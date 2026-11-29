# WRDS financial coverage and DCF audit

Inspected 2026-11-28. This is a financial-input completeness preflight and an
audit of saved portfolios. The production financial adapter, DCF formulas,
economic settings and saved portfolio results have not been replaced.

## Data acquired and access verified

The configured private WRDS credentials successfully read Compustat annual
and quarterly fundamentals, Compustat Snapshot point-in-time annual and
quarterly records, and Worldscope annual fundamentals. Seeing a library in
the catalog alone is not evidence of table access; a separate historical
Compustat table did not pass its read test. Capital IQ metadata/capital
structure tables were visible, but a broad Capital IQ financial-statements
subscription was not established.

The selected source is `comp_snapshot.wrds_csa_pit` and
`comp_snapshot.wrds_csq_pit`. The local download contains 11,984 annual
vintages and 38,344 quarterly vintages for all 444 screened GVKEYs, covering
the 2016–2025 history required by the existing experiment. These counts are
vendor versions, not distinct fiscal periods. Selected missing-value data
codes were also downloaded from the corresponding `_dc` tables. No data
code or missing numeric item was converted to zero.

Compustat Snapshot is preferable here to a download of today's ordinary
`funda`/`fundq`: the latter alone would not establish which historical
revision was available at a portfolio decision. Worldscope access therefore
does not automatically justify using its current data in this backtest.

## Coverage result

The screened universe contains 444 stable companies, with 443 having an
eligible SEC filing at least once. Counts below use the same monthly
membership keys as the saved repaired run; a company need only pass once to
enter the company column.

| Financial source/check | Companies | Company-months | Monthly range |
| --- | ---: | ---: | ---: |
| Existing SEC financial adapter | 127 | 4,253 | 58–83 |
| Compustat PIT, cash field CH, no SEC fallback | 403 | 19,015 | 287–342 |
| Compustat PIT with explicit dated SEC field fallbacks | 416 | 19,961 | 313–351 |
| Above, retaining previously complete SEC snapshots | 416 | 20,080 | 320–352 |

All 4,253 previously complete financial observations are retained. The union
adds 15,827 observations and 289 companies. Its company coverage is 416/443
(93.9%) of those with eligible filings, and its monthly coverage is
20,080/22,648 (88.7%). This does **not** mean 416 companies already produce
valid DCFs or tone portfolios. The source has not yet been integrated into
production preparation or backtesting.

The exploratory CH/CHE-only probe preceded the final checks and is preserved
as `probe.json`. Its preliminary 19,039 CH observations should not be quoted
as the final 19,015: the final audit also checks filing availability, numeric
signs and the required periods. CHE is never a fallback in the final test.

## Exact completeness procedure

1. Keep the existing screened company and formation-date keys.
2. Set the vendor/fallback cutoff to two trading sessions before formation.
   Select only records whose inclusive `pitdate1`–`pitdate2` interval covers
   that cutoff, and whose financial period ends no later than the cutoff.
3. Require four consecutive annual endpoints, 330–400 days apart. Four
   revenue/balance-sheet endpoints supply a three-year CAGR and three annual
   FCFF histories, including changes in working capital and average debt.
4. Require SALE, AT, ACT, LCT, CH, DLC and DLTT at the four endpoints, plus
   OIADP, NI, TXT, OANCF, CAPX, DP and XINT in the latest three annual periods.
   These preserve the current adapter's required diagnostics as well as the
   actual DCF inputs. NI, TXT and AT remain required in this audit even though
   the valuation's fixed-tax FCFF does not use all of them directly.
5. Select the latest quarterly period, require cash/current debt/long-term
   debt/common shares, and reject periods more than 190 days old. A missing
   quarter-end balance can use an available annual value only for that same
   period. A partial new quarter is not silently replaced by an older one.
6. Where necessary, require matching current/prior fiscal-year YTD sales and
   the correct last annual base for TTM revenue. Reject ambiguous current
   periods, incompatible fiscal histories, non-USD records and invalid signs.
7. For a missing supported field, try an actual SEC fact available by the
   same cutoff. Use the existing explicit tag/component rules, preserve the
   accession, and require the same fiscal endpoint. Because Compustat
   normalizes 52/53-week endpoints to month-end, the unique closest SEC
   endpoint within seven days is allowed. Ambiguous matches fail.
8. Retain existing complete SEC financial snapshots where the vendor route
   fails. Report this union separately from vendor-only coverage.

Vendor amounts and common shares are reported in millions. SEC fallback
amounts are explicitly divided by one million for this preflight. The audit
does not yet construct production per-share valuations from these records.

CH and CHE are not synonyms. S&P's guide defines CH as cash, including cash
equivalents under the cash-flow-statement convention; CHE additionally
includes short-term investments and other items. This audit uses CH and
only explicit SEC cash-and-equivalents facts as its cash fallback. A stricter
diagnostic requiring the exact SEC cash concept everywhere passes only
387 companies / 16,043 company-months. This demonstrates why substituting
sources still needs accounting reconciliation, even when fields are present.

The final evidence audit checks 1,222,506 used vendor field observations and
3,511 SEC fallback observations against availability constraints. These
counts include attempted snapshots with another missing field, not only
complete ones.

## Remaining company-level gaps

The following mutually exclusive diagnostic groups describe the 28 screened
companies never complete in the combined test. AMTM has no eligible filing
in its two screened months, leaving 27 financial gaps among the 443 issuers
with an eligible filing. Several companies have additional overlapping gaps.

| Primary unresolved issue | Count | Tickers |
| --- | ---: | --- |
| Separate interest expense unavailable through current mappings | 11 | RHI, WSM, DASH, POOL, FFIV, ALGN, CMG, IPGP, LULU, ULTA, EPAM |
| Current assets/current liabilities unavailable | 8 | DE, LEN, PCAR, PHM, TXT, NVR, DHI, WU |
| Incomplete standalone annual history / filing availability | 7 | VNT, SOLV, GEV, AMTM, SNDK, SOLS, Q |
| Current debt unavailable in the relevant latest quarter | 2 | APP, CXO |

These are observed field/history gaps, not a claim that the companies never
disclose the information. Interest footnotes and explicit debt components
can still repair some. Unclassified balance sheets need an economically
justified working-capital method. New standalone companies need defensible
carve-out histories or a different history requirement. Neither missing
interest nor missing debt proves the value is zero.

Examples of restored monthly financial observations: MSFT 58/60, WMT 55/60,
IBM 60/60, COST 44/60, ADSK 9/60 and LHX 22/60; all were 0/60 in the existing
monthly SEC financial check. LHX also illustrates why duplicates in an
irrelevant old fiscal quarter should not invalidate an unambiguous current
period, while needed-period ambiguity must still fail.

## DCF ranking and tone findings

The friend's figures describe `full-final`, not the newer `full-repaired`
portfolio. The audit reproduces the old figures and measures the new run.
Percentiles below are over company-month valuations/holding-months, not
independent firms.

| Diagnostic | Original | Repaired |
| --- | ---: | ---: |
| Valid company-month valuations | 2,799 | 4,145 |
| Baseline median upside, all | −24.7% | −30.1% |
| Baseline 5th-percentile upside, all | −403.1% | −400.8% |
| Maximum baseline upside | +1,584.1% | +1,584.1% |
| Selected baseline median upside | +211.4% | +236.9% |
| Selected baseline 90th-percentile upside | +602.9% | +599.8% |
| Selected median beta / all median beta | 0.720 / 0.938 | 0.689 / 0.955 |
| Selected median terminal PV / enterprise value | 86.0% | 86.5% |
| WACC range | 2.56%–13.22% | 2.56%–15.27% |
| WACC minus g below two percentage points | 12.29% | 9.26% |
| Beta below 0.3 | 3.72% | 2.75% |
| Baseline FCFF margin, 1st–99th percentiles | −19.3%–35.6% | −18.9%–37.8% |
| Valuations hitting the tone-growth cap | 30.83% | 27.86% |

Six tasks fail WACC > g in each run. Other finite outputs, including negative
enterprise/equity values, are currently labeled numerically valid. An upside
below −100% reflects a negative model equity value, not an attainable stock
loss. Such names fail the positive-upside portfolio cutoff but should have
an explicit economic-validity diagnostic in a revised model.

The code estimates raw historical beta without shrinkage, uses no minimum
WACC–g spread beyond positivity, and carries the historical FCFF/revenue
margin through the terminal period. The three-year working-capital average
can therefore propagate temporary releases into long-run cash flow. Ranking
the ten highest estimates amplifies estimation error in those assumptions.

This is a substantive fragility finding, not proof that every large upside
is an error, that a low beta is necessarily wrong, or that it caused more
underperformance than coverage. The previously repaired coverage changed
baseline return from 11.75% to 42.53% with the economic specification fixed.
Controlled sensitivity/ablation work is needed to attribute performance.
The friend's 2020 regime row is one formation date (2020-12-31), not a full
year of portfolio returns.

| Actual baseline/tone orders | Original | Repaired |
| --- | ---: | ---: |
| Baseline holding-months | 555 | 585 |
| Tone holding-months | 557 | 583 |
| Common holding-months | 539 (97.12% of baseline) | 562 (96.07%) |
| Baseline-only / tone-only holding-months | 16 / 18 | 23 / 21 |
| Identical monthly portfolios | 45/60 | 38/60 |
| Baseline cumulative return | 11.75% | 42.53% |
| Tone cumulative return | 18.19% | 38.77% |
| Tone minus baseline, percentage points | +6.43 | −3.76 |

The tone mapping is sometimes large, but usually does not change the
selected names. The portfolios are highly overlapping and the positive
tone return gap does not survive the already completed coverage repair.
This does not demonstrate statistical noise by itself. A few distinct
positions, different cash slots and subsequent compounding can matter;
holding-months are dependent observations. Paired monthly active-return
analysis, dependence-aware inference and leave-one-name/year-out checks
would be appropriate before claiming a tone signal. No significance claim
or causal attribution is supported by this audit alone.

## Recommended next sequence

1. Finish the accounting reconciliation of PIT/SEC cash, interest, debt and
   lease treatment, plus shares and non-common claims. Preserve source
   versions and an explicit source priority; do not optimize source choice
   using subsequent returns.
2. Integrate the reconciled financial adapter separately from MD&A scoring.
   Fetch/score the newly reachable issuers' comparable filing histories.
   Apply the existing dated identity, share, price, beta and execution
   checks, and publish a fresh complete retention funnel.
3. Preserve the original DCF as the lecture benchmark. Define a separately
   versioned robust DCF before viewing its results: normalize operating
   margins and reinvestment, tie terminal reinvestment to sustainable growth
   and ROIC, estimate a more stable beta, and report discount-rate/growth
   sensitivity and economic-validity flags. Arbitrarily capping upside or
   raising WACC until performance improves is not a defensible solution.
4. Reassess the tone experiment on a matched common universe, explicitly
   reporting portfolio overlap, active return concentration and uncertainty.
   Previously inspected evaluation years cannot be relabeled an untouched
   holdout for these new choices.

Updating cash flows, debt, shares, forecasts and discount rates when new
public information arrives is normal valuation practice. Changing the
economic model is justified when the business or measurement warrants it;
merely obtaining a different database does not require changing the model.
For historical research, each update must use only information then known,
and model-design changes need a new documented specification.

## Code and reproducibility

- `research/compustat.py`: portable WRDS PIT acquisition, interval selection
  and financial-completeness checks.
- `diagnostics/compustat_coverage.py`: dated SEC fallbacks, original-SEC
  retention, field-level evidence and exclusion reporting.
- `diagnostics/valuation_sensitivity.py`: saved valuation distributions and
  actual order overlap; does not reconstruct trades with new assumptions.
- `tests/test_compustat.py`: effective-date boundaries, future revisions,
  period matching, units, missingness, source fallback and invalid inputs.

From the repository root, after setting one's own private WRDS credentials:

```sh
python -c 'from research.config import settings; from research.compustat import acquire; acquire(settings()["research"])'
python -m diagnostics.compustat_coverage --run outputs/research/full-repaired
python -m diagnostics.valuation_sensitivity --run outputs/research/full-final
python -m diagnostics.valuation_sensitivity --run outputs/research/full-repaired
python -m pytest tests --doctest-modules dcf project.py -q
python -m flake8 project.py dcf research diagnostics tests
```

Acquisition uses each collaborator's `.env`/WRDS credential configuration.
Coverage diagnostics thereafter use checked local caches and do not log in.
Raw WRDS/SEC data, evidence and results remain ignored by Git. The main local
report is `outputs/research/compustat-coverage/coverage.json`; per-CIK evidence
is under its `evidence/` subdirectory. Each saved portfolio has a separate
`valuation_sensitivity_audit.json`.

Validation: all 111 tests/doctests pass, lint passes, and every production
research module recorded in the repaired run's manifest retains its saved
hash. The new modules add acquisition and diagnostics only. Final fiscal-year
and YTD compatibility checks removed two observations from the preliminary
20,082 union; the final count is 20,080.

## Primary documentation

- [WRDS / S&P Global product catalog](https://wrds-www.wharton.upenn.edu/pages/about/data-vendors/sp-global-market-intelligence/)
- [S&P Compustat User's Guide, hosted by Boston University](https://sites.bu.edu/qm222projectcourse/files/2014/08/compustat_users_guide-2003.pdf): cash/short-term investments and interest definitions; historical documentation, supplemented by the live WRDS field descriptions and observed PIT records.
- [Damodaran: introduction to valuation](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/background/valintro.htm): update valuations when new company and market information warrants it.
- [Damodaran: terminal value](https://pages.stern.nyu.edu/adamodar/New_Home_Page/littlebook/terminalvalue.htm): stable growth, risk and reinvestment must be internally consistent.
- [Damodaran: beta estimation questions](https://pages.stern.nyu.edu/adamodar/New_Home_Page/project/prques.htm): regression uncertainty and bottom-up industry beta estimates.
- [CFA Institute: equity valuation concepts](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/equity-valuation-concepts-basic-tools): select models appropriate to available inputs and recognize valuation uncertainty.
