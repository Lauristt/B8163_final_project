# Engineering specification

Updated 2026-11-27. Current stage: repository setup and data-access validation.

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

## Implementation sequence after setup

1. Freeze sample dates and the historical S&P 500 membership/sampling rule.
2. Build valid-date CIK/GVKEY/PERMNO links and an inclusion/exclusion ledger.
3. Retrieve original filings with accession and public acceptance timestamp.
4. Extract 10-K Item 7 and 10-Q Part I Item 2, separating actual report text
   from tables of contents, tables, exhibits and repeated headers.
5. Pair reporting periods and identify new sentences using a frozen,
   inspectable comparison rule. Preserve current/prior sentence offsets.
6. Count dictionary words and compute the approved tone/change measure.
7. Reconcile contemporaneously available financial inputs, derive accruals
   and cash earnings, then apply the approved DCF growth adjustment.
8. Evaluate incremental contribution against the unadjusted DCF and suitable
   controls, using only information available at the decision timestamp.

These stages are planned, not implemented by the setup task.

## Data contracts

| Input | Candidate source | Required treatment |
| --- | --- | --- |
| S&P 500 membership | `crsp.dsp500list` | Use membership start/end dates; avoid a present-day constituent list for a historical sample. |
| Identities and links | `crsp.dsenames`, `crsp.ccmxpf_linktable`, `comp.company` | Respect link dates and types; audit issuer/class ambiguity and CIK history. |
| Annual financials | `comp.funda` and original SEC filing/XBRL | Retain accession, public timestamp, period and units; current Compustat values can reflect later revisions. |
| Quarterly financials | `comp.fundq` and original SEC filing/XBRL | Distinguish quarter flows from cumulative year-to-date values; difference YTD cash flows only within the same fiscal year and compatible filing versions. |
| Filings and timestamps | SEC submissions/Archives; `wrdssec.dforms` | Retain original bytes and hashes; distinguish filing dates from full public acceptance timestamps. |
| Dictionary | Official Loughran-McDonald master CSV | Pin version and hash. Positive category values indicate included words; negative values flag removal. No BERT substitution. |
| Prices, returns, corporate actions | `crsp.dsf`, `crsp.dsedelist` | Audit executable prices, splits, dividends and delistings using the selected data format. |
| Risk-free series | `ff.factors_daily` | Specify units and timing before use. |

Full sentence-level MD&A is required. Precomputed whole-document sentiment or
bag-of-words counts cannot establish which sentences are new.
The setup's dictionary validation counts current active memberships; it does
not reconstruct historical dictionary editions or compute a strategy signal.

Raw downloads and intermediate outputs stay in ignored local directories.
Provenance records should contain source, accession/version, retrieval time,
content hash and relevant units, without passwords or user-specific paths.
The code resolves paths relative to the checkout and reads personal settings
from environment variables or the ignored `.env` file.

## Choices to settle before analysis

- Study dates, historical membership convention and sample size. Do not import
  the prior draft's Nasdaq themes or 2021-2025 dates automatically.
- Definition of previous reporting period: sequential quarters, same fiscal
  quarter a year earlier, annual-to-annual, or a documented combination.
- Sentence segmentation, matching normalization and the definition of new
  text. Decide how to handle no new sentences, negation and short sections.
- Tone formula and denominator, and the definition of tone change. Preserve
  positive/negative counts and text length; do not reuse probability thresholds.
- Dictionary vintage: the accessible 1993-2025 release was published in 2026.
  Decide whether to use an earlier archived edition or clearly label use of
  this edition in a retrospective study; word-category year flags alone are
  not a complete reconstruction of past editions.
- Exact accrual and cash-earnings formulas, plus quarter/YTD and annualization
  conventions. Do not assume that a missing input is zero.
- The course baseline DCF implementation and its growth sensitivity range,
  then the bounded mapping from tone changes to growth.
- Decision/execution timing, holding period, costs and comparison portfolios.

The supplied lecture 20 notebook merges previously computed model outputs.
The underlying quantitative DCF and text-extraction lecture code, if available,
would help preserve the course baseline for the next implementation stage.

## Validation boundary

Access checks are small probes. Success does not prove complete coverage across
the future sample, reliable MD&A extraction, historical data availability, or
absence of look-ahead bias. No universe, DCF valuation, tone signal, trade or
strategy return has been computed in this stage.

References: [WRDS Python SDK](https://github.com/wharton/wrds),
[official dictionary](https://sraf.nd.edu/loughranmcdonald-master-dictionary/),
[SEC data APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces).
