# DCF baseline and sufficiency assessment

The supplied lecture 10 notebook is sufficient to implement the course's
complete baseline DCF for a nonfinancial company. The repository now implements
that baseline as reusable modules and verifies concurrent calculations. It is
separate from the historical cash/accrual and dictionary-tone model now
implemented in `research/`; see [research methods](RESEARCH_METHODS.md).

## Source and preserved calculations

Sources are the unchanged `official_guidance/dcf_example/DCF-lecture-10.ipynb` and
`official_guidance/dcf_example/lecture_10_afa_solutions.pdf`.

The baseline computes mean historical financial-statement ratios to revenue,
mean year-over-year revenue growth, five forecast years, and:

```text
FCF = EBIT - tax provision + depreciation/amortization
      + working-capital cash-flow contribution + signed CAPEX

Cost of debt = absolute interest expense / book debt
WACC = market-equity weight * cost of equity
       + book-debt weight * cost of debt * (1 - 21%)

Terminal value = final forecast FCF * (1 + terminal growth)
                 / (WACC - terminal growth)
Enterprise value = discounted explicit FCF + discounted terminal value
Equity value = enterprise value - debt + cash and cash equivalents
Share price = equity value / actual shares outstanding
```

The lecture uses a 4% risk-free rate, 4% terminal growth, 252 trading days and
CAPM against `^GSPC`. The annual market premium retains the notebook's convention:
compound the arithmetic mean daily excess return over 252 days. These are
explicit course assumptions, not an assertion that they fit every company or
historical period. All monetary inputs are in USD units, shares in actual
shares, and rates in decimals. A later Compustat adapter must convert its
units explicitly; it cannot insert millions into dollar-based inputs.

## Modules

| Module | Responsibility |
| --- | --- |
| `models.py`, `validation.py` | Immutable company inputs, assumptions and validity checks |
| `yahoo.py` | Serial acquisition and normalization of current Yahoo inputs |
| `capital.py` | Date-aligned CAPM, cost of debt and WACC |
| `forecast.py` | Historical ratios, revenue and component-level cash flows |
| `valuation.py` | Terminal value, equity bridge and sensitivity grids |
| `batch.py` | Isolated process workers, deterministic ordering and company errors |
| `storage.py`, `cli.py` | Versioned input snapshots, command line and parent-only writes |
| `plots.py` | Sensitivity heatmaps with invalid scenarios visibly marked |

## Corrections and explicit policies

- All company state is passed as immutable data. There are no mutable globals
  for ticker, statements, ratios, debt or share counts.
- Stock and benchmark closes are aligned by date before computing returns.
  Missing quotes are not forward-filled; both affected daily intervals are
  excluded. Insufficient samples and a constant market series are rejected.
- Missing taxes are errors. The original notebook's zero-tax fallback is not
  used. Income, cash flow and balance sheet must share their latest annual
  date, and the retained history must contain consecutive, complete years.
- The historical CAPEX ratio is the general default. The notebook's year-one
  CAPEX of -30% of revenue, year-two recent mean and later historical mean
  are available only through `lecture_nvda`, explicitly restricted to NVDA.
- Debt-free companies need no interest expense and use equity-only WACC.
- WACC must exceed perpetual growth. Invalid sensitivity scenarios have no
  price and a recorded reason. They are not shown as infinite or zero values.
- Negative modeled equity remains visible as a diagnostic, matching the
  course arithmetic. It is not a trade recommendation or an executable price.
- The input source and retrieval time are saved. Current Yahoo financials,
  market capitalization and shares are explicitly labeled as unsuitable for
  reconstructing historical information availability.

## Two sensitivity definitions

`lecture_scaled` reproduces the notebook and slide 52: multiply baseline WACC
and revenue growth independently by 0.5 through 1.5 in steps of 0.1, giving an
11-by-11 grid.

`lecture_solution` follows the literal code on slide 60: WACC 5% through 15%
in one-percentage-point steps; revenue growth from baseline minus 0.25 through
baseline plus 0.25 in five-percentage-point steps. For baseline growth of 10%,
that is -15% through 35%. The preceding slide's wording can be read as a
relative +/-25%; the solution code implements +/-25 percentage points. The
research tone-to-growth mapping has not silently adopted either interpretation.

## Concurrency and reproducibility

`run_batch(..., workers=N)` uses Python's process pool with the portable
`spawn` start method. Each worker receives a complete immutable company
snapshot and calculates its CAPM, forecast, baseline value and sensitivity
grid. Results retain input order. An invalid company produces an error record
without contaminating another company's inputs or discarding valid results.
Duplicate task keys are rejected.

The parent downloads a shared benchmark/stock price panel once, then retrieves
statements serially with yfinance's own download threading disabled. Database
connections, HTTP clients and files are never shared with calculation workers.
Only the parent writes results. Default output directories use a unique run ID;
JSON writes use a temporary file and atomic replacement.

Invoke multiprocessing through the CLI or a Python script guarded by
`if __name__ == '__main__':`. For interactive use choose `workers=1` or call the
CLI. Multiprocessing has startup overhead; no speedup is claimed for small
batches. Independent companies run concurrently; the 121 cells within one
company are calculated in the same worker, avoiding nested pools.

## Validation evidence

Validation performed on 2026-11-27:

- All 58 collected unit/doctest checks pass; flake8 and the installed-package
  compatibility check pass.
- Executed the original supplied notebook with deterministic Yahoo-shaped
  inputs, intercepting downloads. The modular NVDA compatibility mode agrees
  with the original WACC, annual FCF, baseline share price and all 121 grid
  cells to relative tolerance `1e-12`.
- Checked an independent growing-perpetuity identity at 1-, 5- and 10-year
  forecast horizons to verify discount timing and the equity bridge.
- Tested missing taxes, mismatched fiscal years, zero debt, missing quotes,
  invalid terminal denominators, invalid scenarios and negative equity.
- Compared sequential and spawned-process results exactly, including mixed
  valid/invalid firms, ordering and input immutability.
- Replayed the saved live-run inputs offline and from a different working
  directory. Complete calculation results match the original live run.
- Completed a live NVDA/MSFT run using current Yahoo inputs, with 1,253 common
  CAPM return observations for each. Sequential and two-worker outputs match
  exactly. Both runs produced forecasts and full sensitivity matrices.
- The live NVDA example has mean historical revenue growth of about 101.8%,
  which this baseline extrapolates for all five forecast years. This exposes
  a substantive modeling limitation: successful calculation is not evidence
  that the resulting growth path or valuation is economically plausible.
- The original source files are unchanged. Downloaded inputs, figures and
  calculated valuations remain in ignored local output directories.

Saved lecture slide prices cannot be expected to match a new live download:
the original input snapshot was not supplied, and current Yahoo values change.
The controlled notebook-equivalence test checks the refactor against identical
inputs instead.

## Boundary between the lecture baseline and the research layer

The research layer now implements the following areas separately. This list
describes what the lecture baseline alone does not supply; it is not the
current project to-do list. Coverage limitations remain documented in the
research methods and each run's audit reports.

1. Study dates and historical S&P 500 sample/membership rules.
2. Financial, share-count, price and risk-input observations known at each
   filing timestamp. Current Yahoo data is suitable for the baseline example,
   not for this historical step. Compustat revisions need to be reconciled
   with original filings or a properly dated source.
3. An exact accrual/cash-earnings definition. The course already includes D&A
   and working-capital cash flows; the extension must avoid subtracting the
   same accrual or cash-flow adjustment twice and reconcile to unlevered FCF.
4. MD&A extraction, period pairing, new-sentence matching and dictionary tone.
   The baseline accepts a growth override, but does not compute a tone signal
   or invent a tone-to-growth mapping.
5. Quarterly-versus-annual conventions for 10-Q events, including cumulative
   cash-flow conversion and any trailing-year construction.
6. Treatment of banks and other businesses for which this operating-company
   DCF is unsuitable. Lecture 20 mentions a residual-income model for banks;
   that model is not supplied here and is not implemented.
7. Final tax, cash/investment, debt-like claim, share-class and execution
   conventions. The baseline preserves the course's simplified equity bridge
   and tax-provision forecast; those choices need an explicit research policy.

The baseline code and course sensitivity ranges are now available. No further
DCF notebook is needed; the historical extensions live in `research/`.

Implementation references:
[Python 3.11 process pools](https://docs.python.org/3.11/library/concurrent.futures.html#processpoolexecutor),
[yfinance download parameters](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html).
