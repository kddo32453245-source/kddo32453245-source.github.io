#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AGKUN 밤사이 지표 수집기 — 공개 페이지만 (로그인·쿠키·비밀값 없음)

매일 밤 1회 가볍게 아래 공개 엔드포인트만 읽어서
  metrics/daily/YYYY-MM-DD.json  (KST 날짜별 스냅샷)
  metrics/latest.json            (최신 스냅샷 + 전일 대비 증감)
에 저장한다.

수집 대상 (모두 비로그인 공개 주소)
  1. YouTube @Agkun_Kim / @LowpolyTownStories — 공개 채널 페이지(구독자·영상 수)
     + 공개 RSS(최근 업로드 15편 중 최신 ID·제목)
  2. Gumroad https://kddocean.gumroad.com — HTTP 상태 · 공개 상품 수
  3. GitHub Pages https://kddo32453245-source.github.io/saju/ · /library/ — HTTP 200 헬스체크
  4. 티스토리 https://agkun.tistory.com/rss — 최신 글 제목·날짜

실행
  python collect-metrics.py --dry-run      # 수집만 하고 JSON 을 표준출력 (파일 안 씀)
  python collect-metrics.py                # 수집 후 저장
  python collect-metrics.py --repo-root C:\\Users\\Win\\agkun-hub
"""

from __future__ import annotations

import argparse
import gzip
import html
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
SCHEMA = "agkun-metrics-v1"
COLLECTOR = "pc2-metrics/collect-metrics.py"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

YT_CHANNELS = [
    {
        "key": "Agkun_Kim",
        "handle": "@Agkun_Kim",
        "url": "https://www.youtube.com/@Agkun_Kim",
        # 채널 페이지 파싱이 실패해도 RSS 는 읽을 수 있게 공개 채널 ID 를 보관
        "fallback_channel_id": "UCuCACokBnlsmEJlNsyXtqCQ",
    },
    {
        "key": "LowpolyTownStories",
        "handle": "@LowpolyTownStories",
        "url": "https://www.youtube.com/@LowpolyTownStories",
        "fallback_channel_id": "UCzhPUN6OHjgSp0A2Y_WYXTA",
    },
]

GUMROAD_URL = "https://kddocean.gumroad.com"
GITHUB_PAGES = [
    ("saju", "https://kddo32453245-source.github.io/saju/"),
    ("library", "https://kddo32453245-source.github.io/library/"),
]
TISTORY_RSS_URL = "https://agkun.tistory.com/rss"

YT_NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}


# ------------------------------------------------------------------ HTTP

def http_get(url: str, timeout: int = 25, max_bytes: int = 4_000_000) -> dict:
    """GET 한 번. 예외를 삼키고 결과 dict 로 돌려준다 (body 는 bytes)."""
    req = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    t0 = time.monotonic()
    try:
        with urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", None) or resp.getcode() or 0
            raw = resp.read(max_bytes)
            enc = (resp.headers.get("Content-Encoding") or "").lower()
            if "gzip" in enc:
                raw = gzip.decompress(raw)
            clen = resp.headers.get("Content-Length")
            try:
                content_length = int(clen) if clen else len(raw)
            except (TypeError, ValueError):
                content_length = len(raw)
            return {
                "ok": 200 <= int(status) < 300,
                "status": int(status),
                "url": resp.geturl(),
                "body": raw,
                "charset": resp.headers.get_content_charset() or "utf-8",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "content_length": content_length,
                "error": None,
            }
    except HTTPError as exc:
        return {
            "ok": False,
            "status": int(exc.code),
            "url": url,
            "body": b"",
            "charset": "utf-8",
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
            "content_length": 0,
            "error": "HTTP %s" % exc.code,
        }
    except (URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", None) or exc
        return {
            "ok": False,
            "status": None,
            "url": url,
            "body": b"",
            "charset": "utf-8",
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
            "content_length": 0,
            "error": (type(exc).__name__ + ": " + str(reason))[:200],
        }


def _decode(body: bytes, charset: str = "utf-8") -> str:
    try:
        return body.decode(charset, errors="replace")
    except (LookupError, TypeError):
        return body.decode("utf-8", errors="replace")


# ------------------------------------------------------------------ YouTube

def parse_count(token) -> int | None:
    """'24' · '1,234' · '1.2K' · '3천' → int."""
    if token is None:
        return None
    text = str(token).strip().replace(",", "")
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s*([KkMmBb천만억])?", text)
    if not m:
        return None
    number = float(m.group(1))
    unit = (m.group(2) or "").lower()
    mult = {"k": 1e3, "m": 1e6, "b": 1e9, "천": 1e3, "만": 1e4, "억": 1e8}.get(unit, 1)
    return int(round(number * mult))


def parse_channel_page(html_text: str) -> dict:
    """공개 채널 페이지 HTML 에서 channel_id · 구독자 · 전체 영상 수를 뽑는다."""
    out = {
        "channel_id": None,
        "title": None,
        "subscribers": None,
        "video_count": None,
        "subscribers_text": None,
    }
    m = re.search(r'"externalId"\s*:\s*"(UC[A-Za-z0-9_-]{20,})"', html_text)
    if m:
        out["channel_id"] = m.group(1)
    if not out["channel_id"]:
        m = re.search(r"youtube\.com/channel/(UC[A-Za-z0-9_-]{20,})", html_text)
        if m:
            out["channel_id"] = m.group(1)

    m = re.search(r'"channelMetadataRenderer"\s*:\s*\{\s*"title"\s*:\s*"([^"]+)"', html_text)
    if m:
        out["title"] = m.group(1)

    # 채널 머리말 요약 문구: "24 subscribers, 76 videos" / "구독자 24명, 동영상 76개"
    lm = re.search(r'"accessibilityLabel"\s*:\s*"([^"]*(?:subscribers?|구독자)[^"]*)"', html_text)
    if lm:
        label = lm.group(1)
        out["subscribers_text"] = label
        sm = re.search(r"([0-9][0-9.,]*\s*[KkMmBb]?)\s*subscribers?", label) or re.search(
            r"구독자\s*([0-9][0-9.,]*\s*[천만억]?)", label
        )
        if sm:
            out["subscribers"] = parse_count(sm.group(1))
        vm = re.search(r"([0-9][0-9.,]*\s*[KkMmBb]?)\s*videos?", label) or re.search(
            r"동영상\s*([0-9][0-9.,]*\s*[천만억]?)", label
        )
        if vm:
            out["video_count"] = parse_count(vm.group(1))
    return out


def parse_yt_rss(xml_bytes: bytes) -> dict:
    root = ET.fromstring(xml_bytes)
    title = (root.findtext("a:title", default="", namespaces=YT_NS) or "").strip()
    entries = []
    for e in root.findall("a:entry", YT_NS):
        vid = (e.findtext("yt:videoId", default="", namespaces=YT_NS) or "").strip()
        link_el = e.find("a:link", YT_NS)
        href = link_el.get("href") if link_el is not None else ""
        if not href and vid:
            href = "https://www.youtube.com/watch?v=" + vid
        entries.append(
            {
                "id": vid,
                "title": (e.findtext("a:title", default="", namespaces=YT_NS) or "").strip(),
                "published": (e.findtext("a:published", default="", namespaces=YT_NS) or "").strip(),
                "url": href,
            }
        )
    return {"title": title, "entries": entries}


def collect_youtube(channel: dict, timeout: int) -> dict:
    key = channel["key"]
    handle = channel["handle"]
    url = channel["url"]
    res = {
        "ok": False,
        "handle": handle,
        "url": url,
        "channel_id": None,
        "title": None,
        "subscribers": None,
        "video_count": None,
        "subscribers_text": None,
        "page_ok": False,
        "rss_ok": False,
        "http_status": None,
        "recent_upload_count": 0,
        "recent_upload_ids": [],
        "latest_upload": None,
        "recent_uploads": [],
        "errors": [],
    }

    page = http_get(url, timeout=timeout, max_bytes=4_000_000)
    res["http_status"] = page["status"]
    if page["ok"]:
        text = _decode(page["body"], page["charset"] if page["charset"] else "utf-8")
        parsed = parse_channel_page(text)
        for k in ("channel_id", "title", "subscribers", "video_count", "subscribers_text"):
            if parsed.get(k) is not None:
                res[k] = parsed[k]
        # 채널 페이지가 정상 응답이어도 요약 문구를 못 찾았으면 page_ok 는 False
        res["page_ok"] = parsed.get("subscribers") is not None or parsed.get("video_count") is not None
        if not res["page_ok"]:
            res["errors"].append("channel page: subscriber/video count not found")
    else:
        res["errors"].append("channel page: " + (page["error"] or ("HTTP %s" % page["status"])))

    cid = res["channel_id"] or channel.get("fallback_channel_id")
    if not res["channel_id"] and cid:
        res["channel_id"] = cid
    if cid:
        rss_url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + cid
        rss = http_get(rss_url, timeout=timeout, max_bytes=1_000_000)
        if rss["ok"]:
            try:
                parsed_rss = parse_yt_rss(rss["body"])
                entries = parsed_rss["entries"]
                res["rss_ok"] = True
                res["recent_upload_count"] = len(entries)
                res["recent_upload_ids"] = [e["id"] for e in entries if e.get("id")]
                res["recent_uploads"] = entries[:3]
                res["latest_upload"] = entries[0] if entries else None
                if not res["title"]:
                    res["title"] = parsed_rss["title"]
            except ET.ParseError as exc:
                res["errors"].append("rss parse: " + str(exc)[:120])
        else:
            res["errors"].append("rss: " + (rss["error"] or ("HTTP %s" % rss["status"])))
    else:
        res["errors"].append("channel id not found")

    res["ok"] = bool(res["page_ok"] and res["rss_ok"])
    if not res["errors"]:
        res["errors"] = None
    else:
        res["errors"] = res["errors"][:4]
    return res


# ------------------------------------------------------------------ Gumroad

def parse_gumroad(html_text: str) -> dict:
    """Gumroad 스토어 HTML(Inertia data-page JSON)에서 공개 상품 수를 뽑는다."""
    page_json = None
    m = re.search(r'data-page="([^"]+)"', html_text)
    if m:
        try:
            page_json = json.loads(html.unescape(m.group(1)))
        except (ValueError, TypeError):
            page_json = None
    total = None
    names = []
    if isinstance(page_json, dict):
        props = page_json.get("props") or {}
        for sec in props.get("sections") or []:
            if not isinstance(sec, dict):
                continue
            sr = sec.get("search_results")
            if not isinstance(sr, dict):
                continue
            if total is None and isinstance(sr.get("total"), int):
                total = sr["total"]
            for prod in sr.get("products") or []:
                if isinstance(prod, dict) and prod.get("name") and prod["name"] not in names:
                    names.append(str(prod["name"]))
    if total is None:
        # 마크업이 바뀌었을 때의 최소 대비책
        tm = re.search(r'"search_results"\s*:\s*\{\s*"total"\s*:\s*(\d+)', html_text)
        if tm:
            total = int(tm.group(1))
    return {"product_count": total, "listed_on_page": len(names), "product_names": names[:12]}


def collect_gumroad(timeout: int) -> dict:
    res = {
        "ok": False,
        "url": GUMROAD_URL,
        "http_status": None,
        "elapsed_ms": None,
        "store_title": None,
        "product_count": None,
        "listed_on_page": None,
        "product_names": [],
        "error": None,
    }
    r = http_get(GUMROAD_URL, timeout=timeout, max_bytes=2_000_000)
    res["http_status"] = r["status"]
    res["elapsed_ms"] = r["elapsed_ms"]
    if not r["ok"]:
        res["error"] = r["error"] or ("HTTP %s" % r["status"])
        return res
    text = _decode(r["body"], r["charset"] if r["charset"] else "utf-8")
    tm = re.search(r"<title[^>]*>([^<]+)</title>", text)
    if tm:
        res["store_title"] = html.unescape(tm.group(1)).strip()
    try:
        parsed = parse_gumroad(text)
        res["product_count"] = parsed["product_count"]
        res["listed_on_page"] = parsed["listed_on_page"]
        res["product_names"] = parsed["product_names"]
    except Exception as exc:  # noqa: BLE001 — 한 소스 실패가 전체를 막지 않게
        res["error"] = ("parse: " + str(exc))[:200]
    res["ok"] = r["status"] == 200 and res["product_count"] is not None
    if not res["ok"] and not res["error"]:
        res["error"] = "product_count not found"
    return res


# ------------------------------------------------------------------ GitHub Pages

def collect_pages(timeout: int) -> dict:
    out = {}
    for name, url in GITHUB_PAGES:
        r = http_get(url, timeout=timeout, max_bytes=2048)
        out[name] = {
            "ok": bool(r["status"] == 200),
            "url": url,
            "http_status": r["status"],
            "elapsed_ms": r["elapsed_ms"],
            "bytes": r["content_length"],
            "error": r["error"],
        }
    return out


# ------------------------------------------------------------------ Tistory

def rfc822_to_iso(raw: str) -> str:
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return dt.astimezone(KST).isoformat(timespec="seconds")
    except (TypeError, ValueError, IndexError):
        return ""


def collect_tistory(timeout: int) -> dict:
    res = {
        "ok": False,
        "url": TISTORY_RSS_URL,
        "http_status": None,
        "feed_title": None,
        "item_count": 0,
        "latest_post": None,
        "recent_posts": [],
        "error": None,
    }
    r = http_get(TISTORY_RSS_URL, timeout=timeout, max_bytes=1_500_000)
    res["http_status"] = r["status"]
    if not r["ok"]:
        res["error"] = r["error"] or ("HTTP %s" % r["status"])
        return res
    try:
        root = ET.fromstring(r["body"])
        ch = root.find("channel")
        if ch is None:
            raise ValueError("channel not found")
        res["feed_title"] = (ch.findtext("title") or "").strip()
        posts = []
        for it in ch.findall("item"):
            raw_date = (it.findtext("pubDate") or "").strip()
            posts.append(
                {
                    "title": html.unescape((it.findtext("title") or "").strip()),
                    "url": (it.findtext("link") or "").strip(),
                    "published": rfc822_to_iso(raw_date),
                }
            )
        res["item_count"] = len(posts)
        res["recent_posts"] = posts[:5]
        res["latest_post"] = posts[0] if posts else None
        res["ok"] = True
    except (ET.ParseError, ValueError) as exc:
        res["error"] = ("parse: " + str(exc))[:200]
    return res


# ------------------------------------------------------------------ 조립 · 저장

def _delta(old, new):
    if isinstance(old, int) and isinstance(new, int):
        return new - old
    return None


def build_changes(prev: dict | None, cur: dict) -> dict | None:
    """전날 daily 스냅샷과 비교한 증감. 이전 파일이 없으면 None."""
    if not isinstance(prev, dict):
        return None
    changes = {"previous_date": prev.get("date")}
    for ch in YT_CHANNELS:
        key = ch["key"]
        a = (prev.get("youtube") or {}).get(key) or {}
        b = (cur.get("youtube") or {}).get(key) or {}
        old_ids = set(a.get("recent_upload_ids") or [])
        new_ids = [i for i in (b.get("recent_upload_ids") or []) if i not in old_ids]
        changes["youtube_" + key] = {
            "subscribers_delta": _delta(a.get("subscribers"), b.get("subscribers")),
            "video_count_delta": _delta(a.get("video_count"), b.get("video_count")),
            "new_upload_count": len(new_ids),
            "new_upload_ids": new_ids[:10],
        }
    pg_a = prev.get("gumroad") or {}
    pg_b = cur.get("gumroad") or {}
    changes["gumroad"] = {
        "product_count_delta": _delta(pg_a.get("product_count"), pg_b.get("product_count")),
        "http_status_changed": (
            pg_a.get("http_status") != pg_b.get("http_status")
            if pg_a.get("http_status") is not None
            else None
        ),
    }
    pages_a = prev.get("github_pages") or {}
    pages_b = cur.get("github_pages") or {}
    pages_changed = []
    for name, _ in GITHUB_PAGES:
        pa = pages_a.get(name) or {}
        pb = pages_b.get(name) or {}
        if pa.get("http_status") != pb.get("http_status"):
            pages_changed.append(name)
    changes["github_pages"] = {"status_changed": pages_changed}
    ta = prev.get("tistory") or {}
    tb = cur.get("tistory") or {}
    old_urls = {p.get("url") for p in (ta.get("recent_posts") or [])}
    new_posts = [p for p in (tb.get("recent_posts") or []) if p.get("url") and p.get("url") not in old_urls]
    changes["tistory"] = {
        "item_count_delta": _delta(ta.get("item_count"), tb.get("item_count")),
        "new_post_count": len(new_posts),
        "new_post_titles": [p.get("title") for p in new_posts[:5]],
    }
    return changes


def atomic_write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".tmp")
    text = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def find_previous_daily(daily_dir: Path, today: str) -> dict | None:
    if not daily_dir.is_dir():
        return None
    candidates = sorted(
        p for p in daily_dir.glob("*.json") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem) and p.stem < today
    )
    for p in reversed(candidates):
        try:
            with open(p, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            continue
    return None


def collect_all(timeout: int) -> dict:
    t0 = time.monotonic()
    now = datetime.now(KST)
    today = now.strftime("%Y-%m-%d")

    youtube = {}
    for ch in YT_CHANNELS:
        try:
            youtube[ch["key"]] = collect_youtube(ch, timeout)
        except Exception as exc:  # noqa: BLE001 — 한 소스 실패가 전체를 막지 않게
            youtube[ch["key"]] = {
                "ok": False,
                "handle": ch["handle"],
                "url": ch["url"],
                "errors": [("collect: " + str(exc))[:200]],
            }
    try:
        gumroad = collect_gumroad(timeout)
    except Exception as exc:  # noqa: BLE001
        gumroad = {"ok": False, "url": GUMROAD_URL, "error": ("collect: " + str(exc))[:200]}
    try:
        pages = collect_pages(timeout)
    except Exception as exc:  # noqa: BLE001
        pages = {name: {"ok": False, "url": url, "error": ("collect: " + str(exc))[:200]} for name, url in GITHUB_PAGES}
    try:
        tistory = collect_tistory(timeout)
    except Exception as exc:  # noqa: BLE001
        tistory = {"ok": False, "url": TISTORY_RSS_URL, "error": ("collect: " + str(exc))[:200]}

    checks = {
        "youtube:" + YT_CHANNELS[0]["key"]: bool(youtube[YT_CHANNELS[0]["key"]].get("ok")),
        "youtube:" + YT_CHANNELS[1]["key"]: bool(youtube[YT_CHANNELS[1]["key"]].get("ok")),
        "gumroad": bool(gumroad.get("ok")),
        "github_pages:saju": bool((pages.get("saju") or {}).get("ok")),
        "github_pages:library": bool((pages.get("library") or {}).get("ok")),
        "tistory": bool(tistory.get("ok")),
    }
    failed = [k for k, ok in checks.items() if not ok]

    return {
        "schema": SCHEMA,
        "date": today,
        "collected_at": now.isoformat(timespec="seconds"),
        "collected_at_utc": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "collector": COLLECTOR,
        "duration_ms": int((time.monotonic() - t0) * 1000),
        "summary": {
            "sources_total": len(checks),
            "sources_ok": len(checks) - len(failed),
            "all_ok": len(failed) == 0,
            "failed": failed,
        },
        "youtube": youtube,
        "gumroad": gumroad,
        "github_pages": pages,
        "tistory": tistory,
    }


def print_summary(data: dict) -> None:
    s = data["summary"]
    print(
        "[metrics] %s %s — %d/%d OK (%dms)"
        % (
            data["date"],
            data["collected_at"][11:19],
            s["sources_ok"],
            s["sources_total"],
            data["duration_ms"],
        )
    )
    for key, yt in data["youtube"].items():
        latest = yt.get("latest_upload") or {}
        print(
            "  youtube %-19s ok=%s subscribers=%s video_count=%s latest=%s %s"
            % (key, yt.get("ok"), yt.get("subscribers"), yt.get("video_count"), latest.get("id"), (latest.get("title") or "")[:40])
        )
        if yt.get("errors"):
            print("    errors: " + " | ".join(yt["errors"]))
    g = data["gumroad"]
    print(
        "  gumroad             ok=%s status=%s products=%s listed=%s"
        % (g.get("ok"), g.get("http_status"), g.get("product_count"), g.get("listed_on_page"))
    )
    if g.get("error"):
        print("    error: " + str(g["error"]))
    for name, pg in data["github_pages"].items():
        print("  pages %-13s ok=%s status=%s %sms %sB" % (name, pg.get("ok"), pg.get("http_status"), pg.get("elapsed_ms"), pg.get("bytes")))
    t = data["tistory"]
    lp = t.get("latest_post") or {}
    print("  tistory             ok=%s items=%s latest=%r %s" % (t.get("ok"), t.get("item_count"), (lp.get("title") or "")[:50], lp.get("published")))
    if t.get("error"):
        print("    error: " + str(t["error"]))
    if s["failed"]:
        print("  FAILED: " + ", ".join(s["failed"]))


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001 — 콘솔 인코딩이 다를 때만 무시
        pass

    default_root = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser(description="AGKUN 밤사이 지표 수집기 (공개 페이지만)")
    ap.add_argument("--repo-root", default=str(default_root), help="agkun-hub 저장소 루트 (기본: 이 스크립트 기준)")
    ap.add_argument("--dry-run", action="store_true", help="수집만 하고 JSON 을 표준출력 (파일 저장 안 함)")
    ap.add_argument("--timeout", type=int, default=25, help="HTTP 요청 1회 타임아웃 초 (기본 25)")
    args = ap.parse_args(argv)

    timeout = max(5, min(int(args.timeout), 120))
    data = collect_all(timeout)
    summary = data["summary"]

    if summary["sources_ok"] == 0:
        print("[metrics] 모든 소스 수집 실패 — 저장하지 않음", file=sys.stderr)
        print_summary(data)
        return 1

    repo_root = Path(args.repo_root).resolve()
    daily_dir = repo_root / "metrics" / "daily"
    latest_path = repo_root / "metrics" / "latest.json"

    prev = find_previous_daily(daily_dir, data["date"])
    latest = dict(data)
    latest["changes_vs_previous"] = build_changes(prev, data)

    if args.dry_run:
        print(json.dumps(latest, ensure_ascii=False, indent=2))
        return 0

    daily_path = daily_dir / (data["date"] + ".json")
    atomic_write_json(daily_path, data)
    atomic_write_json(latest_path, latest)
    print_summary(data)
    print("[metrics] saved %s, %s" % (daily_path.relative_to(repo_root).as_posix(), latest_path.relative_to(repo_root).as_posix()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
