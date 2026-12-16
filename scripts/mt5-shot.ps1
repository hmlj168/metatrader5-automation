# 抓 MT5（或任何 Windows 窗口）截图，供视觉模型核对界面状态。
# 用法（WSL 里调用）：先把本文件复制到 Windows 侧可读路径，例如
#   cp mt5-shot.ps1 /mnt/c/Users/<user>/mt5_shot.ps1
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'C:\Users\<user>\mt5_shot.ps1' -Out 'C:\Users\<user>\Desktop\mt5.png'
#
# 关键坑：不要在抓图前用 ShowWindow(9)=SW_RESTORE，那会把最大化窗口缩回
# 默认尺寸，布局变了、停靠面板可能整块抓不到。要抓就先 SW_MAXIMIZE(3)。
param(
  [string]$ProcName = "terminal64",
  [string]$Out = "C:\Users\<user>\Desktop\mt5_win.png",
  [switch]$NoRestore
)
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class W {
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
}
"@
$p = Get-Process $ProcName -ErrorAction Stop | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
$h = $p.MainWindowHandle
if (-not $NoRestore) {
  [W]::ShowWindow($h, 3) | Out-Null          # 3 = SW_MAXIMIZE，保持最大化布局
  [W]::SetForegroundWindow($h) | Out-Null
  Start-Sleep -Milliseconds 700
}
$r = New-Object W+RECT
[W]::GetWindowRect($h, [ref]$r) | Out-Null
$w = $r.Right - $r.Left; $ht = $r.Bottom - $r.Top
Write-Output "pid=$($p.Id) handle=$h size=${w}x${ht} at $($r.Left),$($r.Top)"
$bmp = New-Object System.Drawing.Bitmap $w, $ht
$g = [System.Drawing.Graphics]::FromImage($bmp)
$hdc = $g.GetHdc()
$ok = [W]::PrintWindow($h, $hdc, 2)
$g.ReleaseHdc($hdc); $g.Dispose()
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
Write-Output "printwindow=$ok saved=$Out"
