#!/usr/bin/env python3
"""把已打开的 MT5 图表改成中国股票软件风格：黑底、红涨绿跌、无网格。

前提：scripts/mt5mcp.py 可用，凭证在 ~/.mt5mcp.env。
用法：python3 mt5-chart-style.py            # 改所有已开图表并存模板
      python3 mt5-chart-style.py <chart_id> # 只改一张

MQL 颜色格式是 0x00BBGGRR：value = R + G*256 + B*65536。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt5mcp  # noqa: E402


def bgr(r, g, b):
    return r + (g << 8) + (b << 16)


STYLE = {
    "mode": "candles",
    "volumes": "tick",
    "show_grid": False,              # 不要格子背景
    "show_period_separators": False,
    "show_ticker": True,
    "show_ohlc": True,
    "show_bid_line": False,          # 否则红绿虚线与「红涨」语义冲突
    "show_ask_line": False,
    "scroll_mode": True,
    "shift_mode": True,
    "shift_size": 12,
    "color_background": bgr(0, 0, 0),
    "color_foreground": bgr(235, 235, 235),
    "color_grid": bgr(40, 40, 40),
    "color_chart_up": bgr(255, 60, 60),
    "color_chart_down": bgr(0, 192, 96),
    "color_candle_bull": bgr(255, 40, 40),
    "color_candle_bear": bgr(0, 200, 100),
    "color_chart_line": bgr(235, 235, 235),
    "color_volume": bgr(120, 120, 130),
}


def chart_ids():
    if len(sys.argv) > 1:
        return [sys.argv[1]]
    res = mt5mcp.rpc("tools/call", {"name": "list_open_charts", "arguments": {}})
    return [c["chart_id"] for c in json.loads(res["result"]["content"][0]["text"])["charts"]]


def main():
    ids = chart_ids()
    print("charts:", len(ids))
    for cid in ids:
        r = mt5mcp.rpc("tools/call", {"name": "chart_set_properties",
                                      "arguments": dict(STYLE, chart_id=cid)})
        txt = r.get("result", {}).get("content", [{}])[0].get("text", "{}")
        try:
            p = json.loads(txt)
            p = p.get("properties", p)
        except Exception:
            print(cid, "FAIL", txt[:200])
            continue
        # setter 失败不会直接报错，只认回读值
        print(cid, "bg=%s grid=%s bull=%s bear=%s" % (
            p.get("color_background"), p.get("show_grid"),
            p.get("color_candle_bull"), p.get("color_candle_bear")))
    if ids:
        r = mt5mcp.rpc("tools/call", {"name": "chart_save_template",
                                      "arguments": {"chart_id": ids[0],
                                                    "template_filename": "CN-Stock-RedGreen",
                                                    "overwrite": True}})
        print("template:", r.get("result", {}).get("content", [{}])[0].get("text", r)[:200])


if __name__ == "__main__":
    main()
