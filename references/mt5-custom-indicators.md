# 自定义指标：写、编译、挂载（MT5 / MQL5）

## 编译：不开 MetaEditor GUI

```bash
powershell.exe -NoProfile -Command "\$p = Start-Process -FilePath 'C:\Program Files\MetaTrader 5\metaeditor64.exe' \
  -ArgumentList '/compile:\"C:\Program Files\MetaTrader 5\MQL5\Indicators\X.mq5\"','/log' -PassThru -Wait; Write-Output \$p.ExitCode"
```

- **必须 `Start-Process -Wait`**。直接在 PowerShell 里 `& metaeditor64.exe /compile:...` 会立即返回，`.ex5` 不产出（看起来像编译没跑）。
- **MetaEditor 是单实例**：已经有一个 MetaEditor 进程（哪怕是几小时前留下的空闲 GUI）时，命令行 `/compile` 被转发给那个实例后静默丢弃——`.ex5` 不产出、`.log` 不生成、退出码仍是 0。先 `Stop-Process -Name MetaEditor64 -Force`，或先确认 `Get-Process MetaEditor64` 为空再编译。唯一判据是「`.ex5` 的时间戳变新了」。
- **WSL → cmd 的引号会被吞**：`cmd.exe /c '"C:\Program Files\...\MetaEditor64.exe" /compile:...'` 直接报「不是内部或外部命令」。可靠做法是写个 `.bat` 再调用：

  ```bat
  @echo off
  cd /d "C:\Program Files\MetaTrader 5"
  start "" /wait "C:\Program Files\MetaTrader 5\MetaEditor64.exe" /compile:"C:\Program Files\MetaTrader 5\MQL5\Experts\X.mq5" /log
  exit /b %ERRORLEVEL%
  ```

  然后 `cmd.exe /c "C:\\build.bat"`。PowerShell 的 `Start-Process -Wait` 同样可用，二选一，别用裸 `&` 调用。
- **退出码 1 也可能是成功**。判据只有两条：同目录下生成了 `.ex5`，且 `<name>.log` 末行 `Result: 0 errors`。
- 日志是 **UTF-16LE**：`iconv -f UTF-16LE -t UTF-8 <name>.log | tr -d '\000' | grep -E "error|warning|Result"`。
- 编译一次约 0.4–0.5 秒。

## 挂载：运行中的终端不认新文件

`chart_add_indicator {chart_id, indicator_name, custom_indicator_path, indicator_parameters:"InpA=1,InpB=2"}`，参数名必须与源文件里的 `input` 变量同名。

但终端只在**启动时**索引 `MQL5\Indicators`。新编译的 `.ex5` 在运行中会得到：

- `chart_add_indicator` → `specified indicator not found in base`
- `list_available_indicators` 里也看不到它
- 走模板也无效：`path=CN_MACD.ex5`、`path=Indicators\CN_MACD.ex5`、绝对路径三种写法都加载不上（模板与 API 用的是同一份索引）

所以必须先让终端刷新索引：导航器右键 → 刷新，或重启终端。**先确认索引里有了再加**；反复换路径写法是白费，用户在用终端时也不要为了这个自己去点 GUI。

### 自己重启终端（唯一不依赖用户点击的路径）

1. 先 `get_trading_open_positions` 确认空仓——重启会断连几秒。
2. **优雅关闭，不要 `taskkill /F`**。强杀不保存 profile，图表和图上指标全丢：

   ```powershell
   # PostMessage(hwnd, WM_CLOSE=0x0010, 0, 0)，实测 4–5 秒自行退出
   ```

   退出即落盘当前的图表/指标配置。
3. `Start-Process terminal64.exe`：22346 端口约 2 秒重新监听，但索引扫描更久，**等 6–8 秒**再查 `list_available_indicators`。
4. 重启后：图表、图上已加载的自定义指标都自动恢复；窗口排列会回到层叠/塌陷状态，归用户自己排（没有 MCP 工具，别抢键盘）。
5. **MCP 会话同时失效**：旧 `Mcp-Session-Id` 的请求返回 `HTTP 404`，不是 401。长驻 kernel / notebook / 脚本里缓存的 SID 必须清空并重新 `initialize`，否则表现为「curl 打得通、我的调用全 404」。

## 子窗口指标在模板里的写法

从内置 MACD 存一份模板当骨架，子窗口是独立一段：

```
<window> height=50.000000 objects=0
  <indicator> name=… path=… apply=0 … <graph>…</graph> 输入参数… </indicator>
</window>
```

并且 `<chart>` 段的 `windows_total` 要同步加一，否则子窗口不被创建。

## 双线 MACD（国内股票软件口径）

```
DIF = EMA(close,12) - EMA(close,26)     白线
DEA = EMA(DIF,9)                        黄线
柱  = 2 x (DIF - DEA)                   正红 / 负绿
```

MT5 自带 MACD 有两处不同：信号线用 SMA，柱子画的是 DIF 本身。所以国内口径改参数改不出来，必须自定义。

可用写法：`indicator_separate_window` + 3 plots —— plot0 `DRAW_COLOR_HISTOGRAM`（配套一个 `INDICATOR_COLOR_INDEX` buffer，值 0=红 / 1=绿）、plot1/plot2 `DRAW_LINE`；另开两个 `INDICATOR_CALCULATIONS` buffer 存 EMA 中间值，首根用 `close[0]` 播种避免前面一大段 0；`prev_calculated==0` 时全量算，否则从 `prev_calculated-1` 续算。

## 双线 CCI（国内股票软件口径）

```
TP  = (high + low + close) / 3
CCI = (TP - SMA(TP,n)) / (0.015 x 平均绝对偏差)
```

两条不同周期的 CCI 画在同一子窗口，快线上穿慢线 = 金叉。写法：4 个 `INDICATOR_DATA` buffer（快线、慢线、金叉箭头、死叉箭头），箭头用 `DRAW_ARROW` + `PLOT_ARROW 233/234`，非交叉棒填 `EMPTY_VALUE`；`+100 / 0 / -100` 用 `indicator_level1..3` + `indicator_levelstyle STYLE_DOT`。

性能：每个 bar 内层循环算窗口均值与偏差，M1 十万根首算几十毫秒，可接受；把 CCI 抽成 `CCI(i,n,...)` 函数，快慢线各调一次，不要在循环里重复算同一周期。

周期选择不要拍数字，用 `references/indicator-param-research.md` 的流程跑网格（黄金实测：H4 用 12/84，H1/M15 无效）。

## 主图信号标注（箭头 + 文字 + 统计行）

用途：把回测结论落到图上——金叉画↑并写「多 5↑135」，死叉画↓并写「平 +0.44%」（这笔实际盈亏），角落挂一行累计统计。

- 主图叠加用 `indicator_chart_window`；均线值走 `iMA()` 句柄 + `CopyBuffer`，不要在指标里重写一遍 SMA。
- 文字用 `ObjectCreate(0, name, OBJ_TEXT, 0, time[i], price[i])`，`OBJPROP_ANCHOR` 进场取 `ANCHOR_UPPER`（字在点下方）、离场取 `ANCHOR_LOWER`；字体 `"Microsoft YaHei"` 8 号。统计行用 `OBJ_LABEL` + `OBJPROP_CORNER` + X/Y distance。
- **文字必须自解释**：进场写「多 5↑135」（带参数），离场写「平 +0.44%」（带这笔盈亏）。只写「多」用户会问这到底是什么信号。
- **不设上限会堆出上千个对象**：二十年历史逐信号标注一次就是上千个 OBJ_TEXT，终端明显变卡。用环形槽位 `g_slots[g_seq % InpMaxLabels]`，新建前先删该槽的旧对象；`OnDeinit` 按名字前缀 `ObjectDelete` 全清，进场/离场用不同前缀（`_E_` / `_X_`）便于分辨。
- **字符串数组不能用 `ArrayInitialize`**：`ArrayInitialize(string_arr, "")` 编译报 `error 246: unsupported array type`，改 for 循环逐元素赋值。

### 验证：读对象，不要读截图

`chart_object_get {chart_id, name}` 返回的 `state.description` 就是文字内容，进场/离场/统计行都能直接读——这是权威来源。参数名是 `name`，写成 `object_name` 会得到 `unknown tool arg<乱码>`。

视觉模型读 8px 小字经常串行（把「平 +0.44%」读成「多 0.44%」、把「多 5↑135」读成价格）。**截图只用于确认「渲染出来了」，文字内容一律以对象读取为准。**

### 上线后拿 Python 对账（既查代码，也查优势）

指标里带着统计行时，用 Python 报**完全相同的成交口径**（同一开仓价、同一出场价、同一止损基准、扣同样成本）重放一遍，把笔数和累计盈亏与图上统计行逐字对齐。实测某空单指标：Python 重放 227 笔 / +2.0%，终端统计行也是 227 笔 / +2.0%，才能说实现无错——之前那个 +20% 是 Python 侧用了不同成交假设，不是指标算错。对不上就改指标，不要改口径去凑数字。

### 视野里没箭头不等于坏了

H4 上一次 50/100 交叉可能八九天才一次，可视区只有 49 根，看不到箭头是正常的。用 `chart_objects_list` 取对象名里的时间戳（如 `MASIG_E_<unix>`）与最后可见 K 线时间比对，确认信号在视野之外再下结论。

## 收尾

- 验证顺序固定：编译日志 → `.ex5` 存在 → `list_open_charts` 指标数（模板套完等 3–4 秒）→ `chart_save_screenshot` 出图 → 像素统计颜色。
- 探针文件（`zz_probe.*`、`*_probe.tpl`、试验模板）用完删掉，`MQL5\Profiles\Templates` 只留正式模板，否则用户下次套模板会看到一堆垃圾条目。
