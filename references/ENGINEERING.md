# Engineering specification

The active portfolio is now the [independent joint-signal strategy](JOINT_SIGNAL_PORTFOLIO.md), with configurable 75/25 capital weights and no tone-to-growth adjustment. Earlier four-variant selection and growth settings below describe the archived experiment.

Updated 2026-11-28. Current stage: historical research implementation with
validated SEC runs and a production WRDS point-in-time bridge. See the
[WRDS rebuild](WRDS_REBUILD.md) and earlier
[implementation status](IMPLEMENTATION_STATUS.md) for coverage and results,
and [research methods](RESEARCH_METHODS.md) for the approved
settings, implemented commands and financial-adapter assumptions.

## Authority and scope

The official course guidance governs deliverables. The active research design
is `official_guidance/Final Project Proposal - Group 2.docx`, together with the
explicit instruction to use dictionary tone only. The earlier
`proposal_subject_to_edit/FinBERT_DCF_Backtest_V1.md` is historical reference;
its universe, dates, thresholds, model and trading rules are not active defaults.

The current proposal requires:

1. Recent S&P 500 filings, with a historical membership rule to be specified.
2. MD&A from original 10-Ks and 10-Qs.
3. Loughran-McDonald financial dictionary tone, focusing on sentences new
   relative to the previous reporting period.
4. A Sloan-motivated cash-earnings/accruals extension to DCF.
5. Tone changes moving the DCF revenue-growth assumption within the course's
   sensitivity range.

There are no transformer models, Hugging Face dependencies, downloaded model
weights, FinBERT scores or inherited FinBERT thresholds in the active setup.

## Implemented research sequence

1. Freeze sample dates and the historical S&P 500 membership/sampling rule.
2. Build valid-date CIK/GVKEY/PERMNO links and an inclusion/exclusion ledger.
3. Retrieve original filings with accession and public acceptance timestamp.
4. Extract 10-K Item 7 and 10-Q Part I Item 2, with explicit boundary checks
   and heuristic filtering of numerical tables and repeated headers.
5. Pair reporting periods and identify new sentences using a frozen,
   inspectable comparison rule. Preserve current/prior sentence offsets.
6. Count dictionary words and compute the approved tone/change measure.
7. Reconcile contemporaneously available financial inputs, derive accruals
   and cash earnings, then apply the approved DCF growth adjustment.
8. Evaluate incremental contribution against the unadjusted DCF and suitable
   controls, using only information available at the decision timestamp.

These stages now run through `python project.py research`. The lecture 10
baseline remains separately implemented in `dcf/`, with notebook-equivalence
tests and sequential/parallel agreement. See
[DCF baseline](DCF_BASELINE.md) for its scope and limitations.

## Data contracts

| Input | Implemented source | Required treatment |
| --- | --- | --- |
| S&P 500 membership | `crsp_m_indexes.dsp500list_v2` | Use membership start/end dates; avoid a present-day constituent list for a historical sample. |
| Identities and links | `crsp_m_stock.stocknames_v2`, `crsp.ccmxpf_linktable`, `comp.company`, `comp.co_hgic` | Respect link, security and sector dates; audit issuer/class ambiguity and CIK history. |
| Annual financials | `comp_snapshot.wrds_csa_pit` plus dated SEC fallbacks | Require effective finalized USD versions; reconcile operating leases, DPC, cash and claims; retain field provenance. |
| Quarterly financials | `comp_snapshot.wrds_csq_pit` plus dated SEC fallbacks | Apply the same timing/accounting rules; use compatible current/prior YTD revenue for TTM. Cash margins use completed annual history. |
| Filings and timestamps | SEC submissions/Archives | Retain original bytes and hashes; distinguish filing dates from full public acceptance timestamps. |
| Dictionary | LM.csv from the verified June 2020 distribution artifact | Pin archive and CSV hashes. Positive category values indicate included words; negative values flag removal. No BERT substitution. |
| Prices, returns, corporate actions | `crsp_m_stock.dsf_v2` | Preserve CIZ terminal rows and count delisting payoffs once; check executable prices, splits and dividends. |
| Risk-free series | `ff.factors_daily` and FRED DGS10 | Daily cash returns use decimals; the discount-rate yield is converted from percent and lagged one observation. |

Full sentence-level MD&A is required. Precomputed whole-document sentiment or
bag-of-words counts cannot establish which sentences are new.
The separate setup check validates the official 2025 dictionary. Historical
research uses the pre-sample artifact and computes its own new-text signals.

Raw downloads and intermediate outputs stay in ignored local directories.
Provenance records should contain source, accession/version, retrieval time,
content hash and relevant units, without passwords or user-specific paths.
The code resolves paths relative to the checkout and reads personal settings
from environment variables or the ignored `.env` file.

## Frozen choices and remaining quality limits

The six research decisions are approved and pinned in `config/project.toml`.
The pre-2021 dictionary is now a verified June 2020 distribution artifact.
See [research methods](RESEARCH_METHODS.md) for every exact setting:

- 2021–2025, with a predeclared 2024–2025 evaluation split; historical index
  membership for the full sample and a seeded 50-company pilot cohort.
- Annual-to-annual and same-fiscal-quarter comparisons; normalized exact
  sentence matching, with insufficient new text marked missing.
- `(positive - negative) / all new-text words`, compared with the prior
  comparable period's new-text tone. Whole-section diagnostics are retained.
- A verified pre-2021 dictionary snapshot; the official 2025 release remains
  available for retrospective robustness work.
- CFO-based FCFF with interest added after tax and CAPEX deducted once;
  three annual cash margins and compatible YTD revenue for quarterly events.
- A growth adjustment capped at +/-2.5 percentage points; monthly long-only
  portfolios, delayed close execution, explicit costs and matched controls.

No further DCF notebook is needed. Remaining research-quality limitations
include standard-tag financial coverage, manual MD&A-boundary auditing,
the balance-sheet working-capital approximation, book values of non-common
claims and sensitivity of conclusions to model assumptions. They are recorded
in each run manifest and coverage report.

## Validation boundary

The current WRDS rebuild produces 15,455 valid company-month valuations
across 386 issuers, from 15,490 input tasks, with exact sequential/parallel
agreement and offline replay. Monthly eligibility is 235–308 (median 252.5).
The same 22,657 universe keys are retained. The source and extraction changes,
full funnel, model-sensitivity audit and results are in
[WRDS rebuild](WRDS_REBUILD.md).

Access checks alone do not establish sample coverage. The implemented pilot
now computes historical tone, four DCF variants, orders, trades and daily
portfolio returns. Its corrected extraction run produced 305 issuer/date
valuations with exact sequential/parallel agreement and offline replay.
After the earlier SEC coverage repair, that saved run produced 4,145 valid monthly
valuations across 124 issuers, from 4,151 input tasks, with exact
sequential/parallel agreement and offline replay. This is up from 2,799
valuations across 92 issuers; every previously valid observation remains
valid. The 446-security universe and economic settings are unchanged.
Monthly common eligibility ranges from 57 to 80 companies, with median 69.5.
The expanded codebase passes 124 tests, including filing availability,
future-restatement exclusion, YTD conversion, split invariance, execution
timing, two-sided costs and delisting accounting. Coverage and scientific
conclusions must be assessed from the run-specific audit reports.

References: [WRDS Python SDK](https://github.com/wharton/wrds),
[official dictionary](https://sraf.nd.edu/loughranmcdonald-master-dictionary/),
[SEC data APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces).
