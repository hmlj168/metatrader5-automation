#!/usr/bin/env python3
"""拿干净的黄金报价做交叉验证：新浪 COMEX 黄金 GC（国内可直连，无需账号）。

两个接口在不同 host 上，写错会返回 {"__ERRORMSG":"Service not valid"}：
  日线  stock2.finance.sina.com.cn/futures/api/jsonp.php/.../GlobalFuturesService.getGlobalFuturesDailyKLine?symbol=GC
  分钟  gu.sina.cn/ft/api/jsonp.php/.../GlobalService.getMink?symbol=GC&type=60|30|5   （每次硬上限约 1000 根）

注意：GC 是期货，和 XAUUSD 现货有漂移的基差（实测中位 +12.8 美元、标准差 12、范围 -6.5~+34.6），
不能减个固定值当现货用；只能整体当标的，或只用于形态/相对指标。

用法: /usr/bin/python3 gold-alt-source.py [OUT_DIR]
"""
import json
import os
import subprocess
import sys

BASE_D = "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_x=/"
BASE_M = "https://gu.sina.cn/ft/api/jsonp.php/var%20_x=/"

JOBS = [
    ("gc_daily", BASE_D, "GlobalFuturesService.getGlobalFuturesDailyKLine?symbol=GC", "date"),
    ("gc_60m", BASE_M, "GlobalService.getMink?symbol=GC&type=60", "d"),
    ("gc_30m", BASE_M, "GlobalService.getMink?symbol=GC&type=30", "d"),
    ("gc_5m", BASE_M, "GlobalService.getMink?symbol=GC&type=5", "d"),
]


def fetch(base, url):
    for _ in range(3):
        p = subprocess.run(["curl", "-sSL", "--max-time", "30", base + url],
                           capture_output=True, text=True)
        s = p.stdout
        if "=(" in s:
            return s[s.index("=(") + 2: s.rindex(")")]
    raise RuntimeError("取数失败: " + url)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/mnt/c/Users/<user>/Desktop/gold_alt"
    os.makedirs(out, exist_ok=True)
    summary = []
    for name, base, url, tf in JOBS:
        rows = json.loads(fetch(base, url))
        if isinstance(rows, dict):
            raise RuntimeError("%s 返回错误: %s" % (name, rows.get("__ERRORMSG")))
        # 日线用 open/high/low/close，分钟线用 o/h/l/c
        k = lambda r, a, b: r[a] if a in r else r[b]
        lines = ["time,open,high,low,close"]
        for r in rows:
            lines.append("%s,%s,%s,%s,%s" % (r[tf], k(r, "o", "open"), k(r, "h", "high"),
                                             k(r, "l", "low"), k(r, "c", "close")))
        open(os.path.join(out, name + ".csv"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
        summary.append("%-9s %5d 根  %s → %s" % (name, len(rows), rows[0][tf][:16], rows[-1][tf][:16]))
    print("新浪 COMEX 黄金 GC 取数完成")
    print("\n".join(summary))
    print("CSV -> " + out)


if __name__ == "__main__":
    main()
