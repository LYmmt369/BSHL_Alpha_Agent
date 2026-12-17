# Quickstart / 快速开始


> 本仓库是研究与复盘工具，不构成投资建议，不保证任何收益。This is a research tool, not financial advice.

## Environment

Python 3.10+ and Git. Clone this repository and enter its directory:

```shell
git clone https://github.com/LYmmt369/BSHL_Alpha_Agent.git
cd BSHL_Alpha_Agent
```

Use an isolated environment. On Windows installation includes `tzdata` for IANA timezones. JSON Schema validation is a development dependency:

```shell
python -m venv .venv
```

Windows PowerShell: `.venv\Scripts\python -m pip install -e ".[dev]"`.
Linux/macOS: `.venv/bin/python -m pip install -e ".[dev]"`.
Use that same interpreter for verification. Schema tests explicitly report a skip if the optional validator is absent.

Activate the environment first (Linux/macOS: `source .venv/bin/activate`;
Windows PowerShell: `.venv\Scripts\Activate.ps1`), then:

```shell
python -m bshl demo --scenario breakout --output outputs/demo
python -m unittest discover -s tests -v
python scripts/check_repository.py
``` The demo writes `card.md` and `card.json`. A synthetic breakout can report `simulation_status: Trade Ready`, but its real `final_status` remains `Research Only`. Try `--scenario no-stop` and `--scenario overheated` to see blockers.

For your own CSV, provide metadata and research context following [the data contract](docs/DATA_CONTRACT.md).
A runnable example using the bundled synthetic data (fictional prices):

```shell
python -m bshl analyze --csv bshl/assets/breakout.csv --metadata bshl/assets/breakout.metadata.json --context bshl/assets/demo.context.json --as-of 2025-05-23T20:00:00+00:00 --output outputs/my-analysis
```

Then replace the three file paths with your own CSV, metadata and context files.

## Load the Agent framework

Use a folder named `bshl-alpha` containing this repository, including SKILL.md and its relative resources. For Codex, place it in `~/.codex/skills/bshl-alpha`; for Claude Code, `~/.claude/skills/bshl-alpha`. Keep code and references together. Restart/reload the target agent's skill discovery as needed and verify the displayed skill before relying on automatic routing.

Start with an explicit request: “Use bshl-alpha to organize evidence for this asset; list missing data and risk blockers.” Loading instructions does not configure a market-data provider.

## Data boundaries

Legacy Yahoo, SEC, news and Crypto adapter names do not imply working API integrations. Mock sources must be explicitly selected and marked. Missing data cannot establish Trade Ready or Pass. Imported daily CSV is available; live providers are not implemented. See the [README](README.md) for acceptance.


## Swing / multi-timeframe structure (Python API)

```python
from bshl.fractal import Bar, aggregate_bars, multi_timeframe_setups
# large_bars/small_bars: closed Bar lists; large timeframe sets direction,
# small timeframe refines 锚K/验K/回K entry/exit. Counter-bias setups are
# returned with aligned=False.
setups = multi_timeframe_setups(large_bars, small_bars)
weekly = aggregate_bars(daily_bars, 5)  # unfinished group dropped
```
