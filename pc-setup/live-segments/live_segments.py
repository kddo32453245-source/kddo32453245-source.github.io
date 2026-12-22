#!/usr/bin/env python3
"""
live_segments.py — 24h 라이브 '조각 + 목록' 관리기 (AG-20261220-PC-02 §7)

라이브 소스를 통파일 1개 대신 '곡/회차 1개 = 조각 1개'로 나눠 두고,
송출은 목록(concat.txt)을 재인코딩 없이(-c copy) 흘린다.
새 곡·새 회차는 그 1개만 인코딩해서 목록에 추가 → 다음 재연결(최대 11h30m) 때 반영.

하위 명령
  build   incoming/ (+ 감시 폴더)에서 허용 목록(allow.txt)에 있는 새 파일만 조각으로 인코딩
  concat  조각 목록을 섞어서 max_seconds 이상 길이로 concat.txt 작성 (송출 직전, 1초 이내)
  status  조각 수·총 길이·마지막 추가 항목 출력

프로필
  agkun    음원(풀곡) + 배경 루프 영상 → 1920x1080 30fps
  lowpoly  영상(롱폼·합본, 자체 오디오) → 1280x720 30fps

안전 규칙
  - allow.txt 에 '파일 이름(확장자 제외)'이 정확히 있는 것만 넣는다 → 미발매 곡·미공개 회차 차단.
  - 스트림 키·로그인 정보는 이 스크립트가 다루지 않는다.
  - 인코딩은 낮은 우선순위 + 스레드 2 (게임·라이브 우선).
  - 표준 라이브러리 + ffmpeg/ffprobe 만 사용.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".flac", ".aac"}
VIDEO_EXT = {".mp4", ".mov", ".mkv"}

# 모든 조각이 같은 규격이어야 concat + -c copy 가 된다. 바꾸면 기존 조각 전부 재인코딩 필요.
PROFILES = {
    "agkun": {
        "w": 1920, "h": 1080, "fps": 30, "vbr": "4500k", "abr": "160k",
        "kind": "audio",  # 음원 + 배경 루프 영상
    },
    "lowpoly": {
        "w": 1280, "h": 720, "fps": 30, "vbr": "2000k", "abr": "128k",
        "kind": "video",  # 영상 자체 오디오 사용
    },
}

BELOW_NORMAL = 0x00004000  # Windows BELOW_NORMAL_PRIORITY_CLASS


def log(base: Path, msg: str) -> None:
    line = time.strftime("[%Y-%m-%d %H:%M:%S] ") + msg
    print(line, flush=True)
    try:
        (base / "logs").mkdir(parents=True, exist_ok=True)
        with open(base / "logs" / "segments.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def load_state(base: Path) -> dict:
    p = base / "state" / "segments.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            pass
    return {"segments": []}


def save_state(base: Path, state: dict) -> None:
    d = base / "state"
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "segments.json.tmp"
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, d / "segments.json")


def refresh_allow(base: Path, src: str | None) -> None:
    """허용 목록을 원본(파일 경로 또는 https 주소)에서 받아 base/allow.txt 로 갱신.
    실패하면 기존 allow.txt 를 그대로 둔다(빈 목록으로 덮어쓰지 않음)."""
    if not src:
        return
    try:
        if src.startswith("https://"):
            from urllib.request import urlopen
            with urlopen(src + ("&" if "?" in src else "?") + f"t={int(time.time())}", timeout=30) as r:
                text = r.read(500_000).decode("utf-8-sig")
        else:
            text = Path(src).read_text(encoding="utf-8-sig")
        names = [l for l in text.splitlines() if l.strip() and not l.strip().startswith("#")]
        if not names:
            log(base, "allow: 원본이 비어 있어 기존 목록 유지")
            return
        tmp = base / "allow.txt.tmp"
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, base / "allow.txt")
    except Exception as e:  # 네트워크·경로 문제
        log(base, f"allow: 원본 갱신 실패({type(e).__name__}) — 기존 목록 유지")


def fetch_published(base: Path, fetch_base: str | None) -> None:
    """공개 미러의 index.txt(한 줄에 pc-setup 기준 상대 경로)를 읽어
    없는 파일만 incoming/ 으로 내려받고, 목록 그 자체를 allow.txt 로 쓴다.
    (공개 미러에 올라간 것 = 이미 유튜브에 공개된 것만 → 미공개 유출 없음)"""
    if not fetch_base:
        return
    from urllib.request import urlopen
    root = fetch_base.rstrip("/")
    try:
        with urlopen(f"{root}/lowpoly-segments/index.txt?t={int(time.time())}", timeout=30) as r:
            lines = [l.strip() for l in r.read(200_000).decode("utf-8-sig").splitlines()
                     if l.strip() and not l.strip().startswith("#")]
    except Exception as e:
        log(base, f"fetch: index.txt 받기 실패({type(e).__name__}) — 이번엔 건너뜀")
        return
    if not lines:
        return
    inc = base / "incoming"
    inc.mkdir(parents=True, exist_ok=True)
    names = []
    for rel in lines:
        name = Path(rel).stem
        names.append(name)
        dst = inc / Path(rel).name
        if dst.exists() and dst.stat().st_size > 0:
            continue
        part = dst.with_name(dst.name + ".part")
        try:
            with urlopen(f"{root}/{rel}", timeout=600) as r, open(part, "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            os.replace(part, dst)
            old = time.time() - 600
            os.utime(dst, (old, old))  # 다 받은 파일은 바로 처리되게
            log(base, f"fetch: 내려받음 {dst.name} ({dst.stat().st_size // 1_000_000}MB)")
        except Exception as e:
            log(base, f"fetch: {rel} 실패({type(e).__name__})")
            try:
                part.unlink()
            except OSError:
                pass
    tmp = base / "allow.txt.tmp"
    tmp.write_text("# 공개 미러 index.txt 에서 자동 생성 — 직접 고치지 마세요\n" + "\n".join(names) + "\n", encoding="utf-8")
    os.replace(tmp, base / "allow.txt")


def load_allow(base: Path) -> set[str]:
    p = base / "allow.txt"
    if not p.exists():
        return set()
    out = set()
    for raw in p.read_text(encoding="utf-8-sig").splitlines():
        s = raw.strip()
        if s and not s.startswith("#"):
            out.add(s)
    return out


def sha1_file(p: Path) -> str:
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def probe_duration(p: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(p)],
        capture_output=True, text=True, timeout=60,
    )
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def run_low(cmd: list[str], timeout: int) -> int:
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = BELOW_NORMAL
    else:
        cmd = ["nice", "-n", "10"] + cmd
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-2000:])
    return r.returncode


def encode_segment(profile: str, src: Path, out: Path, bg: Path | None) -> int:
    pr = PROFILES[profile]
    gop = pr["fps"] * 2
    vf = (f"scale={pr['w']}:{pr['h']}:force_original_aspect_ratio=decrease,"
          f"pad={pr['w']}:{pr['h']}:(ow-iw)/2:(oh-ih)/2,fps={pr['fps']},format=yuv420p")
    common_v = ["-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-threads", "2",
                "-g", str(gop), "-keyint_min", str(gop), "-sc_threshold", "0",
                "-b:v", pr["vbr"], "-maxrate", pr["vbr"], "-bufsize", str(int(pr["vbr"][:-1]) * 2) + "k",
                "-x264-params", "nal-hrd=cbr"]
    common_a = ["-c:a", "aac", "-b:a", pr["abr"], "-ar", "48000", "-ac", "2",
                "-af", "loudnorm=I=-14:TP=-1.0:LRA=11"]
    tmp = out.with_suffix(".part.mp4")
    if pr["kind"] == "audio":
        if not bg or not bg.exists():
            raise FileNotFoundError(f"배경 루프 영상 없음: {bg}")
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
               "-stream_loop", "-1", "-i", str(bg), "-i", str(src),
               "-map", "0:v:0", "-map", "1:a:0", "-shortest", "-vf", vf] + common_v + common_a + \
              ["-movflags", "+faststart", str(tmp)]
    else:
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
               "-map", "0:v:0", "-map", "0:a:0", "-vf", vf] + common_v + common_a + \
              ["-movflags", "+faststart", str(tmp)]
    rc = run_low(cmd, timeout=3 * 3600)
    if rc == 0:
        os.replace(tmp, out)
    elif tmp.exists():
        tmp.unlink()
    return rc


def cmd_build(a: argparse.Namespace) -> int:
    base = Path(a.base)
    fetch_published(base, a.fetch_base)
    refresh_allow(base, a.allow_src)
    allow = load_allow(base)
    state = load_state(base)
    known = {s["src_sha1"] for s in state["segments"]}
    seg_dir = base / "segments"
    seg_dir.mkdir(parents=True, exist_ok=True)

    lock = base / "state" / "build.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.exists() and time.time() - lock.stat().st_mtime < 4 * 3600:
        log(base, "build: 다른 build 가 실행 중이라 건너뜀")
        return 0
    lock.write_text(str(os.getpid()), encoding="utf-8")
    try:
        exts = AUDIO_EXT if PROFILES[a.profile]["kind"] == "audio" else VIDEO_EXT
        dirs = [base / "incoming"] + [Path(w) for w in (a.watch or [])]
        added = 0
        for d in dirs:
            if not d.exists():
                continue
            for src in sorted(d.iterdir()):
                if src.suffix.lower() not in exts or ".part" in src.name:
                    continue
                if src.stem not in allow:
                    continue  # 허용 목록에 없는 파일(미발매·미공개)은 조용히 건너뜀
                if any(x in src.name for x in (a.exclude or [])):
                    continue  # 쇼츠·업로드용 사본 등 제외
                if a.min_seconds and probe_duration(src) < a.min_seconds:
                    continue  # 짧은 영상(쇼츠)은 라이브 조각으로 쓰지 않음
                # 복사 중인 파일 보호: 2분 이상 크기 변화 없을 때만
                if time.time() - src.stat().st_mtime < 120:
                    continue
                digest = sha1_file(src)
                if digest in known:
                    continue
                n = len(state["segments"]) + 1
                out = seg_dir / f"s{n:04d}.mp4"
                log(base, f"build: 인코딩 시작 {src.name} → {out.name}")
                bg = Path(a.bg) if a.bg else None
                try:
                    rc = encode_segment(a.profile, src, out, bg)
                except (subprocess.TimeoutExpired, FileNotFoundError) as e:
                    log(base, f"build: 실패 {src.name} ({e})")
                    continue
                if rc != 0:
                    log(base, f"build: 실패 {src.name} (ffmpeg rc={rc})")
                    continue
                dur = probe_duration(out)
                state["segments"].append({
                    "file": out.name, "title": src.stem, "src_sha1": digest,
                    "duration": round(dur, 2), "added": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "enabled": True,
                })
                known.add(digest)
                save_state(base, state)
                added += 1
                log(base, f"build: 추가 {src.stem} ({dur:.1f}s) — 다음 재연결부터 송출")
                if a.max and added >= a.max:
                    break
        # 허용 목록에서 빠진 항목은 송출 제외(파일은 남김 → 되돌리기 쉬움)
        changed = False
        for s in state["segments"]:
            en = s["title"] in allow
            if s.get("enabled", True) != en:
                s["enabled"] = en
                changed = True
                log(base, f"build: {'다시 포함' if en else '송출 제외'} {s['title']}")
        if changed:
            save_state(base, state)
        log(base, f"build: 완료 (새 조각 {added}개, 전체 {len(state['segments'])}개)")
        return 0
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


def cmd_concat(a: argparse.Namespace) -> int:
    base = Path(a.base)
    state = load_state(base)
    segs = [s for s in state["segments"]
            if s.get("enabled", True) and s.get("duration", 0) > 1 and (base / "segments" / s["file"]).exists()]
    if not segs:
        log(base, "concat: 송출할 조각이 없습니다")
        return 2
    rng = random.Random(a.seed if a.seed is not None else time.time_ns())
    target = a.max_seconds + 600
    lines, total, last = [], 0.0, None
    while total < target:
        order = segs[:]
        rng.shuffle(order)
        # 바퀴가 바뀔 때 같은 곡이 연달아 나오지 않게
        if last is not None and len(order) > 1 and order[0]["file"] == last:
            order.append(order.pop(0))
        for s in order:
            p = (base / "segments" / s["file"]).resolve().as_posix()
            lines.append(f"file '{p}'")
            total += s["duration"]
            last = s["file"]
    out = base / "concat.txt"
    tmp = base / "concat.txt.tmp"
    tmp.write_text("ffconcat version 1.0\n" + "\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, out)
    log(base, f"concat: 조각 {len(segs)}개 섞음 → {len(lines)}줄, {total/3600:.2f}시간")
    return 0


def cmd_status(a: argparse.Namespace) -> int:
    base = Path(a.base)
    state = load_state(base)
    segs = state["segments"]
    on = [s for s in segs if s.get("enabled", True)]
    tot = sum(s.get("duration", 0) for s in on)
    print(f"조각 {len(segs)}개 (송출 {len(on)}개) · 한 바퀴 {tot/60:.1f}분")
    for s in segs[-5:]:
        print(f"  {s['file']}  {s['title']}  {s['duration']}s  {s['added']}  {'ON' if s.get('enabled', True) else 'OFF'}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", required=True, help="라이브 설치 폴더 (예: %%USERPROFILE%%\\AGKUN-Live)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--profile", choices=PROFILES, required=True)
    b.add_argument("--bg", help="agkun: 배경 루프 영상 경로")
    b.add_argument("--watch", nargs="*", help="추가 감시 폴더 (예: agkun-hub\\jobs\\out)")
    b.add_argument("--max", type=int, default=0, help="이번 실행에서 최대 몇 개 인코딩 (0=제한 없음)")
    b.add_argument("--fetch-base", help="공개 미러 pc-setup 주소 — lowpoly-segments/index.txt 의 파일을 받아 incoming/ 에 넣고 허용 목록으로 씀")
    b.add_argument("--allow-src", help="허용 목록 원본(파일 경로 또는 https 주소) — 매번 받아서 allow.txt 갱신")
    b.add_argument("--min-seconds", type=float, default=0, help="이보다 짧은 파일은 제외 (lowpoly: 120 권장)")
    b.add_argument("--exclude", nargs="*", default=["_upload", ".part", "agkun-hook"], help="이름에 들어 있으면 제외")
    c = sub.add_parser("concat")
    c.add_argument("--max-seconds", type=int, default=41400)
    c.add_argument("--seed", type=int)
    sub.add_parser("status")
    a = ap.parse_args()
    return {"build": cmd_build, "concat": cmd_concat, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
