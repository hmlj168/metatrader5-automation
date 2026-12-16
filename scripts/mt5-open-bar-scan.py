#!/usr/bin/env python3
"""扫描某符号每天开盘第一根 H1 bar 的报价异常（点差爆表 / 首笔整体错位）。

判定口径与解读见 references/mt5-quote-quality.md：
  - 取每天第一根有 tick 的 H1 bar（开盘时刻随夏令时在 00:00/01:00 漂移，不写死小时）；
  - 拉该 bar 前 70 秒 tick，取首位有效报价作真实开盘：
      有效 = 点差 <= THR 且 与窗口内 mid 中位数偏离 <= THR
  - 异常 = 首笔点差超阈值，或首笔价格偏离超阈值，或 bar.open 与真实开盘相差超阈值；
  - 输出被污染的影线长度，便于剔除。

用法: /usr/bin/python3 mt5-open-bar-scan.py [SYMBOL] [START] [END] [THR_POINTS] [OUT_CSV]
      THR_POINTS 默认 300（黄金 0.01 点/point → 300 点 = 3 美元）
"""
import csv
import importlib.util
import json
import statistics
import sys
from datetime import datetime, timedelta

# 复用 Hermes 侧 CLI 客户端的 MCP 会话管理（initialize / session 头 / SSE 解析）
MCP_CLI = "~/mt5mcp.py"
spec = importlib.util.spec_from_file_location("mt5mcp", MCP_CLI)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

PT = 0.01  # 商品最小点；非黄金品种按需改
FIELDS = ["date", "bar_time", "first_tick", "bar_open", "bar_high", "bar_low",
          "bar_close", "first_bid", "first_ask", "first_spread", "real_open",
          "real_high", "real_low", "fake_wick_pts", "verdict"]


def call(tool, args):
    resp = m.rpc("tools/call", {"name": tool, "arguments": args})
    if "error" in resp:
        raise RuntimeError(resp)
    res = resp.get("result", {})
    if res.get("isError"):
        raise RuntimeError(res)
    content = res.get("content") or []
    return json.loads(content[0].get("text", "") if content else "{}")


def h1_bars(symbol, start, end):
    # limit 必须显式给大；默认 100000。传小值会静默截断成最近 N 根。
    return call("get_chart_history", {"symbol": symbol, "period": "H1",
                                      "datetime_from": start, "datetime_to": end,
                                      "limit": 100000}).get("history", [])


def ticks(symbol, t0, seconds=70):
    # 不做 sleep 重试：单次约 0.01s，空结果就是本地没这段 tick。
    t1 = (datetime.fromisoformat(t0) + timedelta(seconds=seconds)).isoformat()
    return call("get_chart_ticks_history", {"symbol": symbol, "datetime_from": t0,
                                            "datetime_to": t1,
                                            "limit": 5000}).get("history", [])


def row(**kw):
    r = dict.fromkeys(FIELDS)
    r.update(kw)
    return r


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "XAUUSD"
    start = sys.argv[2] if len(sys.argv) > 2 else "2025-01-01T00:00:00"
    end = sys.argv[3] if len(sys.argv) > 3 else datetime.now().isoformat(timespec="seconds")
    thr = float(sys.argv[4]) if len(sys.argv) > 4 else 300.0
    out = sys.argv[5] if len(sys.argv) > 5 else "~/mt5_open_bar_scan.csv"

    bars = h1_bars(symbol, start, end)
    by_day = {}
    for b in bars:
        by_day.setdefault(b["time"][:10], []).append(b)
    print("H1 bars=%d, 交易日=%d, 阈值 %.0f 点" % (len(bars), len(by_day), thr), flush=True)

    rows, skipped = [], []
    for day in sorted(by_day):
        tk, b = [], None
        for cand in by_day[day][:3]:          # 该 bar 可能无 tick，最多退让 3 根
            tk = ticks(symbol, cand["time"])
            if tk:
                b = cand
                break
        if not tk:
            skipped.append(day)
            continue

        mid = statistics.median((x["bid"] + x["ask"]) / 2 for x in tk)
        f = tk[0]
        fsp = round((f["ask"] - f["bid"]) / PT)
        fmis = round(abs((f["bid"] + f["ask"]) / 2 - mid) / PT)

        good = [x for x in tk if (x["ask"] - x["bid"]) / PT <= thr
                and abs((x["bid"] + x["ask"]) / 2 - mid) / PT <= thr]
        ro = rh = rl = None
        if good:
            ro = good[0]["bid"]
            rh = max(x["bid"] for x in good)
            rl = min(x["bid"] for x in good)

        bad = (fsp > thr) or (fmis > thr) or (ro is not None and abs(b["open"] - ro) / PT > thr)
        fake = None
        if ro is not None and abs(b["low"] - f["bid"]) / PT < 1:
            fake = round((ro - b["low"]) / PT)

        rows.append(row(date=day, bar_time=b["time"], first_tick=f["time_ms"],
                        bar_open=b["open"], bar_high=b["high"], bar_low=b["low"],
                        bar_close=b["close"], first_bid=f["bid"], first_ask=f["ask"],
                        first_spread=fsp, real_open=ro, real_high=rh, real_low=rl,
                        fake_wick_pts=fake, verdict="异常" if bad else "正常"))

    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    bad = [r for r in rows if r["verdict"] == "异常"]
    sp = sorted(float(r["first_spread"]) for r in rows if r["first_spread"])
    print("合计 %d 天，异常 %d 天 (%.0f%%)，无tick跳过 %d 天"
          % (len(rows), len(bad), 100.0 * len(bad) / max(1, len(rows)), len(skipped)))
    if sp:
        print("首笔点差 中位 %.0f / 最大 %.0f 点" % (statistics.median(sp), sp[-1]))
    print("CSV -> " + out)
    if skipped:
        print("跳过: %s ... %s（本地无 tick，不算正常）" % (skipped[:3], skipped[-3:]))


if __name__ == "__main__":
    main()
