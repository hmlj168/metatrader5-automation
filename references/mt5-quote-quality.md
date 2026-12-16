# MT5 报价质量：开盘首根 bar 的假影线

## 症状（用户怎么发现）

- 每天开盘第一根 bar 的 `open` 正好等于 `low`（少数时候等于 `high`），带一根 5~60 美元的影线，与前一交易日收盘形成假跳空。
- 这根 bar 在 H1 / H4 / D1 上都能看到；D1 的 open 直接取了这个坏价。
- M1 上表现为单分钟振幅离谱（黄金实测 17 美元），而 `tick_volume` 只有几十笔。

## 根因

券商在那个时刻的第一笔 tick 是抢跑报价：`bid` 与 `ask` 拉开几个到上百美元（实测最大 14891 点 = 148 美元），MT5 按 bid 建 bar，`open`/`low` 就被污染。
**不是全市场没价**：同一时刻期货源价格连续。说明是这家 feed 在该时段的流动性薄、点差失控，不要说成「市场休市」。

## 判定（必须拉 tick，不能信 bar 的 spread 字段）

bar 自带的 `spread` 不是该 bar 内最大点差：实测一例 M1 `spread=164` 点，同分钟首笔实际 2346 点。它只能定性参考。

三条判据，缺一会漏判：

1. 首笔点差 `(ask-bid)` > 阈值（黄金 0.01 点/point，300 点 = 3 美元）；
2. 首笔 mid 与 bar 首 70 秒内 mid 中位数的偏离 > 阈值 —— **有的坏点点差完全正常、价格整体错位**（实测出现 90 美元错位而首笔点差只有 60 点）；
3. `bar.open` 与「首个有效 tick 的 bid」相差 > 阈值。

真实开盘 = 窗口内第一个满足「点差 ≤ 阈值 且 偏离中位 ≤ 阈值」的 tick 的 bid。

## 取样口径

- 取**当天第一根 H1 bar**，不要硬编码 01:00：服务器时区在 UTC+2/+3 之间随夏令时切换，开盘 bar 会在 00:00 / 01:00 漂移，写死小时会把正常 bar 当成开盘 bar 扫一遍。
- 该 bar 可能没有 tick（本地无历史，或它本身是空 bar）：按当天第 2、3 根依次退让；仍无则在报告里**单列「无tick」**，不要并进「正常」。
- MT5 本地 tick 历史远短于 bar 历史（实测约 1 年多；同一符号 H1 可回溯到 2004）。扫历史前先探 tick 可用起点。

## 影响面

用 `open` 定价的策略（缺口回补、开盘区间突破 ORB、Heikin-Ashi）、前高前低/结构位、ATR（一根假 bar 会把阈值整体抬高一档）、回测成交价。

## 结论必须按时间分段

同一符号的报价质量会中途变化（券商换流动性提供商）。全区间平均值会掩盖 regime change：本机实测 2025 年异常率 0%，2026-06 起 100%，全区间平均 52% 毫无信息量。**报「每天都这样」之前先按月算异常率**，上一轮就是这么被数据打脸的。

## 修复选项（券商历史改不了，每天会重新下发）

1. **指标/EA 过滤**（当天可用）：开盘后 60~120 秒不采样；`iSpread` 超阈值跳过；基准用 bar 的 close 而不是 open。挡得住坏价成交，挡不住图表假影线，也挡不住指标读假 low。
2. **自定义品种**（真修复）：MQL5 脚本 `CustomSymbolCreate` + `CustomRatesReplace` 写入修正后的 OHLC，原品种不动、可删。成本：M1 70 万根级别，且新数据要每日增量重灌；tick 级真实跳动回测仍会碰到坏 tick，除非连千万级 tick 一起清洗。
3. **换源**：见下。

## 备用源（国内可直连，实测）

- **新浪 COMEX 黄金 GC**：日线 `stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_x=/GlobalFuturesService.getGlobalFuturesDailyKLine?symbol=GC`（2016 至今，2589 根）；分钟 `gu.sina.cn/ft/api/jsonp.php/var%20_x=/GlobalService.getMink?symbol=GC&type=60|30|5`，**每次硬上限约 1000 根**（60min≈2 个月、30min≈1 个月、5min≈1 周）。
  - 两个接口在不同 host 上：拿 `stock2.finance.sina.com.cn` 去调 `getMink` 会返回 `{"__ERRORMSG":"Service not valid"}` 的 dict（不是列表），别当成解析失败去调格式。
- **东财** `push2his.eastmoney.com/api/qt/stock/kline/get?secid=101.GC00Y&klt=60`：历史深（约 4 年 60min / 9334 根），但必须带 `cb=x` 才稳定返回，`lmt` 过大会被掐断，且会限流（表现为 `SSL_read: unexpected eof`），只当后备。
- **Dukascopy 原始 tick** 质量最好，走不通时不要纠缠：先用 `curl -x <proxy> https://api.ipify.org` 验证代理本身活着（CONNECT 能建但 TLS 全断 = 节点废了），再谈拉数据。

## 基差不能按固定值抹平

GC 期货 − XAUUSD 现货（同一时刻、开盘时点，22 个样本）：中位 **+12.8 美元**，标准差 **12.0**，范围 **−6.5 ~ +34.6**。任何「减 13 块当现货」的做法都会带进 20 美元级误差。期货源只能整体当标的，或只用于形态/相对指标，不能用于绝对价位。

## 扫描脚本

`scripts/mt5-open-bar-scan.py`：按上面口径逐日拉 tick 判定，输出 CSV（含 `real_open/high/low` 与 `fake_wick_pts`）。

```bash
/usr/bin/python3 scripts/mt5-open-bar-scan.py XAUUSD 2025-05-01T00:00:00 2026-12-09T03:00:00 300
```

性能：单次 MCP tick 调用约 0.01 秒，500 个交易日全量扫描 13 秒。**不要给空结果加重试和 sleep**——之前 3 次重试 × 0.4 秒 × 每天 3 根候选，把 13 秒的活儿拖成十几分钟，用户当场问「为什么这么慢」。空就是空，跳过并单列。

另一个静默坑：`get_chart_history` 的 `limit` 默认 100000，显式传小值会**静默截断成最近 N 根**（传 5000 时两年 H1 只剩半年，样本天数直接错一半），返回的 `ok` 依然是 true。
