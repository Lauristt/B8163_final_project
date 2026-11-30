# Historical research implementation

The active portfolio is now the [independent joint-signal strategy](JOINT_SIGNAL_PORTFOLIO.md), with configurable 75/25 capital weights and no tone-to-growth adjustment. Earlier four-variant selection and growth settings below describe the archived experiment.

The approved specification is pinned in `config/project.toml`. These settings
were chosen before inspecting portfolio performance. The exact lecture DCF in
`dcf/` remains separately reproducible; `research/` implements the historical
adapters and research extensions.

## Run

```sh
python project.py research run --scope pilot --financial-source sec --workers 2 --verify-concurrency --plot
```

Stages can also be resumed separately:

```sh
python project.py research market --scope full
python project.py research financials --scope full
python project.py research prepare --scope full
python project.py research backtest --scope full --workers 2 --verify-concurrency --plot
```

`--offline` requires cached inputs and makes no network requests. `prepare
--limit N` is a diagnostic acquisition option, not a smaller backtest disguised
as the full sample. Each backtest writes a new run directory. Raw licensed
data, SEC documents, dictionaries and output remain ignored by Git. Each
collaborator uses their own WRDS credentials and SEC contact identity.

Prepared SEC data are versioned under `prepared/<preparation_hash>/` inside
the configured research data directory. A parser or mapping change creates a
new preparation version; old run inputs remain intact. The run manifest names
its preparation directory. Compare coverage with:

```sh
python -m diagnostics.coverage_comparison --before outputs/research/full-final --after outputs/research/full-repaired
```

## Universe and timing

- Evaluate 2021–2025; retrieve history from 2016. Development is 2021–2023;
  the predeclared chronological evaluation window is 2024–2025. Numerical
  settings were not fitted to returns, but pilot charts were viewed during
  implementation QA before extraction fixes were complete. Consequently,
  this window is not a pristine unseen holdout or a live test.
- The pilot is a fixed 50-issuer cohort, proportionally sampled by historical
  GICS sector from 2020-12-31 membership, using NumPy seed 42. Sector quotas
  use the largest-remainder method, with stable security ordering.
- The full run uses historical S&P 500 membership at each month-end.
  The pilot retains former index members, so it is explicitly a cohort study.
- Require US-incorporated common-equity issuers, valid-date CCM links and
  historical GICS. Exclude financials and real estate. Ambiguous mappings
  are not resolved by picking a convenient current ticker.
- Resolve SEC CIKs using `wrdssec.wciklink_gvkey` and its dated link intervals,
  with SEC history beginning by the decision date. Prefer CCM, then Compustat
  Security, Compustat Company and Capital IQ; reject conflicts at the best
  available priority. Retain valid links and explicitly labeled name-mismatch
  links, with source and description in the audit output. A last-observed SEC
  filing date is not treated as the issuer's termination date. Current
  `comp.company.cik` is not a historical identifier. Distinct CIK counts can
  exceed issuer counts; use GVKEY for issuer-level coverage comparisons.
- Filings must be original 10-K or 10-Q events. Two complete trading sessions
  after the filing's Eastern calendar date must elapse by the decision close.
  A conservative end-of-day timestamp is used if only a filing date exists.
- Decisions use month-end information; orders execute at the following
  trading day's close. That day's return belongs to the old holdings.

## Market data

The legacy CRSP stock and index series stop in December 2024. The pipeline
uses `crsp_m_stock.dsf_v2`, `wrds_dailyindexret_query`, `stocknames_v2` and
`crsp_m_indexes.dsp500list_v2` throughout the research window.

CIZ total returns already carry terminal delisting observations. Those rows
must be retained even when trading status is no longer active. No legacy
`DLRET` is appended. A nonmissing final value is marked to cash on the
vendor's terminal-return date; missing held returns stop the run rather than
being replaced by zero. Executable prices require a closing trade, active
trading status and regular-way trading. Bid/ask averages are not fill prices.

CRSP shares are in thousands; SEC facts use their reported units, with USD
and actual shares required here. Share splits use the ratio of cumulative
share factors between the SEC cover-page share date and the decision date.
SEC/CRSP share counts differing by more than 25% require review.

SPY total returns provide the investable S&P 500 benchmark and beta benchmark.
The cash return is WRDS `ff.factors_daily.rf`, which is already a decimal.
The discount-rate risk-free input is FRED DGS10, converted from percent to
decimal and lagged one observation. Beta uses at most 60 complete monthly
observations, with at least 36 required. Partial months and missing returns
are not forward-filled. The assumed equity premium is 5%.

## Dictionary and new text

The main dictionary is the LM.csv artifact bundled in the `pysentiment2`
0.1.1 wheel uploaded to PyPI on 2020-06-02. Both the archive and extracted CSV
are pinned by SHA-256. This proves the chosen word list predates the test
period; it does not assert an unverified original publisher edition year.
The dictionary contains 354 positive and 2,355 negative active entries.

Only the CSV is read. The package is neither installed nor imported, and its
stemming, stopword removal and alternative polarity formula are not used.
The official 1993–2025 dictionary remains a separate local robustness input.

Original filing HTML is bounded by MD&A item headings and following item
headings. Complete end-heading lines prevent page-break cross-references from
ending a section early. Scripts, styles and hidden inline-XBRL content are removed.
A numeric-density heuristic removes numerical tables while retaining
narrative layout tables; mixed tables and some page headers can remain.
Small item-heading tables are protected from numerical-table removal; inline
spans are joined without inserting spaces inside words. A fallback requires
complete standalone MD&A and following section headings. Reordered risk
factors and management/auditor reports also stop this fallback. Multiple
disjoint standalone MD&A sections require review, rather than automatically
combining different registrants' narratives.
Unsupported boundaries produce explicit exclusions. Extracted text, hashes,
sentence offsets and matched prior offsets are retained for inspection.
Manual boundary checks do not establish that every table or header was
removed, so the extraction audit remains part of interpreting the results.

Pair annual reports with the prior annual report and quarterly reports with
the same fiscal quarter a year earlier. Allow 330–400 days for fiscal-calendar
variation. Sentence matching normalizes Unicode, whitespace and case,
preserves numbers/negation and uses exact matches. Repeated identical
sentences within a section count once. There is no automatic negation flip.

New-text tone is `(positive - negative) / all new-text words`; words are
alphabetic tokens, matched to complete dictionary entries. Require at least
100 words and five new sentences. Inadequate text is missing, not zero.
Tone change compares current new-text tone with the previous comparable
period's new-text tone, requiring three comparable reports.

## Financial inputs and valuation

The current default is finalized Compustat Snapshot point-in-time annual and
quarterly data, with dated SEC field fallbacks and complete SEC snapshots when
the vendor route fails. The [WRDS rebuild](WRDS_REBUILD.md) specifies the
effective-date/finalization checks, cash-flow D&A, operating-lease debt
reconciliation, cash concepts, claims and units. The earlier SEC-only adapter
remains available through `--financial-source sec`; its rules are below.

SEC companyfacts is filtered by original accessions and their public
acceptance timestamps. Facts filed after the event are unavailable, including
later restatements of an earlier period. Each selected value retains its tag,
period, accession, unit and filing date. Conflicting contexts and missing
required tags fail rather than being imputed. Only entity-wide standard
US-GAAP facts are covered by the initial adapter; custom-tag coverage is a
substantive sample limitation.

The coverage repair corrects the case-sensitive
`InterestExpenseNonoperating` concept. Where an aggregate is unavailable,
explicit depreciation plus intangible amortization, or continuing plus
discontinued operating cash flow, can reconstruct it only for the same
accession and period. Missing components do not become zero; ambiguous
aggregate facts do not fall through to a substitute. Reported total debt
plus current debt can supply the debt bridge without a redundant noncurrent
tag. Narrow issuer/date mappings in `research/financial_rules.py` retain
original-filing evidence for Adobe's noncurrent `LongTermDebt` and Costco's
FY2021–2022 bank borrowings. These mappings substitute concepts, not values.
Debt-only interest is not silently treated as total interest; custom
depreciation amounts that also contain impairments or other adjustments are
not treated as pure D&A. Financial diagnostics record overlapping missing
core requirements in addition to the first exclusion reason.

Use three completed fiscal years of operating ratios and four annual revenue
endpoints for the three-year CAGR. A 10-Q updates revenue using
`last fiscal year + current YTD - prior comparable YTD`; never multiply the
latest quarter by four. The three-year normalized cash margin updates with
annual history rather than treating seasonal quarterly cash flow as annual.

The historical baseline forecasts the mean component/revenue ratios:

```
FCFF = EBIT * (1 - 21%) + D&A + working-capital cash contribution - CAPEX
Operating NWC = current assets - cash - current liabilities + current debt
Working-capital cash contribution = prior NWC - current NWC
```

This balance-sheet NWC adapter is an explicit research adaptation where the
lecture's Yahoo cash-flow aggregate is unavailable. It can differ because
of acquisitions, classifications and noncash balance-sheet changes. It is
not claimed to reproduce the original lecture inputs exactly.

The cash model forecasts the median of three annual `FCFF / revenue` ratios:

```
Cash FCFF = CFO + interest expense * (1 - 21%) - CAPEX
Accrual diagnostic = (net income - CFO) / average total assets
```

Do not subtract NWC changes or add D&A again to CFO-based FCFF. This comparison
tests cash-based forecasting and normalization together; it does not isolate
a structural accrual-persistence coefficient or exactly replicate Sloan.

Both models use a five-year forecast. Initial growth is the three-year annual
revenue CAGR clipped to [-5%, 20%]. Tone adds `clip(5 * tone_change,
-2.5%, 2.5%)`, followed by the same growth bounds. Annual growth fades linearly
to 2.5% in year five. Terminal growth is 2.5%; WACC must exceed it.

WACC combines CAPM equity cost and annual interest expense divided by average
beginning/end debt, with a 21% tax shield. Decision-date equity capitalization
uses the split-adjusted known share count. The equity bridge subtracts debt,
adds cash and equivalents, and separately subtracts disclosed preferred and
minority claims at carrying value. Short-term investments are excluded. These
are explicit approximations, not estimated fair values of those claims.
Only the supported standard claim tags are identified: their absence means
no separately identified claim is deducted, not proof that no claim exists.
Custom-tag or otherwise undiscovered claims require a broader filing audit.
The WRDS bridge first uses total vendor preferred/NCI claims; the same
disclosed-claims limitation applies where both vendor totals and dated SEC
facts are unavailable.

## Portfolios and outputs

Four variants share the same complete-data observations: baseline, cash,
tone and combined. Rank by DCF upside. Select up to ten names above 15% upside,
at 10% each, with at most three per sector. Unused slots remain cash. There
is no leverage or shorting. Rebalance monthly and charge 10 bps per side;
repeat at 25 bps. Transaction costs are solved against post-cost capital so
fees do not create a negative cash balance.

Comparators are SPY total returns, monthly equal-weight common-eligible
issuers, and diagnostic SPY/cash blends using each strategy's prior-day
exposure. The blends do not charge the strategy's stock-selection costs.

Run artifacts include frozen valuation inputs, four sets of forecasts,
coverage/exclusion records, orders, trades, daily returns, costs, full-period
and holdout metrics, assumptions, provenance and PNG/SVG figures. The figures
show net wealth, drawdown, cash exposure, turnover and benchmark comparisons.
One realized historical path does not establish statistical significance.

The [saved-run model audit](WRDS_COVERAGE_AND_MODEL_AUDIT.md) finds 97.12%
baseline/tone holding-month overlap in the original run and 96.07% after the
SEC coverage repair. The tone-minus-baseline cumulative return gap changes
from +6.43 to −3.76 percentage points. These highly overlapping portfolios
do not establish a robust incremental tone signal. The audit also documents
terminal-value concentration, low discount-rate spreads and raw-beta
sensitivity; no new economic guardrails have yet been adopted.

The subsequent [WRDS rebuild](WRDS_REBUILD.md) expands fully eligible coverage
to 386 issuers and 15,455 company-months. Baseline/tone overlap remains 96.5%,
and selected median baseline upside rises to 778.4%. Broader source coverage
has not established economically reliable DCF ranks or an incremental tone
effect. A short portfolio remains a separate research extension requiring
valuation, borrow-data and accounting work.

## Primary implementation references

- [SEC submissions and XBRL APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
- [Pre-sample package publication record](https://pypi.org/project/pysentiment2/0.1.1/)
- [Original dictionary publisher](https://sraf.nd.edu/loughranmcdonald-master-dictionary/)
- [CFA Institute FCFF definitions](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/free-cash-flow-valuation)
- [CRSP CIZ guide](https://indexes.morningstar.com/docs/guide/crsp-us-stock-databases-guide-for-flat-file-format-2-0?isRdp=true)
- [FRED 10-year Treasury series](https://fred.stlouisfed.org/series/DGS10)
