#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""관제실 — 라이브·사이트 감시 + 폰 알림 (PC 1 · 5분마다)  AG-20261220-PC-02 추가 활용 (대표 지시 12/20 19:42)

공개 페이지만 확인(로그인·쿠키·키 없음):
  - 유튜브 라이브 2개(AGKUN·Lowpoly)가 켜져 있는지
  - 사주웹·자료실·Gumroad 등이 열리는지
상태가 바뀔 때만 ntfy(무료 푸시)로 폰에 알림:
  - 2회 연속 실패(약 10분)면 "꺼짐" 알림, 다시 켜지면 "복구" 알림
  - 꺼진 채로 있으면 60분마다 한 번 더 알림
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
PC2_STATUS = "https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/status/pc2.json"
SELF_URL = "https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/extras/watchdog.py"
PC2_STALE_MIN = 75   # 우체부가 30분마다 갱신 + 캐시 여유
FAILS_TO_ALERT = 2
REMIND_MIN = 60


def get(url: str, timeout: int = 25) -> tuple[int, str]:
    req = Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9",
                                "Accept-Encoding": "gzip"})
    with urlopen(req, timeout=timeout) as r:
        body = r.read(6_000_000)
        if r.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        return r.status, body.decode("utf-8", "replace")


def is_live(html: str) -> bool:
    return bool(re.search(r'"isLiveNow":true', html) or re.search(r'"videoDetails":\{[^}]*"isLive":true', html))


def check_all() -> dict[str, tuple[bool, str]]:
    res: dict[str, tuple[bool, str]] = {}
    for name, url in LIVES:
        try:
            _, html = get(url)
            ok = is_live(html)
            res[name] = (ok, "방송 중" if ok else "방송 꺼짐(라이브 페이지에 방송 없음)")
        except (HTTPError, URLError, TimeoutError, OSError) as e:
            res[name] = (None, f"확인 실패 {type(e).__name__}")  # 내 PC 인터넷 문제일 수 있음 → 판정 보류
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
        try:
            st, _ = get(url)
            res[name] = (200 <= st < 400, f"HTTP {st}")
        except HTTPError as e:
            res[name] = (False, f"HTTP {e.code}")
        except (URLError, TimeoutError, OSError) as e:
            res[name] = (None, f"확인 실패 {type(e).__name__}")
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
    a = ap.parse_args()
    base = Path(a.base)
    cfg = json.loads((base / "config.json").read_text(encoding="utf-8"))
    sp = base / "state.json"
    state = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    now = time.time()
    stamp = datetime.now(KST).strftime("%m-%d %H:%M")
    self_update(base)
    if a.test:
        ok = notify(cfg, "AGKUN 관제실", f"[{stamp}] 시험 알림이에요. 이게 보이면 연결 완료.")
        print("시험 알림", "OK" if ok else "실패")
        return 0 if ok else 1

    res = check_all()
    # 내 PC 인터넷이 통째로 안 되면(전부 확인 실패) 알림 없이 끝냄
    if all(v[0] is None for v in res.values()):
        print(f"[{stamp}] 전부 확인 실패 — 이 PC 인터넷 문제로 보고 판정 보류")
        return 0
    alerts = []
    for name, (ok, why) in res.items():
        s = state.get(name, {"down": False, "fails": 0, "last_alert": 0})
        if ok is None:
            state[name] = s
            continue
        if ok:
            if s["down"]:
                alerts.append(("복구", name, why))
            s = {"down": False, "fails": 0, "last_alert": 0}
        else:
            s["fails"] = s.get("fails", 0) + 1
            if not s["down"] and s["fails"] >= FAILS_TO_ALERT:
                s["down"] = True
                s["last_alert"] = now
                alerts.append(("꺼짐", name, why))
            elif s["down"] and name != "PC 2 자동 작업" and now - s.get("last_alert", 0) >= REMIND_MIN * 60:
                s["last_alert"] = now
                alerts.append(("계속 꺼짐", name, why))
        state[name] = s
    for kind, name, why in alerts:
        high = kind != "복구"
        notify(cfg, f"AGKUN 관제실 · {name} {kind}", f"[{stamp}] {name}: {why}", "high" if high else "default")
    sp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    line = f"[{stamp}] " + " · ".join(f"{k}={'OK' if v[0] else ('?' if v[0] is None else 'X')}" for k, v in res.items())
    if alerts:
        line += " | 알림: " + ", ".join(f"{n} {k}" for k, n, _ in alerts)
    print(line)
    with open(base / "watch.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
