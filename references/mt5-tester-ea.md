# 策略测试器与 EA（MCP 驱动，本机已验证）

Python 回测只能当筛查；要拿到「真实点差 + 真实成交」的数字，必须在 MT5 自带测试器里跑 EA。测试器可以完全用 MCP 驱动，不必打开 GUI。

## 三步流程

1. `tester_prepare_config`：`mql5_program_path`（.ex5 绝对路径）、`output_path`（必须在 `MQL5\Profiles\Tester` 下、`.ini`）、`symbol`、`timeframe`、`model`（`every tick` / `m1 ohlc` / `open prices` / `real ticks`）、`from_date` / `to_date`、`deposit`、`leverage`、`optimization:false`、`execution_delay:0`。
2. `tester_run_backtest {config_path, wait:true, timeout_sec}` → `run_id`。黄金 H4 十年 every tick 约 40 秒；real ticks 更慢。
3. `tester_get_report {run_id, file_format:"json"}` → 汇总：`profit`、`profit_factor`、`trades`、`profit_trades`、`drawdown_percent_balance`、`drawdown_percent_equity`、`sharpe_ratio`、`expected_payoff`、`recovery_factor`、`generated_ticks`。报告**不含逐笔明细**。

命令行路线拿不到 `tester_get_report` 时，指标自己从日志算：`Tester\Agent-127.0.0.1-3000\logs\<date>.log`（UTF-16LE）里 `deal #N buy|sell <lot> XAUUSD at <price>` 就是成交明细。只取本次 run 的时间戳前缀（同一日志文件里攒着历次测试，别把旧 run 的 deal 算进去），按 buy→sell 配对，`pnl = (sell−buy)×10`（0.1 手黄金每 1 美元波动 = 10 美元）。校验口径：算出的期末余额要和日志里的 `final balance` 对上（差额就是 swap/佣金）。

ini 里的 `Report=` / `ReplaceReport=` 在本版本（build 6380）**不落盘任何报告文件**，别指望找 `.htm`。EA 自己在 `OnDeinit` 打的那行计数（信号数 / 入场数 / 过期数 / 时间止损数）是定位「为什么交易这么少」的最快入口——比读报告快，也比猜代码快。

## 命令行编译 EA（WSL 侧，已验证）

WSL 里直接 `./MetaEditor64.exe /compile:... /log` **静默失败**：退出码 0、不生成 `.ex5`、不写 `.log`。可行的做法是写成 `.bat` 再用 `cmd.exe /c` 调：

```bat
@echo off
cd /d "C:\Program Files\MetaTrader 5"
start "" /wait "C:\Program Files\MetaTrader 5\MetaEditor64.exe" /compile:"C:\Program Files\MetaTrader 5\MQL5\Experts\X.mq5" /log
exit /b 0
```

- `start "" /wait` 那层不能省；`cmd.exe` 里嵌套引号直接拼 exe 路径会被报「不是内部或外部命令」。
- **MetaEditor 已有实例在跑时，命令行参数被那个实例吞掉，同样什么都不编译**。先 `Stop-Process -Name MetaEditor64 -Force`（只是编辑器，不影响 terminal64 的 EA、持仓和模拟盘）。
- 验收看两样：`.ex5` 的 mtime 变新；`.log`（UTF-16LE，`iconv -f UTF-16LE` 或 python 解码）尾部有 `Result: 0 errors, 0 warnings`。
- 编译成功 ≠ 测试器能用：新 `.ex5` 仍需重启终端才被索引（见下方 `must reference a compiled program`）。

## 命令行跑测试器（MCP 的 `tester_*` 被白名单排除时的退路）

```ini
; <MT5>\MQL5\Profiles\Tester\xxx.ini —— 必须 UTF-16LE + BOM，否则整段解析失败且不报错
[Tester]
Expert=X.ex5
Symbol=XAUUSD
Period=H4
Model=1
Optimization=0
FromDate=2016.01.01
ToDate=2026.12.01
Deposit=10000
Currency=USD
Leverage=100
Visual=0
```

`terminal64.exe /config:<ini>` **只在终端没在运行时生效**。终端已在跑时再调一次，参数被交给已有实例后整段忽略：不生成 metatester 进程、`Tester\Agent-*\logs\<date>.log` 不追加、终端 `MQL5\Logs\<date>.log` 里也没有任何 tester 记录——表现成「命令执行成功但什么都没发生」。

所以命令行回测的顺序只能是：优雅关终端（`WM_CLOSE`）→ 带 `/config` 启动 → 跑完再启动一次恢复。**用户正在盯盘或图上挂着 EA 时先问一句再关**：关掉等于停掉图上的 EA（持仓在服务器端不受影响，图表 EA 重启后自动恢复）。

判据：动手前记下 `Tester\Agent-127.0.0.1-3000\logs\<date>.log` 的字节数，30 秒后没变大就是没启动，别在那等。

## 坑（按遇到顺序，每条都吃过时间）

- **`must reference a compiled program`**：刚编译的 .ex5 终端还没索引。EA 和自定义指标一样只在终端启动时扫描目录——优雅关（`WM_CLOSE`）再启动，然后重调。
- **数字与上一轮一模一样有两种原因，先分清再改代码**：
  1. *根本没重跑*：<1 秒返回，多为 OnInit 报错让测试立即 `stopped`，而 `tester_get_report` 仍返回上一次结果。查 `Tester\logs\<yyyyMMdd>.log`（UTF-16LE，先 iconv）：`OnInit critical error`、`tester stopped because OnInit failed`、`read error`。
  2. *重跑了，但用的是旧二进制*：运行时长正常（数十秒）、换 deposit 确实重算，数字却一位不差。终端把编译好的 EA 缓存在内存里，**原地重新编译 `.ex5` 不会被测试器重新加载**——`InpStopATR` 从 0 改到 3、参数确实生效（用 `InpLots` 翻倍做探针可证），结果却完全相同。
  判据：去日志里找**本该变化的那个值**（例如打印的出场原因和当时 cci 数值），不要只看总收益。

- **多参数对照实验：每个变体单独一个 .mq5/.ex5**（`CN_X_cci100.ex5`、`CN_X_cci50.ex5`…），路径不同 = 缓存键不同，互不污染。新 EA 文件仍需重启终端才能被 `tester_prepare_config` 接受（`must reference a compiled program`），所以顺序是：写完所有变体 → 全部编译 → 重启一次 → 逐个跑。测完把主 EA 改回原版再编译一次。

- **`.set` 参数文件是四段格式**：`名字=值||起点||步长||终点||Y/N`。只传 `InpStopATR=0.3` 时工具会补成 `InpStopATR=0.3||2.0||0.2||20||N`，MT5 实际取到的是 **2.0**（旧默认），只有日志里的 `stopATR=2.00` 会露馅。要么传全四段 `InpStopATR=0.3||0.3||0.1||5||N`，要么索性改源码默认值再编译（0.6 秒一次，做对照最稳）。参数是否真生效用一个必变的量验证：`InpLots=0.2` 时收益应精确翻倍。
- **`iCustom` 必须写相对名**（`"CN_MACD"`），写绝对路径会被前缀成 `Indicators\C:\...` → `invalid ex5-file request`、`cannot load custom indicator [4802]`。
- **内置 `iMACD` 的信号线是 SMA(9)，自写 CN_MACD 是 EMA(9)**，交叉点不同、交易数差两成。要用自写指标就 `iCustom`，并记住缓冲区顺序：`2 = DIF`、`3 = DEA`（`0` 柱、`1` 柱颜色、`4/5` 计算用 EMA）。否则测的不是你验证过的规则。
- **测试器自己用 M1 聚合成 H4**，K 线边界与 `get_chart_history` 拿到的 H4 不完全一致，同一条规则交易数能差一倍以上（Python 354 笔 vs EA 139 笔）。**以测试器为准**，不要拿 Python 笔数去「证明」EA 有 bug；真要定位就给 EA 加逐笔 `Print`（ENTRY/EXIT + 指标值）再两边对时间戳。
- **`real ticks` 才反映真实报价**（本机黄金可回溯到 2023 起）。`every tick` 是 M1 生成的模拟 tick，快但乐观。两个都跑：every tick 看长期形态，real ticks 看近年是否真实。

## EA 骨架要点

```cpp
// 只在新 K 线判断，避免同一根重复触发
datetime bt = (datetime)SeriesInfoInteger(_Symbol, _Period, SERIES_LASTBAR_DATE);
if(bt == lastBar) return;
lastBar = bt;
// CopyBuffer(..., 0, 0, 3, arr)：0=未完成根, 1=刚收盘根, 2=前一根
```

- 信号一律用**已收盘**的 bar（索引 1/2），不要用未完成 bar 的值。
- 持仓判断按 magic 过滤（`PositionGetTicket` → `POSITION_MAGIC`），`CTrade::SetTypeFillingBySymbol()`。
- 只在空仓时进场，平仓后等下一条信号；不要同根反手。
- 加逐笔 `Print`：`ENTRY/EXIT + 时间 + dif/dea/cci/close/ma`，并累计「持仓期间遇到的信号数」——这三个数能一次定位「少交易」是过滤问题还是持仓状态问题。

## 挂到图表（模拟盘/实盘）

测试器跑完、用户说「挂上」时才做这一步。顺序固定，跳步会得到「EA 显示已加载但一单不开」。

1. **先确认算法交易真的开着**：`terminal_get_info` 的 `experts_trade_allowed` 为 `false` 时，EA 挂上去也只空转。**光是重启终端（包括为跑命令行回测而重启）就可能把它关掉**，所以每次重启后都要复查一次，不要假定上次开着这次还开着。GUI 路径不可靠——自绘工具栏按钮点不动、`keybd_event` 发 Ctrl+E 需要真前台才生效。可靠办法是启动配置：

```ini
; <MT5>\Config\autotrade.ini，UTF-16
[Experts]
Enabled=1
AllowLiveTrading=1
AllowDllImport=0
Account=0
```

`WM_CLOSE` 关掉终端 → `terminal64.exe /config:<绝对路径>` 启动 → 复查 `experts_trade_allowed`。**布尔值必须写 `1`/`0`，写 `true`/`false` 会被忽略**（实测 true 无效、改成 1 立刻生效），这是最容易卡住的一步。
2. **重启后所有 MCP 会话失效**，`SID` 要重置再调工具。
3. **给图补齐指标再挂**：重启后部分图会掉指标（套过模板的图尤甚）。先 `list_open_charts` 数指标个数，缺了就 `chart_apply_template {chart_id, template_filename}`（参数名是 `template_filename`，写 `template_name` 只得到 `unknown tool arg<乱码>`）。
4. **`chart_add_expert {chart_id, expert_path, expert_parameters}` 是一次性设置，不是追加**：对同一张图再调一次会把已挂的 EA 移除（日志 `expert 'X' removed`），而两次都返回 `ok:true`。**调用一次就立刻验收，不要为了「补参数」再调一次。**
5. **同一品种跑多个 EA，magic 必须互不相同**：EA 的持仓判断是 `POSITION_SYMBOL + POSITION_MAGIC`，magic 相同会让 B 把 A 的持仓当成自己的，长期不开单。`expert_parameters` 可能被静默忽略（schema 自己也这么写），所以**把 magic 写进源码默认值再编译**，不要只靠传参。
6. **验收三件套**（缺一不可）：
   - 终端日志 `<MT5>\Logs\<yyyyMMdd>.log`（不是 `MQL5\Logs`）grep `expert .* loaded successfully` 和 `expert '<name>' added`；
   - `chart_save_screenshot` 看图表右上角是否出现 EA 名；
   - `get_expert_advisor_parameters {expert_path}` 读 `parameters[].default_value`，确认**编译进去的默认值**是什么——这条抓到过实验残留的 `InpUseCCIExit=false`（等于关掉出场过滤，正是测出来最差的配置）。注意它的入参是 `expert_path`，不是 `chart_id`。
7. **改了 EA 源码就要重新编译并重启终端再挂**，和自定义指标一样，运行中的终端不会重载磁盘上的新二进制。
8. 挂完记录每张图的「周期 / EA 名 / magic / 手数 / 出场口径」，后续对账靠 magic 分组；可直接用 `scripts/mt5-compare-eas.py`。
9. **用户切图表周期时，挂在上面的 EA 会跟着换周期**：H4 图上挂的 EA 被切到 W1 后 magic、手数全不变，日志也没有异常，但那条腿已经在用周线信号——对比实验被悄悄污染。每次接手、重启前用 `list_open_charts` 读每张图的 `period` 和 `expert` 段核对；出现「H4 图没有 EA、W1 图挂着原本给 H4 的 EA」要当场报给用户，别默认它还在按原设计跑。

## 黄金 EA 实测（XAUUSD H4，0.1 手，1 万本金）

规则：MACD 金叉（DIF 上穿 DEA）+ CCI(14)>0 + 收盘>MA200 → 开多；死叉 / CCI<0 / 收盘<MA200 → 平仓。

| 区间 | 收益 | 笔数 | PF | 余额回撤 | 净值回撤 | Sharpe |
|---|---|---|---|---|---|---|
| 2016–2026 every tick | +43.0% | 139 | 1.45 | 11.2% | 27.8% | 1.38 |
| 2016–2021 | −7.8% | 62 | 0.66 | 8.2% | 11.9% | −2.34 |
| 2021–2026 | +50.9% | 77 | 1.70 | 10.6% | 26.7% | 2.17 |
| 2023–2026 real ticks | +48.6% | 61 | 1.69 | 12.2% | 25.7% | 3.67 |

判读（交付时必须这样讲）：

- 同一规则前五年亏、后五年赚 → 趋势跟随吃的是行情，**不构成稳定优势**。只报「全程 +43%」等于隐瞒 2016–2021 的亏损。
- 净值回撤明显大于余额回撤（27.8% vs 11.2%）= 持仓浮亏先打穿净值：0.1 手黄金≈4 万美元名义压在 1 万本金上过重。实盘先降到 0.02–0.03 手或按 ATR 风险定量。
- `generated_ticks` 要一起报（real ticks 那轮 2.47 亿），否则无法判断结论有多硬。
- 测试器结论与 Python 筛查冲突时，先怀疑两边 K 线口径不同，再怀疑代码；把冲突写进答复，不要静默选一个。
