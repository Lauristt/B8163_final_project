# Acquisition package: page 8 code-delivery design

This package downloads the raw inputs for the current 2021–2025 project. It
contains code and request definitions, not downloaded observations, credentials,
model weights, DCF calculations or portfolio results.

## Run from the extracted ZIP

Install Python 3.11 and the pinned dependencies, then supply your own credentials:

```sh
uv sync --locked
source .venv/bin/activate
cp .env.example .env
python project.py --plan
python project.py
```

`python project.py` runs market/universe acquisition, Compustat PIT financials,
Treasury and dictionary downloads, then the recorded SEC request set. `--plan`
performs no network requests and requires no credentials. WRDS access still
requires an authorized personal account and may require Duo. Set
`WRDS_USERNAME` and `WRDS_PASSWORD` in `.env`; approve Duo if prompted.
SEC requests default to the public project URL as identification;
`SEC_USER_AGENT` supplies your personal project/contact identification. In our
live check, the generic default returned 403 and private contact returned 200,
so a fresh SEC download may require this extra setting. WRDS credentials alone
cannot guarantee SEC access. No personal contact is embedded in the ZIP. Do not copy
anyone else's password or pgpass file. Relative `DATA_DIR` resolves against the
extracted package, not the shell working directory.

From the main repository, copy `acquisition/.env.example` to
`acquisition/.env`, fill in your credentials, and use
`python -m acquisition.cli` instead. That private file is loaded before the root
`.env`, without overriding existing shell variables. The repository
root `project.py` keeps its existing research/DCF commands; the ZIP intentionally
has the acquisition-specific `project.py` at its root.

## Engineering criteria from final_project.pdf page 8

- Entry point: `python project.py` runs all acquisition stages, conditional on
  WRDS access as acknowledged in the assignment.
- DRY: maintained source imports the production `research.config`, `market`,
  `compustat` and `sec` adapters. `python -m acquisition.build_package` bundles
  those exact files automatically. There is no separately maintained copied
  implementation. Changes to shared acquisition logic reach the next ZIP build.
- Doctests: every named bundled function contains executable examples.
  `python -m acquisition.verify` checks the acquisition and shared adapter
  examples offline, validates public request paths and tests cache-corruption
  detection. Database/network boundaries are mocked in examples.
- Style/readability: PEP 8, descriptive names, small shared operations and
  uppercase constants. Comments explain scope/assumptions; API docstrings
  explain interfaces and examples.
- Reproducibility: cache sidecars include source, retrieval time and SHA-256;
  a corrupt cache is rejected. The build uses deterministic ZIP metadata and
  includes checksums of bundled source. Existing valid caches are reused.

An acquisition-only package cannot regenerate report plots by itself. In the
full repository, `research joint-replay` checks frozen results and
`python -m analytics.build` recreates the report figures/tables. Selected PNG,
SVG and PDF figures are tracked under `reports/latest/`, with source-run and
file-hash manifests. No claim is made that redownloading mutable vendor feeds
will reproduce the original bytes. Reproduction of a saved result uses its
frozen inputs; acquisition of new inputs creates a new data vintage.

## Stages and scope

```sh
python project.py market
python project.py financials
python project.py external
python project.py sec
python project.py diagnostics
python project.py all --include-pilot --include-diagnostics
```

The financials/diagnostics stages require the full universe built by `market`.
Diagnostics include financial item-code checks, an Apple accounting review,
Markit schema/read samples/coverage aggregates, and the newer access-check
lexicon. They do not pull a full securities-lending panel. The active historical
lexicon remains the pinned June 2020 artifact.

Default `--sec-mode manifest` uses 10,500 recorded public URLs and relative
cache paths in `acquisition/sec_requests.json`. It includes earlier pilot and
diagnostic history. For a newly selected universe use `--sec-mode all-filings`:
this discovers all original 10-K/10-Q documents in the configured filing-date
window and can download more documents than the production financial screen
needs. The frozen request manifest does not adapt to changed dates.

The study is configured for 2021–2025 with a 2016 warmup. Some source SQL and
formation boundaries remain fixed at 2020-12-31; arbitrary earlier study starts
require adapting those boundaries. The package is a reproducible delivery of
this project, not a general historical-data service.

SEC requests are throttled and cached. The broader original SEC cache is about
30.4 GB uncompressed; allow enough disk space. Failures are written to
`acquisition_sec_status.json` and cause a nonzero exit; rerun to resume.

## Validation and source review

```sh
python -m acquisition.verify
# In the source repository with development dependencies:
python -m pytest tests --doctest-modules acquisition research dcf analytics diagnostics project.py workflow.py -q
python -m flake8 acquisition research
python -m acquisition.build_package
```

`pyproject.toml` and `uv.lock` pin the project environment. Shared modules
are bundled by file, so some unused financial helper definitions and legacy
transitive dependencies remain. No financial analysis executes during a pull.
Live redownload of the multi-gigabyte corpus is deliberately not part of offline
tests. Raw data and personal configuration must not be committed or uploaded.
