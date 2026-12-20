#!/usr/bin/env python3
"""
collect.py — 관심 종목 일봉 종가 수집 (무료 · 하루 1회 · 알림 전용)  AG-20261220-STOCK-01

- FinanceDataReader(오픈소스, 무료) 사용. 로그인·API 키·계좌 정보 없음.
  (pykrx 1.2.x 는 KRX 로그인 환경변수를 요구하므로 쓰지 않는다 — 자격증명 저장 금지 규칙)
- 결과: data/<코드>.csv (date,close). signals.py 가 이 CSV 만 읽는다.
- 실패한 종목은 건너뛰고 기존 CSV 를 그대로 둔다(잘못된 신호보다 공백이 낫다).

사용
  pip install finance-datareader
  python collect.py --watch watchlist.json --data data --days 450
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path


def fetch(code: str, start: str):
    import FinanceDataReader as fdr  # 지연 import: 설치 안 돼 있으면 여기서만 실패
    df = fdr.DataReader(code, start)
    if df is None or df.empty or "Close" not in df.columns:
        return []
    out = []
    for idx, close in df["Close"].items():
        try:
            c = float(close)
        except (TypeError, ValueError):
            continue
        if c > 0:
            out.append((idx.strftime("%Y-%m-%d"), round(c, 4)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--days", type=int, default=450, help="200일선 + 여유 (영업일 기준 약 300일)")
    a = ap.parse_args()

    wl = json.loads(Path(a.watch).read_text(encoding="utf-8"))
    data = Path(a.data)
    data.mkdir(parents=True, exist_ok=True)
    start = (dt.date.today() - dt.timedelta(days=a.days)).isoformat()
    ok = fail = 0
    for t in wl.get("tickers", []):
        code = str(t.get("code", "")).strip()
        if not code or code.startswith("SAMPLE") or code == "NONE":
            continue
        try:
            rows = fetch(code, start)
        except Exception as e:  # 네트워크·사이트 구조 변경 등
            print(f"[실패] {code} {t.get('name','')}: {type(e).__name__}: {e}", file=sys.stderr)
            fail += 1
            continue
        if len(rows) < 30:
            print(f"[부족] {code}: {len(rows)}일", file=sys.stderr)
            fail += 1
            continue
        tmp = data / f"{code}.csv.tmp"
        with open(tmp, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["date", "close"])
            w.writerows(rows)
        tmp.replace(data / f"{code}.csv")
        ok += 1
        print(f"[완료] {code} {t.get('name','')}: {len(rows)}일, 마지막 {rows[-1][0]}")
    print(f"collect: 성공 {ok} · 실패 {fail}")
    return 0 if ok or not fail else 1


if __name__ == "__main__":
    raise SystemExit(main())
