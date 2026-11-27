# B8163 Group 2 project

This repository has verified data access and a modular lecture DCF baseline.
The full research strategy remains to be implemented. The active design is
[Final Project Proposal - Group 2](official_guidance/Final%20Project%20Proposal%20-%20Group%202.docx),
subject to the official course guidance. Tone will use the **Loughran-McDonald
dictionary only**. There is no BERT dependency, model download or inference.

The proposal studies S&P 500 filings, compares new MD&A sentences in 10-Ks and
10-Qs with the previous reporting period, and extends DCF using cash earnings
and tone-dependent revenue growth. The older FinBERT draft is superseded.
See [the engineering specification](docs/ENGINEERING.md) for the active scope
and unresolved research choices.
See [verified access results](docs/DATA_ACCESS.md) for the setup checks.

## Install

Use Python 3.11 and run these commands from your checkout:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

On Windows, use `py -3.11 -m venv .venv`, activate with
`.venv\Scripts\Activate.ps1`, and copy `.env.example` to `.env`.
No checked-in source requires a particular username or local directory.
Relative configured paths resolve from the location of `project.py`.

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
See [DCF sufficiency and validation](docs/DCF_BASELINE.md) for the preserved
formulas, intentional corrections, remaining research work and test evidence.

## Personal credentials

Each collaborator needs their own WRDS account and dataset entitlements.
Set `WRDS_USERNAME` in their local `.env`. Store the password in their own
PostgreSQL password file, outside the repository. On macOS/Linux this is
`~/.pgpass`, with permissions `chmod 600 ~/.pgpass` (read-only `400` also works).
On Windows the default is `%APPDATA%\postgresql\pgpass.conf`.
The `PGPASSFILE` environment variable can select another private password file.

The password-file entry has this format; replace the placeholders locally:

```text
wrds-pgdata.wharton.upenn.edu:9737:wrds:YOUR_WRDS_USERNAME:YOUR_WRDS_PASSWORD
```

Escape literal colons and backslashes in password-file values with a backslash.
The [WRDS Python package](https://github.com/wharton/wrds) uses this connection
mechanism. Approve your own Duo request when required. If the saved login fails,
the WRDS SDK can prompt in your terminal; do not paste passwords into chat or Git.

Set `SEC_USER_AGENT` to a project name and your own contact email in `.env`,
for example `B8163 research your.name@university.edu`.
Keep the example configuration free of personal values.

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
The current dictionary's availability does not establish historical
point-in-time dictionary availability; that choice remains to be documented.

WRDS checks use bounded, read-only sample queries. SEC checks read one issuer's
metadata, XBRL facts, and original 10-K and 10-Q documents. The sample issuer and
2024 probe dates are not the selected research universe or study period.
Checks return a nonzero exit status on failure and save a local summary to
`outputs/data_access_report.json`. A successful check establishes access,
not complete research-sample coverage or point-in-time correctness.

`python project.py` without flags lists the available entry points. The full
research strategy has not been implemented.

## Repository contents

- `official_guidance/`: supplied course materials and the active group proposal.
- `proposal_subject_to_edit/`: historical, superseded FinBERT design.
- `config/project.toml`: active method and pending decisions; no credentials.
- `project.py`: portable access-check entry point.
- `dcf/`: financial-input normalization, forecasts, WACC, valuation, sensitivity,
  process isolation, output and plotting modules.
- `dcf_example/`: original, unchanged lecture 10 notebook and slides.
- `docs/ENGINEERING.md`: engineering scope and data contracts.
- `data/`, `outputs/`, `.venv/`, `.env`: local only, ignored by Git.

Do not commit WRDS extracts, downloaded dictionaries, filings, credentials,
notebook outputs containing restricted data, or model weights. Share scripts
and configuration; collaborators retrieve inputs with their own access.

## Developer checks

```sh
python -m pip install -r requirements-dev.txt
python -m pytest tests --doctest-modules dcf project.py -q
python -m flake8 project.py dcf tests
```

`requirements.in` lists direct runtime dependencies. `requirements.txt` locks
the dependency resolution for Python 3.11 across supported platforms. Change
the lock deliberately when upgrading packages.
