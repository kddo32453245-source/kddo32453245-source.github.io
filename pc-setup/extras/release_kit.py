#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""② 발매 홍보 재료 자동 생성 (PC 1 · 30분마다) — AG-20261220-PC-02 추가 활용 2

incoming\ 에 마스터 음원을 넣고 allow.txt 에 곡 이름(파일 이름, 확장자 제외)이 있으면:
  hook_30s.mp3   쇼츠용 30초 하이라이트 (에너지 가장 높은 구간 자동)
  lofi.mp3       비 오는 밤 로파이 변주 (0.94배속·EQ·미세 리버브)
  hook.srt / hook.words.json   하이라이트 30초 가사 단어 타이밍 (쇼츠 자막용, 한국어)
  lyrics.srt     곡 전체 가사 타이밍 (가사 영상·유튜브 자막용)
→ out\<곡 이름>\ 에 저장. 또롱·까미가 원격으로 꺼내 씀.

- 미발매 곡은 allow.txt 에 없으면 아무것도 안 만든다(유출 방지).
- 가사 자동 받아쓰기는 틀릴 수 있다 → 게시 전 실제 가사로 한 번 맞춰 볼 것.
- 표준 라이브러리 + ffmpeg + (선택) faster-whisper.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

AUDIO = {".wav", ".mp3", ".m4a", ".flac"}


CHILD_ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


def run(cmd: list[str], timeout: int) -> int:
    kw = {"creationflags": 0x00004000} if os.name == "nt" else {}
    try:
        # 하위 출력은 UTF-8 로 읽는다 (윈도우 기본 cp949 로 읽으면 한글·이모지에서 UnicodeDecodeError)
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=CHILD_ENV, timeout=timeout, **kw)
        if r.returncode != 0:
            sys.stderr.write((r.stderr or r.stdout)[-800:] + "\n")
        return r.returncode
    except subprocess.TimeoutExpired:
        return 124


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="작업 폴더 (incoming\\ · allow.txt · out\\ 가 있는 곳)")
    ap.add_argument("--tools", required=True, help="make_audio_variants.py · whisper_word_subs.py 가 있는 폴더")
    ap.add_argument("--out-name", default="out", help="결과 폴더 이름 (masters 브랜치는 kits)")
    ap.add_argument("--max", type=int, default=2)
    ap.add_argument("--no-whisper", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="처리할 곡만 보여 주고 아무것도 만들지 않음 (검증용)")
    a = ap.parse_args()
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")  # cp949 콘솔·로그 리다이렉트에서도 멈추지 않게
        except Exception:
            pass
    base, tools = Path(a.base), Path(a.tools)
    inc, outr = base / "incoming", base / a.out_name
    inc.mkdir(parents=True, exist_ok=True)
    outr.mkdir(parents=True, exist_ok=True)
    allow = set()
    if (base / "allow.txt").exists():
        allow = {l.strip() for l in (base / "allow.txt").read_text(encoding="utf-8-sig").splitlines()
                 if l.strip() and not l.startswith("#")}
    mav, wws = tools / "make_audio_variants.py", tools / "whisper_word_subs.py"
    done = 0
    for src in sorted(inc.iterdir()):
        if src.suffix.lower() not in AUDIO or src.stem not in allow:
            continue
        if time.time() - src.stat().st_mtime < 120:
            continue
        out = outr / src.stem
        if (out / "done.json").exists():
            continue
        if a.dry_run:
            print(f"[대상] {src.name}")
            done += 1
            if done >= a.max:
                break
            continue
        out.mkdir(parents=True, exist_ok=True)
        print(f"[시작] {src.name}")
        info = {"song": src.stem, "made_at": None, "files": {}}
        rc = run([sys.executable, str(mav), "hook", str(src), "--out", str(out / "hook_30s.mp3"), "--quiet"], 900)
        info["files"]["hook_30s.mp3"] = rc == 0
        rc = run([sys.executable, str(mav), "lofi", str(src), "--out", str(out / "lofi.mp3"), "--quiet"], 1800)
        info["files"]["lofi.mp3"] = rc == 0
        if not a.no_whisper and wws.exists():
            if info["files"]["hook_30s.mp3"]:
                rc = run([sys.executable, str(wws), str(out / "hook_30s.mp3"), "--language", "ko", "--cpu-threads", "4",
                          "--initial-prompt", "AGKUN", "--out-json", str(out / "hook.words.json"),
                          "--out-srt", str(out / "hook.srt"), "--quiet"], 1800)
                info["files"]["hook.srt"] = rc == 0
            rc = run([sys.executable, str(wws), str(src), "--language", "ko", "--cpu-threads", "4",
                      "--srt-words", "8", "--max-gap", "1.2", "--initial-prompt", "AGKUN",
                      "--out-json", str(out / "lyrics.words.json"), "--out-srt", str(out / "lyrics.srt"), "--quiet"], 3600)
            info["files"]["lyrics.srt"] = rc == 0
        info["made_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        info["note"] = "가사 자동 받아쓰기는 틀릴 수 있음 — 게시 전 실제 가사로 확인"
        (out / "done.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[완료] {src.stem}: " + ", ".join(k for k, v in info["files"].items() if v))
        done += 1
        if done >= a.max:
            break
    print(f"release_kit: {'대상' if a.dry_run else '처리'} {done}곡")
    return 0


if __name__ == "__main__":
    sys.exit(main())
