#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""lowpoly-live-sync — @LowpolyTownStories 24H 라이브 '신작 자동 합류' (PC 2 전용)

독립 폴더 `C:\agkun-live-lowpoly\` 만 쓴다. 기존 @Agkun_Kim 24H 라이브
(live_segments.py · agkun-allow.txt) 와 폴더 · 상태 · 락 · 예약 작업 이름이 모두 다르다.
스트림 키는 이 스크립트가 읽지도 쓰지도 않는다 — 송출은 start-lowpoly-live24h.bat 이
`C:\agkun-live-lowpoly\stream_key.txt` 에서 직접 읽는다.

한 번 실행(sync)이 하는 일
  1) agkun-hub 의 upload_done/*.result.json · roblox-done/*.json 스캔
  2) lowpoly-allow.txt 에 '공개 완료된 Lowpoly 신작' 자동 추가
     (하드 블랙리스트 candle · mirror · r2 · r3 · chicken 은 절대 편입 안 함)
  3) 공개가 끝난 허용작의 9:16 숏츠 → 1920x1080 30fps H.264 + AAC 48k stereo 조각 생성
     (기본 레이아웃: 블러 배경 + 가운데 9:16 원본 / letterbox 선택 가능)
  4) playlist.txt(ffconcat) 를 os.replace 로 원자적 교체
     → 송출 중인 ffmpeg 는 끊기지 않고, 다음 재연결(다음 바퀴)부터 새 목록을 -c copy 로 흘린다.

안전 규칙
  - 공개 전(예약 시각 전) 숏츠는 조각으로 만들지 않는다 → 미공개 유출 0.
  - allow 에 없는 작품은 절대 편입하지 않는다.
  - 블랙리스트 토큰이 이름에 들어가면 allow 에 있어도 제외한다.
  - agkun-hub · 업로더 · 기존 라이브 파일은 읽기만 한다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path, PureWindowsPath

KST = timezone(timedelta(hours=9))
CHANNEL_ID_LOWPOLY = "UCzhPUN6OHjgSp0A2Y_WYXTA"

# 하드 블랙리스트 (폐기 건) — allow 에 적혀 있어도 절대 편입하지 않는다.
BLACKLIST = ("candle", "mirror", "r2", "r3", "chicken")
# 초기 허용 목록 (2027-01-01 완주·예약 확정 Roblox Studio 30fps 신작 5편)
SEED_KEYS = ("appalachia-02", "waterpark-02", "reststop-01", "polaroid-01", "laketown-01")
SEED_AUTO_SINCE = "2027-01-02T00:00:00+09:00"

ID_RE = re.compile(r"^yt-\d{8}-lowpoly-(?P<key>[A-Za-z0-9][A-Za-z0-9._-]{0,60})$")
ROBLOX_RE = re.compile(r"^rb-\d{8}-(?P<key>[A-Za-z0-9][A-Za-z0-9._-]{0,60})$")
KEY_OK_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,60}$")

# 조각 규격 (모든 조각이 같아야 ffmpeg -c copy concat 이 된다)
PROFILE = {
    "width": 1920, "height": 1080, "fps": 30,
    "preset": "veryfast", "vbitrate": "3000k", "abitrate": "128k", "threads": 2,
}
DEFAULT_MAX_SECONDS = 41400          # 11h30m — 유튜브 12시간 VOD 한도 전 재연결
PLAYLIST_MARGIN_SEC = 600
LOCK_TTL_SEC = 40 * 60               # 락이 이보다 오래되면 죽은 실행으로 보고 넘어간다
MIN_SRC_SEC = 3.0
MAX_SRC_SEC = 900.0
BELOW_NORMAL = 0x00004000            # Windows BELOW_NORMAL_PRIORITY_CLASS

ALLOW_HEADER = (
    "# Lowpoly 24H 라이브 송출 허용 목록 — 한 줄에 작품 key 하나 (날짜·확장자 없음)\n"
    "#   예: appalachia-02  ← upload id 'yt-20270101-lowpoly-appalachia-02' 의 key\n"
    "# 규칙\n"
    "#  - 여기 있는 작품 중 '@LowpolyTownStories 업로드 성공(status ok) + 공개 시각이 지난' 것만 조각으로 만들어 송출한다.\n"
    "#  - 미공개(예약 시각 전) 작품은 조각으로 만들지 않는다 → 미공개 유출 0.\n"
    "#  - 하드 블랙리스트(폐기): candle · mirror · r2 · r3 · chicken → allow 에 있어도 절대 제외.\n"
    "#  - upload_done 에 새 Lowpoly 공개 성공 건이 생기면 sync 가 auto_since 이후 건만 이 파일 아래에 자동 추가한다.\n"
)
AUTO_SECTION = "# auto_added — upload_done 공개 성공 건 자동 추가"


# ──────────────────────────────────────────────────────────── 기본 도구

def log(msg: str, base: Path | None = None) -> None:
    line = time.strftime("[%Y-%m-%d %H:%M:%S] ") + msg
    try:
        print(line, flush=True)
    except Exception:
        pass
    if base is not None:
        try:
            d = Path(base) / "logs"
            d.mkdir(parents=True, exist_ok=True)
            with open(d / "sync.log", "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass


def safe_stdout() -> None:
    for name in ("stdout", "stderr"):
        try:
            getattr(sys, name).reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def parse_time(s) -> datetime | None:
    if not isinstance(s, str) or not s.strip():
        return None
    t = s.strip()
    if t.endswith("Z"):
        t = t[:-1] + "+00:00"
    dt = None
    try:
        dt = datetime.fromisoformat(t)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(t, fmt)
                break
            except ValueError:
                continue
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return dt


def iso_kst(dt: datetime) -> str:
    return dt.astimezone(KST).isoformat(timespec="seconds")


def atomic_write_text(path: Path, text: str, retries: int = 10) -> None:
    """같은 폴더의 임시 파일에 쓰고 os.replace 로 원자적 교체(Windows 점유 시 재시도)."""
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    last: Exception | None = None
    for _ in range(retries):
        try:
            os.replace(tmp, path)
            return
        except PermissionError as e:      # 다른 프로세스가 잠깐 읽는 중 (Windows)
            last = e
            time.sleep(0.5)
    try:
        tmp.unlink()
    except OSError:
        pass
    raise last if last else OSError(f"replace failed: {path}")


# ──────────────────────────────────────────────────────────── 규칙 (순수 함수)

def key_tokens(key: str) -> list[str]:
    return [t for t in re.split(r"[-._\s]+", str(key).lower()) if t]


def is_blacklisted(key: str) -> bool:
    """폐기 건 하드 차단 — 이름의 토큰 단위로 본다 (mirror-02-v21 · r2-lie · b-chicken …)."""
    toks = key_tokens(key)
    return any(t in BLACKLIST for t in toks)


def upload_key(upload_id: str) -> str | None:
    m = ID_RE.match(str(upload_id or ""))
    return m.group("key").lower() if m else None


def roblox_key(job_id: str) -> str | None:
    m = ROBLOX_RE.match(str(job_id or ""))
    return m.group("key").lower() if m else None


def released_at(rec: dict) -> datetime | None:
    """공개가 된(또는 공개될) 시각 — 자동 추가 기준선(auto_since) 비교용."""
    priv = (rec.get("privacy") or "").lower()
    if priv == "public":
        return parse_time(rec.get("uploaded_at")) or parse_time(rec.get("publish_at"))
    if priv == "scheduled":
        return parse_time(rec.get("publish_at"))
    return None


def is_public_now(rec: dict, now: datetime) -> bool:
    """'공개 성공' 인가 — status ok + video_id + (public 이거나 예약 공개 시각이 지났다)."""
    if (rec.get("status") or "").lower() != "ok" or not rec.get("video_id"):
        return False
    priv = (rec.get("privacy") or "").lower()
    if priv == "public":
        return True
    if priv == "scheduled":
        t = parse_time(rec.get("publish_at"))
        return bool(t and t <= now)
    return False


def ffconcat_line(path) -> str:
    """ffconcat 목록 한 줄 — Windows 경로도 'C:/...' 슬래시 형태로."""
    s = str(path)
    if re.match(r"^[A-Za-z]:[\\/]", s) or ("\\" in s):
        s = PureWindowsPath(s).as_posix()
    return "file '" + s + "'"


# ──────────────────────────────────────────────────────────── 파일 읽기/쓰기

def seed_allow_text(auto_since_iso: str) -> str:
    return (ALLOW_HEADER + f"# auto_since={auto_since_iso}\n" + "\n".join(SEED_KEYS) + "\n")


def read_allow(path: Path) -> tuple[list[str], str | None]:
    entries: list[str] = []
    auto_since = None
    if not Path(path).exists():
        return entries, None
    for raw in Path(path).read_text(encoding="utf-8-sig").splitlines():
        s = raw.strip()
        if not s:
            continue
        if s.startswith("#"):
            m = re.search(r"auto_since\s*=\s*([0-9T:.+\-]+)", s)
            if m:
                auto_since = m.group(1)
            continue
        key = s.split("#", 1)[0].strip()
        if key and key not in entries:
            entries.append(key)
    return entries, auto_since


def set_auto_since(path: Path, iso: str) -> None:
    """헤더 주석 블록 바로 뒤에 auto_since 줄을 넣는다(기존 목록·주석 보존)."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    idx = 0
    while idx < len(lines) and lines[idx].strip().startswith("#"):
        idx += 1
    lines.insert(idx, f"# auto_since={iso}")
    atomic_write_text(path, "\n".join(lines) + "\n")


def append_allow_keys(path: Path, keys: list[str]) -> None:
    text = Path(path).read_text(encoding="utf-8-sig") if Path(path).exists() else ALLOW_HEADER
    if text and not text.endswith("\n"):
        text += "\n"
    if AUTO_SECTION not in text:
        text += AUTO_SECTION + "\n"
    for k in keys:
        text += k + "\n"
    atomic_write_text(path, text)


def load_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def load_state(base: Path) -> dict:
    st = load_json(base / "state" / "sync.json", {})
    if not isinstance(st, dict):
        st = {}
    st.setdefault("version", 1)
    st.setdefault("segments", {})
    return st


def save_state(base: Path, state: dict) -> None:
    d = base / "state"
    d.mkdir(parents=True, exist_ok=True)
    atomic_write_text(d / "sync.json", json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def load_config(base: Path) -> dict:
    c = load_json(base / "config.json", {})
    return c if isinstance(c, dict) else {}


# ──────────────────────────────────────────────────────────── 스캔 (읽기 전용)

def scan_upload_results(hub: Path | None) -> list[dict]:
    out: list[dict] = []
    if not hub:
        return out
    d = Path(hub) / "upload_done"
    if not d.is_dir():
        return out
    for p in sorted(d.glob("*.result.json")):
        j = load_json(p, None)
        if not isinstance(j, dict):
            continue
        uid = str(j.get("id") or p.name[: -len(".result.json")])
        ch = str(j.get("channel") or "").lower()
        chid = str(j.get("channel_id") or "")
        out.append({
            "id": uid,
            "key": upload_key(uid),
            "lowpoly": ch == "lowpoly" or chid == CHANNEL_ID_LOWPOLY,
            "status": str(j.get("status") or "").lower(),
            "privacy": str(j.get("privacy") or "").lower(),
            "publish_at": j.get("publish_at"),
            "uploaded_at": j.get("uploaded_at"),
            "video_id": j.get("video_id"),
            "title": j.get("title") or "",
        })
    return out


def scan_roblox_done(hub: Path | None) -> dict:
    out: dict = {}
    if not hub:
        return out
    d = Path(hub) / "roblox-done"
    if not d.is_dir():
        return out
    for p in sorted(d.glob("rb-*.json")):
        j = load_json(p, None)
        if not isinstance(j, dict):
            continue
        job = str(j.get("job_id") or p.stem)
        k = roblox_key(job)
        if not k:
            continue
        out[k] = {"job_id": job, "status": str(j.get("status") or ""),
                  "title": str(j.get("title") or ""), "finished_at": j.get("finished_at")}
    return out


def resolve_source(key: str, rec: dict | None, base: Path, hub: Path | None,
                   inbox: Path | None, media: Path | None) -> Path | None:
    """영상 원본 찾기 — 로컬 incoming → hub 미디어 → (아직 안 지워진) yt-inbox."""
    uid = rec.get("id") if rec else None
    cands: list[Path] = [base / "incoming" / f"{key}.mp4"]
    if uid:
        cands.append(base / "incoming" / f"{uid}.mp4")
    if media:
        cands.append(Path(media) / f"{key}.mp4")
        if uid:
            cands.append(Path(media) / f"{uid}.mp4")
    if hub:
        cands.append(Path(hub) / "jobs" / "out" / f"{key}.mp4")
    if uid and inbox:
        cands.append(Path(inbox) / "inbox" / uid / "video.mp4")
    for c in cands:
        try:
            if c.is_file() and c.stat().st_size > 0:
                return c
        except OSError:
            continue
    return None


# ──────────────────────────────────────────────────────────── ffmpeg / ffprobe

def run_low(cmd: list[str], timeout: int) -> int:
    kw: dict = {}
    if os.name == "nt":
        kw["creationflags"] = BELOW_NORMAL
    else:
        cmd = ["nice", "-n", "10"] + cmd
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, **kw)
    except subprocess.TimeoutExpired:
        return 124
    except OSError as e:
        sys.stderr.write(f"run_low: {e}\n")
        return 127
    if r.returncode != 0:
        sys.stderr.write((r.stderr or "")[-1500:] + "\n")
    return r.returncode


def _f(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def ffprobe(path: Path) -> dict | None:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        if r.returncode != 0:
            return None
        j = json.loads(r.stdout or "{}")
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    streams = j.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur = _f((j.get("format") or {}).get("duration"))
    if v is None:
        return {"has_video": False, "has_audio": a is not None, "duration": dur}
    fps = 0.0
    rate = v.get("avg_frame_rate") or v.get("r_frame_rate") or "0/1"
    try:
        n, d = rate.split("/")
        fps = float(n) / float(d) if float(d) else 0.0
    except (ValueError, ZeroDivisionError):
        pass
    return {
        "has_video": True, "has_audio": a is not None,
        "width": int(v.get("width") or 0), "height": int(v.get("height") or 0),
        "vcodec": v.get("codec_name"), "acodec": (a or {}).get("codec_name"),
        "fps": fps, "duration": dur,
        "sample_rate": int(_f((a or {}).get("sample_rate"))),
        "channels": int(_f((a or {}).get("channels"))),
    }


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_filter(layout: str, width: int, height: int, fps: int) -> str:
    if layout == "letterbox":
        return (f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,fps={fps},format=yuv420p[v]")
    # blur (기본): 9:16 원본을 높이에 꽉 맞춰 가운데 두고, 좌우는 같은 화면 확대 + 블러로 채운다
    return ("[0:v]split=2[bs][fs];"
            f"[bs]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},boxblur=24:2,setsar=1[bg];"
            f"[fs]scale=-2:{height}:flags=bicubic,setsar=1[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,fps={fps},format=yuv420p[v]")


def encode_segment(src: Path, out: Path, *, layout: str = "blur", vbitrate: str = "3000k",
                   abitrate: str = "128k", preset: str = "veryfast", threads: int = 2,
                   width: int = 1920, height: int = 1080, fps: int = 30,
                   duration: float = 0.0, has_audio: bool = True, timeout: int = 3600) -> bool:
    """9:16 숏츠 1편 → 1920x1080 30fps H.264 + AAC 48k stereo 조각 1개(임시파일 → os.replace)."""
    gop = fps * 2
    vb = vbitrate[:-1] if vbitrate.lower().endswith("k") else vbitrate
    try:
        bufsize = f"{int(float(vb) * 2)}k"
    except ValueError:
        bufsize = vbitrate
    vf = build_filter(layout, width, height, fps)
    tmp = out.with_name(out.name + ".part.mp4")
    cmd: list[str] = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src)]
    if not has_audio:
        cmd += ["-f", "lavfi", "-t", f"{max(duration, 0.1):.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-filter_complex", vf, "-map", "[v]", "-map", "0:a:0" if has_audio else "1:a:0",
            "-c:v", "libx264", "-preset", preset, "-profile:v", "high", "-threads", str(threads),
            "-g", str(gop), "-keyint_min", str(gop), "-sc_threshold", "0",
            "-b:v", vbitrate, "-maxrate", vbitrate, "-bufsize", bufsize, "-x264-params", "nal-hrd=cbr",
            "-c:a", "aac", "-b:a", abitrate, "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", str(tmp)]
    rc = run_low(cmd, timeout)
    try:
        if rc == 0 and tmp.exists() and tmp.stat().st_size > 0:
            os.replace(tmp, out)
            return True
    except OSError:
        pass
    try:
        if tmp.exists():
            tmp.unlink()
    except OSError:
        pass
    return False


# ──────────────────────────────────────────────────────────── 판정 · 재생목록

def evaluate_entries(entries: list[str], results: list[dict], roblox: dict, now: datetime,
                     base: Path, hub: Path | None, inbox: Path | None, media: Path | None) -> list[dict]:
    by_key: dict[str, list[dict]] = {}
    for r in results:
        if r.get("lowpoly") and r.get("key"):
            by_key.setdefault(r["key"], []).append(r)
    plans: list[dict] = []
    for k in entries:
        p: dict = {"key": k, "status": "unknown", "detail": "", "result": None, "src": None}
        plans.append(p)
        if is_blacklisted(k):
            p["status"], p["detail"] = "blocked", "하드 블랙리스트(폐기) — 절대 제외"
            continue
        rs = by_key.get(k, [])
        ok = [r for r in rs if r.get("status") == "ok" and r.get("video_id")]
        if rs and not ok:
            p["status"] = "rejected"
            p["detail"] = "업로드 결과 status=" + (rs[-1].get("status") or "?")
            continue
        rec = None
        if ok:
            pub = [r for r in ok if is_public_now(r, now)]
            if pub:
                rec = sorted(pub, key=lambda r: str(r.get("publish_at") or r.get("uploaded_at") or ""))[0]
            else:
                rec = sorted(ok, key=lambda r: str(r.get("publish_at") or r.get("uploaded_at") or ""))[-1]
                p["result"] = rec
                p["status"] = "waiting_public"
                p["detail"] = "공개 예약 " + str(rec.get("publish_at") or rec.get("uploaded_at") or "?")
                continue
            p["result"] = rec
        rb = roblox.get(k)
        if rb:
            p["roblox"] = rb
        src = resolve_source(k, rec, base, hub, inbox, media)
        p["src"] = src
        if src is None:
            p["status"] = "no_source"
            p["detail"] = ("영상 파일 없음 (incoming·media 대기)" if rec
                           else "upload 결과 없음 · 영상 파일 없음")
            continue
        p["status"] = "ready"
        p["detail"] = (f"video {rec.get('video_id')}" if rec else "upload 결과 없음(수동 허용)")
    return plans


def build_playlist_text(segs: list[dict], max_seconds: int) -> tuple[str, int, float]:
    """같은 조각 집합이면 언제나 같은 순서(집합 해시 시드) → 쓸데없는 재작성 0."""
    keys = sorted(s["key"] for s in segs)
    seed = int(hashlib.sha1("|".join(keys).encode("utf-8")).hexdigest()[:8], 16)
    rng = random.Random(seed)
    target = max_seconds + PLAYLIST_MARGIN_SEC
    lines: list[str] = []
    total = 0.0
    last = None
    cycle_total = sum(float(s.get("duration") or 0.0) for s in segs)
    if cycle_total <= 0:
        return "", 0, 0.0
    guard = 0
    while total < target and guard < 100000:
        guard += 1
        order = list(segs)
        rng.shuffle(order)
        if last is not None and len(order) > 1 and order[0]["key"] == last:
            order.append(order.pop(0))          # 바퀴 이음매에 같은 편이 연달아 나오지 않게
        for s in order:
            lines.append(ffconcat_line(s["_path"]))
            total += float(s.get("duration") or 0.0)
            last = s["key"]
    return "ffconcat version 1.0\n" + "\n".join(lines) + "\n", len(lines), total


def write_playlist(base: Path, segs: list[dict], max_seconds: int, log_base: Path | None) -> dict:
    pl = base / "playlist.txt"
    if not segs:
        log("playlist: 합류 가능한 조각이 없어 기존 playlist.txt 를 그대로 둔다", log_base)
        return {"changed": False, "lines": 0, "seconds": 0.0, "keys": []}
    text, n, total = build_playlist_text(segs, max_seconds)
    if not text:
        log("playlist: 조각 길이가 0이라 다시 계산하지 않는다", log_base)
        return {"changed": False, "lines": 0, "seconds": 0.0, "keys": []}
    info = {"changed": False, "lines": n, "seconds": round(total, 1), "keys": sorted(s["key"] for s in segs)}
    try:
        old = pl.read_text(encoding="utf-8") if pl.exists() else None
    except OSError:
        old = None
    if old == text:
        return info
    atomic_write_text(pl, text)
    info["changed"] = True
    return info


# ──────────────────────────────────────────────────────────── 경로 기본값

def default_base(cli_value: str | None) -> Path:
    if cli_value:
        return Path(cli_value)
    if os.name == "nt":
        c = Path(r"C:\agkun-live-lowpoly")
        if c.exists():
            return c
    return Path(__file__).resolve().parent


def resolve_paths(a) -> dict:
    base = default_base(a.base).resolve()
    cfg = load_config(base)
    hub_s = a.hub or cfg.get("hub") or os.environ.get("AGKUN_HUB") or ""
    hub = Path(hub_s) if hub_s else (Path.home() / "agkun-hub")
    if not hub.is_dir():
        hub = None
    inbox_s = a.inbox or cfg.get("inbox") or ""
    inbox = Path(inbox_s) if inbox_s else (Path.home() / "agkun-yt-inbox")
    media_s = a.media_dir or cfg.get("media_dir") or ""
    media = Path(media_s) if media_s else ((hub / "lowpoly-live-media") if hub else None)
    allow = Path(a.allow) if a.allow else base / "lowpoly-allow.txt"
    max_seconds = int(a.max_seconds or cfg.get("max_seconds") or DEFAULT_MAX_SECONDS)
    return {"base": base, "cfg": cfg, "hub": hub, "inbox": inbox, "media": media,
            "allow": allow, "max_seconds": max_seconds}


# ──────────────────────────────────────────────────────────── sync / status

def cmd_sync(a) -> int:
    safe_stdout()
    P = resolve_paths(a)
    base = P["base"]
    for d in ("logs", "state", "segments"):
        (base / d).mkdir(parents=True, exist_ok=True)
    now = parse_time(a.now) if getattr(a, "now", None) else datetime.now(timezone.utc)
    if now is None:
        log("sync: --now 형식 오류", base)
        return 2

    lock = base / "state" / "live_sync.lock"
    if lock.exists():
        try:
            age = time.time() - lock.stat().st_mtime
        except OSError:
            age = LOCK_TTL_SEC + 1
        if age < LOCK_TTL_SEC:
            log(f"sync: 다른 sync 실행 중(락 {int(age // 60)}분 전) → 이번 실행 건너뜀", base)
            return 0
        log("sync: 오래된 락(40분 초과) → 이어서 진행", base)
    try:
        lock.write_text(f"{os.getpid()} {iso_kst(now)}\n", encoding="utf-8")
    except OSError:
        pass
    try:
        return _sync_locked(a, P, now)
    except Exception as e:                                   # noqa: BLE001 — 예약 작업이 조용히 죽지 않게
        log(f"sync: 오류 {type(e).__name__}: {e}", base)
        return 1
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


def _sync_locked(a, P: dict, now: datetime) -> int:
    base, hub, inbox, media = P["base"], P["hub"], P["inbox"], P["media"]
    allow_path: Path = P["allow"]
    max_seconds = P["max_seconds"]

    # ── 0) 허용 목록 준비
    if not allow_path.exists():
        atomic_write_text(allow_path, seed_allow_text(iso_kst(now)))
        log(f"allow: 파일이 없어 씨앗 목록으로 새로 만듦 ({len(SEED_KEYS)}편)", base)
    entries, auto_since_raw = read_allow(allow_path)
    auto_since = parse_time(auto_since_raw)
    if auto_since is None:
        auto_since = now
        set_auto_since(allow_path, iso_kst(auto_since))
        log("allow: auto_since 기록 (지금부터 공개되는 신작만 자동 추가)", base)

    # ── ① 스캔
    results = scan_upload_results(hub)
    roblox = scan_roblox_done(hub)
    lp_results = [r for r in results if r.get("lowpoly") and r.get("key")]
    log(f"scan: upload_done Lowpoly {len(lp_results)}건 · roblox-done 완주 {sum(1 for v in roblox.values() if v.get('status') == 'ok')}건", base)

    state = load_state(base)
    seen: dict = state.get("seen_keys") if isinstance(state.get("seen_keys"), dict) else {}
    for k in entries:
        seen.setdefault(k, iso_kst(now))          # 한 번이라도 허용 목록에 있던 key

    # ── ② 새 공개 성공 건을 allow 에 자동 추가 (블랙리스트 하드 차단 · auto_since 이후만)
    #    이미 허용 목록에 있었거나(seen) 자동 추가된 적이 있는 key 는 되살리지 않는다
    #    → 운영자가 allow 에서 한 줄 지우면 그대로 송출 제외(되돌리기 가능).
    added, blocked = [], []
    for r in sorted(lp_results, key=lambda x: (str(x.get("uploaded_at") or ""), x["id"])):
        k = r["key"]
        if not KEY_OK_RE.match(k) or k in entries or k in seen:
            continue
        if r.get("status") != "ok" or not r.get("video_id"):
            continue
        rel = released_at(r)
        if rel is None or rel < auto_since or not is_public_now(r, now):
            continue
        if is_blacklisted(k):
            blocked.append(k)
            continue
        entries.append(k)
        added.append(k)
        seen[k] = iso_kst(now)
    if added:
        append_allow_keys(allow_path, added)
        log(f"allow: 자동 추가 {len(added)}편 — {', '.join(added)}", base)
    if blocked:
        log(f"allow: 블랙리스트라 자동 추가 차단 — {', '.join(sorted(set(blocked)))}", base)
    state["seen_keys"] = seen

    # ── 판정
    plans = evaluate_entries(entries, results, roblox, now, base, hub, inbox, media)
    segments: dict = state.get("segments") or {}
    new_builds = 0
    enc_fail = 0
    max_build = a.max_build if a.max_build is not None else 5

    for p in plans:
        if p["status"] != "ready":
            continue
        k = p["key"]
        src = Path(p["src"])
        try:
            digest = sha256_file(src)
        except OSError as e:
            p["status"], p["detail"] = "no_source", f"읽기 실패 {type(e).__name__}"
            continue
        seg = segments.get(k)
        if seg and seg.get("source_sha256") == digest and (base / "segments" / seg["file"]).is_file():
            p["segment"] = seg
            continue
        info = ffprobe(src)
        if not info or not info.get("has_video"):
            p["status"], p["detail"] = "bad_source", "영상 스트림 없음/판독 실패"
            continue
        dur = float(info.get("duration") or 0.0)
        if dur < MIN_SRC_SEC or dur > MAX_SRC_SEC:
            p["status"], p["detail"] = "bad_source", f"길이 {dur:.1f}s (허용 {MIN_SRC_SEC:.0f}~{MAX_SRC_SEC:.0f}s 밖)"
            continue
        if max_build and new_builds >= max_build:
            p["status"], p["detail"] = "queued", f"다음 회차에 인코딩 (이번 회차 최대 {max_build}개)"
            continue
        name = f"{k}.{digest[:8]}.mp4"
        out = base / "segments" / name
        log(f"encode: 시작 {k} ({dur:.1f}s, {info.get('width')}x{info.get('height')}) ← {src.name}", base)
        ok = encode_segment(
            src, out, layout=a.layout or "blur", vbitrate=a.vbitrate or PROFILE["vbitrate"],
            abitrate=a.abitrate or PROFILE["abitrate"], preset=a.preset or PROFILE["preset"],
            threads=PROFILE["threads"], width=PROFILE["width"], height=PROFILE["height"],
            fps=PROFILE["fps"], duration=dur, has_audio=bool(info.get("has_audio")))
        new_builds += 1
        if not ok:
            enc_fail += 1
            p["status"], p["detail"] = "encode_failed", "ffmpeg 인코딩 실패 (다음 회차 재시도)"
            log(f"encode: 실패 {k}", base)
            continue
        oi = ffprobe(out) or {}
        seg = {"key": k, "file": name, "source_sha256": digest,
               "duration": round(float(oi.get("duration") or dur), 3),
               "width": oi.get("width"), "height": oi.get("height"), "fps": round(float(oi.get("fps") or 0), 3),
               "built_at": iso_kst(now),
               "upload_id": (p.get("result") or {}).get("id"),
               "video_id": (p.get("result") or {}).get("video_id")}
        segments[k] = seg
        state["segments"] = segments
        save_state(base, state)
        p["segment"] = seg
        log(f"encode: 완료 {k} → segments/{name} ({seg['duration']}s, {seg.get('width')}x{seg.get('height')})", base)

    # ── ④ playlist.txt 원자적 교체
    active = []
    for p in plans:
        seg = p.get("segment")
        if seg and p["status"] == "ready":
            active.append({"key": p["key"], "duration": seg.get("duration") or 0.0,
                           "_path": (base / "segments" / seg["file"])})
    pl = write_playlist(base, active, max_seconds, base)
    if pl["changed"]:
        state["last_playlist"] = {"keys": pl["keys"], "lines": pl["lines"], "seconds": pl["seconds"],
                                  "changed_at": iso_kst(now)}
        log(f"playlist: 교체 완료 — 조각 {len(active)}개 · {pl['lines']}줄 · {pl['seconds'] / 3600:.2f}시간 분량 (다음 재연결부터 반영)", base)
    elif active:
        log(f"playlist: 변경 없음 — 조각 {len(active)}개 · {pl['lines']}줄", base)

    # ── 상태 저장
    summary = {
        "at": iso_kst(now),
        "allow": len(entries),
        "active": [p["key"] for p in plans if p.get("segment") and p["status"] == "ready"],
        "waiting_public": [p["key"] for p in plans if p["status"] == "waiting_public"],
        "no_source": [p["key"] for p in plans if p["status"] == "no_source"],
        "blocked": [p["key"] for p in plans if p["status"] == "blocked"],
        "other": {p["key"]: p["status"] for p in plans
                  if p["status"] not in ("ready", "waiting_public", "no_source", "blocked", "queued")},
        "new_builds": new_builds, "encode_failed": enc_fail,
        "auto_added": added, "auto_blocked": sorted(set(blocked)),
        "playlist_lines": pl["lines"], "playlist_seconds": pl["seconds"],
    }
    state["last_run"] = iso_kst(now)
    state["last_summary"] = summary
    save_state(base, state)

    counts = {s: sum(1 for p in plans if p["status"] == s) for s in
              ("ready", "waiting_public", "no_source", "blocked", "queued", "bad_source",
               "encode_failed", "rejected")}
    log("sync: 완료 — 허용 {a}편 · 합류 {r} · 공개대기 {w} · 소스대기 {n} · 차단 {b} · 새 조각 {nb}개 · playlist {pl}줄({h:.2f}h)".format(
        a=len(entries), r=len(summary["active"]), w=counts["waiting_public"], n=counts["no_source"],
        b=counts["blocked"], nb=new_builds, pl=pl["lines"], h=(pl["seconds"] or 0) / 3600), base)

    if not getattr(a, "no_heartbeat", False):
        send_heartbeat(hub, base, f"seg {len(summary['active'])}/{len(entries)} · pl {pl['lines']} lines")
    return 0


def send_heartbeat(hub: Path | None, base: Path, msg: str) -> None:
    if not hub:
        return
    hb = Path(hub) / "pc-setup" / "extras" / "heartbeat.py"
    if not hb.is_file():
        return
    try:
        r = subprocess.run([sys.executable, str(hb), "--repo-root", str(hub), "set",
                            "lowpoly-live-sync", "ok", "--every-min", "60", "--msg", msg[:120]],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        if r.returncode != 0:
            log(f"heartbeat: 실패 rc={r.returncode} {(r.stderr or '').strip()[-160:]}", base)
    except Exception as e:                                   # noqa: BLE001
        log(f"heartbeat: 건너뜀 ({type(e).__name__})", base)


def cmd_status(a) -> int:
    safe_stdout()
    P = resolve_paths(a)
    base = P["base"]
    now = parse_time(a.now) if getattr(a, "now", None) else datetime.now(timezone.utc)
    entries, auto_since = read_allow(P["allow"])
    results = scan_upload_results(P["hub"])
    roblox = scan_roblox_done(P["hub"])
    state = load_state(base)
    segs = state.get("segments") or {}
    plans = evaluate_entries(entries, results, roblox, now, base, P["hub"], P["inbox"], P["media"])

    print(f"Lowpoly 24H 라이브 sync 상태 — base={base}")
    print(f"  허용 {len(entries)}편 · auto_since={auto_since or '-'} · hub={P['hub'] or '(없음)'} · media={P['media'] or '-'}")
    for p in plans:
        k = p["key"]
        seg = segs.get(k) if p["status"] == "ready" else None
        if p["status"] == "ready" and seg:
            label, extra = "ON  ", f"{seg.get('duration')}s  segments/{seg.get('file')}"
        elif p["status"] == "ready":
            label, extra = "READY", "조각 미생성 — 다음 sync 에서 인코딩"
        elif p["status"] == "waiting_public":
            label, extra = "WAIT", p["detail"]
        elif p["status"] == "blocked":
            label, extra = "BLOCK", p["detail"]
        else:
            label, extra = p["status"].upper()[:5].ljust(5), p["detail"]
        print(f"  [{label}] {k:<22} {extra}")
    pl = base / "playlist.txt"
    if pl.exists():
        try:
            n = sum(1 for l in pl.read_text(encoding="utf-8").splitlines() if l.startswith("file "))
        except OSError:
            n = 0
        lp = state.get("last_playlist") or {}
        print(f"  playlist.txt: {n}줄" + (f" · {lp.get('seconds', 0) / 3600:.2f}시간 · 갱신 {lp.get('changed_at')}" if lp else ""))
    else:
        print("  playlist.txt: 아직 없음")
    print(f"  마지막 sync: {state.get('last_run', '-')}")
    return 0


# ──────────────────────────────────────────────────────────── CLI

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="lowpoly-live-sync — @LowpolyTownStories 24H 라이브 신작 자동 합류")
    ap.add_argument("--base", help=r"독립 작업 폴더 (기본 C:\agkun-live-lowpoly)")
    ap.add_argument("--hub", help=r"agkun-hub 경로 (기본 %%USERPROFILE%%\agkun-hub · 없으면 자동 감지 안 함)")
    ap.add_argument("--inbox", help="agkun-yt-inbox 클론 경로 (기본 %USERPROFILE%\\agkun-yt-inbox)")
    ap.add_argument("--media-dir", help="공개 숏츠 원본 폴더 (기본 <hub>\\lowpoly-live-media)")
    ap.add_argument("--allow", help="허용 목록 파일 (기본 <base>\\lowpoly-allow.txt)")
    ap.add_argument("--max-seconds", type=int, help=f"한 연결 최대 길이(초) 기본 {DEFAULT_MAX_SECONDS}")
    ap.add_argument("--max-build", type=int, default=None, help="이번 회차 최대 인코딩 수 (기본 5 · 0=무제한)")
    ap.add_argument("--layout", choices=("blur", "letterbox"), help="9:16 → 16:9 배치 (기본 blur)")
    ap.add_argument("--vbitrate", help="영상 비트레이트 (기본 3000k)")
    ap.add_argument("--abitrate", help="오디오 비트레이트 (기본 128k)")
    ap.add_argument("--preset", help="libx264 프리셋 (기본 veryfast)")
    ap.add_argument("--now", help="현재 시각 강제 (ISO, 시험용)")
    ap.add_argument("--no-heartbeat", action="store_true", help="heartbeat 갱신 안 함")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync", help="스캔 → 자동 추가 → 조각 인코딩 → playlist 교체")
    sub.add_parser("status", help="현재 상태만 출력 (아무것도 바꾸지 않음)")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    a = ap.parse_args(argv)
    return cmd_sync(a) if a.cmd == "sync" else cmd_status(a)


if __name__ == "__main__":
    sys.exit(main())
