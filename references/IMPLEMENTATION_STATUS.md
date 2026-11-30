# Earlier SEC implementation and repaired coverage

Validated on 2026-11-28. This page preserves the earlier SEC-only run at
`outputs/research/full-repaired/`. The original `full-final/` run is preserved.
Inputs and outputs remain outside Git. Economic settings are unchanged;
tone remains dictionary-only, with no BERT model.

See [the WRDS rebuild](WRDS_REBUILD.md) for the subsequent production source
and accounting reconciliation. Counts below describe `full-repaired`, not
the expanded WRDS experiment.

The subsequent [WRDS coverage and model audit](WRDS_COVERAGE_AND_MODEL_AUDIT.md)
tests Compustat Snapshot point-in-time data and dated SEC fallbacks separately
from this saved production run. It also documents DCF sensitivity and the
baseline/tone portfolio overlap. Its financial-completeness counts must not
be substituted for the fully eligible valuation counts below.

## Coverage improvement

| Measure | Original | Repaired |
| --- | ---: | ---: |
| Candidate securities | 446 | 446 |
| Candidate issuers, stable GVKEY | 444 | 444 |
| Monthly universe observations | 22,657 | 22,657 |
| Issuers with usable financial events | 109 | 134 |
| Issuers with combined financial/text events | 100 | 131 |
| Issuers with valid monthly valuations | 92 | 124 |
| Valid issuer-month valuations | 2,799 | 4,145 |
| Median eligible issuers per month | 50.5 | 69.5 |
| Monthly eligibility range | 22–59 | 57–80 |

The repair adds 32 issuers (+34.8%) and 1,346 valid monthly observations
(+48.1%). Every previously valid observation remains valid; its estimated
value or tone can change. Prices, membership, security names, CCM links,
GICS, risk-free data and the economic specification match the original run.
No monthly universe keys were added or removed.

The dated identity history contains 446 CIKs for 444 stable issuers; headline
counts use GVKEY to avoid inflating coverage when a CIK changes. Preparation
contains 10,224 filing events, 1,864 financially usable events, 1,821 combined
usable events and 2,801 extracted sections.

## Repairs

- Corrected the case-sensitive `InterestExpenseNonoperating` tag.
- Added explicit same-period/same-accession reconstruction of D&A and CFO
  from compatible components. Missing components do not become zero.
- Accepted reported total debt plus current debt without a redundant
  noncurrent tag. Added original-filing-reviewed mappings for Adobe's
  noncurrent debt and Costco's FY2021–2022 bank borrowings.
- Preserved small MD&A heading tables and words split across inline spans.
  Added bounded standalone headings for reordered filings. Risk factors and
  financial reports stop the fallback; disjoint registrant sections are
  flagged for review.
- Replaced current CIKs with dated WRDS links, correcting 186 monthly
  identity assignments, including ExxonMobil and Corteva. This repair alone
  does not supply their missing financial inputs.
- Versioned preparation caches and added overlapping financial diagnostics.

Recovered monthly observations previously failed first on D&A (449), CFO
(293), interest (279), text extraction/comparison (288), or noncurrent debt
(37). These are previous failure categories, not isolated causal ablations;
one observation can require several repairs.

Newly valued issuers: ABBV, ABT, ADBE, ADI, AMZN, APD, AWK, CAH, CEG, DOV,
ECL, EIX, FMC, GILD, IR, KDP, MOS, NTAP, ORCL, PH, PWR, ROK, RVTY, SHW, SNPS,
SWKS, TFX, TMO, TXN, VRSK, WRK and XEL. No previously valued issuer was lost.

## Validation

- All 100 tests/doctests, lint and dependency checks pass.
- All 4,151 valuation tasks agree exactly between sequential and two-worker
  execution. Six fail the unchanged WACC/terminal-growth rule.
- Offline replay reproduces valuations and orders exactly and daily
  accounting within tolerance `1e-12`, with no network requests.
- Independent audits pass 367,937 fact-availability checks and 2,358 selected
  position checks, including publication lag and portfolio constraints.
- Ten previously failed original filings were inspected: nine yield bounded
  sections; Entergy's disjoint registrant sections remain flagged. Adobe's
  mapping was checked against original annual and quarterly statements.
  Sample checks do not establish correctness for every extraction.

The run includes `coverage_comparison.json`, `validation_audit.json`, frozen
inputs/returns, orders, trades, coverage, overlapping financial exclusions and
extraction previews. Five PNG/SVG plots were regenerated from the repaired
daily results.

## Updated historical results

2021–2025 returns after 10 bps per side for strategies and the equal-weight
eligible portfolio; SPY uses its total-return series. This is one historical
path without statistical confidence intervals.

| Portfolio | Total return | CAGR | Maximum drawdown |
| --- | ---: | ---: | ---: |
| Baseline DCF | 42.53% | 7.38% | −22.30% |
| Cash forecast | 33.76% | 6.01% | −21.10% |
| Tone adjustment | 38.77% | 6.80% | −22.30% |
| Combined | 37.25% | 6.56% | −21.85% |
| Equal-weight eligible | 64.26% | 10.48% | −19.20% |
| SPY | 95.43% | 14.40% | −24.50% |

Combined now trails baseline DCF; all four strategies trail both benchmarks.
Coverage improvement is not evidence of improved investment performance.
Settings were not fitted to returns. Pilot charts were viewed during QA, so
2024–2025 is a chronological evaluation, not a pristine unseen holdout.

## Remaining limitations

Only 124 of 444 candidate issuers produce valid monthly valuations. Of the
remaining 320, 310 have no fully usable financial event, three fail text
requirements and seven do not reach monthly eligibility. This remains a
nonrandom complete-case sample.

The largest overlapping core gaps are debt (6,226 filing events), interest
(2,593), EBIT (1,253) and cash (1,149). Counts overlap and refer to filings,
not issuers. Further gains require audited custom-XBRL concepts and explicit
component/zero disclosures. Debt-only interest, D&A containing impairment or
other adjustments, and multi-class equity bridges remain unresolved where
totals cannot be reconciled. The working-capital and non-common-claim
approximations remain documented in [research methods](RESEARCH_METHODS.md).

## Reproduce

```sh
python project.py research run --scope full --financial-source sec --workers 2 --verify-concurrency --plot
python project.py research replay --from-run outputs/research/full-repaired --workers 2 --verify-concurrency
python -m diagnostics.coverage_comparison --before outputs/research/full-final --after outputs/research/full-repaired
```

The first command creates a new run directory. Substitute local run paths as
needed or add `--offline` after acquisition. Each collaborator supplies their
own WRDS credentials and SEC contact identity. Inputs and model files stay
outside GitHub.
