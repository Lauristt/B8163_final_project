# Data preparation

<p class="chapter-deck">Reconstruct the information set first. A financial period end is not the date an investor could use the statement.</p>

## What we actually downloaded

The market and financial request window is **2016–2025**, including warmup;
the portfolio evaluation window is **2021–2025**. The cache census below was
recorded on November 29, 2026. These are cached rows or responses, not counts
of independently investable companies.

| Source | Downloaded objects | Observed cache | Role |
| --- | --- | ---: | --- |
| WRDS / CRSP CIZ | Daily prices, total and price-only returns, shares, split and trading flags | 1,060,516 rows; 447 securities including SPY | Valuation market inputs and daily accounting |
| WRDS / Compustat Snapshot | Annual point-in-time standardized statements | 11,984 rows | Annual cash-flow margin and growth history |
| WRDS / Compustat Snapshot | Quarterly point-in-time standardized statements | 38,344 rows | Latest balance sheet, shares and YTD revenue bridge |
| SEC submissions | Current and historical index responses | 715 responses | Filing identity and availability |
| SEC Companyfacts | Full entity fact payloads | 449 responses | Same-period reconciliation and fallbacks |
| SEC EDGAR Archives | Original filing HTML / inline XBRL | 9,336 documents | Local MD&A extraction |
| WRDS / Fama–French | Daily risk-free return | 2,514 rows | Cash accrual, excess returns and Sharpe |
| FRED DGS10 | Daily 10-year Treasury yield | 2,608 rows, including unavailable observations | DCF risk-free input |
| Public pre-sample dictionary artifact | LM dictionary bundled in `pysentiment2` 0.1.1 | 86,486 word entries | Positive/negative dictionary membership |

The [full inventory](source_inventory.md) gives table names, financial fields,
units, cache scope and diagnostic-only downloads. No analyst target prices,
consensus forecasts or FinBERT models are downloaded.

## Reconstruct the universe

At each formation date, use historical S&P 500 membership and dated security
eligibility. Exclude Financials and Real Estate. Join **PERMNO** (security),
**GVKEY** (company accounts) and **CIK** (SEC filer) using the dated CCM and
WRDS SEC links. Current tickers and current company CIKs do not establish a
historically valid identity. Historical GICS sectors come from `comp.co_hgic`.

The resulting universe has **444 distinct GVKEYs**, **446 dated securities**
and **22,657 company-months**. The market cache additionally includes SPY.

## Three clocks, one cutoff

| Clock | Meaning | Eligibility rule |
| --- | --- | --- |
| `datadate` / `reportDate` | Economic period reported | Must not exceed the information cutoff |
| `pitdate1`, `pitdate2` | Effective interval of a Compustat version | Select the version in force at the cutoff; open end permitted |
| Finalization / SEC acceptance | When a statement or filing becomes available | Require final statements and the two-trading-session information lag |

The financial cutoff is two trading sessions before formation. SEC tone filings
become eligible on the second trading session strictly after acceptance. Fiscal
year ends need not match across companies: comparability is enforced within
an issuer, including consecutive annual periods and matched fiscal YTD data.

## Construct the financial snapshot

1. Select finalized USD Compustat PIT records. Convert vendor **millions** into
   dollars and actual shares.
2. Require four annual endpoints to obtain three annual cash-flow observations
   and a three-year revenue CAGR. Preserve the current model's upstream
   EBIT/D&A/NWC completeness checks as well.
3. Prefer dated SEC cash-and-equivalents facts, then Compustat `ch`; do not
   silently substitute `che`, which includes investments.
4. Reconcile `dlc`/`dltt` by removing capitalized operating leases (`llc`/`lllt`).
   Keep finance leases. Missing components require supported SEC borrowing or
   lease facts; otherwise exclude the observation.
5. Use cash-flow `dpc` for D&A in the archived EBIT calculation. Deduct disclosed
   preferred and noncontrolling claims once in the equity bridge.
6. Bridge revenue as last fiscal year plus current YTD minus comparable prior
   YTD when needed. Use the latest available balance sheet and common shares.
7. If the vendor route fails, try the complete SEC snapshot for the eligible
   filing. Keep field-level source evidence. Missing amounts are not zero-filled.
8. Adjust financial shares to the decision-date split basis and reconcile with
   CRSP before combining a per-share DCF estimate with market price.

## Coverage at each gate

Distinct company counts mean retained **at least once**, not held simultaneously.

| Requirement | Distinct companies | Company-months | Removed here |
| --- | ---: | ---: | ---: |
| Screened universe | 444 | 22,657 | — |
| Eligible filing | 443 | 22,648 | 9 |
| Reconciled financial inputs | 410 | 16,585 | 6,063 |
| Comparable dictionary tone | 400 | 16,032 | 553 |
| Active closing price | 400 | 16,032 | 0 |
| Shares / split reconciliation | 388 | 15,582 | 450 |
| Sufficient beta history | 386 | 15,490 | 92 |
| Risk inputs | 386 | 15,490 | 0 |
| Numerically valid DCF | 386 | 15,455 | 35 |

The WRDS bridge improved financial coverage from 127 to 410 issuers. Remaining
first-reported financial gaps include current operating-lease reconciliation
(3,490 company-months), interest (732), current assets (619) and current debt
(594). This is still a nonrandom complete-case sample. The 35 DCF failures
violate WACC greater than terminal growth.

## Implementation

[`research/market.py`](https://github.com/Lauristt/B8163_final_project/blob/main/research/market.py)
handles acquisition and dated identities;
[`compustat.py`](https://github.com/Lauristt/B8163_final_project/blob/main/research/compustat.py),
[`wrds_financials.py`](https://github.com/Lauristt/B8163_final_project/blob/main/research/wrds_financials.py)
and [`sec_bridge.py`](https://github.com/Lauristt/B8163_final_project/blob/main/research/sec_bridge.py)
construct admissible financial inputs. [Continue to tone](tone.md).
