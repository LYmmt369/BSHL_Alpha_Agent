# BSHL — Three-Segment Structure Scenarios for Right-Side Trading （三段式结构概率 · 右侧交易）

[![Verification](https://github.com/LYmmt369/BSHL_Alpha_Agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/LYmmt369/BSHL_Alpha_Agent/actions/workflows/ci.yml)
[English](#english) · [中文](#中文) · [Quickstart](QUICKSTART.md)

**判定之后是等待。** 一段周期内，大多数时候没有符合条件的交易机会——
默认答案是 WAIT（等待）。Any AI agent, any K-line market: judge the
probability of the current three-segment structure (impulse → pullback →
continuation or failure) from naked-K data, pinpoint swing extremes
（锚K/守位/启位）, then wait. Only when structure, right-side confirmation,
timeframe alignment, scenario conviction and risk gates all pass together
does BSHL call a precise strike at a high-certainty setup
（高确定性精准击中）. Not high-frequency trading, not gambling, not luck,
not mechanical signal trading, not left-side top/bottom guessing.

![BSHL — three-segment structure probability, right-side trading](assets/social-preview.png)

> **Not financial advice. No win rate or profit is claimed.** Paper
> execution is bundled; live orders exist only through an
> operator-supplied adapter behind hard gates (dry-run default, kill
> switch, per-order human confirmation). Confidence scores are evidence
> tallies; scenario probabilities are heuristic model estimates,
> not calibrated frequencies. Any real trading decision is yours.

## English

BSHL is a probabilistic structure-judgement Agent framework and Python toolkit
any AI agent can call. Feed it
closed OHLCV bars from any K-line market (stocks, crypto spot and
leveraged contracts, forex, commodities); the larger timeframe sets
direction and structure, the smaller timeframe refines 锚K/验K/回K
entry and exit, Gann time-space references (angles, Square of Nine, Square of 144, time cycles) add confluence, and the
risk engine sizes the plan — spot or leveraged, with liquidation
estimates and TP/SL ladders. Missing information blocks the plan
instead of silently becoming approval. See
[Agent architecture](docs/AGENT_ARCHITECTURE.md),
[risk & leverage](docs/RISK_AND_LEVERAGE.md) and the
[Gann system reference](references/gann_system.md).

### Methodology: low-entry/high-exit swing structures （低进高出结构）

The structure method is distilled from the author's hands-on trading experience and lessons learned,
summarised faithfully in
[references/structure_rules.md](references/structure_rules.md)
and implemented deterministically in `bshl/fractal.py`. Notation:

| Code | English | Meaning | Role |
|---|---|---|---|
| 锚K | AnchorK | Extreme candle of one swing | Defines the structure and its two levels |
| 验K | VerifyK | Confirmation candle | Confirms the 锚K as the swing extreme |
| 回K | RetestK | Retest/pullback candle | First pullback to the 启位 after confirmation |
| 守位 | Guard level | Stop/invalidation level | Break beyond it invalidates or stops the setup |
| 启位 | Ignition level | Entry/trigger level | Confirmation close and retest are measured against it |

- **Multi-timeframe**: "one wave" is read by switching timeframes — pure naked-K, larger timeframe sets direction/structure,
  smaller timeframe refines 锚K/验K/回K entry/exit (`multi_timeframe_setups`).
- **Structure-low setup**: 锚K is the swing-low bar; 守位 = 锚K.low is the stop
  reference, 启位 = 锚K.high the entry reference. 验K confirms when its
  close is above 启位; 回K is the first later bar that retraces to 启位.
  **Structure-high setup** mirrors this.
- **123 structure**: up–down–up swings, self-similar across timeframes;
  trend weakening is observed via trendline break, lower rebound high, then
  break of the prior low.
- **RSI**: overbought/oversold at 80/20 for stocks, 90/10 for crypto;
  divergence is an observation input, not an automatic signal.
- **Staged sizing**: aggressive 1-2-3-4 in / 4-3-2-1 out; conservative
  1-1-2-2-4 or 1-1-2-3-3, tranches placed at 启位 (Ignition) levels; roughly ten
  leading assets, investment money kept separate from living money.

These are experience rules from the author's live trading, not validated edges.
A detected swing structure never bypasses the evidence, stop, risk/reward and risk
gates below.

### A 30-second offline demo after installation

Python 3.10+, Git, an isolated environment, and no API keys. Windows installation
includes `tzdata` for exchange timezones. First run downloads the dev
dependencies (jsonschema, PyYAML) from PyPI; the demo itself is offline.

```shell
git clone https://github.com/LYmmt369/BSHL_Alpha_Agent.git
cd BSHL_Alpha_Agent
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python scripts/run_demo.py
```

Linux/macOS:

```shell
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python scripts/run_demo.py
```

The script generates three Markdown/JSON/SVG cards under `outputs/three-cases`.
All bundled data, calendars and evidence are fictional.

| Example | Measured structure | Simulated gate result | Actual research status |
|---|---|---|---|
| [Breakout](examples/current/breakout/card.md) | Confirmed Breakout | Trade Ready | Research Only — mock data |
| [No selected stop](examples/current/no-stop/card.md) | Confirmed Breakout | Avoid | Research Only — mock data |
| [Overheated](examples/current/overheated/card.md) | Exhaustion | Veto | Research Only — mock data |

### What works

- **Structure reading** — multi-timeframe naked-K, low-entry/high-exit
  swing structures （锚K AnchorK / 验K VerifyK / 回K RetestK, 守位 guard,
  启位 ignition), nested inner three-segment reading inside outer
  segment 2/3, Wilder RSI zones, staged-sizing arithmetic.
  [Rules](references/structure_rules.md)
- **Scenario probabilities** — three-segment state machine;
  continuation / deep-pullback / reversal / range with disclosed
  evidence weights, right-side triggers, prediction logging and Brier
  calibration. [Reference](references/scenario_structure.md) ·
  [Calibration](docs/CALIBRATION.md)
- **Agent trade plans** — market-agnostic OHLCV contract, structured
  plan with dual-display levels, entry zone, stop, TP ladder,
  invalidation, evidence tally. [Architecture](docs/AGENT_ARCHITECTURE.md) ·
  [Real output example](examples/plan_output.md)
- **Gann time-space** — angles/fan, Square of Nine, Square of 144,
  eighths, time cycles, anniversaries, squaring; heuristic confluence
  tally with evidence stated. [Reference](references/gann_system.md)
- **Risk, leverage, execution** — spot/contract sizing, liquidation
  estimates, volatility leverage caps, portfolio heat, cost model;
  paper venue bundled, live only via operator adapter behind
  dry-run/kill-switch/confirmation gates.
  [Risk & leverage](docs/RISK_AND_LEVERAGE.md)
- **Validation** — event simulation and agent backtest (prefix-only
  signals, fees/slippage/funding, liquidation simulation,
  walk-forward), universal platform-adapter contract, and a published
  real-data report with negative results as-is.
  [Backtest report](docs/BACKTEST_REPORT.md) ·
  [Adapters](docs/ADAPTERS.md)
- **Research workflow** — daily CSV contract, evidence/risk cards,
  local journal, candidate comparison, share cards.
  [Data contract](docs/DATA_CONTRACT.md) · [Workspace](docs/WORKSPACE.md)

### Real output, in 20 seconds

From synthetic bars, `build_trade_plan` returns (full JSON in
[examples/plan_output.json](examples/plan_output.json)):

```text
status: watch · direction: long · stop 守位 (guard): 119.5
phase: segment3_continuation · leading: continuation 67%
right-side actionable: False — watch only, confirmation incomplete
```

Watch, not actionable, is the point: no confirmation, no entry.

No live data adapter, broker connection or credential storage ships in
this repo; live execution is an interface the operator implements and
gates. There is no validated trading edge and no claimed win rate:
scores are evidence tallies and Gann confluence is a heuristic
attention layer (see the evidence assessment in the Gann reference).
Imported data remains user-supplied and needs independent checking.

### Verify

Use the venv interpreter from the demo step above (`.venv/bin/python`
on Linux/macOS, `.venv/Scripts/python` on Windows), or activate the
venv first:

```shell
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/check_repository.py
.venv/bin/python scripts/validate_examples.py
```

CI runs Windows, Linux and macOS on Python 3.10 and 3.13. Tests verify
mechanics, not investment performance. See [the changelog](CHANGELOG.md)
and [Contributing](CONTRIBUTING.md).

## 中文

**三段式结构概率判断，右侧交易。** 从当前一段 K 线判定三段式结构
（第一段推动、第二段回撤、第三段延续或失败）的概率，找准最低/最高点
定进出场位置；等结构确认后在右侧提前布局，不是机械套公式，
也不是左侧猜顶猜底。每次判断都说清：依据是什么、什么触发确认、
什么变化会让它失效。

> **不构成投资建议。** BSHL 是研究与复盘工具，默认不下单（实盘仅经操作者适配器与硬门控）、不预测收益，
> 分数与结构都不是盈利概率或保证。真实交易决定由使用者自行作出。

结构方法源自作者多年实操经验与教训的沉淀，规则整理见
[低进高出结构规则](references/structure_rules.md)，确定性实现见
`bshl/fractal.py`。代号如下：

| 代号 | English | 含义 | 作用 |
|---|---|---|---|
| 锚K | AnchorK | 一波行情的极值 K 线 | 定义结构及其两个价位 |
| 验K | VerifyK | 确认 K 线 | 确认锚K 为一波行情极值 |
| 回K | RetestK | 回踩/回撤 K 线 | 确认后首次回撤到启位 |
| 守位 | Guard level | 止损/失效价位 | 跌破/突破则结构失效或止损 |
| 启位 | Ignition level | 进场/触发价位 | 确认收盘与回踩均以此为参照 |

结构低点锚K 为一波行情最低 K 线，守位为其最低点（止损参考），
启位为其最高点（进场参考），验K 收盘高于启位确认，回K 回撤到启位进场观察；
结构高点镜像。RSI 股票 80/20、币圈 90/10；分级建仓激进 1234/4321、
保守 11224/11233。这些是作者实操沉淀的经验规则，未经样本外验证，
不能绕过证据、止损、盈亏比与风控门控。

面向想保留研究过程和复盘依据的人。导入带来源与时点的日线 CSV，补充人工
研究证据，计算 K 线结构与风险状态，再保存判断。缺止损、未收盘、证据不足、
风控未知时，系统不会默认为通过。三个示例全部使用虚构数据，
**“模拟准备就绪”不等于真实交易许可**。

先读[快速开始](QUICKSTART.md)，再按[工作区指南](docs/WORKSPACE.md)完成保存
与复盘。真实行情接口、券商下单、后台盯盘和收益优势均未验收。结构判断适用于任何 K 线市场（股票、加密现货与合约、外汇、商品）；
日线研究卡与事件模拟仍以美股/ETF 现金口径为已验证边界，其他资产需独立适配与验证。

MIT License · [Security](SECURITY.md) · [Support](SUPPORT.md) · [Commercial](docs/COMMERCIAL.md) · [About](ABOUT.md)
