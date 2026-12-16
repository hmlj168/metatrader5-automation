# MT5 MCP 接入实录（build 6380，2026-12）

## 关键事实

| 项 | 值 |
|---|---|
| 端口 | 22346 在听（terminal64 独占），22345 是 MetaEditor 的，两者 key 互通 |
| 鉴权头 | `Authorization: Bearer <明文 key>`，`WWW-Authenticate: Bearer realm="MetaTrader5-MCP"` |
| ini 里的 key | hex 密文 168 字符 → 当 Bearer 用必 401 |
| 明文 key 来源 | 工具 → 选项 → MCP → Copy（给 Claude Code / Codex 两段配置） |
| 协议 | streamable HTTP，`MCP-Protocol-Version: 2025-06-18`，session 头 `Mcp-Session-Id` |
| 工具数 | 107 |

## 401 排查顺序

1. `curl -s -i http://127.0.0.1:22346/mcp` 看头，能回头说明服务活着。
2. 用 Copy 出来的**两把** key 都试一遍（不要假定 port 对应那把对）。
3. 还 401 → 论坛解法：删空 key → 保存 → 重启终端 → 等 MQL5 账户授权，自动下发默认 key。
4. `Config/agents.dat`、`Config/servers.dat` 是加密的，别指望 strings 能捞明文。

## 已验证的调用样例

```bash
~/mt5mcp.py call get_trading_account_info
~/mt5mcp.py call get_trading_open_positions
~/mt5mcp.py call get_chart_history '{"symbol":"XAUUSD","period":"M5","datetime_from":"2026-12-08T15:00:00Z","datetime_to":"2026-12-08T16:10:00Z","limit":5}'
```
返回 JSON 直接是工具结果，`content[0].text` 里再套一层 JSON 字符串。

## 图表样式：颜色能直接设，线型/宽度必须走模板

- `chart_set_properties` 只能改颜色（`color_candle_bull`、`color_background`、`show_grid`、`volumes` 等），MQL 颜色是 `0x00BBGGRR` = `R + G*256 + B*65536`。
- 指标（均线等）的**颜色/线型/宽度不是 input 参数**，`chart_add_indicator` 传 `indicator_parameters` 改不了，只能加默认外观的指标。要自定义必须写 `.tpl` 模板再 `chart_apply_template`。

### 写 .tpl 模板的四个坑（实测）

1. **文件是 UTF-16LE + BOM + CRLF**，不是 UTF-8。写错编码 MT5 静默忽略。
2. **`</indicator>` 和下一个 `<indicator>` 之间必须有一个空行**。只换行不空行时，MT5 只应用第一个指标，后面全部丢掉，且 `chart_apply_template` 仍返回 `{"ok": true}`——不报错，只能靠 `list_open_charts` 数指标个数发现。
3. **输入参数完全相同的指标会被去重**。模板里放两组 `period=20` 的 Bollinger Bands，加载器只建一组，第二组静默丢失。要两份就把其中一个输入挪一点（`deviation=2.000100`，图上无差别），其余参数别动。
4. **模板会把窗口几何一起应用**。`window_type` / `window_left` / `window_top` / `window_right` / `window_bottom` 都写在 `<chart>` 段里，批量套到多张图时这些图被塞进同一个停靠位，平铺布局塌成一张、屏幕大片空白。批量套前先删掉这几个键，只留颜色 + 指标；单张套不影响。

模板结构（指标块）：`<indicator>` + `name=Moving Average` + `path=` + `apply=0`(主窗口叠加) + 各种 scale 键 + `<graph>`(`draw=129` `style=` `width=` `color=`) + 输入参数(`period=` `method=`)。`style`: 0 实线 / 1 虚线 / 2 点线 / 3 点划线 / 4 双点划线。

生成模板的最稳办法：先用 `chart_add_indicator` 加一个默认指标 → `chart_save_template` 存一份 → 读回来当骨架改。

### `chart_apply_template` 是异步的

返回 `ok:true` 后立刻 `list_open_charts` 会看到 0 个指标。等 3 秒再查才是真实结果。批量套模板时别逐张校验，最后统一睡 3 秒再数。

### 空心阳线：不用写指标，颜色搭配就能做（已验证）

MT5 蜡烛的**填充色**和**边框/影线色是两个独立键**，所以国内那种"红框黑心"阳线可以直接调出来：

- `bullcandle_color` = 背景色（黑底就是 0）→ 实体内部透明，透出背景
- `barup_color` = 红 → 剩下红色边框和上影线
- `bearcandle_color` = `bardown_color` = 绿 → 阴线实心

**关键坑**：只改 `color_candle_bull`（`bullcandle_color`）而把 `color_chart_up`（`barup_color`）也一起改成黑色，边框就没了，整根阳烛直接隐形。两个键必须分开动：填充改黑、边框保持红。

模板里对应的键名是 `bullcandle_color` / `barup_color` / `bearcandle_color` / `bardown_color`。

## 自定义指标：编写、编译、加载（整条链路已验证）

**编译不需要人工开 MetaEditor**：命令行可以无头编译，

```powershell
Start-Process -FilePath "C:\Program Files\MetaTrader 5\metaeditor64.exe" `
  -ArgumentList "/compile:\"<abs>.mq5\"","/log" -PassThru -Wait
```

- 退出码恒为 1，别拿它判断成败；看同目录 `<name>.log`（UTF-16LE）里的 `Result: N errors`。
- 编译成功后同目录出现 `.ex5`，也自动生成 `.log`。

**写完必须重启终端才会被索引**：运行中的终端只在启动时扫描 `MQL5\Indicators`。没重启时 `chart_add_indicator` 一律报 `specified indicator not found in base`，`list_available_indicators` 也不含新指标；模板里写 `path=CN_MACD.ex5` / `Indicators\...` / 绝对路径三种写法都加载不起来（已验证）。

重启流程（保住用户图表）：确认空仓 → `PostMessage(MainWindowHandle, WM_CLOSE)` 优雅关闭（会保存 profile，**不要 taskkill /F**）→ `Start-Process terminal64.exe` → 等端口 22346 可 POST。实测重启后 8 张图、全部指标自动恢复，但窗口排列会被重置。

**重启后 MCP 会话失效**：旧 `Mcp-Session-Id` 的请求返回 `HTTP 404`，必须重新 `initialize` 拿新会话再调工具。

**MQL5 指标写法要点**：`#property indicator_buffers N` 必须 ≥ 所有 `SetIndexBuffer` 的条数（含 `INDICATOR_COLOR_INDEX` 与 `INDICATOR_CALCULATIONS`）；多色柱用 `DRAW_COLOR_HISTOGRAM` + 颜色索引 buffer；箭头图用 `PLOT_ARROW`(233↑/234↓) 且必须 `PlotIndexSetDouble(EMPTY_VALUE)`，否则每根 K 都画箭头。

### 改模板里某一条指标的颜色：按块定位，别跨块匹配

批量改 `.tpl` 时不要用 `<indicator>[\s\S]*?period=X</indicator>` 这种从第一个 `<indicator>` 起算的正则——非贪婪也照样跨越前面所有块，`re.sub(color=...)` 会把每一指标的 `color=` 全替换掉（表现：六条均线全变成同一个颜色）。

正确做法：先 `re.findall(r"<indicator>[\s\S]*?</indicator>", d)` 切出块列表，逐块读 `period=` 判断是哪一个，只在该块内替换 `<graph>` 段的 `color=`。

改完必须重套到图表上（`.tpl` 改文件不自动生效），再等 3–4 秒查指标数量 + 像素统计验证颜色。

### 黑底上的黑色均线等于隐形

均线没有“边框/填充”两套色，设成黑色就是真看不见（和背景同色），要低调就用 `#808080` 灰。

## 策略测试器（回测）全流程：MCP 可直接驱动

工具链：`tester_prepare_config` → `tester_run_backtest {wait:true}` → `tester_get_report {file_format:"json"}`，另有 `tester_get_status` / `tester_stop` / `tester_get_journal` / `tester_run_optimization`。

> 完整坑表与 EA 骨架以 `references/mt5-tester-ea.md` 为准；本节只留速查对照，两边冲突时信那份。

### 坑 1：EA 首次使用要先重启终端

新编译的 `.ex5` 未进终端索引时，`tester_prepare_config` 直接报 `must reference a compiled program`。重启一次终端（WM_CLOSE → 重启 → 等 22346）即可。**但索引通过不等于代码生效**：原地重新编译同一个 `.ex5` 不会被测试器重新加载，会静默用旧二进制跑出与上一轮一模一样的数字（参数确实生效、运行时长也正常）。做参数对照时每个变体单独一个 `.mq5/.ex5`，全部编译后重启一次再逐跑；验证要看日志里本该变化的指标值，不只看总收益。

### 坑 2：.set 参数文件字段顺序会咬人

原生 SET 格式是 `名字=值||起点||步长||终点||Y/N`。只传 `InpStopATR=0.3` 时工具补出的文件是 `InpStopATR=0.3||2.0||0.2||20||N`，MT5 实际取到的是 **2.0**（旧默认），日志里 `stopATR=2.00` 才暴露。

可靠做法有两个：
- 传全字段：`InpStopATR=0.3||0.3||0.1||5||N`；
- 或者干脆**改源码默认值再编译**（每次约 0.6s），绕开整个 .set 解析环节——做参数对照实验时这个最稳。

**验证参数是否真的生效**：拿一个必变的量当探针（`InpLots=0.2` 收益应精确翻倍），别信 `ok:true`。

### 坑 3：同配置重跑会命中缓存

相同 ini 再跑一次 0.5–1 秒就返回、数字与上次一字不差，说明没真跑。换日期区间/换 deposit 能破缓存，**换 ex5 不一定**（终端会复用内存里的旧 EA，表现为跑满数十秒却结果分毫不差）；`tester_get_status` 显示 `stopped` + 日志无新行也是判据。

### 坑 4：iCustom 必须用相对路径

`iCustom(_Symbol,_Period,"C:\\...\\CN_MACD.ex5",...)` 会被拼成 `Indicators\C:\Program Files\...`，报 `read error` → `loading of ... failed [557]` → `OnInit critical error`。写成 `iCustom(_Symbol,_Period,"CN_MACD",...)` 才对。

### 坑 5：内置 iMACD 的信号线是 SMA，自写指标常是 EMA

两者交叉点不同，同一套规则交易数能差 2 倍以上（实测 159 笔 vs 139 笔，收益 5654 vs 4305）。要对齐自己回测过的规则，就用 `iCustom` 读自写指标的 DIF/DEA 缓冲区。

### 坑 6：Python 筛选 ≠ 测试器结果

同一份 H4 数据、同一套规则，Python 直算 vs 测试器（用 M1 聚合出自己的 H4）会落在不同 K 线边界上，交易数从「每年 31 笔」变成实际「每年 14 笔」，分年盈亏甚至反号。**以测试器为准**，Python 只当信号筛选器。

### EA 调试技巧

- `PrintFormat` 把 `atr / ask / sl / 输入参数值` 打进 `OnInit` 后的首笔进场日志，是排查「止损到底挂没挂」最快的手段。
- 测试器日志在 `<data>\Tester\logs\YYYYMMDD.log`（UTF-16LE），`iconv -f UTF-16LE -t UTF-8 | tr -d '\000'` 后 grep `ENTRY|EXIT`。
- 逐笔日志用 `g_sigWhileInPos` 计数器区分「信号没出现」和「信号出现但已有持仓」，定位是进场少还是出场慢。

## 开启「算法交易」：GUI 无效，只能走启动配置

`terminal_get_info` 里的 `experts_trade_allowed` 为 false 时，挂上 EA 也是空转。实测：

- 工具栏按钮点击（SetCursorPos + mouse_event 打到红方块坐标）**无效**
- `keybd_event` 发 Ctrl+E **无效**（非真前台时被忽略）
- 可行做法：写配置文件 + 用 `/config:` 重启

```ini
[Experts]
Enabled=1
AllowLiveTrading=1
AllowDllImport=0
Account=0
```

关键：布尔值必须写 **1/0**，写 `true/false` 不生效（会静默保持原值）。重启后
`experts_trade_allowed` 变 true，且之后每次用这个 ini 启动都会保持。
文件建议 UTF-16 编码，放在 `<data>\Config\`。日志里出现
`successfully initialized from start config` 才算被读到。

## chart_add_expert：重复调用等于移除

对同一张图连续调两次 `chart_add_expert`，日志会是
`removed → loaded successfully → added → removed`——第二次把已有的移除掉了，
不会叠加。**挂之前先确认图上没有 EA，只调一次**。

验证手段：`chart_save_screenshot` 出图看右上角是否有 EA 名称（文字可读，比 `list_open_charts`
里没有 experts 字段可靠），以及 `<data>\Logs\YYYYMMDD.log` 里的
`expert XXX (SYMBOL,TF) loaded successfully`。

**多个 EA 必须用不同 magic**：EA 的持仓判断普遍是「本符号 + 本 magic」，magic 相同会让
A 的持仓被 B 认为也是自己的，B 从此不开仓。用 `get_expert_advisor_parameters`
读 `default_value` 核对编译进二进制里的 magic/参数，别指望 `expert_parameters` 字符串
一定生效（文档自己写了「可能被静默忽略」）。

## 仓位：没止损的系统按「单笔最坏亏损」定仓

不要按账户余额拍手数。先跑回测拿两个数：`max_loss`（单笔最坏）和
`max_drawdown_equity`（最大浮亏），再按「单笔风险 ≤ 账户 1-2%」反推手数。
实例：0.1 手黄金无止损版本单笔最坏 −1,323 美元，10 万账户即 1.3%，
按 2% 预算最多 0.15 手——看起来很小的手数其实是对的。

XAUUSD 名义价值 = 价格 × 100 × 手数，1:100 杠杆下 1 手约 3,800 美元保证金，
10 万账户从来不是保证金限制，限制是波动。

## 信号研究结论（XAUUSD，2016-2026，测试器口径）

结论与全部数字见 `~/mt5-research-notes.md`，要点：

- 多单（MACD 金叉 + CCI>0 + 价>MA200）**可用但只在趋势行情**：2016-2021 −7.8%，2021-2026 +50.9%
- 出场阈值必须匹配周期：H4 放宽到 CCI<−100 有效，H1 放宽反而变差，H1 关掉 CCI 出场是灾难（−20.5%，回撤 62%）
- ATR 止损/移动止损**救不了**亏损段（亏损来自震荡市信号失效，不是扛单）
- 空单（6 类玩法 + MACD/CCI 组合）**全部无稳定优势**，正收益均来自 2011-2015 熊市

## 验证图表渲染：导画布，别靠窗口截图

核对指标颜色/线型/是否空心时，用 `chart_save_screenshot {chart_id, filename, width, height}`——它按图表自己的画布出图，落在 `MQL5\Files\`，不受窗口停靠/叠放和 PrintWindow 抓帧的影响。`filename` 只给文件名（自动补路径），尺寸上限 4096。

窗口级 PrintWindow 只能用来判断「用户眼前是什么样」，不能用来判断图表内容：窗口被套模板压塜后，PrintWindow 拍出来的大部分区域是黑的，很容易误判成「没有 K 线」。

图看着空先别下结论，用 `chart_navigate {chart_id, position:"CHART_END", shift:0}` 回到最新 bar 再抓。返回值 `first_visible_bar` 是相对最新 bar 的偏移，`width_in_bars` 是当前缩放下可视宽度。

颜色是否真的生效，用像素统计：全图扫描特定 RGB（容差 ±10）计数，改前改后对比。单像素虚线在小图上只有几百像素，别用「看起来淡」当结论。

## GUI 取证的两个坑

- **PrintWindow 前不要 `ShowWindow(9)`**：SW_RESTORE 会把最大化窗口缩回 1920x1080，布局变了，抓到的图里 AI 面板可能整块不见了；要抓就先 `ShowWindow(3)`（最大化）并按 `GetWindowRect` 拿 2575x1407。
- **用户在手动交易时不要发 SendKeys**：Ctrl+O 之类的按键可能落进持仓/平仓对话框，风险不是截图能补救的。要么先问，要么走配置文件路线。
