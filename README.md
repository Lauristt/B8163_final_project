# B8163 Group 2 project

This repository implements a modular lecture DCF and a historical,
dictionary-only research pipeline. The active design is
[Final Project Proposal - Group 2](official_guidance/Final%20Project%20Proposal%20-%20Group%202.docx),
subject to the official course guidance. Tone will use the **Loughran-McDonald
dictionary only**. There is no BERT dependency, model download or inference.

The active portfolio uses **independent dictionary tone and cash-DCF signals**:
long when both exceed positive thresholds; short when both fall below negative
thresholds. The configurable capital allocation is currently **75% long / 25%
short**, equal weighted within each side, with **no tone adjustment to growth**.
See [portfolio rules, settings, commands and results](references/JOINT_SIGNAL_PORTFOLIO.md).
The older FinBERT draft is superseded. The earlier four-variant experiment
(including tone-dependent growth) remains documented in the
[archived research methods](references/RESEARCH_METHODS.md).
See [verified access results](references/DATA_ACCESS.md) for the setup checks.
The [implementation history](references/IMPLEMENTATION_STATUS.md) preserves the
earlier SEC runs. The [WRDS rebuild](references/WRDS_REBUILD.md) documents the current
point-in-time financial bridge, accounting reconciliation and short-selling
research recommendation.

## Portfolio analytics

See [analytics](analytics/README.md) for standalone long/short comparisons,
holding-period DataFrames, monthly loss rankings, drawdowns and historical
GICS sector concentration. Run `python -m analytics.build` after saving the
joint portfolio; open `analytics/results/joint-75-25/index.html` locally.

## Install

Use Python 3.11 and run these commands from your checkout:

```sh
uv sync --locked
source .venv/bin/activate
cp .env.example .env
```

On Windows, run the same `uv sync --locked`, activate with
`.venv\Scripts\Activate.ps1`, and copy `.env.example` to `.env`.
No checked-in source requires a particular username or local directory.
Relative configured paths resolve from the location of `project.py`.

## Run the current pipeline

After dependency installation and private credential setup:

```sh
python project.py
```

This acquires/prepares/values the full universe if the configured frozen source
run is absent, then constructs the 75/25 joint portfolio, builds analytics and
publishes PNG/SVG/PDF figures to `reports/latest`. Existing frozen source inputs
are reused. Each portfolio/analytics run gets a new directory; see
`outputs/latest_run.json` for locations. A fresh checkout requires WRDS dataset
entitlements, network access and disk space for filings. It does not ship data.

The source run and optional replacement price file are configured in
`config/project.toml`, under `[workflow]`. See the
[DCF provider and price contract](references/DCF_INTERFACE.md) to replace the valuation
model without editing selection, accounting or analytics.

## Run the DCF baseline

The supplied lecture 10 notebook now has a reusable implementation in `dcf/`.
Run an offline, explicitly synthetic example without credentials:

```sh
python project.py dcf --demo --workers 2 --verify-concurrency --plot
```

To calculate current Yahoo examples for two companies:

```sh
python project.py dcf --tickers NVDA MSFT --workers 2 --verify-concurrency --plot
```

Each run gets a unique directory under `outputs/dcf/` containing the normalized
inputs, package versions, assumptions, results, five-year forecasts, sensitivity
grids, summary CSV, and optional PNG/SVG heatmaps. All remain local and ignored.
Replay a saved run's inputs without downloading again:

```sh
python project.py dcf --from-json "outputs/dcf/RUN_ID/inputs.json" --workers 2
```

Replace `RUN_ID` with the actual directory name. Pass the original model flags
again if that run used non-default assumptions; those are recorded in its
`results.json`. An explicit `--output-dir` must name a new directory.

`--workers` controls process-isolated company calculations. Downloads remain
serial, the benchmark is fetched once per acquisition batch, and only the
parent process writes outputs. `--verify-concurrency` checks exact agreement
with sequential calculations using the same frozen inputs; it requires at
least two companies and two workers. Small jobs may run faster sequentially.

`--capex-policy historical` uses each company's mean CAPEX/revenue ratio.
`--capex-policy lecture_nvda` explicitly enables the notebook's NVIDIA buildout
assumptions and requires NVDA. `--grid lecture_scaled` reproduces the notebook
grid; `--grid lecture_solution` follows the code on slide 60. Run
`python project.py dcf --help` for overrides and CAPM dates.

These are current snapshot valuations, not historical filing-date valuations.
See [DCF sufficiency and validation](references/DCF_BASELINE.md) for the preserved
formulas, intentional corrections, remaining research work and test evidence.

## Run the historical research pipeline

```sh
python project.py research run --scope pilot --financial-source sec --workers 2 --verify-concurrency --plot
```

This retrieves a fixed, sector-stratified 50-company historical cohort,
prepares original filing comparisons, calculates four matched DCF variants
and produces monthly portfolio backtests and PNG/SVG figures for 2021–2025.
This SEC-only pilot retains the original source comparison. The current full
run defaults to finalized Compustat Snapshot data with dated SEC fallbacks.
WRDS preparation caches each financial snapshot and MD&A section; eight isolated
text workers stay below the aggregate SEC request limit. Valuation workers
verify equality with sequential execution when requested.
All data and results remain local. Each company/date exclusion is recorded.

The main dictionary is a checksum-verified LM snapshot published in a June
2020 package artifact. Only its CSV is used; the package's tokenizer is not
used or installed. The official 2025 dictionary remains a separate local
comparison input. There are no BERT dependencies or weights.

Use `--scope full` for the historical S&P 500 universe at each formation date.
Stages can be resumed independently:

```sh
python project.py research market --scope full
python project.py research financials --scope full
python project.py research prepare --scope full
python project.py research backtest --scope full --workers 2 --verify-concurrency --plot
```

Pass `--offline` after acquisition to rerun from the checksum-checked cache.
Each run writes a new `outputs/research/` directory with inputs, valuations,
coverage, orders, trades, daily returns, summary metrics and figures.
The WRDS adapter requires point-in-time annual/quarterly subscriptions and
explicit accounting reconciliation. Missing or ambiguous inputs are excluded.
Use `--financial-source sec` to reproduce the earlier SEC-only source design.
Inspect coverage before interpreting
portfolio performance. The pilot is a pipeline check, not a representative
estimate of performance across the S&P 500.

Verify an existing run using only its frozen artifacts:

```sh
python project.py research replay --from-run outputs/research/RUN_ID --workers 2 --verify-concurrency
```

This checks valuations and portfolio selections exactly and daily accounting
to a relative/absolute tolerance of `1e-12`, without network requests.

## Personal credentials

Each collaborator needs their own WRDS account and dataset entitlements.
Set `WRDS_USERNAME` and `WRDS_PASSWORD` in their private `.env`; approve Duo
when requested. Existing personal PostgreSQL password files still work when
`WRDS_PASSWORD` is blank. No secrets are distributed.

The research/acquisition SEC client identifies itself with this public project's
GitHub URL by default. SEC rejected that generic identification in our live
check (403), while the private contact identification succeeded (200). For a
fresh download, set `SEC_USER_AGENT` to your project and contact email if needed. The older `--check-sec` email-based access probe needs that override.

## Verify data access

```sh
python project.py --download-dictionary
python project.py --check-wrds --check-sec --check-dictionary
```

The dictionary is fetched from the CSV linked by its
[official publisher](https://sraf.nd.edu/loughranmcdonald-master-dictionary/)
and checked against the pinned SHA-256 in `config/project.toml` before saving.
If downloading manually, place the same CSV at `LM_DICTIONARY_PATH`, or use
the default `data/external/Loughran-McDonald_MasterDictionary_1993-2025.csv`.
This access-check command checks the 2025 dictionary. Historical research
separately retrieves the pinned pre-2021 dictionary described above.

WRDS checks use bounded, read-only sample queries. SEC checks read one issuer's
metadata, XBRL facts, and original 10-K and 10-Q documents. The sample issuer and
2024 probe dates are not the selected research universe or study period.
Checks return a nonzero exit status on failure and save a local summary to
`outputs/data_access_report.json`. A successful check establishes access,
not complete research-sample coverage or point-in-time correctness.

`python project.py` without flags lists the available entry points.

## Repository contents

- `official_guidance/`: supplied course materials and the active group proposal.
- `proposal_subject_to_edit/`: historical, superseded FinBERT design.
- `config/project.toml`: frozen research method and dictionary hashes.
- `project.py`: portable access-check entry point.
- `dcf/`: financial-input normalization, forecasts, WACC, valuation, sensitivity,
  process isolation, output and plotting modules.
- `research/`: dated market data, SEC acquisition, sentence comparisons,
  historical financial inputs, DCF extensions, backtests and figures.
- `official_guidance/dcf_example/`: original, unchanged lecture 10 notebook and slides.
- `references/ENGINEERING.md`: engineering scope and data contracts.
- `data/`, `outputs/`, `.venv/`, `.env`: local only, ignored by Git.

Do not commit WRDS extracts, downloaded dictionaries, filings, credentials,
notebook outputs containing restricted data, or model weights. Share scripts
and configuration; collaborators retrieve inputs with their own access.

## Developer checks

```sh
uv sync --locked
python -m pytest tests --doctest-modules dcf research analytics acquisition diagnostics project.py workflow.py -q
python -m flake8 project.py workflow.py dcf research analytics acquisition diagnostics tests
```

`pyproject.toml` declares runtime and development dependencies; `uv.lock` pins
resolution. Every named application function has a collected doctest, enforced
by an AST coverage test. Unit tests supplement those examples. Tests never
require live WRDS credentials; a full fresh acquisition does.
The inactive `.github/checks.yml.example` contains the corresponding Actions
workflow. Activating it requires GitHub authorization with `workflow` scope.

## Shared figures and acquisition delivery

The [latest tracked plots](reports/latest/README.md) include PNG/SVG exports
and all monthly loss charts. The [acquisition source](acquisition/README.md)
imports shared adapters; [local_data_pull.zip](local_data_pull.zip) is its
standalone delivery with a `python project.py` entrypoint. Rebuild the ZIP
with `python -m acquisition.build_package`. Raw data archives remain local.

## Research webbook

The [ChartBook website](docs/index.html) explains data preparation, tone,
DCF, strategy, backtesting and analytics, with the existing figures and full
method appendices. Its static publish directory is **`docs/`**; it has not
been deployed. [Build and publishing instructions](webbook/README.md).

```sh
uv sync --project webbook --locked
uv run --project webbook python webbook/build.py
```
