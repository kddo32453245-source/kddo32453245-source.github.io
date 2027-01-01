#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lowpoly-live-sync 자가 점검 (오프라인 · 네트워크 없음 · 실제 ffmpeg 사용)

    python pc-setup/lowpoly-live-sync/test_lowpoly_live_sync.py

검증
  1) 규칙 — 블랙리스트(candle·mirror·r2·r3·chicken) 하드 차단 · upload key 파싱 · 공개 게이트 · ffconcat 경로
  2) 자동 추가 — upload_done 공개 성공 건만(auto_since 이후) · 공개 전·실패·타 채널·블랙리스트 제외
  3) 조각 인코딩 — 9:16 → 1920x1080 30fps H.264 + AAC 48k stereo (blur · letterbox · 무음 원본)
  4) playlist.txt — ffconcat 원자적 교체(os.replace) · `-c copy` 로 실제 이어 읽기 · 같은 집합이면 재작성 0
  5) 중복 방지 · 허용 목록에서 빼면 송출 제외 · 조각 없을 때 기존 playlist 보존 · 락(중복 실행) 차단
  6) 원격(상태) · 씨앗 허용 목록 5편 · sync 스크립트가 stream_key 를 다루지 않음
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("sync_lowpoly_live", HERE / "sync_lowpoly_live.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

NOW1 = "2027-01-02T01:00:00+09:00"     # 1/2 01:00 — appalachia-02 만 공개됨
NOW2 = "2027-01-02T12:00:00+09:00"     # 1/2 12:00 — waterpark-02(11:00) · hollow-01(05:00) 공개 후
SEED = HERE / "lowpoly-allow.txt"

FFPRESET = ["--preset", "ultrafast", "--vbitrate", "800k", "--abitrate", "96k"]


def make_clip(path: Path, *, w: int = 270, h: int = 480, sec: float = 4.0, fps: int = 30,
              audio: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-f", "lavfi", "-i", f"testsrc2=size={w}x{h}:rate={fps}:duration={sec}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={sec}"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    if audio:
        cmd += ["-c:a", "aac", "-ar", "48000", "-ac", "2"]
    cmd += [str(path)]
    subprocess.run(cmd, check=True, capture_output=True, timeout=120)


def result_doc(uid: str, *, privacy: str = "scheduled", publish_at: str | None = None,
               uploaded_at: str = "2027-01-01T10:00:00+09:00", status: str = "ok",
               video_id: str = "vid00000001", channel: str = "lowpoly") -> dict:
    return {"id": uid, "channel": channel, "status": status, "video_id": video_id,
            "privacy": privacy, "publish_at": publish_at, "uploaded_at": uploaded_at}


def run_sync(base: Path, now: str, hub: Path, inbox: Path, media: Path, *extra, max_build: int = 10) -> int:
    argv = ["--base", str(base), "--hub", str(hub), "--inbox", str(inbox), "--media-dir", str(media),
            "--now", now, "--no-heartbeat", "--max-build", str(max_build)] + FFPRESET + list(extra) + ["sync"]
    a = mod.build_parser().parse_args(argv)
    return mod.cmd_sync(a)


def run_status(base: Path, now: str, hub: Path, inbox: Path, media: Path) -> int:
    argv = ["--base", str(base), "--hub", str(hub), "--inbox", str(inbox), "--media-dir", str(media),
            "--now", now, "status"]
    return mod.cmd_status(mod.build_parser().parse_args(argv))


class Fixture:
    """공용 테스트 자료 — 가짜 hub(upload_done·roblox-done) + media + inbox + 짧은 9:16 클립."""
    root: Path
    hub: Path
    inbox: Path
    media: Path

    @classmethod
    def build(cls) -> "Fixture":
        f = cls()
        f.root = Path(tempfile.mkdtemp(prefix="lls-test-"))
        f.hub = f.root / "hub"
        f.inbox = f.root / "inbox"
        f.media = f.hub / "lowpoly-live-media"
        up = f.hub / "upload_done"
        rb = f.hub / "roblox-done"
        for d in (up, rb, f.media, f.inbox / "inbox"):
            d.mkdir(parents=True, exist_ok=True)

        docs = [
            # 이미 공개된 신작 (1/1 19:00)
            result_doc("yt-20270101-lowpoly-appalachia-02", privacy="scheduled",
                       publish_at="2027-01-01T19:00:00+09:00",
                       uploaded_at="2027-01-01T13:34:53+09:00", video_id="2aNIFbYRsgA"),
            # 아직 공개 전 (1/2 11:00)
            result_doc("yt-20270102-lowpoly-waterpark-02", privacy="scheduled",
                       publish_at="2027-01-02T11:00:00+09:00",
                       uploaded_at="2027-01-01T16:08:51+09:00", video_id="Uebi3V6rnHg"),
            # 새 공개 건 (auto_since 이후 · 1/2 05:00 공개) → 자동 추가 대상
            result_doc("yt-20270102-lowpoly-hollow-01", privacy="scheduled",
                       publish_at="2027-01-02T05:00:00+09:00",
                       uploaded_at="2027-01-02T00:30:00+09:00", video_id="hollow00001"),
            # 바로 public 으로 올라온 새 건 → 자동 추가 대상
            result_doc("yt-20270102-lowpoly-snowman-01", privacy="public", publish_at=None,
                       uploaded_at="2027-01-02T00:40:00+09:00", video_id="snowman0001"),
            # 폐기(블랙리스트) — 공개 시각이 auto_since 이후라 자동 추가 후보가 되지만 차단돼야 한다
            result_doc("yt-20270102-lowpoly-r2-lie", privacy="scheduled",
                       publish_at="2027-01-02T09:00:00+09:00",
                       uploaded_at="2027-01-02T00:10:00+09:00", video_id="r2lie000001"),
            # auto_since 이전 공개 건 → 자동 추가 안 함
            result_doc("yt-20261231-lowpoly-oldie-01", privacy="scheduled",
                       publish_at="2027-01-01T19:30:00+09:00",
                       uploaded_at="2026-12-31T10:00:00+09:00", video_id="oldie000001"),
            # 실패 · 거절 · 타 채널 → 자동 추가 안 함
            result_doc("yt-20270102-lowpoly-burnt-01", privacy="public", status="failed",
                       uploaded_at="2027-01-02T00:50:00+09:00", video_id=""),
            result_doc("yt-20270102-lowpoly-reject-01", privacy="scheduled",
                       publish_at="2027-01-02T10:00:00+09:00", status="rejected",
                       uploaded_at="2027-01-02T00:55:00+09:00", video_id=""),
            result_doc("yt-20270102-agkun-song-01", privacy="public", channel="agkun",
                       uploaded_at="2027-01-02T00:50:00+09:00", video_id="agkun000001"),
        ]
        for d in docs:
            (up / f"{d['id']}.result.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        (rb / "rb-20270111-polaroid-01.json").write_text(
            json.dumps({"job_id": "rb-20270111-polaroid-01", "title": "The Thrift Store Polaroid",
                        "status": "ok", "finished_at": "2027-01-01T18:46:26+09:00"}), encoding="utf-8")

        # 원본 영상 (짧은 4초 9:16 테스트 클립)
        make_clip(f.media / "appalachia-02.mp4")
        make_clip(f.media / "waterpark-02.mp4")
        make_clip(f.media / "snowman-01.mp4")
        make_clip(f.media / "mirror-02-v21.mp4")
        # hollow-01 은 yt-inbox 클론에만 (아직 안 지워진 상태)
        make_clip(f.inbox / "inbox" / "yt-20270102-lowpoly-hollow-01" / "video.mp4")
        return f

    def new_base(self) -> Path:
        b = Path(tempfile.mkdtemp(prefix="lls-base-", dir=str(self.root)))
        shutil.copyfile(SEED, b / "lowpoly-allow.txt")
        return b


class TestRules(unittest.TestCase):
    def test_blacklist_hard_block(self):
        for k in ("candle", "yt-candle", "mirror-02-v21", "mirror", "r2-lie", "x-r3", "b-chicken", "chicken-soup-01"):
            self.assertTrue(mod.is_blacklisted(k), k)
        for k in ("appalachia-02", "waterpark-02", "reststop-01", "polaroid-01", "laketown-01",
                  "roommate-v2", "subway7-01", "candlelight-01"):
            self.assertFalse(mod.is_blacklisted(k), k)

    def test_upload_key(self):
        self.assertEqual(mod.upload_key("yt-20270103-lowpoly-polaroid-01"), "polaroid-01")
        self.assertEqual(mod.upload_key("yt-20270102-lowpoly-waterpark-02"), "waterpark-02")
        self.assertIsNone(mod.upload_key("yt-20270102-agkun-black22"))
        self.assertIsNone(mod.upload_key("ig-20270102-reels-01"))
        self.assertEqual(mod.roblox_key("rb-20270111-polaroid-01"), "polaroid-01")

    def test_public_gate(self):
        now = mod.parse_time("2027-01-02T01:00:00+09:00")
        sched_future = {"status": "ok", "video_id": "x", "privacy": "scheduled", "publish_at": "2027-01-02T11:00:00+09:00"}
        sched_past = {"status": "ok", "video_id": "x", "privacy": "scheduled", "publish_at": "2027-01-01T19:00:00+09:00"}
        public = {"status": "ok", "video_id": "x", "privacy": "public"}
        failed = {"status": "failed", "video_id": "x", "privacy": "public"}
        nopub = {"status": "ok", "video_id": "x", "privacy": "scheduled", "publish_at": None}
        self.assertFalse(mod.is_public_now(sched_future, now))
        self.assertTrue(mod.is_public_now(sched_past, now))
        self.assertTrue(mod.is_public_now(public, now))
        self.assertFalse(mod.is_public_now(failed, now))
        self.assertFalse(mod.is_public_now(nopub, now))
        self.assertFalse(mod.is_public_now(sched_future, mod.parse_time("2027-01-01T00:00:00+00:00")))
        self.assertTrue(mod.is_public_now(sched_future, mod.parse_time("2027-01-02T03:00:00Z")))

    def test_ffconcat_line_windows(self):
        self.assertEqual(mod.ffconcat_line(r"C:\agkun-live-lowpoly\segments\appalachia-02.mp4"),
                         "file 'C:/agkun-live-lowpoly/segments/appalachia-02.mp4'")
        self.assertEqual(mod.ffconcat_line("/tmp/x/y.mp4"), "file '/tmp/x/y.mp4'")

    def test_seed_allow_file(self):
        entries, auto_since = mod.read_allow(SEED)
        self.assertEqual(entries, ["appalachia-02", "waterpark-02", "reststop-01", "polaroid-01", "laketown-01"])
        self.assertEqual(auto_since, "2027-01-02T00:00:00+09:00")
        self.assertEqual(entries, list(mod.SEED_KEYS))

    def test_sync_script_never_touches_stream_key(self):
        src = (HERE / "sync_lowpoly_live.py").read_text(encoding="utf-8")
        parts = src.split('"""')
        code = parts[0] + ("".join(parts[2:]) if len(parts) > 2 else "")   # docstring 제외
        self.assertNotIn("stream_key", code)
        self.assertNotIn("rtmp://", code)

    def test_seed_allow_for_empty_base(self):
        # --base 가 비어 있으면 allow 가 없을 때 씨앗 5편으로 새로 만든다
        f = Fixture.build()
        empty = f.root / "brand-new-base"
        empty.mkdir()
        rc = run_sync(empty, "2027-01-01T00:30:00+09:00", f.hub, f.inbox, f.media, max_build=0)
        self.assertEqual(rc, 0)
        entries, auto_since = mod.read_allow(empty / "lowpoly-allow.txt")
        self.assertEqual(entries[:5], list(mod.SEED_KEYS))
        self.assertIsNotNone(auto_since)


class TestSyncFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = Fixture.build()
        cls.base = cls.f.new_base()
        cls.rc1 = run_sync(cls.base, NOW1, cls.f.hub, cls.f.inbox, cls.f.media)
        cls.allow1 = (cls.base / "lowpoly-allow.txt").read_text(encoding="utf-8")
        cls.entries1, _ = mod.read_allow(cls.base / "lowpoly-allow.txt")
        cls.state1 = mod.load_state(cls.base)
        cls.playlist1 = (cls.base / "playlist.txt").read_text(encoding="utf-8")
        cls.segs1 = {p.name: (p.stat().st_mtime_ns, p.stat().st_size) for p in (cls.base / "segments").glob("*.mp4")}

    # ── ② 자동 추가 규칙
    def test_a_sync_ok(self):
        self.assertEqual(self.rc1, 0)

    def test_b_auto_added_only_public_new_lowpoly(self):
        self.assertIn("snowman-01", self.entries1)        # public + auto_since 이후
        self.assertNotIn("hollow-01", self.entries1)      # 05:00 공개 전
        self.assertNotIn("r2-lie", self.entries1)         # 블랙리스트 차단
        self.assertNotIn("oldie-01", self.entries1)       # auto_since 이전
        self.assertNotIn("burnt-01", self.entries1)       # 실패
        self.assertNotIn("reject-01", self.entries1)      # 거절
        self.assertNotIn("song-01", self.entries1)        # 타 채널
        self.assertNotIn("mirror-02-v21", self.entries1)
        # 씨앗 5편은 그대로
        for k in mod.SEED_KEYS:
            self.assertIn(k, self.entries1)
        self.assertEqual(len(self.entries1), len(set(self.entries1)))  # 중복 0
        self.assertIn("# auto_added", self.allow1)

    def test_c_only_published_short_built(self):
        segs = self.state1["segments"]
        self.assertIn("appalachia-02", segs)              # 1/1 19:00 공개 완료
        self.assertIn("snowman-01", segs)                 # public
        self.assertNotIn("waterpark-02", segs)            # 11:00 예약 전 → 대기
        self.assertNotIn("hollow-01", segs)               # 05:00 예약 전 → 대기
        self.assertNotIn("reststop-01", segs)             # 업로드 결과 없음 · 소스 없음
        self.assertEqual(len(list((self.base / "segments").glob("*.mp4"))), 2)
        self.assertIn("waterpark-02", self.state1["last_summary"]["waiting_public"])

    def test_d_segment_spec_1080p30_aac48k_stereo(self):
        for key in ("appalachia-02", "snowman-01"):
            seg = self.state1["segments"][key]
            info = mod.ffprobe(self.base / "segments" / seg["file"])
            self.assertTrue(info and info["has_video"] and info["has_audio"], info)
            self.assertEqual((info["width"], info["height"]), (1920, 1080))
            self.assertAlmostEqual(info["fps"], 30.0, places=2)
            self.assertEqual(info["vcodec"], "h264")
            self.assertEqual(info["acodec"], "aac")
            self.assertEqual(info["sample_rate"], 48000)
            self.assertEqual(info["channels"], 2)
            self.assertAlmostEqual(info["duration"], 4.0, delta=0.35)

    def test_e_playlist_ffconcat_and_copy_concat_works(self):
        self.assertTrue(self.playlist1.startswith("ffconcat version 1.0\n"))
        files = [l[len("file '"):-1] for l in self.playlist1.splitlines() if l.startswith("file '")]
        self.assertGreater(len(files), 100)               # 11h30m+ 분량을 반복 나열
        for p in set(files):
            self.assertTrue(Path(p).is_file(), p)
        self.assertEqual(len(set(files)), 2)
        # 실제로 -c copy 로 이어 읽어지는지 (flv 출력)
        out_flv = self.f.root / "concat-check.flv"
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i",
                            str(self.base / "playlist.txt"), "-t", "2", "-c", "copy", "-f", "flv", str(out_flv)],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        self.assertGreater(out_flv.stat().st_size, 10000)
        # 같은 바퀴 이음매에 같은 편 연속 없음
        keys = [Path(p).name.split(".")[0] for p in files]
        for a, b in zip(keys, keys[1:]):
            self.assertNotEqual(a, b)

    def test_f_second_run_same_now_is_noop(self):
        before = {p.name: (p.stat().st_mtime_ns, p.stat().st_size) for p in (self.base / "segments").glob("*.mp4")}
        pl_before = (self.base / "playlist.txt").read_bytes()
        allow_before = (self.base / "lowpoly-allow.txt").read_bytes()
        rc = run_sync(self.base, NOW1, self.f.hub, self.f.inbox, self.f.media)
        self.assertEqual(rc, 0)
        st = mod.load_state(self.base)
        self.assertEqual(st["last_summary"]["new_builds"], 0)
        self.assertEqual({p.name: (p.stat().st_mtime_ns, p.stat().st_size)
                          for p in (self.base / "segments").glob("*.mp4")}, before)
        self.assertEqual((self.base / "playlist.txt").read_bytes(), pl_before)
        self.assertEqual((self.base / "lowpoly-allow.txt").read_bytes(), allow_before)

    def test_g_after_publish_time_new_shorts_join(self):
        rc = run_sync(self.base, NOW2, self.f.hub, self.f.inbox, self.f.media)
        self.assertEqual(rc, 0)
        entries, _ = mod.read_allow(self.base / "lowpoly-allow.txt")
        self.assertIn("hollow-01", entries)               # 05:00 공개 → 자동 추가
        self.assertNotIn("r2-lie", entries)               # 블랙리스트는 계속 차단
        st = mod.load_state(self.base)
        self.assertIn("waterpark-02", st["segments"])     # 예약 시각 지나 편입
        self.assertIn("hollow-01", st["segments"])        # yt-inbox 원본에서 편입
        self.assertEqual(st["last_summary"]["auto_blocked"], ["r2-lie"])
        self.assertEqual(st["last_summary"]["auto_added"], ["hollow-01"])
        pl = (self.base / "playlist.txt").read_text(encoding="utf-8")
        names = {Path(l[len("file '"):-1]).name.split(".")[0] for l in pl.splitlines() if l.startswith("file '")}
        self.assertEqual(names, {"appalachia-02", "snowman-01", "waterpark-02", "hollow-01"})

    def test_h_blacklisted_in_allow_still_blocked(self):
        # allow 에 직접 적어도(블랙리스트) 절대 편입 안 함
        allow = self.base / "lowpoly-allow.txt"
        allow.write_text(allow.read_text(encoding="utf-8") + "mirror-02-v21\n", encoding="utf-8")
        rc = run_sync(self.base, NOW2, self.f.hub, self.f.inbox, self.f.media)
        self.assertEqual(rc, 0)
        st = mod.load_state(self.base)
        self.assertNotIn("mirror-02-v21", st["segments"])
        self.assertIn("mirror-02-v21", st["last_summary"]["blocked"])
        pl = (self.base / "playlist.txt").read_text(encoding="utf-8")
        self.assertNotIn("mirror-02-v21", pl)
        # 정리: allow 에서 다시 뺀다
        allow.write_text("\n".join(l for l in allow.read_text(encoding="utf-8").splitlines()
                                   if l.strip() != "mirror-02-v21") + "\n", encoding="utf-8")

    def test_i_removed_from_allow_leaves_playlist(self):
        allow = self.base / "lowpoly-allow.txt"
        orig = allow.read_text(encoding="utf-8")
        allow.write_text(orig.replace("\nwaterpark-02\n", "\n"), encoding="utf-8")
        try:
            rc = run_sync(self.base, NOW2, self.f.hub, self.f.inbox, self.f.media)
            self.assertEqual(rc, 0)
            pl = (self.base / "playlist.txt").read_text(encoding="utf-8")
            self.assertNotIn("waterpark-02", pl)
            # 조각 파일은 남겨 둔다 → allow 에 다시 넣으면 바로 복귀
            self.assertTrue(list((self.base / "segments").glob("waterpark-02.*.mp4")))
            allow.write_text(orig, encoding="utf-8")
            run_sync(self.base, NOW2, self.f.hub, self.f.inbox, self.f.media)
            self.assertIn("waterpark-02", (self.base / "playlist.txt").read_text(encoding="utf-8"))
        finally:
            allow.write_text(orig, encoding="utf-8")

    def test_j_status_ok(self):
        self.assertEqual(run_status(self.base, NOW2, self.f.hub, self.f.inbox, self.f.media), 0)


class TestEdgeCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = Fixture.build()
        cls.clip = cls.f.media / "appalachia-02.mp4"

    def test_no_segments_keeps_existing_playlist(self):
        b = self.f.root / "base-empty"
        b.mkdir()
        (b / "lowpoly-allow.txt").write_text("# only comment\nauto_since_placeholder\n".replace(
            "auto_since_placeholder", "reststop-01"), encoding="utf-8")
        (b / "playlist.txt").write_text("OLD PLAYLIST SENTINEL\n", encoding="utf-8")
        rc = run_sync(b, NOW1, self.f.hub, self.f.inbox, self.f.media)
        self.assertEqual(rc, 0)
        self.assertEqual((b / "playlist.txt").read_text(encoding="utf-8"), "OLD PLAYLIST SENTINEL\n")
        self.assertEqual(list((b / "segments").glob("*.mp4")), [])

    def test_allow_without_auto_since_is_stamped_and_old_not_added(self):
        b = self.f.root / "base-noautosince"
        b.mkdir()
        (b / "lowpoly-allow.txt").write_text("# comment\nappalachia-02\n", encoding="utf-8")
        rc = run_sync(b, NOW1, self.f.hub, self.f.inbox, self.f.media)
        self.assertEqual(rc, 0)
        entries, auto_since = mod.read_allow(b / "lowpoly-allow.txt")
        self.assertEqual(entries, ["appalachia-02"])      # 옛 공개 건·현재 공개 건 모두 자동 추가 안 함
        self.assertEqual(auto_since, NOW1)

    def test_lock_blocks_second_run(self):
        b = self.f.root / "base-lock"
        b.mkdir()
        shutil.copyfile(SEED, b / "lowpoly-allow.txt")
        (b / "state").mkdir()
        lock = b / "state" / "live_sync.lock"
        lock.write_text("999\n", encoding="utf-8")
        rc = run_sync(b, NOW1, self.f.hub, self.f.inbox, self.f.media)
        self.assertEqual(rc, 0)
        self.assertFalse((b / "playlist.txt").exists())
        self.assertTrue(lock.exists())                    # 남의 락은 지우지 않는다
        # 오래된 락은 이어서 진행
        os.utime(lock, (0, 0))
        rc = run_sync(b, NOW1, self.f.hub, self.f.inbox, self.f.media)
        self.assertEqual(rc, 0)
        self.assertTrue((b / "playlist.txt").exists())
        self.assertFalse(lock.exists())

    def test_playlist_replaced_atomically_with_os_replace(self):
        b = self.f.root / "base-atomic"
        b.mkdir()
        shutil.copyfile(SEED, b / "lowpoly-allow.txt")
        calls = []
        real = os.replace

        def spy(src, dst, *a, **k):
            calls.append((str(src), str(dst)))
            return real(src, dst, *a, **k)

        with mock.patch.object(mod.os, "replace", side_effect=spy):
            rc = run_sync(b, NOW1, self.f.hub, self.f.inbox, self.f.media)
        self.assertEqual(rc, 0)
        self.assertTrue(any(dst.endswith("playlist.txt") for _, dst in calls))
        self.assertTrue(any(dst.endswith("lowpoly-allow.txt") for _, dst in calls))
        self.assertEqual(list(b.glob("*.tmp")), [])      # 임시 파일 잔여 0
        self.assertEqual(list((b / "state").glob("*.tmp")), [])

    def test_letterbox_layout(self):
        out = self.f.root / "letterbox.mp4"
        ok = mod.encode_segment(self.clip, out, layout="letterbox", vbitrate="800k", abitrate="96k",
                                preset="ultrafast", duration=4.0, has_audio=True)
        self.assertTrue(ok)
        info = mod.ffprobe(out)
        self.assertEqual((info["width"], info["height"]), (1920, 1080))
        self.assertAlmostEqual(info["fps"], 30.0, places=2)

    def test_silent_source_gets_silent_aac(self):
        src = self.f.root / "silent.mp4"
        make_clip(src, audio=False)
        out = self.f.root / "silent-seg.mp4"
        ok = mod.encode_segment(src, out, layout="blur", vbitrate="800k", abitrate="96k",
                                preset="ultrafast", duration=4.0, has_audio=False)
        self.assertTrue(ok)
        info = mod.ffprobe(out)
        self.assertTrue(info["has_audio"])
        self.assertEqual((info["sample_rate"], info["channels"]), (48000, 2))

    def test_concat_path_is_posix_for_windows_style_base(self):
        # PC 2 는 Windows 경로 — pathlib.WindowsPath 이 없어도 ffconcat_line 이 슬래시로 바꾼다
        line = mod.ffconcat_line(r"C:\agkun-live-lowpoly\segments\appalachia-02.ab12cd34.mp4")
        self.assertEqual(line, "file 'C:/agkun-live-lowpoly/segments/appalachia-02.ab12cd34.mp4'")

    def test_bad_source_too_short_skipped(self):
        b = self.f.root / "base-short"
        b.mkdir()
        h = self.f.root / "hub-short"
        shutil.copytree(self.f.hub, h)
        short = h / "lowpoly-live-media" / "appalachia-02.mp4"
        make_clip(short, sec=1.0)
        shutil.copyfile(SEED, b / "lowpoly-allow.txt")
        rc = run_sync(b, NOW1, h, self.f.inbox, h / "lowpoly-live-media")
        self.assertEqual(rc, 0)
        st = mod.load_state(b)
        self.assertNotIn("appalachia-02", st["segments"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
