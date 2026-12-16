# MetaTrader 5 Automation · 用 AI 驱动 MT5

> MCP 或 Python 两条路，把 MT5 的行情、图表、下单、回测接到你的 AI 助手上——附实测的 107 个 MCP 工具分域清单。

这是 MetaTrader 5（build 6380 起内置 MCP 服务）的自动化技能包。面向想在 MT5 上做研究/回测/自动化的交易者：从确认版本、发现 MCP 服务、打开 AI 助手面板，到 Python 备选路线与图表批量操作，全部记录在案。

---

## ✨ 亮点

### 🔍 先确认装的是哪一版
MT5 新版本内置 MCP 服务。技能给出判断版本、验证 MCP 是否可用的步骤，避免在旧版上白折腾。

### 🧰 107 个 MCP 工具，按域分类
实测工具清单（`references/mcp-tool-catalog.md`）：行情、图表、下单、账户、回测等域逐一列出，并附「从 exe 里枚举工具名与 UI 文案」的取证手段（拿不到 token 时也能知道有什么）。

### 🐍 Python 路线（备选，不依赖 MCP）
哪个 Python 解释器能跑回测/分析脚本（踩过 6+ 次坑，先看这条）；脚本取数三条硬规则。

### 📊 图表批量操作与看盘配色
可复用的图表样式脚本（`mt5-chart-style.py`），深色主题、空心阳线、双线 MACD/CCI 这类国内软件习惯。

### 🧪 配套脚本
- `mt5mcp.py` — 只读命令行客户端
- `ma-backtest.py` — 均线回测
- `mt5-open-bar-scan.py` — 未收盘 K 线扫描
- `mt5-compare-eas.py` — EA 对比
- `gold-alt-source.py` — 黄金备用数据源
- `mt5-shot.ps1` — 图表截图

### 📂 8 篇参考
MCP 工具目录、集成配置、自定义指标、自定义品种、策略测试器 EA、UI 导航、报价质量、指标参数研究。

---

## 📦 安装

```bash
mkdir -p ~/.hermes/skills/trading
cp -r . ~/.hermes/skills/trading/metatrader5-automation
```

依赖：Windows + MetaTrader 5（内置 MCP 版本）、Python 3（`MetaTrader5` 包仅 Python 路线需要）。

---

## 🗺️ 仓库结构

```
SKILL.md                  # 主文件：版本确认、MCP 发现、工具能力、Python 路线、接入
references/               # 8 篇专项参考
scripts/                  # 7 个脚本（MCP 客户端/回测/指标/截图）
LICENSE                   # MIT
```

---

## 📄 许可

MIT License，见 [LICENSE](LICENSE)。
