#!/usr/bin/env python3
"""按 magic 分组对比多个已挂 EA 的模拟/实盘表现。

用法:
    /usr/bin/python3 mt5-compare-eas.py [起始日期 YYYY-MM-DD]

magic 写在下面 MAGICS 里；手工单（magic=0）会被排除并单独计数。
依赖 ~/mt5mcp.py 与 ~/.mt5mcp.env（见 SKILL.md 六·五）。
"""
import sys
import json
import datetime

sys.path.insert(0, "/root")
import mt5mcp  # noqa: E402

# magic -> 展示名（挂 EA 时记录，不同 EA 必须不同 magic）
MAGICS = {
    20261208: "H4  CN_MACD_CCI_EA (CCI<0)",
    20261209: "H1  CN_H1_CCI50 (CCI<-50)",
}


def call(name, args):
    r = mt5mcp.rpc("tools/call", {"name": name, "arguments": args})
    if "error" in r:
        raise RuntimeError(r["error"])
    return json.loads(r["result"]["content"][0]["text"])


def main():
    start = sys.argv[1] if len(sys.argv) > 1 else datetime.date.today().isoformat()
    now = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

    hist = call(
        "get_trading_history_positions",
        {"datetime_from": f"{start}T00:00:00", "datetime_to": now, "limit": 5000},
    )
    positions = hist.get("positions", [])

    stats = {m: {"n": 0, "win": 0, "profit": 0.0, "gw": 0.0, "gl": 0.0} for m in MAGICS}
    for p in positions:
        m = int(p.get("magic") or 0)
        if m not in stats:
            continue
        pr = sum(float(p.get(k) or 0) for k in ("profit", "swap", "commission"))
        s = stats[m]
        s["n"] += 1
        s["profit"] += pr
        if pr > 0:
            s["win"] += 1
            s["gw"] += pr
        else:
            s["gl"] += -pr

    acct = call("get_trading_account_info", {})["account"]
    print(f"账户 {acct['login']} ({acct['type']})  余额 {acct['balance']:.2f}  净值 {acct['equity']:.2f}")
    print(f"区间 {start} -> {now[:10]}\n")
    print(f"{'EA':34}{'笔数':>6}{'胜率':>7}{'净利':>10}{'PF':>7}{'平均每笔':>10}")

    for magic, label in MAGICS.items():
        s = stats[magic]
        if s["n"] == 0:
            print(f"{label:34}{0:>6}{'-':>7}{0.0:>10.2f}{'-':>7}{'-':>10}")
            continue
        pf = s["gw"] / s["gl"] if s["gl"] > 0 else float("inf")
        print(
            f"{label:34}{s['n']:>6}{100 * s['win'] / s['n']:>6.0f}%"
            f"{s['profit']:>10.2f}{pf:>7.2f}{s['profit'] / s['n']:>10.2f}"
        )

    others = [p for p in positions if int(p.get("magic") or 0) not in stats]
    print(f"\n（另有 {len(others)} 笔手工/其他 magic 未计入）")
    opened = call("get_trading_open_positions", {}).get("positions", [])
    print("当前持仓:", [(p["symbol"], p["type"], p["volume"], p.get("magic")) for p in opened] or "无")


if __name__ == "__main__":
    main()
