#!/usr/bin/env python3
"""
signals.py — 매수·매도 '후보 알림' 계산 + 간단 백테스트 (초안 · AG-20261220-STOCK-01)

- 주문 기능 없음. 브로커 API 없음. 결과는 알림용 JSON 한 개뿐.
- 표준 라이브러리만 사용. 입력은 종목별 일봉 CSV(date,close) — 데이터 수집은 별도 단계.
- 규칙은 대표가 정한 단순 규칙을 그대로 계산할 뿐이며 투자 판단이나 수익을 보장하지 않는다.

사용
  python signals.py scan --data data/ --watch watchlist.json --out latest.json
  python signals.py backtest --csv data/069500.csv --cost 0.0025
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import time
from pathlib import Path

# ---- 규칙 기본값 (watchlist.json 의 rules 로 덮어씀) ----------------------
DEFAULT_RULES = {
    "ma_long": 200,        # 장기 추세선 (일)
    "ma_short": 20,        # 단기선
    "rsi_len": 14,
    "rsi_buy": 30,         # 추세 위에서 RSI 가 이 아래면 '분할매수 후보'
    "dd_alert": 0.15,      # 최근 고점 대비 하락폭 이 이상이면 '점검' 알림
    "confirm_days": 2,     # 추세선 돌파를 며칠 연속 확인할지 (속임 돌파 줄이기)
}


def read_closes(path: Path) -> list[tuple[str, float]]:
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            try:
                rows.append((r["date"], float(r["close"])))
            except (KeyError, ValueError):
                continue
    rows.sort()
    return rows


def sma(vals: list[float], n: int) -> list[float | None]:
    out, s = [], 0.0
    for i, v in enumerate(vals):
        s += v
        if i >= n:
            s -= vals[i - n]
        out.append(s / n if i >= n - 1 else None)
    return out


def rsi(vals: list[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(vals)
    if len(vals) <= n:
        return out
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = vals[i] - vals[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    ag, al = gains / n, losses / n
    out[n] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n + 1, len(vals)):
        d = vals[i] - vals[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def evaluate(rows: list[tuple[str, float]], rules: dict) -> dict:
    closes = [c for _, c in rows]
    ml = sma(closes, rules["ma_long"])
    ms = sma(closes, rules["ma_short"])
    rs = rsi(closes, rules["rsi_len"])
    i = len(closes) - 1
    if i < rules["ma_long"] + rules["confirm_days"]:
        return {"state": "데이터 부족", "signals": [], "need_days": rules["ma_long"] + rules["confirm_days"]}
    k = rules["confirm_days"]
    above_now = all(closes[j] > ml[j] for j in range(i - k + 1, i + 1))
    below_now = all(closes[j] < ml[j] for j in range(i - k + 1, i + 1))
    was_above = closes[i - k] > ml[i - k]
    peak = max(closes[max(0, i - 251): i + 1])
    dd = 1 - closes[i] / peak
    sig = []
    if above_now and not was_above:
        sig.append({"type": "buy_candidate", "label": "매수 후보", "why": f"{rules['ma_long']}일선 위로 {k}일 연속 마감"})
    if below_now and was_above:
        sig.append({"type": "sell_candidate", "label": "매도 후보", "why": f"{rules['ma_long']}일선 아래로 {k}일 연속 마감"})
    if closes[i] > ml[i] and rs[i] is not None and rs[i] < rules["rsi_buy"]:
        sig.append({"type": "dip_candidate", "label": "분할매수 후보", "why": f"추세선 위 + RSI {rs[i]:.0f} (<{rules['rsi_buy']})"})
    if dd >= rules["dd_alert"]:
        sig.append({"type": "risk_check", "label": "점검", "why": f"최근 1년 고점 대비 -{dd*100:.1f}%"})
    return {
        "date": rows[i][0], "close": closes[i],
        "ma_long": round(ml[i], 4), "ma_short": round(ms[i], 4) if ms[i] else None,
        "rsi": round(rs[i], 1) if rs[i] is not None else None,
        "drawdown": round(dd, 4),
        "state": "추세 위" if closes[i] > ml[i] else "추세 아래",
        "signals": sig,
    }


def cmd_scan(a: argparse.Namespace) -> int:
    wl = json.loads(Path(a.watch).read_text(encoding="utf-8"))
    rules = {**DEFAULT_RULES, **wl.get("rules", {})}
    items = []
    for t in wl["tickers"]:
        p = Path(a.data) / f"{t['code']}.csv"
        if not p.exists():
            items.append({**t, "state": "데이터 없음", "signals": []})
            continue
        items.append({**t, **evaluate(read_closes(p), rules)})
    out = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "notice": "알림 전용 · 자동 주문 없음 · 투자 판단과 책임은 본인에게 있음",
        "rules": rules,
        "items": items,
        "alert_count": sum(len(x.get("signals", [])) for x in items),
    }
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"scan: {len(items)}종목, 알림 {out['alert_count']}건 → {a.out}")
    return 0


def cmd_backtest(a: argparse.Namespace) -> int:
    rows = read_closes(Path(a.csv))
    rules = {**DEFAULT_RULES}
    closes = [c for _, c in rows]
    ml = sma(closes, rules["ma_long"])
    k = rules["confirm_days"]
    start = rules["ma_long"] + k
    if len(closes) <= start + 20:
        print("데이터 부족")
        return 1
    eq, pos, trades, peak, mdd = 1.0, 0, 0, 1.0, 0.0
    bh_start = closes[start]
    curve = []
    for i in range(start, len(closes)):
        if pos:
            eq *= closes[i] / closes[i - 1]
        above = all(closes[j] > ml[j] for j in range(i - k + 1, i + 1))
        below = all(closes[j] < ml[j] for j in range(i - k + 1, i + 1))
        if not pos and above:
            pos, trades = 1, trades + 1
            eq *= 1 - a.cost
        elif pos and below:
            pos, trades = 0, trades + 1
            eq *= 1 - a.cost
        peak = max(peak, eq)
        mdd = max(mdd, 1 - eq / peak)
        curve.append(eq)
    years = (len(closes) - start) / 252
    bh = closes[-1] / bh_start
    bh_peak, bh_mdd = 0.0, 0.0
    for c in closes[start:]:
        bh_peak = max(bh_peak, c)
        bh_mdd = max(bh_mdd, 1 - c / bh_peak)
    res = {
        "period": f"{rows[start][0]} ~ {rows[-1][0]} ({years:.1f}년)",
        "rule": f"{rules['ma_long']}일선 {k}일 확인 돌파 매수/이탈 매도, 거래비용 {a.cost*100:.2f}%",
        "strategy": {"cagr": round(eq ** (1 / years) - 1, 4) if years > 0 else None, "mdd": round(mdd, 4), "trades": trades},
        "buy_and_hold": {"cagr": round(bh ** (1 / years) - 1, 4) if years > 0 else None, "mdd": round(bh_mdd, 4)},
        "notice": "과거 데이터 계산 결과이며 미래 수익을 뜻하지 않음",
    }
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--data", required=True)
    s.add_argument("--watch", required=True)
    s.add_argument("--out", required=True)
    b = sub.add_parser("backtest")
    b.add_argument("--csv", required=True)
    b.add_argument("--cost", type=float, default=0.0025)
    a = ap.parse_args()
    return {"scan": cmd_scan, "backtest": cmd_backtest}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
