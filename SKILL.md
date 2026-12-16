---
name: metatrader5-automation
description: 用 MCP 或 Python 驱动 MT5（行情/图表/下单/回测）。
color: blue
emoji: 📈
version: 1.0.0
author: Erxia
license: MIT
metadata:
  hermes:
    tags: [mt5, metatrader, mcp, trading]
    related_skills: [windows-desktop-control, browser-automation]
---

# MT5 自动化（内置 MCP 服务 / Python API）

## When to Use

- 用户问 MT5 有没有 AI / MCP 工具、要接行情源、要自动化下单或回测
- 要核实某篇关于 MT5 新版本（MCP、AI 助手、策略测试器）的报道是否属实
- 要给 Hermes 挂 MT5 数据源，或排查 MT5 AI 功能为什么连不上

## 一、先确认装的是哪一版

```powershell
powershell.exe -NoProfile -Command "(Get-Item 'C:\Program Files\MetaTrader 5\terminal64.exe').VersionInfo.FileVersion"
```

Build ≥ 6360 才带内置 MCP 服务。终端自己在 `logs/<yyyyMMdd>.log` 里写启动信息，该文件是 UTF-16LE；用 read_file 直读是乱码，先 `iconv -f UTF-16LE` 或 python 解码再读，关键字 `MCP started on 127.0.0.1:<port>`。

## 二、内置 MCP 服务的发现与验证

配置文件（便携模式在安装目录，否则在 AppData）：`<MT5>/Config/assistant.ini`，UTF-16LE：

```
[MCP.MetaEditor]  Endpoint=http://127.0.0.1:22345/mcp  ApiKey=...
[MCP.MetaTrader]  Endpoint=http://127.0.0.1:22346/mcp  ApiKey=...
[MCP.Custom]
```

验证步骤（顺序别跳）：

1. `Get-NetTCPConnection -State Listen -LocalPort <port>` 看是否在听、OwningProcess 是不是 terminal64.exe。
2. `curl -s -i http://127.0.0.1:<port>/mcp` 看响应头：`Server: MetaTrader5-MCP`、`MCP-Protocol-Version: 2025-06-18`、`WWW-Authenticate: Bearer realm="MetaTrader5-MCP"`。头能回来就说明服务活着，401 只代表 token 不对。
3. 用 `Authorization: Bearer <ApiKey>` POST `initialize` JSON-RPC（`Accept: application/json, text/event-stream`）。

**token 已解（build 6380 实测）**：`assistant.ini` 里的 ApiKey 是 hex 密文（168 字符 = 84 字节），拿去当 Bearer 发出去**永远 401**，别在上面耗时间。服务器要的是明文 key，明文只在 UI 里：**工具 → 选项 → MCP 标签页 → Copy 按钮**，吐出 Claude Code / Codex 两段配置，里面的 `Bearer <key>` 就是可用的。让用户复制粘贴一次最省事。

实测反直觉的一点：**两个 port 共用同一把 key，而且我们这台机上能通的是 MetaEditor 那把**（`MCP.MetaEditor` 的 key 对 22346 返回 200，`MCP.MetaTrader` 那把对 22346/22345 都 401）。所以拿到 Copy 出来的两把 key 就都试一遍，不要假定 port 对应的那把才对。

MQL5 论坛已知问题：重新生成的 key 会 401，原解法是「把 key 删空 → 保存 → 重启终端 → 等 MQL5 账户授权 → 自动下回默认 key」（`mql5.com/en/forum/515076`）。另外日志里 `mql5_community_connected:false` 不影响 key 有效性。

**先开面板再折腾 token**：AI 助手的首次运行页只是免责声明，聊天框、提供商配置（提供商 / 端点 / API 密钥 / 模型）、权限（交易、网页、危险的 shell 操作）和 MCP 端点授权都在面板里。没配提供商时面板没有输入框，看起来像「打不开」，其实是没配置。

客户端不必在 Windows 跑：本机 WSL 是 mirrored 网络（`ip -4 addr` 里 eth1 拿的是 192.168.1.x 而不是 172.x），可直接 `curl 127.0.0.1:22346`。若 WSL 是 NAT 模式且服务只绑 127.0.0.1，就必须用 Windows 侧 Python 起客户端（Windows 那份 Python 需要 `pip install mcp`）。

## 三、打开 AI 助手 UI（要找配置、取 token、看权限都在这里）

终端和 MetaEditor 都带 AI 助手，入口是同一个命令「新的 AI 助手 / New A I Assistant」，快捷键 **Alt+/**。实测可行的开法：

```powershell
# ShowWindow(9)=SW_RESTORE → SetForegroundWindow → SendKeys 才落到位
$wsh = New-Object -ComObject WScript.Shell
$wsh.SendKeys("%/")     # Alt+/
```

打开后面板停靠在右侧，约占屏宽 40%，标题「欢迎使用 AI 助手」。MetaEditor 工具栏第 7 个蓝色星形/闪光图标是同一功能的按钮，但直接点它没有可见反馈——找入口用 Alt+/，不要靠猜图标。

面板里的配置项（从 exe 本地化字符串取证，逐字）：提供商 / 端点 / API 密钥 / 模型 / 刷新；权限：交易、网页、危险的 shell 操作（powershell python 等）、在助手处于活动状态时启动交易终端 / MetaEditor；角色：主 / 投资者（只读）/ 交易者（只交易）/ 资金（只操作余额）。

GUI 取证的具体命令、截图脚本和坑见 `references/mt5-ui-navigation.md`。前提规则只有三条：

- **MT5/MetaEditor 是自绘 UI**：UIA 只能枚举 ~33 个元素、拿不到工具栏按钮名；`tooltips_class32` 窗口 GetWindowText 也是空。别在这上面耗时间，改读 exe 里的本地化字符串。
- **截图用 PrintWindow 不要用 CopyFromScreen**：`CopyFromScreen` 抓的是前台窗口（用户开着浏览器时抓到的是浏览器）。
- **别信视觉模型给的坐标**：先用像素颜色扫描定位色块，再点，点完立刻 PrintWindow 复核。

## 二·五、AI 助手面板在哪（实测）

- **快捷键 `Alt+/`**，终端和 MetaEditor 通用，命令名「新的 AI 助手」/New AI Assistant。按下后面板停靠在窗口右侧，约占宽度 40%，标题「欢迎使用 AI 助手」。
- MetaEditor 工具栏第 7 个图标（蓝色星形/闪光，`编写`按钮左边）是入口，但直接点没反应——它走设置，不开聊天面板。
- 首次打开只有欢迎/免责页，**没有输入框也没有设置按钮**，说明还没配 AI 提供商，聊天是锁着的。面板内的配置项：提供商 / 端点 / API 密钥 / 模型 / 刷新；权限开关：交易、网页、危险 shell 操作、活动时启动 MetaEditor；角色：主 / 投资者(只读) / 交易者(只交易) / 资金(只操作余额)。
- 程序里「MCP 未经授权」这条提示 = 我们遇到的 401，token 就在这面板的 MCP 端点设置里授权。

**定位 UI 文字的方法**：MT5 是多语言硬编码，中文字符串以 UTF-16LE 存在 exe 里。直接搜 `"助手".encode("utf-16-le")`，按出现位置取前后 120 字节解码，就能读到菜单名、快捷键、设置项全称。比截图猜坐标快得多——工具栏是自绘的，UIA 只能拿到 33 个元素、读不到按钮名，tooltips 也是自绘窗口，`GetWindowText` 全空。

截图要点：前台被浏览器抢时用 `PrintWindow(hdc, 2)` 直接抓窗口位图；`CopyFromScreen` 抓的是最上层窗口，会拍到别的程序。

## 三、工具能力（107 个，按域分）

全表见 `references/mcp-tool-catalog.md`；接入实测、401 排查顺序与可复制配方见 `references/mt5-mcp-integration.md`；写/编译/挂载自定义指标、重启终端、国内双线 MACD / 双线 CCI 公式、主图信号标注（箭头+文字+统计行）见 `references/mt5-custom-indicators.md`；指标周期该不该调、**该不该再加一个指标（叠加诊断三步：正交性 / 分层一致性 / 阈值平台）**、布林带突破成系统、结构位（斐波那契回撤 / 前高前低）该用在入场还是出场、验证流程与黄金实测结论见 `references/indicator-param-research.md`；**自定义品种（清洗坏 tick 造干净副本、多周期只认一个底座、导入 D1 会生成假 00:00 bar、chart_add_script 要先重启索引）** 见 `references/mt5-custom-symbol.md`；EA 级验证（测试器三步流程、**WSL 侧命令行编译的 bat + `start /wait` 写法**、命令行跑测试器必须重启终端、`Report=` 不落盘时从 agent 日志配对 deal 算指标、iCustom 相对路径 / 重启索引 / 缓存重跑 / real ticks 四类坑、黄金 EA 分段实测、挂到图表时的算法交易开关与 magic 隔离）见 `references/mt5-tester-ea.md`；**报价质量**（开盘首根 bar 的假影线：判定要靠逐笔 tick 而不是 bar 的 spread、两条判据缺一漏判、按「当天第一根 bar」取样、备用源清单与基差不可固定）见 `references/mt5-quote-quality.md`。那里的核心规则：前向收益网格只是筛查，**给用户任何参数/策略建议前必须补事件驱动回测（净值 + 最大回撤 + 成本 + 隔夜利息 + 样本内外）**，只报「平均每笔赚多少」会被用户当场判定为偷懒。要点：

- 图表：切品种/周期、套模板、加指标和 EA、画/改/删对象、截图、读写图表属性
- 交易：`trade_check_market_order`、`trade_order_calc_margin`、`trade_order_calc_profit` 是预检/算账；`trade_send_market_order`、`trade_send_pending_order`、`trade_modify_sl_tp`、`trade_close_single_position`、`trade_close_by_position`、`trade_delete_order` 是**真下单**
- 行情：`market_book_get`（DOM）、`terminal_get_info`
- 预警 / 新闻 / 财经日历 / 回测（tester_run_backtest、tester_run_optimization、tester_get_report）/ 文件与工作区

**安全规则**：接进 Hermes 前先定权限范围。默认只读（行情+持仓+图表），任何 `trade_send_*` / `trade_close_*` / `trade_modify_*` 要用户明确点头才能开，且先在模拟账户（MetaQuotes-Demo）上试。不要因为「官方说预检不下单」就以为整套工具只读——下单工具是实打实存在的。

**用户在用终端时不要驱动 GUI**：`SendKeys`、`SetForegroundWindow`、按坐标点击都会落进用户当时正在操作的窗口——持仓列表、平仓对话框、下单确认框都算，一次误击就是真实成交或平仓。查数据走 MCP（22346）或读配置文件；必须要读 UI 里的配置（如 Options→MCP 的 key）就先问一句、等用户离开或授权。

## 五、从 exe 里枚举工具名与 UI 文案（没 token 时的取证手段）

工具名和工具描述是编译进 terminal64.exe 的字符串，可以直接捞：

```bash
strings -n 6 terminal64.exe | grep -i mcp          # 先定位
```

要点与坑：

- 先试 UTF-16LE 搜（`"工具名".encode("utf-16-le")`），找不到就改 UTF-8；这批字符串是 UTF-8 + `\x00` 分隔的符号表，混杂 SQLite/ISA/语言名。
- 定位办法：`data.find(b"alerts_list")` 拿到锚点（build 6380 在 ~42.4MB 处），再取锚点后 ±300KB 解码成 UTF-8 再按正则捞，比全文件 `strings | grep` 干净得多。
- 捞出来的是候选：`^[a-z][a-z0-9]*(_[a-z0-9]+){1,3}$` 里同时混着参数名（`chart_id`、`order_ticket`、`file_glob`、`template_filename`）。按前缀（chart_/trade_/tester_/alerts_/market_book_/economic_/profile_/services_）+ 动词过滤，`*_id`、`*_ticket`、`*_path`、`*_name` 这类一律当参数丢掉。
- 精确清单只能靠带 token 的 `tools/list`，二进制取证用于「有哪些能力」的定性判断。

## 六、Python 路线（备选，不依赖 MCP）

`pip install MetaTrader5` 只能在 **Windows** 侧运行，靠 IPC 连本机终端；WSL 里的 Python 装不了也用不了。走 Windows python 脚本 + 把结果读回 WSL 是本机通用做法（`powershell.exe -NoProfile -Command "& 'C:\...\python.exe' script.py"`）。

### 六·一、回测/分析脚本用哪个 python（踩过 6+ 次，先看这条）

PATH 上的 `python3` 是 Hermes install venv（3.14.9），**没有 numpy/pandas**；`execute_code` 沙箱同样没有。回测、指标计算、画图脚本一律显式写 `/usr/bin/python3`（3.10.12，numpy 2.2.6 + pandas 2.3.3 + PIL + yaml 都在）。

```bash
readlink -f $(which python3)      # 解析到 .hermes/installs/.../venv → 说明不能用
/usr/bin/python3 ~/.hermes/skills/trading/metatrader5-automation/scripts/ma-backtest.py
```

- 不要用 `python3 -c "import numpy"` 试探——直接换绝对路径重跑，试探本身又白耗一轮。
- 报 `ModuleNotFoundError: No module named 'numpy'` / `'pandas'` 就只改解释器，不要重装包、不要换库。
- **不要先拿 `execute_code` 探一下**：沙箱同样没有 numpy，等于把同一个错再犯一次（近 7 日 16 次
  `execute_code` 失败里 6 次就是这个）。数值脚本从第一版起就 `write_file` 落盘 + `/usr/bin/python3` 跑。

### 六·二、脚本取数三条硬规则（同源失败近 7 日约 7 次，先看这条再动手）

1. **先打印形状，再按键取值**。同一个取数接口在不同参数/不同源下返回过 `list[dict]`、`list[list]`、
   纯 `str`、以及 `{'result': ...}` / `{'error': ...}` 两种信封：`gold_alt_source.py` 一个脚本连着
   三版报 `TypeError: string indices must be integers` → `KeyError: 'open'` → `KeyError: 0`；
   另有 `AttributeError: 'str' object has no attribute 'get'`（回测里把行情行当 dict）和
   `KeyError: 'result'`（MCP 返回错误信封却直接取 result）。
   写法：入口先 `print(type(x), len(x))` 和 `list(x[0]) if x else None`（或 `list(x)[:3]`），
   再加一层 `def norm(r): return r if isinstance(r, dict) else {"o": r[1], ...}` 兼容两种形状；
   取 MCP 结果一律 `d.get("result")`，先判 `d.get("error")` 再往下一层走。
2. **Windows 路径要翻译成 `/mnt/c/...`**。MT5/EA 回报的 `C:/Program Files/MetaTrader 5/MQL5/Files/x.png`
   或 `C:\\...` 是 Windows 侧路径，WSL 的 Python 直接 `open` / `shutil.copy` 必报
   `FileNotFoundError: 'C:/Program Files/...'`。翻译：`p.replace('C:','/mnt/c').replace('\\','/')` 后再用。
   反向（WSL 路径交给 powershell / MT5）同理，需要 `wslpath -w`。
3. **subprocess 读 Windows 输出按 GBK 兜底**。PowerShell / cmd 的输出是 codepage 936，
   `subprocess.run(..., text=True)` 会抛 `UnicodeDecodeError: 'utf-8' codec can't decode byte 0xce`。
   改用 `capture_output=True`（bytes）+ `.decode('utf-8', 'replace')`，或 `encoding='gbk', errors='replace'`。

## 六·五、接入 Hermes（成品，build 6380 已跑通）

1. CLI 直连（不需要重启 Hermes，随时可用）：`~/mt5mcp.py list | info <tool> | call <tool> '{json}'`，凭证在 `~/.mt5mcp.env`（`MCP_KEY` 明文 key，chmod 600）。MCP 走 streamable HTTP：先 `initialize` 拿 `Mcp-Session-Id`，再 `notifications/initialized`，之后每个请求带 session 头；响应可能是 SSE，取最后一条 `data:`。
2. 常驻注册：`~/.hermes/config.yaml` → `mcp_servers.mt5`（`url` + `headers.Authorization` + `tools.include` 白名单 + `tools.exclude` 兜底），并且 **`platform_toolsets.cli` 里要加 `mt5`**，否则工具注册了也不进 CLI 工具集。HTTP transport 改完必须**整进程重启**，`/reload-mcp` 不够。
3. 白名单思路：`get_*` / `list_*` / `market_book_get` / `trade_check_*` / `trade_order_calc_*` 可开；`trade_send_*`、`trade_close_*`、`trade_modify_*`、`trade_delete_*`、`tester_run_*` 一律 exclude。服务端有 `mcp_trade_allowed` 开关（`get_trading_account_info` 里能读到），默认可能为 true，所以客户端侧必须自己拦。
4. 工具总数 107 个，全注册会吃掉大量 prompt；`tools.include` 收窄到 ~18 个只读工具是性价比最高的做法。
5. 参数名要查 schema：`get_chart_history` 用的是 `datetime_from/datetime_to/symbol/period/limit`（不是 `count/timeframe`），日历工具用 `change_id` 字符串。传错会得到乱码错误 `unknown tool arg<乱码>`（codepage 936 的锅）。**`limit` 默认 100000，显式传小值会静默截断成最近 N 根**（传 5000 时两年 H1 只剩半年，返回的 `ok` 照样是 true，样本天数默默错一半）。
6. **终端重启过就换了会话**：旧 `Mcp-Session-Id` 一律 `HTTP 404`（不是 401），客户端要重新 `initialize`；长驻进程里缓存的 session 变量不清会表现为「服务活着但每个调用都 404」。

完整版（协议细节、逐条排查表、18 个只读白名单工具参数、常用配方）见 `references/mt5-mcp-integration.md`。可直接复用的脚本：`scripts/mt5mcp.py`（CLI 客户端）、`scripts/mt5-chart-style.py`（批量改配色）、`scripts/ma-backtest.py`（事件驱动均线回测：净值/CAGR/回撤/MAR/样本内外/swap 敏感性）、`scripts/mt5-compare-eas.py`（按 magic 分组对比多个已挂 EA 的模拟盘表现）、`scripts/mt5-open-bar-scan.py`（逐日扫开盘首根 bar 的报价异常，输出剔除清单）、`scripts/gold-alt-source.py`（取新浪 COMEX 黄金 GC 做交叉验证）、`scripts/mt5-shot.ps1`（窗口截图）。

## 六·六、图表批量操作与看盘配色（用户固定偏好）

用户看盘要的是**中国股票软件风格**：黑底、红涨绿跌、无网格。不要用 MT5 默认交付（默认是绿涨红跌 + 网格 + 红绿 bid/ask 虚线，语义正好相反）。

1. **批量开图**：`chart_open {symbol, period}` 一次开一张，循环开完再用 `list_open_charts` 复核数量/品种/周期，不要凭调用顺序推断哪张是哪张。开完是层叠窗口，需要平铺时让用户点「窗口 → 水平排列」（没有对应 MCP 工具，别为此抢键盘）。
2. **配色一次改完**（`chart_set_properties`，颜色是 MQL 的 `0x00BBGGRR`，换算 `value = R + G*256 + B*65536`；顺序写反会得到蓝紫图）：

   | 字段 | 值 | 效果 |
   |---|---|---|
   | `color_background` | `0` | 纯黑底 |
   | `color_foreground` | `15461355` | 近白 RGB(235,235,235) |
   | `color_candle_bull` / `color_chart_up` | `2631935` | 涨 = 红 RGB(255,40,40) |
   | `color_candle_bear` / `color_chart_down` | `6604800` | 跌 = 绿 RGB(0,200,100) |
   | `show_grid` / `show_period_separators` | `false` | 关网格、关周期分隔线 |
   | `show_bid_line` / `show_ask_line` | `false` | 否则红绿虚线和「红涨」打架 |
   | `mode` / `volumes` / `color_volume` | `candles` / `tick` / `7864440` | K 线 + 灰色成交量柱 |
   | `shift_mode` / `shift_size` | `true` / `12` | 右侧留白 |

3. **必须回读验证**：`chart_set_properties` 的文档明说单个 setter 失败不会直接报错，要读返回的 `properties` 里的实际值才算生效——只看 `ok` 是不够的。改完再截一张图让视觉模型确认「纯黑无网格、红绿两色」。
4. **存成模板复用**：`chart_save_template {chart_id, template_filename:"CN-Stock-RedGreen", overwrite:true}`，落在 `MQL5\Profiles\Templates`。以后新图套模板即可，不必重复调 20 个属性。
5. 批量场景写脚本而不是手敲 N 次 CLI：`scripts/mt5-chart-style.py` 一次改完所有已开图表并自动存模板。
6. **套模板前先删窗口几何键**（`window_type` / `window_left|top|right|bottom`），否则批量套会把多张图的平铺布局压成一张——这个副作用不影响数据，但用户看到的就是「图全不见了」。改布局只能走 GUI（窗口 → 横向/纵向排列），没有 MCP 工具，也不要在用户盯盘时抢键盘。
7. **验证渲染用 `chart_save_screenshot` 导出画布**，不要用窗口截图判断指标是否生效：窗口叠层时 PrintWindow 拍到的多半是黑屏。导出图只用于确认「画出来了」；标注文字、对象数量一律用 `chart_object_get` / `chart_objects_list` 读回，视觉模型读 8px 小字会串行。
8. **本机已成型的固定组合**（用户口味，别每次重问）：均线 `5/20/50/80/135/270` = 白实线宽2 / 黄实线宽2 / 紫实线宽2 / 蓝点划线宽1 / 红双点划线宽1 / 灰 `#808080` 实线宽2；布林带两组、周期 20、黄色 `#FFFF00`、宽 1 + 宽 2；阳烛空心（红框黑心）。这套已存成 `MA6-CN.tpl` 与 `CN-Stock-RedGreen.tpl`（`MQL5\Profiles\Templates`），新图直接套。
9. **指标的线型/宽度/颜色不是 input 参数**，`chart_add_indicator` 改不了，只能改 `.tpl` 再套；模板结构、去重坑、空心烛配方见 `references/mt5-mcp-integration.md`，写/编译/挂载自定义指标见 `references/mt5-custom-indicators.md`。

## 七、回答风格

用户要「是不是有」「看下这个新闻」这类问题，先给**核对过的事实**（版本号、端口、配置文件、工具名），再说结论，别复述文章。事实与文章不一致时明确点出（例：文章说 AI 只做预检不下单，实际有 `trade_send_*`）。有一步卡住就直说卡在哪、需要用户给什么。

**交易策略/参数类结论**：先给回测口径（CAGR、最大回撤、笔数、在场时间、样本内外是否同号），再给建议；如果策略总收益打不过买入持有，就直接说，改用风险调整指标（MAR）解释它的价值，不要把低回撤包装成收益优势。发现自己上一轮的口径不够硬（只算了前向收益）时，主动说明旧结论哪里站不住并重算，不要静默改口。任何策略结论都要过**成交口径敏感性**（收盘出场 vs 次根开盘出场、止损 ATR 当根 vs 上一根）：符号会随口径翻转的，直接判定为没有优势、不交付。**出场阈值也要逐周期单独验证**，H4 的最优平仓线搬到 H1 可能直接反向。到「要不要实盘/挂模拟盘」这步，必须先用 MT5 策略测试器（`real ticks` 模型）跑 EA 级回测，并报分段结果——前五年亏后五年赚的规则不许包装成「全程盈利」；流程与坑见 `references/mt5-tester-ea.md`。用户问「多加点指标能不能提高准确率」时，直接答不能：指标都是同一价格序列的变换，增量来自正交信息（不同市场、波动率状态、regime）而非数量；诊断三步见 `references/indicator-param-research.md`。

**用户说「看下 XX 指标」「我做 XX 时效果很好」= 要实测数据，不是要定性讨论**：这类话之后直接拉数据跑，别先回一段原理。他的经验陈述通常是真做过，问题在于他把单腿收益当成了整体、或把入场端的有效性记成了出场端——按方向/按用法拆开重算，用他的原参数（周期、宽度、点位）而不是默认值，这样结论才能对上他的实盘感受。跑完给表，并在最后一句指出他哪个用法需要改。

**任何跨多个月的统计结论都要按月/按段分开报**：同一符号的报价质量、点差、成交量级都会中途变（券商换流动性提供商、换服务器时区）。先按月出异常率再下结论，全区间平均会掩盖 regime change——本机实测过同一现象「2025 年 0%、2026-06 起 100%」，先说成「每天都这样」被数据当场推翻，只能自己改口。

**写批量扫描脚本前先 benchmark 单次调用**：MT5 MCP 单次 tick/bar 请求约 0.01 秒，500 天全量扫描十几秒就能跑完；真正把活儿拖成十几分钟的是脚本里自加的「空结果重试 + sleep」。空结果先当「本地没这段数据」处理并单列，不要靠重试掩盖。用户对无进度反馈的静默等待没耐心，超过半分钟没有输出就会被问「为什么这么慢」。

**动终端之前先核对图表**（编译后重启、跑测试器、写图表属性都一样）：`list_open_charts` 读每张图的 `period` 与 `expert` 段，确认「哪张图、什么周期、挂哪个 EA、magic 多少」。用户换周期时 EA 会跟着换，magic 和手数不变、日志无异常，「H4 实验」可能已经在周线上跑了几小时——发现漂移当场报，别默认它还在按原设计跑。
