#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AGKUN PC 2 CPU 팩 ④ — 보유 마스터곡 → ① 30초 훅 클립 ② 비 오는 밤 로파이 변주 자동 생성

ffmpeg/ffprobe 만으로 동작한다(파이썬 표준 라이브러리만). 결과물은 모두 -14 LUFS / -1.0 dBTP.

  ① hook : 지정 시작(--start) 또는 **피크 에너지 자동 구간**(1초 RMS 슬라이딩 창으로 가장 센 30초)을 잘라
           페이드 인/아웃 → 라우드니스 정규화 → mp3(320k)/m4a(AAC 256k)/wav
  ② lofi : 속도 0.94x(테이프처럼 피치도 살짝 내려감, --speed 1.0 으로 끔)
           + 저역 따뜻하게(+1.5 dB @110Hz) · 고역 부드럽게(-3.5 dB @4.5kHz · 10kHz 롤오프)
           + 미세 리버브(aecho 45/90ms, --reverb 0.16)
           + 선택적 빗소리 레이어(--rain 파일, --rain-db -24 dB, 자동 루프·믹스)
           → -14 LUFS / -1.0 dBTP → mp3/m4a/wav

사용:
  python make_audio_variants.py hook "master.mp3" --out hook_30s.mp3
  python make_audio_variants.py hook "master.mp3" --out hook_30s.mp3 --start 42.0 --length 30
  python make_audio_variants.py lofi "master.mp3" --out lofi_rain.mp3 --rain rain_loop.wav
  python make_audio_variants.py both "master.mp3" --out-dir out --rain rain_loop.wav
  python make_audio_variants.py --self-test      # 합성 오디오로 실제 파이프라인 검증(약 5초)
  python make_audio_variants.py --check          # ffmpeg/ffprobe 확인

안전·자원 규칙
  - 원본 마스터는 읽기만 한다(덮어쓰지 않음). 출력은 --out / --out-dir 에만 쓴다.
  - Windows 는 BelowNormal 우선순위, ffmpeg 스레드 상한 --threads(기본 2).
  - 비밀값·네트워크 없음.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TOOL = "pc-setup/pc2-cpu-pack/make_audio_variants.py"


class AudioError(RuntimeError):
    pass


# ------------------------------------------------------------------ 자원 보호

def set_below_normal_priority() -> None:
    try:
        if os.name == "nt":
            import ctypes

            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.kernel32.SetPriorityClass(handle, 0x00004000)  # BELOW_NORMAL
        else:
            try:
                os.nice(5)
            except (AttributeError, OSError):
                pass
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ 도구·프로브

def find_tool(name: str, explicit: str | None = None, env_key: str | None = None) -> str | None:
    if explicit and (Path(explicit).is_file() or shutil.which(explicit)):
        return explicit
    if env_key and os.environ.get(env_key):
        p = os.environ[env_key]
        if Path(p).is_file() or shutil.which(p):
            return p
    hit = shutil.which(name) or shutil.which(name + ".exe")
    if hit:
        return hit
    local = os.environ.get("LOCALAPPDATA")
    if local:
        for p in (Path(local) / "Microsoft" / "WinGet" / "Links" / (name + ".exe"),):
            if p.is_file():
                return str(p)
    for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(key)
        if base:
            p = Path(base) / "ffmpeg" / "bin" / (name + ".exe")
            if p.is_file():
                return str(p)
    return None


def run_cmd(cmd: list[str], timeout: int | None = 600) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError as exc:
        raise AudioError(f"실행 파일 없음: {cmd[0]} ({exc})") from exc
    except subprocess.TimeoutExpired as exc:
        raise AudioError(f"ffmpeg 타임아웃 {timeout}s") from exc


def probe_audio(path: Path, ffprobe: str) -> dict:
    r = run_cmd([ffprobe, "-v", "error", "-show_entries",
                 "format=duration,size,bit_rate:stream=codec_type,codec_name,sample_rate,channels",
                 "-of", "json", str(path)], timeout=60)
    if r.returncode != 0:
        raise AudioError(f"ffprobe 실패: {(r.stderr or '').strip()[:200]}")
    data = json.loads(r.stdout or "{}")
    a = next((s for s in (data.get("streams") or []) if s.get("codec_type") == "audio"), None)
    if not a:
        raise AudioError(f"오디오 스트림 없음: {path}")
    fmt = data.get("format") or {}
    dur = fmt.get("duration")
    return {
        "duration": round(float(dur), 3) if dur not in (None, "N/A") else None,
        "sample_rate": int(a.get("sample_rate") or 0) or None,
        "channels": int(a.get("channels") or 0) or None,
        "codec": a.get("codec_name"),
        "bit_rate": int(fmt["bit_rate"]) if fmt.get("bit_rate") not in (None, "N/A") else None,
        "size_bytes": int(fmt["size"]) if fmt.get("size") not in (None, "N/A") else None,
    }


# ------------------------------------------------------------------ 피크 에너지 구간

def parse_rms_profile(stdout: str) -> list[float]:
    """astats metadata 출력에서 초당 RMS(dB) 목록을 뽑는다. 무음은 -120dB 로 본다."""
    times: list[float] = []
    levels: list[float] = []
    cur_time = None
    for line in stdout.splitlines():
        line = line.strip()
        m = re.search(r"pts_time:([0-9.]+)", line)
        if m:
            cur_time = float(m.group(1))
            continue
        m = re.search(r"RMS_level=(-?[0-9.]+|-inf)", line)
        if m:
            tok = m.group(1)
            db = -120.0 if tok == "-inf" else max(-120.0, min(0.0, float(tok)))
            times.append(cur_time if cur_time is not None else float(len(times)))
            levels.append(db)
    return levels


def choose_peak_start(levels_db: list[float], window_seconds: int) -> tuple[int, float | None]:
    """초당 RMS 배열에서 가장 에너지가 큰 연속 window_seconds 구간의 시작(초)을 찾는다."""
    if not levels_db:
        return 0, None
    w = max(1, int(window_seconds))
    if len(levels_db) <= w:
        powers = [10.0 ** (d / 10.0) for d in levels_db]
        avg = sum(powers) / len(powers)
        return 0, round(10.0 * math.log10(max(avg, 1e-12)), 2)
    powers = [10.0 ** (d / 10.0) for d in levels_db]
    cur = sum(powers[:w])
    best_sum, best_i = cur, 0
    for i in range(1, len(powers) - w + 1):
        cur += powers[i + w - 1] - powers[i - 1]
        if cur > best_sum:
            best_sum, best_i = cur, i
    avg_db = round(10.0 * math.log10(max(best_sum / w, 1e-12)), 2)
    return best_i, avg_db


def analyze_rms(input_path: Path, ffmpeg: str, timeout: int = 300) -> list[float]:
    af = ("aresample=48000,asetnsamples=n=48000:p=0,astats=metadata=1:reset=1,"
          "ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-")
    r = run_cmd([ffmpeg, "-hide_banner", "-nostats", "-nostdin", "-loglevel", "error",
                 "-i", str(input_path), "-vn", "-af", af, "-f", "null", "-"], timeout=timeout)
    if r.returncode != 0:
        raise AudioError(f"RMS 분석 실패: {(r.stderr or '').strip()[:300]}")
    return parse_rms_profile(r.stdout or "")


def find_peak_start(input_path: Path, length: float, ffmpeg: str) -> tuple[float, float | None]:
    levels = analyze_rms(input_path, ffmpeg)
    start, rms_db = choose_peak_start(levels, int(round(length)))
    return float(start), rms_db


# ------------------------------------------------------------------ 필터 체인

def fmt_num(x: float) -> str:
    return f"{float(x):.4f}".rstrip("0").rstrip(".") or "0"


def build_hook_chain(start: float, length: float, fade_in: float = 0.05, fade_out: float = 0.8) -> str:
    parts = [f"atrim=start={fmt_num(start)}:end={fmt_num(start + length)}", "asetpts=PTS-STARTPTS"]
    if fade_in and fade_in > 0:
        parts.append(f"afade=t=in:st=0:d={fmt_num(min(fade_in, length))}")
    if fade_out and fade_out > 0:
        fo = min(fade_out, max(0.0, length - 0.01))
        if fo > 0:
            parts.append(f"afade=t=out:st={fmt_num(max(0.0, length - fo))}:d={fmt_num(fo)}")
    return ",".join(parts)


def build_lofi_chain(*, speed: float = 0.94, start: float | None = None, length: float | None = None,
                     low_gain: float = 1.5, high_gain: float = -3.5, lowpass: float = 10000.0,
                     reverb: float = 0.16, fade_in: float = 0.03, fade_out: float = 0.08,
                     out_duration: float | None = None) -> str:
    parts: list[str] = []
    if start is not None or length is not None:
        st = max(0.0, float(start or 0.0))
        if length is not None:
            parts.append(f"atrim=start={fmt_num(st)}:end={fmt_num(st + float(length))}")
        elif st > 0:
            parts.append(f"atrim=start={fmt_num(st)}")
        parts.append("asetpts=PTS-STARTPTS")
    parts.append("aresample=48000")
    if abs(speed - 1.0) > 1e-6:
        # 테이프/레코드처럼 속도를 낮추면 피치도 같이 내려간다(asetrate + aresample).
        parts.append(f"asetrate=48000*{fmt_num(speed)}")
        parts.append("aresample=48000")
    parts.append("highpass=f=28")
    if abs(low_gain) > 1e-6:
        parts.append(f"bass=g={fmt_num(low_gain)}:f=110:w=0.8")
    if abs(high_gain) > 1e-6:
        parts.append(f"treble=g={fmt_num(high_gain)}:f=4500:w=0.7")
    if lowpass and lowpass < 20000:
        parts.append(f"lowpass=f={fmt_num(lowpass)}:p=2")
    if reverb and reverb > 0:
        r = min(0.9, float(reverb))
        parts.append(f"aecho=0.8:0.6:45|90:{r:.2f}|{r * 0.5:.2f}")
    if fade_in and fade_in > 0:
        parts.append(f"afade=t=in:st=0:d={fmt_num(fade_in)}")
    if fade_out and fade_out > 0 and out_duration and out_duration > fade_out + 0.05:
        parts.append(f"afade=t=out:st={fmt_num(out_duration - fade_out)}:d={fmt_num(fade_out)}")
    return ",".join(parts)


def build_filter_graph(pre_chain: str, *, rain: bool = False, out_duration: float | None = None,
                       rain_db: float = -24.0, lufs: float = -14.0, tp: float = -1.0,
                       loudnorm_params: str | None = None) -> str:
    """pre_chain(메인 단독 필터)에 빗소리 믹스(선택)와 loudnorm 을 붙여 -filter_complex 문자열로."""
    if loudnorm_params is None:
        ln = f"loudnorm=I={fmt_num(lufs)}:TP={fmt_num(tp)}:LRA=11:print_format=json"
    else:
        ln = f"loudnorm=I={fmt_num(lufs)}:TP={fmt_num(tp)}:LRA=11:{loudnorm_params}:linear=true:print_format=summary"
    if rain:
        dur = fmt_num(out_duration or 0.0)
        graph = (f"[0:a]{pre_chain}[main];"
                 f"[1:a]aresample=48000,atrim=0:{dur},asetpts=PTS-STARTPTS,volume={fmt_num(rain_db)}dB[rain];"
                 f"[main][rain]amix=inputs=2:duration=first:normalize=0,{ln},aresample=48000[out]")
    else:
        graph = f"[0:a]{pre_chain},{ln},aresample=48000[out]"
    return graph


# ------------------------------------------------------------------ 라우드니스

def parse_loudnorm_json(stderr: str) -> dict:
    blocks = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr or "", flags=re.DOTALL)
    if not blocks:
        raise AudioError("loudnorm 측정 JSON 을 찾지 못했습니다: " + (stderr or "")[-200:])
    data = json.loads(blocks[-1])
    out = {}
    for k in ("input_i", "input_tp", "input_lra", "input_thresh", "output_i", "output_tp", "target_offset"):
        try:
            out[k] = float(data.get(k))
        except (TypeError, ValueError):
            raise AudioError(f"loudnorm 측정값이 숫자가 아님({k}={data.get(k)!r}) — 무음이거나 분석 불가")
    return out


def measure_file_loudness(path: Path, ffmpeg: str, lufs: float = -14.0, tp: float = -1.0) -> dict:
    r = run_cmd([ffmpeg, "-hide_banner", "-nostats", "-nostdin", "-i", str(path),
                 "-af", f"loudnorm=I={fmt_num(lufs)}:TP={fmt_num(tp)}:LRA=11:print_format=json", "-f", "null", "-"],
                timeout=300)
    if r.returncode != 0:
        return {"lufs": None, "true_peak_db": None, "error": (r.stderr or "")[-200:]}
    try:
        d = parse_loudnorm_json(r.stderr or "")
        return {"lufs": round(d["input_i"], 2), "true_peak_db": round(d["input_tp"], 2), "lra": round(d["input_lra"], 2)}
    except AudioError as exc:
        return {"lufs": None, "true_peak_db": None, "error": str(exc)[:200]}


# ------------------------------------------------------------------ 인코딩

def codec_args_for(out: Path, mp3_bitrate: str = "320k", aac_bitrate: str = "256k") -> list[str]:
    ext = out.suffix.lower()
    if ext == ".mp3":
        return ["-c:a", "libmp3lame", "-b:a", mp3_bitrate]
    if ext in (".m4a", ".aac"):
        return ["-c:a", "aac", "-b:a", aac_bitrate, "-movflags", "+faststart"]
    if ext == ".wav":
        return ["-c:a", "pcm_s16le"]
    raise AudioError(f"지원하지 않는 출력 확장자: {ext or '(없음)'} — .mp3 / .m4a / .wav")


def render_variant(*, input_path: Path, out_path: Path, pre_chain: str, out_duration: float,
                   rain_path: Path | None, rain_db: float, lufs: float, tp: float, threads: int,
                   mp3_bitrate: str, aac_bitrate: str, ffmpeg: str, ffprobe: str, log: bool = True) -> dict:
    base_inputs = ["-nostdin", "-i", str(input_path)]
    if rain_path is not None:
        base_inputs += ["-stream_loop", "-1", "-i", str(rain_path)]
    common_tail = ["-map", "[out]", "-vn", "-ar", "48000", "-threads", str(max(1, threads))]
    codec_args = codec_args_for(out_path, mp3_bitrate, aac_bitrate)

    # 1패스: 라우드니스 측정
    measure_graph = build_filter_graph(pre_chain, rain=rain_path is not None, out_duration=out_duration,
                                       rain_db=rain_db, lufs=lufs, tp=tp, loudnorm_params=None)
    cmd_m = [ffmpeg, "-hide_banner", "-nostats"] + base_inputs + [
        "-filter_complex", measure_graph, "-map", "[out]", "-f", "null", "-"]
    r = run_cmd(cmd_m, timeout=900)
    if r.returncode != 0:
        raise AudioError(f"라우드니스 측정 실패: {(r.stderr or '')[-300:]}")
    measured = parse_loudnorm_json(r.stderr or "")

    # 2패스: 측정값으로 선형 정규화 + 인코딩
    params = (f"measured_I={measured['input_i']}:measured_TP={measured['input_tp']}:"
              f"measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}:"
              f"offset={measured['target_offset']}")
    final_graph = build_filter_graph(pre_chain, rain=rain_path is not None, out_duration=out_duration,
                                     rain_db=rain_db, lufs=lufs, tp=tp, loudnorm_params=params)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_path.with_name(out_path.stem + ".encoding" + out_path.suffix)
    cmd_f = [ffmpeg, "-y", "-hide_banner", "-nostats"] + base_inputs + [
        "-filter_complex", final_graph] + common_tail + codec_args + [str(tmp_out)]
    r2 = run_cmd(cmd_f, timeout=1200)
    if r2.returncode != 0:
        try:
            tmp_out.unlink()
        except OSError:
            pass
        raise AudioError(f"인코딩 실패: {(r2.stderr or '')[-300:]}")
    tmp_out.replace(out_path)

    final = measure_file_loudness(out_path, ffmpeg, lufs, tp)
    info = probe_audio(out_path, ffprobe)
    if log:
        print(f"[audio] {out_path.name}: {info.get('duration')}s · {final.get('lufs')} LUFS · "
              f"TP {final.get('true_peak_db')} dB", file=sys.stderr)
    return {
        "measured_before": {"lufs": round(measured["input_i"], 2), "true_peak_db": round(measured["input_tp"], 2)},
        "final": final,
        "output": info,
    }


# ------------------------------------------------------------------ 변주 실행

def _resolve_out(input_path: Path, out_arg: str | None, default_suffix: str, ext: str = ".mp3") -> Path:
    if out_arg:
        p = Path(out_arg).expanduser()
        return p
    return input_path.with_name(input_path.stem + default_suffix + ext)


def run_hook(args, input_path: Path, out_path: Path, ffmpeg: str, ffprobe: str, log: bool = True) -> dict:
    t0 = time.monotonic()
    src = probe_audio(input_path, ffprobe)
    src_dur = float(src.get("duration") or 0.0)
    if src_dur <= 0:
        raise AudioError("입력 길이를 확인할 수 없습니다")
    length = float(args.length)
    if args.start is not None:
        start = max(0.0, min(float(args.start), max(0.0, src_dur - 0.05)))
        peak_rms = None
        mode = "manual"
    else:
        if src_dur <= length:
            start, peak_rms, mode = 0.0, None, "full"
        else:
            start, peak_rms = find_peak_start(input_path, length, ffmpeg)
            # 창이 끝을 넘지 않게
            start = min(start, max(0.0, src_dur - length))
            mode = "peak_energy"
    eff_len = min(length, max(0.05, src_dur - start))
    pre = build_hook_chain(start, eff_len, args.fade_in, args.fade_out)
    if args.dry_run:
        return {"ok": True, "dry_run": True, "variant": "hook", "input": str(input_path), "out": str(out_path),
                "start": round(start, 3), "length": round(eff_len, 3), "mode": mode, "peak_window_rms_db": peak_rms,
                "filter": pre}
    res = render_variant(input_path=input_path, out_path=out_path, pre_chain=pre, out_duration=eff_len,
                         rain_path=None, rain_db=0.0, lufs=args.target_lufs, tp=args.true_peak,
                         threads=args.threads, mp3_bitrate=args.mp3_bitrate, aac_bitrate=args.aac_bitrate,
                         ffmpeg=ffmpeg, ffprobe=ffprobe, log=log)
    return {
        "ok": True, "variant": "hook", "input": str(input_path), "out": str(out_path),
        "start": round(start, 3), "length": round(eff_len, 3), "mode": mode,
        "peak_window_rms_db": round(peak_rms, 2) if peak_rms is not None else None,
        "target_lufs": args.target_lufs, "target_true_peak": args.true_peak,
        "measured_lufs": res["final"].get("lufs"), "measured_true_peak_db": res["final"].get("true_peak_db"),
        "duration": res["output"].get("duration"), "size_bytes": res["output"].get("size_bytes"),
        "codec": res["output"].get("codec"), "elapsed_sec": round(time.monotonic() - t0, 1),
    }


def run_lofi(args, input_path: Path, out_path: Path, ffmpeg: str, ffprobe: str, log: bool = True) -> dict:
    t0 = time.monotonic()
    src = probe_audio(input_path, ffprobe)
    src_dur = float(src.get("duration") or 0.0)
    if src_dur <= 0:
        raise AudioError("입력 길이를 확인할 수 없습니다")
    speed = float(args.speed)
    if speed <= 0.5 or speed > 1.2:
        raise AudioError("--speed 는 0.5 ~ 1.2 사이")
    # 트림(원본 기준) → 속도 적용 후 길이
    start = args.start
    length = args.length
    if start is not None or length is not None:
        st = max(0.0, float(start or 0.0))
        ln = float(length) if length is not None else max(0.05, src_dur - st)
        ln = min(ln, max(0.05, src_dur - st))
        out_dur = ln / speed
    else:
        out_dur = src_dur / speed
    rain_path = Path(args.rain).expanduser() if args.rain else None
    if rain_path and not rain_path.is_file():
        raise AudioError(f"빗소리 파일 없음: {rain_path}")
    pre = build_lofi_chain(speed=speed, start=start, length=length, low_gain=args.low_gain,
                           high_gain=args.high_gain, lowpass=args.lowpass, reverb=args.reverb,
                           fade_in=args.fade_in, fade_out=args.fade_out, out_duration=out_dur)
    if args.dry_run:
        return {"ok": True, "dry_run": True, "variant": "lofi", "input": str(input_path), "out": str(out_path),
                "speed": speed, "out_duration": round(out_dur, 3), "rain": str(rain_path) if rain_path else None,
                "rain_db": args.rain_db, "filter": pre}
    res = render_variant(input_path=input_path, out_path=out_path, pre_chain=pre, out_duration=out_dur,
                         rain_path=rain_path, rain_db=args.rain_db, lufs=args.target_lufs, tp=args.true_peak,
                         threads=args.threads, mp3_bitrate=args.mp3_bitrate, aac_bitrate=args.aac_bitrate,
                         ffmpeg=ffmpeg, ffprobe=ffprobe, log=log)
    return {
        "ok": True, "variant": "lofi", "input": str(input_path), "out": str(out_path),
        "speed": speed, "rain": str(rain_path) if rain_path else None, "rain_db": args.rain_db if rain_path else None,
        "target_lufs": args.target_lufs, "target_true_peak": args.true_peak,
        "measured_lufs": res["final"].get("lufs"), "measured_true_peak_db": res["final"].get("true_peak_db"),
        "duration": res["output"].get("duration"), "size_bytes": res["output"].get("size_bytes"),
        "codec": res["output"].get("codec"), "elapsed_sec": round(time.monotonic() - t0, 1),
    }


def run_both(args, input_path: Path, ffmpeg: str, ffprobe: str) -> dict:
    out_dir = Path(args.out_dir).expanduser()
    if not args.dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)
    ext = "." + str(args.ext).lstrip(".")
    stem = args.name or input_path.stem
    # 'both' 는 hook·lofi 옵션을 함께 받는다 — lofi 트림은 lofi_start/lofi_length
    hook_args = argparse.Namespace(**vars(args))
    lofi_args = argparse.Namespace(**vars(args))
    lofi_args.start = getattr(args, "lofi_start", None)
    lofi_args.length = getattr(args, "lofi_length", None)
    lofi_args.fade_in = 0.03
    lofi_args.fade_out = 0.08
    h_out = out_dir / f"{stem}_hook{int(args.length)}s{ext}"
    l_out = out_dir / f"{stem}_lofi-rain-night{ext}"
    res_hook = run_hook(hook_args, input_path, h_out, ffmpeg, ffprobe)
    res_lofi = run_lofi(lofi_args, input_path, l_out, ffmpeg, ffprobe)
    return {"ok": True, "variant": "both", "input": str(input_path), "hook": res_hook, "lofi": res_lofi}


# ------------------------------------------------------------------ 점검 · 자체 테스트

def check_env(args) -> int:
    ffmpeg = find_tool("ffmpeg", args.ffmpeg, "FFMPEG_PATH")
    ffprobe = find_tool("ffprobe", args.ffprobe, "FFPROBE_PATH")
    info = {"ok": bool(ffmpeg and ffprobe), "ffmpeg": ffmpeg, "ffprobe": ffprobe, "python": sys.version.split()[0]}
    if ffmpeg:
        r = run_cmd([ffmpeg, "-version"], timeout=20)
        info["ffmpeg_version"] = (r.stdout or "").splitlines()[0] if r.stdout else None
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0 if info["ok"] else 1


def self_test() -> int:
    """합성 오디오(20초, 8~14초만 크게)로 훅 자동 구간·lofi·빗소리 레이어·라우드니스를 실제 검증."""
    fails: list[str] = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        print(("PASS " if cond else "FAIL ") + name + ((" — " + detail) if detail and not cond else ""))
        if not cond:
            fails.append(name)

    ffmpeg = find_tool("ffmpeg", None, "FFMPEG_PATH")
    ffprobe = find_tool("ffprobe", None, "FFPROBE_PATH")
    check("ffmpeg present", bool(ffmpeg))
    check("ffprobe present", bool(ffprobe))
    if not (ffmpeg and ffprobe):
        print("SELF-TEST FAIL: ffmpeg/ffprobe 없음")
        return 1

    # 순수 로직 먼저
    check("filter hook", build_hook_chain(10.0, 30.0).startswith("atrim=start=10:end=40"))
    check("hook fade out", "afade=t=out:st=29.2:d=0.8" in build_hook_chain(10.0, 30.0, 0.05, 0.8))
    lc = build_lofi_chain(speed=0.94, out_duration=31.9)
    check("lofi chain parts", all(k in lc for k in ("asetrate=48000*0.94", "aresample=48000", "bass=g=1.5",
                                                   "treble=g=-3.5", "lowpass=f=10000", "aecho=")))
    check("lofi speed 1 skips asetrate", "asetrate" not in build_lofi_chain(speed=1.0))
    check("peak choose", choose_peak_start([-40, -40, -10, -10, -10, -40, -40], 3)[0] == 2)
    check("parse rms", parse_rms_profile("frame:0 pts:0 pts_time:0\nlavfi.astats.Overall.RMS_level=-20.5\n"
                                         "frame:1 pts:48000 pts_time:1\nlavfi.astats.Overall.RMS_level=-inf\n") == [-20.5, -120.0])

    with tempfile.TemporaryDirectory(prefix="audio_variants_selftest_") as td:
        tdp = Path(td)
        src = tdp / "tone20s.wav"
        rain = tdp / "rain2s.wav"
        # 20초 사인파, 8~14초만 크게(피크 구간 = 8초)
        r = run_cmd([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                     "-i", "sine=frequency=220:sample_rate=48000:duration=20",
                     "-af", "volume='if(between(t,8,14),0.8,0.05)':eval=frame", "-ac", "2", str(src)], timeout=120)
        check("make test tone", r.returncode == 0 and src.is_file(), (r.stderr or "")[-200:])
        # 2초 빗소리 대용 핑크 노이즈 (파일명은 소음이지만 레이어 루프 테스트용)
        r2 = run_cmd([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                      "-i", "anoisesrc=color=pink:duration=2:sample_rate=48000", "-ac", "2", str(rain)], timeout=120)
        check("make test noise layer", r2.returncode == 0 and rain.is_file(), (r2.stderr or "")[-200:])

        # ① hook (자동 피크)
        hook_out = tdp / "hook.wav"
        args_h = argparse.Namespace(length=6.0, start=None, fade_in=0.05, fade_out=0.5, target_lufs=-14.0,
                                    true_peak=-1.0, threads=2, mp3_bitrate="320k", aac_bitrate="256k", dry_run=False)
        res_h = run_hook(args_h, src, hook_out, ffmpeg, ffprobe, log=False)
        check("hook peak start ≈8s", 7.0 <= res_h["start"] <= 9.0, str(res_h["start"]))
        check("hook duration ≈6s", abs((res_h["duration"] or 0) - 6.0) <= 0.15, str(res_h["duration"]))
        check("hook loudness -14±1", res_h["measured_lufs"] is not None and abs(res_h["measured_lufs"] + 14.0) <= 1.0,
              str(res_h["measured_lufs"]))
        check("hook true peak ≤ -0.5", res_h["measured_true_peak_db"] is not None and res_h["measured_true_peak_db"] <= -0.5,
              str(res_h["measured_true_peak_db"]))

        # ② lofi (속도 0.94 + 트림 6초 + 빗소리 레이어 → 자동 루프·믹스, m4a)
        lofi_out = tdp / "lofi.m4a"
        args_l = argparse.Namespace(speed=0.94, start=8.0, length=6.0, rain=str(rain), rain_db=-24.0,
                                    low_gain=1.5, high_gain=-3.5, lowpass=10000.0, reverb=0.16,
                                    fade_in=0.03, fade_out=0.08, target_lufs=-14.0, true_peak=-1.0, threads=2,
                                    mp3_bitrate="320k", aac_bitrate="256k", dry_run=False)
        res_l = run_lofi(args_l, src, lofi_out, ffmpeg, ffprobe, log=False)
        expect_dur = 6.0 / 0.94
        check("lofi duration ≈ 6/0.94", abs((res_l["duration"] or 0) - expect_dur) <= 0.2, str(res_l["duration"]))
        check("lofi loudness -14±1", res_l["measured_lufs"] is not None and abs(res_l["measured_lufs"] + 14.0) <= 1.0,
              str(res_l["measured_lufs"]))
        check("lofi true peak ≤ -0.5", res_l["measured_true_peak_db"] is not None and res_l["measured_true_peak_db"] <= -0.5,
              str(res_l["measured_true_peak_db"]))
        check("lofi m4a aac", res_l["codec"] == "aac", str(res_l["codec"]))

        # ③ mp3 인코딩 확인 (hook 짧게)
        mp3_out = tdp / "hook.mp3"
        args_h3 = argparse.Namespace(**vars(args_h))
        res_h3 = run_hook(args_h3, src, mp3_out, ffmpeg, ffprobe, log=False)
        check("mp3 output", res_h3["codec"] == "mp3" and mp3_out.is_file(), str(res_h3.get("codec")))

        # ④ dry-run 은 파일을 만들지 않는다
        dry_out = tdp / "dry.mp3"
        args_d = argparse.Namespace(**vars(args_h))
        args_d.dry_run = True
        res_d = run_hook(args_d, src, dry_out, ffmpeg, ffprobe, log=False)
        check("dry-run no file", res_d.get("dry_run") and not dry_out.exists())

    print("SELF-TEST " + ("PASS" if not fails else ("FAIL: " + ", ".join(fails))))
    return 0 if not fails else 1


# ------------------------------------------------------------------ CLI

def add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("input", help="입력 마스터 오디오 (mp3·m4a·wav·flac)")
    p.add_argument("--out", help="출력 파일 경로 (확장자로 mp3/m4a/wav 결정)")
    p.add_argument("--target-lufs", type=float, default=-14.0, help="통합 라우드니스 목표 (기본 -14.0)")
    p.add_argument("--true-peak", type=float, default=-1.0, help="트루피크 상한 dBTP (기본 -1.0)")
    p.add_argument("--threads", type=int, default=2, help="ffmpeg 스레드 상한 (기본 2)")
    p.add_argument("--mp3-bitrate", default="320k")
    p.add_argument("--aac-bitrate", default="256k")
    p.add_argument("--ffmpeg", default=None)
    p.add_argument("--ffprobe", default=None)
    p.add_argument("--dry-run", action="store_true", help="ffmpeg 를 실행하지 않고 계획만 출력")
    p.add_argument("--report", default=None, help="결과 JSON 저장 경로(선택)")
    p.add_argument("--quiet", action="store_true")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="AGKUN 마스터곡 → 30초 훅 클립 · 비 오는 밤 로파이 변주 (-14 LUFS / -1.0 dBTP)")
    ap.add_argument("--self-test", action="store_true", help="합성 오디오로 전체 파이프라인 검증")
    ap.add_argument("--check", action="store_true", help="ffmpeg/ffprobe 확인")
    ap.add_argument("--ffmpeg", default=None)
    ap.add_argument("--ffprobe", default=None)
    sub = ap.add_subparsers(dest="cmd")

    ph = sub.add_parser("hook", help="① 30초 훅 클립 (피크 에너지 자동 또는 --start)")
    add_common(ph)
    ph.add_argument("--length", type=float, default=30.0, help="클립 길이 초 (기본 30)")
    ph.add_argument("--start", type=float, default=None, help="시작 초 (지정하지 않으면 피크 에너지 자동)")
    ph.add_argument("--fade-in", type=float, default=0.05)
    ph.add_argument("--fade-out", type=float, default=0.8)

    pl = sub.add_parser("lofi", help="② 비 오는 밤 로파이 변주")
    add_common(pl)
    pl.add_argument("--speed", type=float, default=0.94, help="속도·피치 배율 (기본 0.94, 1.0 이면 원속도)")
    pl.add_argument("--start", type=float, default=None, help="선택: 자를 시작 초(원본 기준)")
    pl.add_argument("--length", type=float, default=None, help="선택: 자를 길이 초(원본 기준)")
    pl.add_argument("--rain", default=None, help="선택: 빗소리 레이어 오디오 파일 (자동 루프·믹스)")
    pl.add_argument("--rain-db", type=float, default=-24.0, help="빗소리 볼륨 dB (기본 -24)")
    pl.add_argument("--low-gain", type=float, default=1.5, help="저역(110Hz) 부스트 dB (기본 1.5)")
    pl.add_argument("--high-gain", type=float, default=-3.5, help="고역(4.5kHz) 감쇠 dB (기본 -3.5)")
    pl.add_argument("--lowpass", type=float, default=10000.0, help="로우패스 Hz (기본 10000)")
    pl.add_argument("--reverb", type=float, default=0.16, help="미세 리버브(aecho 첫 탭 감쇠 0~0.9, 기본 0.16)")
    pl.add_argument("--fade-in", type=float, default=0.03)
    pl.add_argument("--fade-out", type=float, default=0.08)

    pb = sub.add_parser("both", help="①+② 한 번에")
    add_common(pb)
    pb.add_argument("--out-dir", required=True, help="출력 폴더")
    pb.add_argument("--name", default=None, help="출력 파일 이름 앞부분 (기본: 입력 파일명)")
    pb.add_argument("--ext", default="mp3", choices=["mp3", "m4a", "wav"])
    pb.add_argument("--length", type=float, default=30.0, help="훅 클립 길이 (기본 30)")
    pb.add_argument("--hook-start", dest="start", type=float, default=None, help="훅 시작 초 (기본: 피크 자동)")
    pb.add_argument("--fade-in", type=float, default=0.05)
    pb.add_argument("--fade-out", type=float, default=0.8)
    pb.add_argument("--speed", type=float, default=0.94)
    pb.add_argument("--rain", default=None)
    pb.add_argument("--rain-db", type=float, default=-24.0)
    pb.add_argument("--low-gain", type=float, default=1.5)
    pb.add_argument("--high-gain", type=float, default=-3.5)
    pb.add_argument("--lowpass", type=float, default=10000.0)
    pb.add_argument("--reverb", type=float, default=0.16)
    # 'both' 에서 lofi 는 전체 길이 변주(트림 없음)가 기본 — lofi 전용 트림 변수는 별도 이름으로 둔다
    pb.add_argument("--lofi-start", dest="lofi_start", type=float, default=None)
    pb.add_argument("--lofi-length", dest="lofi_length", type=float, default=None)
    return ap


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--self-test" in argv:
        return self_test()
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.check:
        return check_env(args)
    if not args.cmd:
        ap.print_help()
        return 2

    ffmpeg = find_tool("ffmpeg", getattr(args, "ffmpeg", None), "FFMPEG_PATH")
    ffprobe = find_tool("ffprobe", getattr(args, "ffprobe", None), "FFPROBE_PATH")
    if not ffmpeg or not ffprobe:
        print(json.dumps({"ok": False, "error": "ffmpeg/ffprobe 를 찾지 못했습니다"}, ensure_ascii=False), file=sys.stderr)
        return 2
    input_path = Path(args.input).expanduser()
    if not input_path.is_file():
        print(json.dumps({"ok": False, "error": f"입력 파일 없음: {input_path}"}, ensure_ascii=False), file=sys.stderr)
        return 2

    set_below_normal_priority()
    try:
        if args.cmd == "hook":
            out_path = _resolve_out(input_path, args.out, "_hook30s")
            result = run_hook(args, input_path, out_path, ffmpeg, ffprobe, log=not args.quiet)
        elif args.cmd == "lofi":
            out_path = _resolve_out(input_path, args.out, "_lofi-rain-night")
            result = run_lofi(args, input_path, out_path, ffmpeg, ffprobe, log=not args.quiet)
        elif args.cmd == "both":
            result = run_both(args, input_path, ffmpeg, ffprobe)
        else:
            ap.error("알 수 없는 명령")
    except AudioError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    if args.report and not args.dry_run:
        Path(args.report).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
