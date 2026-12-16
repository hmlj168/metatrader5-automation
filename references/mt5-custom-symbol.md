# 自定义品种（Custom Symbol）：给坏数据造一个干净副本

用途：券商报价源把每日开盘首笔坏 tick 写进 bar，图上出现假跳空/假影线，
回测读到假低点。改不了服务器数据，就在本地造一个清洗过的自定义品种，
原品种一点不动。

## 结论先行：只导入**最细**那个周期

这是全部坑里代价最大的一个。`CustomRatesReplace` 给同一个自定义品种
导入 M5 + M15 + H1 之后，**所有周期读出来都是 H1 形状的数据**：M5 查询
返回一小时一根、tick_volume 等于 H1 的量。MT5 只认一个底座，后导入的
高周期会把低周期盖掉。

正确做法：只导入你能拿到的最细周期（本例 M5），M15/H1/H4/D1 让终端自己
聚合。实测聚合值与手工计算逐根一致（M15 四根 → H1 的 O/H/L/C 全对）。

## 不要导入 D1 / H4

导入 D1 之后，**每个周期都会多出一根 00:00 的合成 bar**，其 O/H/L/C 直接
等于那条 D1 记录。图上就是每天开头一根巨大实体，指标全被污染。
只导入 M5/H1 时该现象消失。

## API 要点

- `CustomSymbolSelect` **不存在**（编译报 undeclared identifier）。判断是否已存在：
  `SymbolInfoInteger(name, SYMBOL_CUSTOM) == 1`。
- 删除顺序：先 `SymbolSelect(name, false)`，再 `CustomSymbolDelete(name)`。
- `CustomSymbolCreate(dst, "Custom\\Gold", src)` 会复制源品种的交易规格，够用。
- `CustomRatesReplace(sym, from, to, rates[], n)` 的 from/to 必须取**本批首尾 bar 的时间**。
  传 0 会把 1970 到现在整段用这一批覆盖，前面导入的数据全丢（表现为只剩最后 5000 根）。
- 分批写 5000 根一批即可，10 万根不到 1 秒。

## 运行：新编译的脚本先进不了索引

`chart_add_script {chart_id, script_path}` 可以直接执行脚本，但**运行中的终端只索引
启动时存在的 ex5**，新编译的会报 `specified script not found in base`。

解法：优雅重启终端（`PostMessage(hwnd, WM_CLOSE)` → `Start-Process terminal64.exe`
→ 等 8–12 秒），重启后 `chart_add_script` 立刻可用。重启前先确认无持仓；
图表与已挂 EA 会自动恢复。

脚本参数用 `script_parameters:"InpA=1,InpB=2"` 严格逗号分隔、无空格。

## 数据可得性先查，别假设

同一台终端里各周期历史深度差很多（实测）：H1 到 2004/2018，D1 到 2010，
**M5 只有 2025-07 起，M1 只有最近几周**。所以：

- 要长历史 → 只能用 H1 当底座，做一个 `_H1` 后缀的姊妹品种；
- 要多周期一致 → 只能拿 M5 当底座，历史被压到 M5 的可得范围。

两个品种并存最省事：`XAUUSD_CLEAN`（M5 底座，近一年多周期）+
`XAUUSD_CLEAN_H1`（H1 底座，2018 起）。

## 修正口径（只改首根 bar 的三个字段）

坏 tick 只污染每天第一根 bar 和 D1 的开盘。做法：

1. 从 tick 里过滤掉 点差>300点 或 偏离窗口中位>300点 的报价；
2. 按周期窗口（1/5/15/60 分钟）算真实 O/H/L；
3. 只在 `bar.open/high/low` 恰好等于坏价（±0.02）时才替换，其他字段不动；
4. 高周期不要单独修，用修正后的低周期聚合出来，否则会和低周期打架。

## 验证清单

- `get_chart_history` 分周期读同一时刻，确认 O/H/L 一致且坏价消失；
- `data_available_from` 确认起止范围符合预期；
- `chart_save_screenshot {width, height}` 两张参数**必须给**，否则报
  `must be integers from 1 to 4096`；出图确认有实体、无假跳空。
- 日志 `MQL5\Logs\<date>.log` 是 UTF-16LE，用 `open(p,'rb').read().decode('utf-16-le')` 读；
  `TimeToString(0)` 会打印 1970.01.01，那是变量被清零后的显示，不是数据错。

## 已知限制（要跟用户讲清）

- 没有 M1，回测只能「1 minute OHLC」或「仅开盘价」，every tick 跑不了；
- 自定义品种不能实盘下单，只用于看图/研究/回测；
- 数据是快照，不自动更新，每天要重跑导入脚本；重建后图要重开、EA 要重挂。
