# Acquisition package: page 8 code-delivery design

This package downloads the raw inputs for the current 2021–2025 project. It
contains code and request definitions, not downloaded observations, credentials,
model weights, DCF calculations or portfolio results.

## Run from the extracted ZIP

Install Python 3.11 and the pinned dependencies, then supply your own credentials:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python project.py --plan
python project.py
```

`python project.py` runs market/universe acquisition, Compustat PIT financials,
Treasury and dictionary downloads, then the recorded SEC request set. `--plan`
performs no network requests and requires no credentials. WRDS access still
requires an authorized personal account and may require Duo. Set
`WRDS_USERNAME` and a project/contact email in `SEC_USER_AGENT`; do not copy
anyone else's password or pgpass file. Relative `DATA_DIR` resolves against the
extracted package, not the shell working directory.

From the main repository, use `python -m acquisition.cli` instead. The repository
root `project.py` keeps its existing research/DCF commands; the ZIP intentionally
has the acquisition-specific `project.py` at its root.

## Engineering criteria from final_project.pdf page 8

- Entry point: `python project.py` runs all acquisition stages, conditional on
  WRDS access as acknowledged in the assignment.
- DRY: maintained source imports the production `research.config`, `market`,
  `compustat` and `sec` adapters. `python -m acquisition.build_package` bundles
  those exact files automatically. There is no separately maintained copied
  implementation. Changes to shared acquisition logic reach the next ZIP build.
- Doctests: acquisition-specific functions contain executable examples, with
  network/database calls mocked. `python -m acquisition.verify` runs these
  offline, validates all public request paths and checks cache-corruption
  detection. The older shared research adapters retain their existing test
  coverage; this acquisition delivery does not claim that every function in
  the entire research repository meets the assignment's doctest criterion.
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
python -m pytest tests acquisition --doctest-modules dcf project.py -q
python -m flake8 acquisition research
python -m acquisition.build_package
```

`requirements.txt` is the existing pinned project environment. Shared modules
are bundled by file, so some unused financial helper definitions and legacy
transitive dependencies remain. No financial analysis executes during a pull.
Live redownload of the multi-gigabyte corpus is deliberately not part of offline
tests. Raw data and personal configuration must not be committed or uploaded.
