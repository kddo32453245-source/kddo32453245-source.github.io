#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""관제실 — 라이브·사이트 감시 + 폰 알림 (PC 1 · 5분마다)  AG-20261220-PC-02 추가 활용 (대표 지시 12/20 19:42)

공개 페이지만 확인(로그인·쿠키·키 없음):
  - 유튜브 라이브 2개(AGKUN·Lowpoly)가 켜져 있는지
  - 사주웹·자료실·Gumroad 등이 열리는지
상태가 바뀔 때만 ntfy(무료 푸시)로 폰에 알림:
  - 2회 연속 실패(약 10분)면 "꺼짐" 알림, 다시 켜지면 "복구" 알림 (1회 실패는 기록만, 복귀하면 리셋)
  - 꺼진 채로 있으면 60분마다 한 번 더 알림
  - 라이브 판정: '꺼짐'으로 보이면 2초 뒤 한 번 더 확인 (2026-12-29 유튜브 레이아웃 변경 반영)
알림 주소(ntfy 토픽)는 이 PC 의 config.json 에만 저장 — 저장소·공개 미러에 올리지 않음.

사용
  python watchdog.py --base C:\Users\Win\AGKUN-Watch            # 1회 점검 (예약 작업이 5분마다 부름)
  python watchdog.py --base ... --test                           # 폰으로 시험 알림
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
LIVES = [
    ("AGKUN 라이브", "https://www.youtube.com/@Agkun_Kim/live"),
    ("Lowpoly 라이브", "https://www.youtube.com/@LowpolyTownStories/live"),
]
SITES = [
    ("사주웹", "https://kddo32453245-source.github.io/saju/"),
    ("자료실", "https://kddo32453245-source.github.io/library/"),
    ("Gumroad", "https://kddocean.gumroad.com"),
]
# 봇 확인 화면(403/429)일 때 한 번 더 확인할 공개 페이지 — 이게 열리면 사이트는 정상
FALLBACK = {
    "Gumroad": "https://kddocean.gumroad.com/l/saju-practical-guide-ko",
}
# 403/429 응답이 '봇 확인 화면'인지 가리는 표시 (Cloudflare 등). 이 표시가 없으면 진짜 접근 오류로 본다
CHALLENGE_MARKERS = ("cf-chl", "challenge-platform", "just a moment", "attention required",
                     "cf_chl_opt", "captcha", "verify you are human", "checking your browser")
UNKNOWN_ALERT_N = 36  # '확인 불가'가 연속 36회(약 3시간)면 한 번 알림 — 꺼짐 알림과 구분
PC2_STATUS = "https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/status/pc2.json"
SELF_URL = "https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/extras/watchdog.py"
PC2_STALE_MIN = 75   # 우체부가 30분마다 갱신 + 캐시 여유
FAILS_TO_ALERT = 2
REMIND_MIN = 60
LIVE_RECHECK_WAIT_S = 2  # 라이브 페이지가 '꺼짐'으로 보이면 잠깐 기다렸다 한 번 더 확인 (순간 빈 화면 대비)


def get(url: str, timeout: int = 25) -> tuple[int, str]:
    req = Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9",
                                "Accept-Encoding": "gzip"})
    with urlopen(req, timeout=timeout) as r:
        body = r.read(6_000_000)
        if r.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        return r.status, body.decode("utf-8", "replace")


def is_challenge(e: HTTPError) -> bool:
    """403/429 가 봇 확인 화면인지 (헤더·본문 표시로 판정). 표시가 없으면 False = 진짜 오류"""
    if e.code not in (403, 429):
        return False
    hdr = {k.lower(): str(v).lower() for k, v in (e.headers or {}).items()}
    if hdr.get("cf-mitigated") == "challenge":
        return True
    try:
        body = e.read(200_000)
        if (e.headers or {}).get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        text = body.decode("utf-8", "replace").lower()
    except Exception:
        text = ""
    return any(m in text for m in CHALLENGE_MARKERS)


def check_site(name: str, url: str) -> tuple[bool | None, str]:
    """True=정상 · False=실패(알림 대상) · None=판정 보류(WARN 미확인)"""
    try:
        st, _ = get(url)
        return (200 <= st < 400, f"HTTP {st}")
    except HTTPError as e:
        if not is_challenge(e):
            return (False, f"HTTP {e.code}")  # 봇 확인 화면이 아닌 403 포함 → 진짜 실패
        fb = FALLBACK.get(name)
        if fb:
            try:
                st2, _ = get(fb)
                if 200 <= st2 < 400:
                    return (True, f"HTTP {e.code} 봇 확인(접근 제한) · 상품 페이지 HTTP {st2} 정상")
            except HTTPError as e2:
                if not is_challenge(e2):
                    return (False, f"HTTP {e.code} 봇 확인 · 상품 페이지 HTTP {e2.code} 실패")
            except (URLError, TimeoutError, OSError):
                pass
        return (None, f"WARN 미확인: 봇 확인 화면(HTTP {e.code})")
    except (URLError, TimeoutError, OSError) as e:
        return (None, f"확인 실패 {type(e).__name__}")


def is_live(html: str) -> bool:
    """라이브 페이지 HTML 이 '지금 방송 중'인지.

    2026-12-29 유튜브 레이아웃 변경: 라이브 표시가 videoPrimaryInfoRenderer > viewCount >
    videoViewCountRenderer 안의 "isLive":true 로 옮겨갔다 (isLiveNow·videoDetails.isLive 사라짐).
    옛 표시도 레이아웃이 되돌아가는 경우를 대비해 함께 본다.
    """
    key = '"videoPrimaryInfoRenderer":{"title"'
    i = html.find(key)
    while i != -1:  # 이 채널의 현재 영상 기본 정보 블록 안에만 라이브 표시가 있는지
        if '"isLive":true' in html[i:i + 4000]:
            return True
        i = html.find(key, i + 1)
    if '"isLiveNow":true' in html:
        return True
    return bool(re.search(r'"videoDetails":\{[^}]*"isLive":true', html))


def check_all() -> dict[str, tuple[bool, str]]:
    res: dict[str, tuple[bool, str]] = {}
    for name, url in LIVES:
        try:
            _, html = get(url)
            ok = is_live(html)
        except (HTTPError, URLError, TimeoutError, OSError) as e:
            res[name] = (None, f"확인 실패 {type(e).__name__}")  # 내 PC 인터넷 문제일 수 있음 → 판정 보류
            continue
        if not ok:
            time.sleep(LIVE_RECHECK_WAIT_S)  # 꺼짐으로 보이면 한 번 더 확인 — 순간 응답 튐(빈 화면) 대비
            try:
                _, html2 = get(url)
                ok = is_live(html2)
            except (HTTPError, URLError, TimeoutError, OSError):
                pass
        res[name] = (ok, "방송 중" if ok else "방송 꺼짐(라이브 페이지에 방송 없음)")
    # PC 2 생존 신호 (우체부가 30분마다 공개 미러에 올림)
    try:
        _, body = get(PC2_STATUS + f"?t={int(time.time())}")
        d = json.loads(body)
        age = (time.time() - d.get("ts", 0)) / 60
        bad = d.get("counts", {}).get("fail", 0) + d.get("counts", {}).get("late", 0)
        if age > PC2_STALE_MIN:
            res["PC 2"] = (False, f"생존 신호 {age:.0f}분째 없음 — PC 2 멈춤 또는 우체부 정지")
        else:
            res["PC 2"] = (True, f"정상 (작업 이상 {bad}개)")
            res["PC 2 자동 작업"] = (bad == 0, "이상 없음" if bad == 0 else
                                 "이상: " + ", ".join(f"{k}({v['state']})" for k, v in d.get("tasks", {}).items() if v.get("state") != "ok"))
    except HTTPError as e:
        res["PC 2"] = (None if e.code == 404 else False, f"생존 신호 HTTP {e.code}")  # 404 = 아직 우체부 설치 전
    except (URLError, TimeoutError, OSError, ValueError) as e:
        res["PC 2"] = (None, f"확인 실패 {type(e).__name__}")
    for name, url in SITES:
        res[name] = check_site(name, url)
    return res


def notify(cfg: dict, title: str, msg: str, prio: str = "default") -> bool:
    """ntfy JSON 발행 — 한글 제목·본문 그대로 (헤더 인코딩 문제 없음)"""
    topic = cfg.get("ntfy_topic")
    if not topic:
        return False
    payload = {"topic": topic, "title": title, "message": msg,
               "priority": 5 if prio == "high" else 3,
               "tags": ["rotating_light"] if prio == "high" else ["white_check_mark"]}
    req = Request(cfg.get("ntfy_server", "https://ntfy.sh").rstrip("/"), method="POST",
                  data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                  headers={"Content-Type": "application/json", "User-Agent": "agkun-watchdog"})
    try:
        with urlopen(req, timeout=20):
            return True
    except (HTTPError, URLError, TimeoutError, OSError):
        return False


def evaluate(state: dict, res: dict[str, tuple[bool | None, str]], now: float) -> list[tuple[str, str, str]]:
    """점검 결과를 상태에 반영하고, 낼 알림 목록 (kind, name, why) 을 돌려준다.

    꺼짐은 FAILS_TO_ALERT(2)회 연속 실패해야 한 번만 알림 · 정상(isLive)으로 돌아오면 실패 카운터 리셋.
    """
    alerts: list[tuple[str, str, str]] = []
    for name, (ok, why) in res.items():
        s = state.get(name, {"down": False, "fails": 0, "last_alert": 0})
        if ok is None:
            s["unknown"] = s.get("unknown", 0) + 1
            if s["unknown"] == UNKNOWN_ALERT_N:
                alerts.append(("확인 불가 지속", name, why))
            state[name] = s
            continue
        if ok:
            if s["down"]:
                alerts.append(("복구", name, why))
            state[name] = {"down": False, "fails": 0, "last_alert": 0, "unknown": 0}
            continue
        s["unknown"] = 0
        s["fails"] = s.get("fails", 0) + 1
        if not s["down"] and s["fails"] >= FAILS_TO_ALERT:
            s["down"] = True
            s["last_alert"] = now
            alerts.append(("꺼짐", name, why))
        elif s["down"] and name != "PC 2 자동 작업" and now - s.get("last_alert", 0) >= REMIND_MIN * 60:
            s["last_alert"] = now
            alerts.append(("계속 꺼짐", name, why))
        state[name] = s
    return alerts


def self_update(base: Path) -> None:
    """6시간마다 공개 미러의 최신 watchdog.py 로 스스로 갱신 (문법 검사 통과한 것만)"""
    stamp = base / "self_update.stamp"
    if stamp.exists() and time.time() - stamp.stat().st_mtime < 6 * 3600:
        return
    stamp.write_text(str(int(time.time())), encoding="utf-8")
    try:
        _, new = get(SELF_URL + f"?t={int(time.time())}")
        me = Path(__file__)
        if new and new != me.read_text(encoding="utf-8") and "def main" in new:
            compile(new, "watchdog.py", "exec")
            tmp = me.with_suffix(".new")
            tmp.write_text(new, encoding="utf-8")
            os.replace(tmp, me)
            print("watchdog: 최신판으로 갱신")
    except Exception:
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="점검만 하고 알림·상태 저장 안 함 (검증용)")
    ap.add_argument("--once", action="store_true", help="1회 점검 (기본 동작과 같음, 호환용)")
    a = ap.parse_args()
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")  # cp949 콘솔에서도 한글·이모지로 멈추지 않게
        except Exception:
            pass
    base = Path(a.base)
    cfg = json.loads((base / "config.json").read_text(encoding="utf-8-sig"))
    sp = base / "state.json"
    state = json.loads(sp.read_text(encoding="utf-8-sig")) if sp.exists() else {}
    now = time.time()
    stamp = datetime.now(KST).strftime("%m-%d %H:%M")
    if not a.dry_run:
        self_update(base)
    if a.test:
        ok = notify(cfg, "AGKUN 관제실", f"[{stamp}] 시험 알림이에요. 이게 보이면 연결 완료.")
        print("시험 알림", "OK" if ok else "실패")
        return 0 if ok else 1

    res = check_all()
    if a.dry_run:
        for k, v in res.items():
            print(f"{k}: {'OK' if v[0] else ('WARN' if v[0] is None else 'FAIL')} — {v[1]}")
        return 0
    # 내 PC 인터넷이 통째로 안 되면(전부 확인 실패) 알림 없이 끝냄
    if all(v[0] is None for v in res.values()):
        print(f"[{stamp}] 전부 확인 실패 — 이 PC 인터넷 문제로 보고 판정 보류")
        return 0
    alerts = evaluate(state, res, now)
    for kind, name, why in alerts:
        high = kind not in ("복구", "확인 불가 지속")
        notify(cfg, f"AGKUN 관제실 · {name} {kind}", f"[{stamp}] {name}: {why}", "high" if high else "default")
    sp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    line = f"[{stamp}] " + " · ".join(f"{k}={'OK' if v[0] else ('?' if v[0] is None else 'X')}" for k, v in res.items())
    warns = [f"{k}({v[1]})" for k, v in res.items() if v[0] is None and "WARN" in v[1]]
    if warns:
        line += " | WARN: " + ", ".join(warns)
    if alerts:
        line += " | 알림: " + ", ".join(f"{n} {k}" for k, n, _ in alerts)
    print(line)
    with open(base / "watch.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
