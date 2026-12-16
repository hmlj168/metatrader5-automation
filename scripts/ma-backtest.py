#!/usr/bin/env python3
"""事件驱动均线回测：净值/CAGR/最大回撤/MAR/笔数 + 样本内外 + 隔夜利息敏感性。

用法：
  1) 先拉数据（MCP）：get_chart_history -> json.dump({period: [[time,o,h,l,c], ...]})
  2) /usr/bin/python3 ma-backtest.py bars.json H4 2019-01-01

约定（不要改，除非有更好的理由）：
  - 信号在第 i 根收盘出现，第 i+1 根开盘成交（避免未来函数）
  - 往返成本 COST=0.02%
  - 隔夜利息单独做 0/0.01/0.02/0.03 %/天 敏感性
  - 只做多；做空在黄金上实测为负贡献，如要测把 allow_short 打开
"""
import json, sys
import numpy as np

COST = 0.02          # % 往返
BARS_PER_DAY = {"H4": 6, "H1": 24, "D1": 1, "M30": 48, "M15": 96}
BARS_PER_YEAR = {"H4": 1500, "H1": 6000, "D1": 250, "M30": 12000, "M15": 24000}


def sma(x, n):
    cs = np.cumsum(np.insert(x, 0, 0.0))
    out = np.full(len(x), np.nan)
    out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def atr(h, l, c, n=14):
    pc = np.roll(c, 1); pc[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    a = np.full(len(c), np.nan)
    a[n - 1] = tr[:n].mean()
    for i in range(n, len(c)):
        a[i] = (a[i - 1] * (n - 1) + tr[i]) / n
    return a


def simulate(o, h, l, c, target, stop_mult=None, atr_arr=None, allow_short=False, tgt_short=None):
    """target[i]=True 表示第 i 根收盘后目标为多仓。返回 (逐根净值, 交易明细)。"""
    n = len(c)
    eq = np.ones(n); pos = 0; entry = 0.0; entry_i = 0
    peak = trough = 0.0; trades = []
    for i in range(1, n):
        if pos != 0:                                   # 持仓按当根收盘 MTM
            eq[i] = eq[i - 1] * (1 + (c[i] - c[i - 1]) / c[i - 1] * (1 if pos > 0 else -1))
            if pos > 0: peak = max(peak, h[i])
            else:       trough = min(trough, l[i])
        else:
            eq[i] = eq[i - 1]

        if pos != 0 and stop_mult and atr_arr is not None:   # 止损按保守价成交
            if pos > 0 and l[i] <= peak - stop_mult * atr_arr[i - 1]:
                px = min(o[i], peak - stop_mult * atr_arr[i - 1])
                eq[i] = eq[i - 1] * (1 + (px - c[i - 1]) / c[i - 1]) * (1 - COST / 100)
                trades.append(dict(entry_i=entry_i, exit_i=i, bars=i - entry_i,
                                   ret=((px / entry) - 1) * 100 - COST, why="stop"))
                pos = 0
            elif pos < 0 and h[i] >= trough + stop_mult * atr_arr[i - 1]:
                px = max(o[i], trough + stop_mult * atr_arr[i - 1])
                eq[i] = eq[i - 1] * (1 - (px - c[i - 1]) / c[i - 1]) * (1 - COST / 100)
                trades.append(dict(entry_i=entry_i, exit_i=i, bars=i - entry_i,
                                   ret=((entry / px) - 1) * 100 - COST, why="stop"))
                pos = 0

        if i + 1 >= n:
            continue
        want = 1 if target[i] else (-1 if (allow_short and tgt_short is not None and tgt_short[i]) else 0)
        if want == pos:
            continue
        if pos != 0:                                    # 平旧仓，下一根开盘
            px = o[i + 1]
            eq[i + 1] = eq[i] * (1 + (px - c[i]) / c[i] * (1 if pos > 0 else -1)) * (1 - COST / 100)
            ret = ((px / entry) - 1) * 100 if pos > 0 else ((entry / px) - 1) * 100
            trades.append(dict(entry_i=entry_i, exit_i=i + 1, bars=(i + 1) - entry_i,
                               ret=ret - COST, why="signal"))
            eq[i] = eq[i + 1]
            pos = 0
        if want != 0:
            entry = o[i + 1]; entry_i = i + 1; pos = want
            peak = trough = entry
    if pos != 0:
        px = c[-1]
        ret = ((px / entry) - 1) * 100 if pos > 0 else ((entry / px) - 1) * 100
        trades.append(dict(entry_i=entry_i, exit_i=n - 1, bars=n - 1 - entry_i, ret=ret - COST, why="open"))
    return eq, trades


def stats(eq, trades, n_bars, bpy, swap_day=0.0, bpd=6):
    if swap_day > 0:                                   # swap 按笔重算，持仓越久扣越多
        eq = np.ones(n_bars)
        acc = 1.0
        for tr in trades:
            acc *= 1 + (tr["ret"] - swap_day * tr["bars"] / bpd) / 100
            eq[tr["exit_i"]] = acc
        for i in range(1, n_bars):
            if eq[i] == 1.0:
                eq[i] = eq[i - 1]
    years = n_bars / bpy
    peak = np.maximum.accumulate(eq)
    dd = ((eq - peak) / peak).min() * 100
    cagr = ((eq[-1]) ** (1 / years) - 1) * 100 if eq[-1] > 0 else -100
    r = np.array([x["ret"] for x in trades]) if trades else np.array([0.0])
    w = r[r > 0].sum(); lo = abs(r[r <= 0].sum())
    return dict(total=(eq[-1] - 1) * 100, cagr=cagr, dd=dd,
                mar=cagr / abs(dd) if dd else 0, n=len(trades),
                win=(r > 0).mean() * 100, avg=r.mean(),
                pf=(w / lo) if lo else float("inf"),
                bars=np.mean([x["bars"] for x in trades]) if trades else 0,
                expo=sum(x["bars"] for x in trades) / n_bars * 100)


def main():
    bars_file = sys.argv[1]
    period = sys.argv[2] if len(sys.argv) > 2 else "H4"
    split = sys.argv[3] if len(sys.argv) > 3 else "2019-01-01"
    raw = json.load(open(bars_file))
    rows = raw[period] if isinstance(raw, dict) else raw
    t = np.array([r[0] for r in rows])
    o, h, l, c = (np.array([r[k] for r in rows], float) for k in (1, 2, 3, 4))
    bpy = BARS_PER_YEAR.get(period, 1500); bpd = BARS_PER_DAY.get(period, 6)
    a14 = atr(h, l, c)

    def cmp(a, b):
        out = np.zeros(len(c), bool)
        ok = ~np.isnan(a) & ~np.isnan(b)
        out[ok] = a[ok] > b[ok]
        return out

    m5, m20, m50, m80, m135, m270 = (sma(c, n) for n in (5, 20, 50, 80, 135, 270))
    m100 = sma(c, 100)
    align = np.zeros(len(c), bool)
    ok = ~np.isnan(m270)
    align[ok] = (m5[ok] > m20[ok]) & (m20[ok] > m50[ok]) & (m50[ok] > m80[ok]) \
                & (m80[ok] > m135[ok]) & (m135[ok] > m270[ok])

    strats = {"六线排列": align, "SMA20>50": cmp(m20, m50),
              "SMA50>100": cmp(m50, m100), "SMA5>135": cmp(m5, m135)}

    bh = np.ones(len(c))
    for i in range(1, len(c)):
        bh[i] = bh[i - 1] * c[i] / c[i - 1]
    peak = np.maximum.accumulate(bh); bh_dd = ((bh - peak) / peak).min() * 100
    bh_cagr = (bh[-1] ** (1 / (len(c) / bpy)) - 1) * 100

    print(f"{period} {t[0][:10]} → {t[-1][:10]}  {len(c)} 根")
    print(f"{'策略':12}{'总收益%':>9}{'CAGR%':>7}{'回撤%':>8}{'MAR':>6}{'笔数':>6}{'胜率%':>7}{'盈亏比':>7}{'在场%':>7}{'持仓根':>7}")
    for name, tgt in strats.items():
        eq, tr = simulate(o, h, l, c, tgt)
        s = stats(eq, tr, len(c), bpy)
        print(f"{name:12}{s['total']:>9.1f}{s['cagr']:>7.2f}{s['dd']:>8.1f}{s['mar']:>6.2f}"
              f"{s['n']:>6}{s['win']:>7.1f}{s['pf']:>7.2f}{s['expo']:>7.1f}{s['bars']:>7.1f}")
    print(f"{'买入持有':12}{((bh[-1]-1)*100):>9.1f}{bh_cagr:>7.2f}{bh_dd:>8.1f}{bh_cagr/abs(bh_dd):>6.2f}")

    print("\n隔夜利息敏感性（SMA20>50）")
    for swap in (0.0, 0.01, 0.02, 0.03):
        eq, tr = simulate(o, h, l, c, strats["SMA20>50"])
        s = stats(eq, tr, len(c), bpy, swap_day=swap, bpd=bpd)
        print(f"  {swap:>4.2f}%/天  总收益 {s['total']:>7.1f}%  CAGR {s['cagr']:>6.2f}%  笔均 {s['avg']:>6.3f}%")

    i_split = int(np.searchsorted(t, split))
    print(f"\n样本内(<{split}) / 样本外")
    for name, tgt in strats.items():
        eq, tr = simulate(o, h, l, c, tgt)
        for lbl, i0, i1 in (("内", 0, i_split), ("外", i_split, len(c))):
            e = eq[i0:i1] / eq[i0]
            ts = [x for x in tr if i0 <= x["entry_i"] < i1]
            s = stats(e, ts, i1 - i0, bpy)
            print(f"  {name:12}{lbl} 总 {s['total']:>7.1f}% 回撤 {s['dd']:>6.1f}% 笔数 {s['n']:>4}", end="")
        print()


if __name__ == "__main__":
    main()
