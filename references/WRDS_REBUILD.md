# Portfolio rebuild with WRDS financials

Completed and validated on 2026-11-28. The local run is
`outputs/research/full-wrds/`; the two earlier SEC runs remain preserved.

The rebuilt experiment keeps the approved long-only DCF and dictionary-tone
settings. Financial sourcing, accounting reconciliation and the MD&A boundary
repair below change; beta,
growth, terminal growth, tax, ranking, position sizes and transaction-cost
parameters are not fitted to the resulting returns.

## Financial source policy

Use Compustat Snapshot annual/quarterly **point-in-time** records. At each
formation date, apply the existing two-session lag and require an effective
vendor version whose finalization date is already known. A preliminary
earnings-release record does not displace the latest finalized statement.
Require consecutive annual history, compatible fiscal YTD comparisons,
positive revenue, nonnegative debt and the existing staleness limit.

The production bridge differs from the earlier completeness probe:

- D&A uses **DPC**, the cash-flow-statement addback, with an explicit SEC
  fallback. DP can differ: Apple's FY2024 finalized record reports DP of
  $8.2 billion and DPC of $11.445 billion.
- Debt subtracts reported operating-lease liabilities (**LLC/LLLT**) from
  vendor **DLC/DLTT**. Operating rent stays in operating expenses; financing
  leases remain in standardized debt. SEC lease facts may supply missing
  components. If lease components cannot be established, explicit SEC
  borrowing amounts can replace that debt component. Otherwise the input
  fails rather than assuming a missing lease is zero. Reported zero total
  debt bounds its nonnegative lease component at zero. Pre-2019 operating
  leases are treated as off-balance-sheet unless a liability is disclosed.
- Cash prefers the dated SEC cash-and-equivalents concept; otherwise use CH.
  CHE, which includes short-term investments, is not substituted.
- Use reported total preferred and noncontrolling claims without adding
  redeemable NCI a second time. Disclosed SEC claims are the fallback.
  Unidentified categories remain flagged under the original disclosed-claims
  policy; absence does not establish zero economic claims.
- Compustat USD amounts and common shares are in millions and are converted
  explicitly. Shares retain their financial-period date and pass the CRSP
  split-factor and share-count reconciliation.
- When the vendor route fails, try the complete existing SEC financial
  snapshot for the latest eligible filing. This source priority is fixed
  before examining returns. A failed vendor statement never becomes a
  zero-filled input.

Each field retains its source/effective interval or SEC accession. Each
monthly input records its financial period, cutoff and source. The monthly
financial snapshot and the latest eligible MD&A are constructed separately;
the latter remains a three-report, same-fiscal-period, dictionary-only
comparison. No BERT dependency or model is introduced.

MD&A end markers now require complete heading lines, including recognized
units/parenthetical suffixes. Start markers reject trailing table-of-contents
page numbers while allowing registrant names and formal title variants. A page-break
cross-reference to “Item 8. Financial Statements—Notes …” previously ended
CMS Energy's FY2024 section too early. Original-filing review restored its
section from 5,352 to 12,867 words; eight other sector samples retained their
narrative boundaries. All required sections
are regenerated under the new parser hash. A regression test covers the
page-break reference; additional tests cover formal heading variants. Ten
issuers affected by the initial strict title rule were checked against their
original filings and recovered. These sample checks do not certify every extraction.

The lease adjustment follows the data issue documented by
[Yueran Ma's Compustat note](https://cpb-us-w2.wpmucdn.com/voices.uchicago.edu/dist/7/1291/files/2017/01/lease.pdf)
and the [Federal Reserve's lease-accounting analysis](https://www.federalreserve.gov/econres/notes/feds-notes/spike-in-2019Q1-leverage-ratios-20191213.html).
Source reconciliation is separate from redesigning the DCF's terminal
economics; the previously identified beta/margin/terminal-value sensitivity
remains relevant to this benchmark.

## Rebuilt coverage and returns

Company counts below use stable GVKEYs and mean “retained at least once.”
They are not the number held simultaneously. The starting 444 issuers map
to 446 dated security/CIK histories. All 22,657 universe keys match the
previous SEC run.

| Requirement | Companies | Company-months | Removed at this step |
| --- | ---: | ---: | ---: |
| Screened universe | 444 | 22,657 | — |
| Eligible filing | 443 | 22,648 | 9 |
| Reconciled financial inputs | 410 | 16,585 | 6,063 |
| Comparable dictionary tone | 400 | 16,032 | 553 |
| Active closing price | 400 | 16,032 | 0 |
| Shares/split reconciliation | 388 | 15,582 | 450 |
| Sufficient beta history | 386 | 15,490 | 92 |
| Risk inputs | 386 | 15,490 | 0 |
| Numerically valid DCF | 386 | 15,455 | 35 |

Financial coverage rises from **127 to 410 companies**; fully eligible
valuation coverage rises from **124 to 386 companies**, and from 4,145 to
15,455 company-months. Monthly eligibility is 235–308, median 252.5, versus
57–80, median 69.5 previously. The new run retains 4,142 old valid months,
adds 11,313, and excludes three previously valid IFF months at the share
reconciliation step. All old valid months still have financial inputs.

The largest first-reported financial gaps are missing current operating-lease
reconciliation (3,490 months), interest expense (732), current assets (619),
and latest current debt (594). Multiple requirements may be missing for an
observation. Text exclusions are 321 unbounded sections, 60 ambiguous
standalone sections and 172 unavailable/insufficient comparable text pairs.
The 35 valuation failures violate the unchanged WACC/terminal-growth rule.
The remaining sample is still a nonrandom complete-case sample.

2021–2025 returns below are after 10 bps per side for the strategies and
equal-weight eligible benchmark. SPY uses its total-return series.

| Portfolio | Total return | CAGR | Maximum drawdown |
| --- | ---: | ---: | ---: |
| Baseline DCF | 34.71% | 6.16% | −19.59% |
| Cash forecast | 52.90% | 8.90% | −20.60% |
| Tone adjustment | 32.53% | 5.82% | −19.88% |
| Combined | 44.00% | 7.60% | −20.89% |
| Equal-weight eligible | 60.09% | 9.91% | −19.78% |
| SPY | 95.43% | 14.40% | −24.50% |

All variants select ten names at every scheduled rebalance. Broader coverage
does not improve every strategy's return: baseline falls from 42.53% in the
SEC-repaired run to 34.71%. Cash forecast is the strongest variant, but all
four trail both benchmarks. The 2024–2025 chronological evaluation has already
been viewed; it is not an unseen holdout.

## Model sensitivity and validation

Raw-upside ranking remains problematic. Selected baseline holdings have
median upside **778.4%**, median beta **0.608** (versus **1.019** across all
valuations), and median terminal-value/enterprise-value share **87.9%**.
Across all valuations, 6.78% have WACC minus terminal growth below two
percentage points and 13.63% imply negative equity values. These are
numerically accepted model outputs, not established fair prices.

Baseline and tone overlap in **579 of 600 selection-months (96.5%)**;
42 of 60 monthly selections are identical. Their cumulative-return difference
is −2.18 percentage points. This does not establish a robust incremental tone
signal. Expanding coverage has not resolved the economic-model sensitivity.

Validation includes 124 passing tests/doctests and lint; exact sequential/two-
worker agreement for 15,490 input tasks; and offline replay of valuations,
orders and daily accounting at tolerance `1e-12`, without network requests.
The independent run audit verifies 902,659 vendor effective-date/finalization/
USD fields, 137,369 SEC fact-availability checks, 129,217 lease adjustments and
2,400 selected positions. A separate financial-stage check covers all
967,111 vendor fields and 146,212 SEC facts before text/risk exclusions.

All 8,811 required documents were acquired, with nine transient connection
failures resolved on resume; 8,599 sections passed the parser. Five PNG/SVG
figures, frozen inputs/returns, orders, trades, the retention funnel,
`rebuild_audit.json`, `valuation_sensitivity_audit.json` and
`coverage_comparison_wrds.json` are saved in the run directory. Figures use
300-dpi PNG exports and editable SVG; the export provenance is recorded in
the manifest. Automated and visual figure checks include grayscale review.

## Reproducible commands

From the repository root, using each collaborator's own private credentials:

```sh
python project.py research financials --scope full
python project.py research prepare --scope full --financial-source wrds
python project.py research backtest --scope full --financial-source wrds --offline --workers 2 --verify-concurrency --plot --output-dir outputs/research/full-wrds
python -m diagnostics.wrds_rebuild --run outputs/research/full-wrds
python -m diagnostics.valuation_sensitivity --run outputs/research/full-wrds
python project.py research replay --from-run outputs/research/full-wrds --workers 2 --verify-concurrency
```

Outputs are versioned separately from `full-final` and `full-repaired`.
Raw data, SEC documents, extracted text and portfolio artifacts remain
ignored by Git. Preparation is resumable at both issuer-financial and
individual-section levels. Eight parsing/download processes each initiate
fewer than one new SEC request per second; calculations independently verify
sequential/two-worker equality.

## Short-selling recommendation

Keep this rebuild's primary portfolio long-only. A separately specified
long-short research extension is worthwhile after evaluating the reconciled
inputs and the robustness of the valuation signal. Do not interpret the
most negative model equity values as the strongest short opportunities.

WRDS read tests establish access to Markit American equity securities-finance
tables for 2020–2025, including indicative fees and available quantities.
These data make a historical borrow-cost/availability test possible; a
positive available quantity does not guarantee the user's broker could
locate the shares, the actual fee, or uninterrupted borrowing.

A sensible initial research specification is 50% long and 50% short, with
ten names per side at 5% each: 100% gross exposure and zero target dollar net
exposure. This is **not** automatically beta neutral or sector neutral.
Use a matched, economically valid universe and preregister filters and
exposure constraints before reading its performance.

The separate short simulator needs dated security links, lagged lending
information, borrow fees and their units/day count, dividend compensation,
short-sale proceeds/collateral and cash rebates, margin requirements,
recalls/forced covers, executable prices and delisting handling. Price and
dividend accounting must be explicit. The current long-only simulator now
rejects negative target weights rather than silently discarding them.

The [SEC's short-selling overview](https://www.sec.gov/investor/pubs/regsho.htm)
explains borrowing/locate requirements and dividend obligations. An
indicative-fee backtest should be labeled a research simulation, with costs
and availability assumptions disclosed. No short portfolio or live orders
are introduced by this rebuild.
