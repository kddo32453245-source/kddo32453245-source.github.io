#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AGKUN PC 2 CPU 팩 ① — faster-whisper 단어 단위 자막 공장 (CPU int8 · cpu_threads=2)

20~60초 쇼츠 오디오(노래·내레이션)에서 GPU 없이 **단어별 타임스탬프 JSON** 과
**2~3단어 단위 .srt** 를 뽑는다. 출력 JSON 은 `scripts/build_word_ass.py`
(한 화면 2~3단어 + 핵심 단어 1개 강조)가 바로 읽는 표준 스키마
(`agkun-word-timestamps-v1`)다.

설치 (PC 2 PowerShell, 1회):
    python -m pip install -r pc-setup\\pc2-cpu-pack\\requirements-whisper.txt
  (또는 install-cpu-pack.ps1 이 자동으로 해준다 — `-SkipWhisper` 로 건너뛸 수 있음)

사용:
    python whisper_word_subs.py audio.m4a
        -> audio.words.json  +  audio.srt  (오디오 옆에 생성)
    python whisper_word_subs.py audio.m4a --out-json out.json --out-srt out.srt
    python whisper_word_subs.py audio.m4a --model base --language ko --cpu-threads 2
    python whisper_word_subs.py --check       # faster-whisper·ffmpeg 설치 확인
    python whisper_word_subs.py --dry-run audio.m4a
    python whisper_word_subs.py --self-test   # 모델 없이 스키마·SRT 로직 검증

안전·자원 규칙
  - CPU 전용(`device=cpu`, `compute_type=int8`), 스레드 기본 2개, Windows 는 BelowNormal 우선순위.
  - 오디오는 ffmpeg 로 16kHz 모노 float32 로 디코드해 넘긴다(PyAV 버전 차이 회피, ffmpeg 없으면 경로 직접 전달).
  - 비밀값·로그인·네트워크 전송 없음. 모델 다운로드만 최초 1회 Hugging Face 에서 받는다.

출력 JSON 표준 스키마 (`agkun-word-timestamps-v1`):
{
  "schema": "agkun-word-timestamps-v1",
  "schema_version": 1,
  "tool": "pc-setup/pc2-cpu-pack/whisper_word_subs.py",
  "generated_at": "2026-12-19T18:30:00+09:00",
  "audio": {"path": "...", "name": "audio.m4a", "duration": 20.01},
  "language": "ko", "language_probability": 0.98,
  "model": "small", "compute_type": "int8", "cpu_threads": 2, "vad_filter": true,
  "text": "전체 텍스트",
  "duration": 20.01,
  "words": [
    {"index": 0, "segment_id": 0, "word": "괜히", "text": "괜히",
     "start": 3.08, "end": 3.68, "probability": 0.91, "score": 0.91}
  ],
  "segments": [
    {"id": 0, "start": 1.2, "end": 7.3, "text": "...", "words": [ ... ]}
  ]
}
  · 최상위 `words` 가 평면(flat) 단어 목록 — build_word_ass.py 는 이걸 읽는다.
  · 각 단어에 `word` 와 `text`(같은 값), `probability` 와 `score`(같은 값)를 함께 둔다.
  · 시간은 초(sec, 소수 3자리), 오디오 시작 기준.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
SCHEMA = "agkun-word-timestamps-v1"
SCHEMA_VERSION = 1
TOOL = "pc-setup/pc2-cpu-pack/whisper_word_subs.py"
SENTENCE_END = (".", "!", "?", "…", "。", "！", "？")
CLAUSE_END = (",", "·", "—", "。", "…")


# ------------------------------------------------------------------ 자원 보호

def set_below_normal_priority() -> None:
    """Windows: 현재 프로세스를 BelowNormal 우선순위로 낮춘다(라이브 송출 무중단)."""
    try:
        if os.name == "nt":
            import ctypes

            BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.kernel32.SetPriorityClass(handle, BELOW_NORMAL_PRIORITY_CLASS)
        else:
            try:
                os.nice(5)
            except (AttributeError, OSError):
                pass
    except Exception:  # noqa: BLE001 — 우선순위 조정 실패가 작업을 막지 않게
        pass


def _limit_thread_env(cpu_threads: int) -> None:
    """CTranslate2·OpenMP 가 cpu_threads 를 넘겨 쓰지 않게 환경 변수도 묶는다."""
    n = str(max(1, int(cpu_threads)))
    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ.setdefault(key, n)


# ------------------------------------------------------------------ ffmpeg 디코드

def find_ffmpeg(explicit: str | None = None) -> str | None:
    if explicit:
        return explicit if (Path(explicit).exists() or shutil.which(explicit)) else None
    return shutil.which("ffmpeg")


def probe_duration(path: Path | str, ffprobe: str | None = None) -> float | None:
    """ffprobe 로 길이(초)만 읽는다. 실패하면 None."""
    exe = ffprobe or shutil.which("ffprobe")
    if not exe:
        return None
    try:
        r = subprocess.run(
            [exe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=30,
        )
        if r.returncode == 0 and r.stdout.strip():
            return round(float(r.stdout.strip().splitlines()[0]), 3)
    except (ValueError, OSError, subprocess.SubprocessError):
        pass
    return None


def decode_audio_ffmpeg(path: Path, ffmpeg: str, sample_rate: int = 16000):
    """ffmpeg → 16kHz 모노 float32 numpy 배열. 실패하면 None(호출측이 경로 전달로 폴백)."""
    try:
        import numpy as np
    except Exception:  # noqa: BLE001
        return None
    try:
        r = subprocess.run(
            [ffmpeg, "-v", "error", "-nostdin", "-i", str(path),
             "-vn", "-ac", "1", "-ar", str(sample_rate), "-f", "f32le", "-"],
            capture_output=True, timeout=300,
        )
        if r.returncode != 0 or not r.stdout:
            return None
        arr = np.frombuffer(r.stdout, dtype=np.float32)
        return arr if arr.size else None
    except (OSError, subprocess.SubprocessError):
        return None


# ------------------------------------------------------------------ 결과 → 스키마

def _r3(value) -> float | None:
    try:
        return round(float(value), 3)
    except (TypeError, ValueError):
        return None


def _clean_word(raw) -> str:
    # Whisper 단어 토큰은 앞에 공백이 붙기도 한다(" 괜히") — 표준 스키마는 공백 없는 단어.
    return re.sub(r"\s+", " ", str(raw or "")).strip()


def result_to_schema(segments, info, args, audio_path: Path, audio_duration: float | None) -> dict:
    """faster-whisper 결과(제너레이터 포함)를 표준 스키마 dict 로 바꾼다."""
    out_segments: list[dict] = []
    flat_words: list[dict] = []
    all_text_parts: list[str] = []

    for seg_index, seg in enumerate(segments or []):
        seg_start = _r3(getattr(seg, "start", 0.0)) or 0.0
        seg_end = _r3(getattr(seg, "end", seg_start)) or seg_start
        seg_text = str(getattr(seg, "text", "") or "").strip()
        if seg_text:
            all_text_parts.append(seg_text)
        seg_words: list[dict] = []

        raw_words = list(getattr(seg, "words", None) or [])
        for w in raw_words:
            word_text = _clean_word(getattr(w, "word", ""))
            if not word_text:
                continue
            ws = _r3(getattr(w, "start", seg_start))
            we = _r3(getattr(w, "end", seg_end))
            if ws is None:
                ws = seg_start
            if we is None or we <= ws:
                we = round(ws + 0.05, 3)
            prob = getattr(w, "probability", None)
            prob = round(float(prob), 4) if prob is not None else None
            item = {
                "word": word_text,
                "text": word_text,
                "start": ws,
                "end": we,
                "probability": prob,
                "score": prob,
            }
            seg_words.append(item)

        if not seg_words and seg_text:
            # 단어 타임스탬프가 비어 있는 세그먼트는 세그먼트 구간을 단어 1개로 채운다.
            parts = seg_text.split()
            if len(parts) <= 1:
                seg_words.append({"word": seg_text, "text": seg_text, "start": seg_start,
                                  "end": max(seg_end, round(seg_start + 0.05, 3)),
                                  "probability": None, "score": None})
            else:
                span = max(seg_end - seg_start, 0.05) / len(parts)
                for k, tok in enumerate(parts):
                    ws = round(seg_start + span * k, 3)
                    we = round(ws + span, 3) if k < len(parts) - 1 else max(seg_end, ws + 0.05)
                    seg_words.append({"word": tok, "text": tok, "start": ws, "end": we,
                                      "probability": None, "score": None})

        indexed: list[dict] = []
        for item in seg_words:
            flat = {"index": len(flat_words), "segment_id": seg_index}
            flat.update(item)
            flat_words.append(flat)
            indexed.append(dict(flat))
        out_segments.append({
            "id": seg_index,
            "start": seg_start,
            "end": seg_end,
            "text": seg_text,
            "words": indexed,
        })

    duration = _r3(audio_duration) or _r3(getattr(info, "duration", None)) or 0.0
    lang_prob = getattr(info, "language_probability", None)
    lang = (getattr(info, "language", None) or args.language or "").strip() or None
    schema = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "audio": {
            "path": str(audio_path),
            "name": audio_path.name,
            "duration": duration,
        },
        "language": lang,
        "language_probability": round(float(lang_prob), 4) if lang_prob is not None else None,
        "model": args.model,
        "compute_type": args.compute_type,
        "device": "cpu",
        "cpu_threads": int(args.cpu_threads),
        "vad_filter": bool(args.vad_filter),
        "duration": duration,
        "text": " ".join(all_text_parts).strip(),
        "words": flat_words,
        "segments": out_segments,
    }
    return schema


# ------------------------------------------------------------------ SRT

def format_srt_time(seconds: float) -> str:
    ms_total = int(round(max(0.0, float(seconds)) * 1000))
    ms = ms_total % 1000
    s_total = ms_total // 1000
    s = s_total % 60
    m_total = s_total // 60
    m = m_total % 60
    h = m_total // 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def group_words_to_cues(words: list[dict], max_words: int = 3, max_gap: float = 0.8,
                        min_dur: float = 0.45, max_dur: float = 3.5) -> list[dict]:
    """평면 단어 목록을 한 화면 2~3단어 큐로 묶는다(SRT·확인용)."""
    max_words = max(1, int(max_words))
    cues: list[dict] = []
    cur: list[dict] = []

    def flush():
        nonlocal cur
        if not cur:
            return
        start = float(cur[0]["start"])
        end = float(cur[-1]["end"])
        if end - start < min_dur:
            end = start + min_dur
        if end - start > max_dur:
            end = start + max_dur
        text = " ".join(w["word"] for w in cur).strip()
        cues.append({"start": round(start, 3), "end": round(end, 3), "text": text, "words": cur})
        cur = []

    for w in words:
        if cur:
            gap = float(w["start"]) - float(cur[-1]["end"])
            prev_text = cur[-1]["word"]
            if len(cur) >= max_words or gap > max_gap:
                flush()
            elif len(cur) >= 2 and (prev_text.endswith(SENTENCE_END) or prev_text.endswith(CLAUSE_END)):
                flush()
        cur.append(w)
    flush()

    # 큐가 겹치지 않게 끝 시간을 다음 큐 시작 - 1ms 로 제한
    for i in range(len(cues) - 1):
        if cues[i]["end"] > cues[i + 1]["start"] - 0.001:
            cues[i]["end"] = max(cues[i]["start"] + 0.05, round(cues[i + 1]["start"] - 0.001, 3))
    return cues


def render_srt(cues: list[dict]) -> str:
    lines: list[str] = []
    for i, cue in enumerate(cues, 1):
        lines.append(str(i))
        lines.append(f"{format_srt_time(cue['start'])} --> {format_srt_time(cue['end'])}")
        lines.append(cue["text"])
        lines.append("")
    return "\n".join(lines)


def write_outputs(schema: dict, out_json: Path, out_srt: Path, srt_words: int,
                  srt_max_gap: float) -> tuple[int, int]:
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_srt.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    cues = group_words_to_cues(schema.get("words", []), max_words=srt_words, max_gap=srt_max_gap)
    out_srt.write_text(render_srt(cues), encoding="utf-8")
    return len(cues), len(schema.get("words", []))


# ------------------------------------------------------------------ 실행

def check_env(args) -> int:
    """faster-whisper · ffmpeg · numpy 설치 상태만 확인."""
    info: dict = {"ok": False, "python": sys.version.split()[0]}
    try:
        import faster_whisper  # noqa: F401
        info["faster_whisper"] = getattr(faster_whisper, "__version__", "installed")
        try:
            import ctranslate2
            info["ctranslate2"] = getattr(ctranslate2, "__version__", "installed")
        except Exception:  # noqa: BLE001
            info["ctranslate2"] = None
    except Exception as exc:  # noqa: BLE001
        info["faster_whisper"] = None
        info["error"] = f"{type(exc).__name__}: {exc}"
    try:
        import numpy  # noqa: F401
        info["numpy"] = getattr(numpy, "__version__", "installed")
    except Exception:  # noqa: BLE001
        info["numpy"] = None
    ff = find_ffmpeg(args.ffmpeg)
    info["ffmpeg"] = ff
    info["ok"] = bool(info.get("faster_whisper") and ff)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if not info["ok"]:
        print("설치: python -m pip install -r pc-setup\\pc2-cpu-pack\\requirements-whisper.txt", file=sys.stderr)
    return 0 if info["ok"] else 1


def run_transcribe(args) -> int:
    audio_path = Path(args.audio).expanduser()
    if not audio_path.is_file():
        print(json.dumps({"ok": False, "error": f"오디오 파일 없음: {audio_path}"}, ensure_ascii=False), file=sys.stderr)
        return 2

    try:
        from faster_whisper import WhisperModel
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({
            "ok": False,
            "error": f"faster-whisper 미설치: {type(exc).__name__}: {exc}",
            "install": "python -m pip install -r pc-setup\\pc2-cpu-pack\\requirements-whisper.txt",
        }, ensure_ascii=False), file=sys.stderr)
        return 3

    out_json = Path(args.out_json).expanduser() if args.out_json else audio_path.with_suffix(".words.json")
    out_srt = Path(args.out_srt).expanduser() if args.out_srt else audio_path.with_suffix(".srt")

    if args.dry_run:
        print(json.dumps({
            "ok": True, "dry_run": True, "audio": str(audio_path),
            "out_json": str(out_json), "out_srt": str(out_srt),
            "model": args.model, "language": args.language, "compute_type": args.compute_type,
            "cpu_threads": args.cpu_threads, "vad_filter": bool(args.vad_filter),
            "duration": probe_duration(audio_path),
        }, ensure_ascii=False, indent=2))
        return 0

    _limit_thread_env(args.cpu_threads)
    set_below_normal_priority()
    t0 = time.monotonic()

    try:
        model = WhisperModel(
            args.model,
            device="cpu",
            compute_type=args.compute_type,
            cpu_threads=int(args.cpu_threads),
            num_workers=1,
            download_root=args.model_cache or None,
        )
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": f"모델 로드 실패({args.model}): {type(exc).__name__}: {exc}"},
                         ensure_ascii=False), file=sys.stderr)
        return 4

    ffmpeg = find_ffmpeg(args.ffmpeg)
    duration = probe_duration(audio_path)
    audio_input = None
    if ffmpeg:
        audio_input = decode_audio_ffmpeg(audio_path, ffmpeg, sample_rate=16000)
    if audio_input is None:
        audio_input = str(audio_path)  # ffmpeg/ numpy 가 없으면 faster-whisper 자체 디코드

    language_arg = None if str(args.language).lower() in ("auto", "") else args.language
    transcribe_kwargs = dict(
        language=language_arg,
        task=args.task,
        beam_size=int(args.beam_size),
        word_timestamps=True,
        vad_filter=bool(args.vad_filter),
        condition_on_previous_text=False,
    )
    if args.vad_filter:
        transcribe_kwargs["vad_parameters"] = dict(min_silence_duration_ms=int(args.vad_min_silence_ms))
    if args.initial_prompt:
        transcribe_kwargs["initial_prompt"] = args.initial_prompt

    try:
        segments, info = model.transcribe(audio_input, **transcribe_kwargs)
        schema = result_to_schema(segments, info, args, audio_path, duration)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": f"변환 실패: {type(exc).__name__}: {exc}"},
                         ensure_ascii=False), file=sys.stderr)
        return 5

    n_cues, n_words = write_outputs(schema, out_json, out_srt, args.srt_words, args.max_gap)
    elapsed = round(time.monotonic() - t0, 1)
    summary = {
        "ok": True,
        "json": str(out_json),
        "srt": str(out_srt),
        "words": n_words,
        "segments": len(schema["segments"]),
        "srt_cues": n_cues,
        "duration": schema["duration"],
        "language": schema["language"],
        "model": args.model,
        "elapsed_sec": elapsed,
    }
    print(json.dumps(summary, ensure_ascii=False))
    if not args.quiet:
        preview = schema["text"][:160]
        print(f"[whisper] {n_words}단어 / {len(schema['segments'])}세그먼트 / SRT {n_cues}큐 · {elapsed}s · {preview}",
              file=sys.stderr)
    return 0


# ------------------------------------------------------------------ 자체 테스트

def self_test() -> int:
    """모델·ffmpeg 없이 스키마·SRT 로직만 검증한다."""
    from types import SimpleNamespace as NS

    fails: list[str] = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        print(("PASS " if cond else "FAIL ") + name + ((" — " + detail) if detail and not cond else ""))
        if not cond:
            fails.append(name)

    segs = [
        NS(start=0.0, end=2.4, text=" 괜히 다른 곳을", words=[
            NS(word=" 괜히", start=0.0, end=0.55, probability=0.91),
            NS(word=" 다른", start=0.6, end=1.1, probability=0.89),
            NS(word=" 곳을", start=1.15, end=1.7, probability=0.83),
            NS(word="", start=1.7, end=1.7, probability=0.1),
        ]),
        NS(start=2.5, end=4.0, text="바라봤어", words=[]),
        NS(start=4.5, end=6.2, text="생각엔 지안은 얼굴로", words=[
            NS(word=" 생각엔", start=4.5, end=5.2, probability=0.5),
            NS(word=" 지안은", start=5.3, end=5.7, probability=0.4),
            NS(word=" 얼굴로", start=5.75, end=6.2, probability=0.6),
        ]),
    ]
    info = NS(language="ko", language_probability=0.98765, duration=20.01)
    args = NS(model="small", compute_type="int8", cpu_threads=2, vad_filter=True)
    schema = result_to_schema(iter(segs), info, args, Path("sample.m4a"), 20.01)

    check("schema id", schema["schema"] == SCHEMA and schema["schema_version"] == 1)
    check("flat words count", len(schema["words"]) == 7, str(len(schema["words"])))
    check("word cleaned", schema["words"][0]["word"] == "괜히" and schema["words"][0]["text"] == "괜히")
    check("word index contiguous", [w["index"] for w in schema["words"]] == list(range(7)))
    check("empty word skipped", all(w["word"] for w in schema["words"]))
    check("segment without words filled", schema["segments"][1]["words"][0]["word"] == "바라봤어")
    check("all times numeric & non-negative", all(
        isinstance(w["start"], (int, float)) and isinstance(w["end"], (int, float))
        and 0 <= w["start"] <= w["end"] for w in schema["words"]))
    check("aliases present", schema["words"][0]["score"] == schema["words"][0]["probability"])
    check("json serializable", isinstance(json.dumps(schema, ensure_ascii=False), str))

    cues = group_words_to_cues(schema["words"], max_words=3, max_gap=0.8)
    check("srt cues not empty", len(cues) >= 2, str(len(cues)))
    check("srt max words per cue", max(len(c["text"].split()) for c in cues) <= 3)
    check("srt times ordered", all(cues[i]["end"] <= cues[i + 1]["start"] + 0.001 for i in range(len(cues) - 1)))
    srt = render_srt(cues)
    check("srt format", "-->" in srt and srt.splitlines()[0] == "1" and re.search(r"\d\d:\d\d:\d\d,\d\d\d", srt) is not None)
    check("srt time format", format_srt_time(3661.234) == "01:01:01,234", format_srt_time(3661.234))

    # 파일 쓰기 라운드트립
    with tempfile.TemporaryDirectory(prefix="whisper_selftest_") as td:
        pj = Path(td) / "a.words.json"
        ps = Path(td) / "a.srt"
        n_cues, n_words = write_outputs(schema, pj, ps, 3, 0.8)
        loaded = json.loads(pj.read_text(encoding="utf-8"))
        check("roundtrip json", loaded["words"] == schema["words"] and n_words == 7)
        check("roundtrip srt", ps.read_text(encoding="utf-8").strip().endswith("얼굴로") or "-->" in ps.read_text(encoding="utf-8"))
        check("roundtrip cues", n_cues == len(cues))

    print("SELF-TEST " + ("PASS" if not fails else ("FAIL: " + ", ".join(fails))))
    return 0 if not fails else 1


# ------------------------------------------------------------------ CLI

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="faster-whisper 단어 단위 자막 공장 (CPU int8 · 2스레드) → words.json + .srt",
    )
    ap.add_argument("audio", nargs="?", help="입력 오디오 (mp3·m4a·wav 등)")
    ap.add_argument("--out-json", help="출력 JSON 경로 (기본: <오디오>.words.json)")
    ap.add_argument("--out-srt", help="출력 SRT 경로 (기본: <오디오>.srt)")
    ap.add_argument("--model", default="small", help="Whisper 모델 (tiny|base|small|medium, 기본 small)")
    ap.add_argument("--language", default="ko", help="언어 코드 (기본 ko, auto 가능)")
    ap.add_argument("--task", default="transcribe", choices=["transcribe", "translate"])
    ap.add_argument("--compute-type", default="int8", help="CTranslate2 양자화 (기본 int8)")
    ap.add_argument("--cpu-threads", type=int, default=2, help="CPU 스레드 수 (기본 2 — 라이브 보호)")
    ap.add_argument("--beam-size", type=int, default=5)
    ap.add_argument("--no-vad", dest="vad_filter", action="store_false", help="VAD 필터 끄기")
    ap.add_argument("--vad-min-silence-ms", type=int, default=300)
    ap.add_argument("--initial-prompt", default="", help="고유명사 힌트 (예: AGKUN)")
    ap.add_argument("--model-cache", default="", help="모델 캐시 폴더 (기본: Hugging Face 캐시)")
    ap.add_argument("--ffmpeg", default=None, help="ffmpeg 경로 (기본: PATH)")
    ap.add_argument("--srt-words", type=int, default=3, help="SRT 한 큐 최대 단어 수 (기본 3)")
    ap.add_argument("--max-gap", type=float, default=0.8, help="SRT 큐 분리 침묵 간격 초 (기본 0.8)")
    ap.add_argument("--dry-run", action="store_true", help="모델을 부르지 않고 입력·출력 경로만 확인")
    ap.add_argument("--check", action="store_true", help="설치 상태 확인")
    ap.add_argument("--self-test", action="store_true", help="오프라인 로직 검증")
    ap.add_argument("--quiet", action="store_true")
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()
    if args.check:
        return check_env(args)
    if not args.audio:
        ap.error("audio 파일이 필요합니다 (또는 --check / --self-test)")
    return run_transcribe(args)


if __name__ == "__main__":
    sys.exit(main())
