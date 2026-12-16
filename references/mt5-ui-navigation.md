# MT5 / MetaEditor GUI 取证（自绘 UI 下怎么找入口、截图、读文案）

适用：要在 MT5 或 MetaEditor 里找某个入口（AI 助手、设置、按钮），或者界面截图不可靠时。

## 1. 打开 AI 助手（已实测）

```powershell
Add-Type @"
using System; using System.Runtime.InteropServices;
public class Fg {
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
}
"@
$p = Get-Process terminal64          # MetaEditor 换成 metaeditor64
$h = $p.MainWindowHandle
[Fg]::ShowWindow($h, 9) | Out-Null      # SW_RESTORE，最小化时必须先做
[Fg]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Milliseconds 800
$wsh = New-Object -ComObject WScript.Shell
$wsh.SendKeys("%/")                 # Alt+/ = 新的 AI 助手
Start-Sleep -Seconds 4
```

结果：右侧出现停靠面板，占屏宽约 40%，标题「欢迎使用 AI 助手」，正文是免责声明。首次运行页没有输入框——属正常，未配置提供商就是这状态。

MetaEditor 工具栏第 7 个蓝色星形/闪光图标是同一功能的按钮（位于「编写」左侧），但点击后没有可见反馈；找入口一律用 Alt+/。

## 2. 截图：PrintWindow，不要 CopyFromScreen

`CopyFromScreen` 抓的是**屏幕当前前台内容**，用户在跑浏览器时抓到的是浏览器。用 PrintWindow(flags=2) 直接抓目标窗口：

```powershell
Add-Type -AssemblyName System.Drawing
# ... P/Invoke PrintWindow / GetWindowRect ...
$bmp = New-Object System.Drawing.Bitmap $w, $ht
$g = [System.Drawing.Graphics]::FromImage($bmp)
$hdc = $g.GetHdc(); [PW]::PrintWindow($h, $hdc, 2) | Out-Null; $g.ReleaseHdc($hdc); $g.Dispose()
$bmp.Save("C:\Users\<user>\Desktop\mt5_win.png", [System.Drawing.Imaging.ImageFormat]::Png)
```

**抓图前不要用 SW_RESTORE(9)**：它会把最大化窗口缩回普通尺寸，布局跟着重排——MT5 里停靠的 AI 助手面板会整块从画面里消失，抓出来的图看不出问题出在哪。要抓最大化布局就 `ShowWindow(3)`（SW_SHOWMAXIMIZED）后按 `GetWindowRect` 的实际尺寸建位图（实测最大化 2575x1407，SW_RESTORE 后变 1920x1080）。SW_RESTORE(9) 只用于「窗口被最小化、要往里发按键」的场景。要看细节就裁切 + 放大再送视觉模型（PIL `crop().resize(..., LANCZOS)`）。

**发送按键的前提**：终端是用户正在操作的程序。桌面上开着持仓/平仓/下单确认对话框时不要发 SendKeys，按键会落进那个对话框——先枚举该进程的顶层窗口确认没有 `#32770` 对话框，再发。

## 3. 定位按钮：像素颜色扫描，别信视觉坐标

视觉模型给的坐标经常偏，且裁剪区域坐标是相对裁剪原点的。可靠做法是按颜色找色块（纯 PIL，沙箱里**没有 numpy**，用 `px[x,y]` 循环）：

```python
from PIL import Image
im = Image.open(png).convert("RGB"); px = im.load()
blue = lambda c: c[2] > 120 and c[2]-c[0] > 50   # 蓝色图标
# 逐列统计 y 区间内的蓝色像素数，连续 >=2 列即一段图标
```

先扫工具栏所在 y 带（用「每行蓝色像素数」的变化找带子的上下界），再在带内扫 x 段，最后点色块中心并立刻 PrintWindow 复核。

## 4. 已经试死、不要再试的路径

- **UI Automation**：`AutomationElement.FindAll` 在 MT5 主窗口只返回约 33 个元素，`ControlType.Button` 没有名字——工具栏是自绘的。
- **tooltips_class32**：EnumWindows 能找到一堆 tooltip 窗口，但 `GetWindowTextW` 全部返回空；悬停读 tooltip 文本这条路不通。
- **悬停截图**：cursor 移开后旧 tooltip 位置会残留，截出来的图容易误读。

## 5. 读 UI 文案：本地化字符串就在 exe 里（UTF-16LE）

terminal64.exe 和 MetaEditor64.exe 都内置简中 + 繁中字符串。按 UTF-16LE 搜中文关键词，取上下文解码即可拿到菜单名、快捷键、对话框文案：

```python
import re
data = open(exe, "rb").read()
pat = "助手".encode("utf-16-le")
for m in re.finditer(re.escape(pat), data):
    i = m.start()
    s = data[max(0, i-120):i+120].decode("utf-16-le", "ignore")
    s = re.sub(r"[^\u4e00-\u9fff\w \-()（）:：/]", " ", s.replace("\x00", ""))
    print(" ".join(s.split()))
```

同一手法换成关键词「设置」「警告」「权限」「账户」「订单」可以捞对应模块的全部界面文案。用 `os.walk` 全目录扫时，大文件逐字节读会慢（100MB+ 约一分钟），先按关键词缩到两个 exe 即可。

## 6. 已取证的界面文案（build 6380）

| 场景 | 文案 / 快捷键 |
|---|---|
| 打开助手 | 新的 AI 助手 / New A I Assistant，Alt+/ |
| 助手内命令 | 打开新的 AI 助手 Ctrl+/、搜索聊天 |
| 欢迎页 | 欢迎使用 AI 助手；交易平台包含 AI 助手，该助手可与选定的外部 AI 提供商和 MCP 端点进行交互 |
| 提供商配置 | 提供商: 端点: API 密钥: 模型: 刷新 |
| 权限项 | 交易： 网页： 危险的 shell 操作：powershell python 等；在助手处于活动状态时启动交易终端 / MetaEditor |
| 角色 | 主 / 投资者（只读）/ 交易者（只交易）/ 资金（只操作余额） |
| 审批模式 | 聊天 已启用 / 人工确认 / 已禁用；仅限 GET 请求 / 所有请求 |
| MCP 状态 | MCP 未经授权（对应 HTTP 401） |
| 数据目录 | 打开数据文件夹 Ctrl+Shift+D |

## 7. 网络

本机 WSL 是 mirrored 网络（eth1 是 192.168.1.x），所以 WSL 里 `curl 127.0.0.1:22346` 直接通；NAT 模式下服务只绑 127.0.0.1，就必须把客户端放到 Windows 侧跑。
