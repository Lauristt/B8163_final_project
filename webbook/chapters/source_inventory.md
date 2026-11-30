# Data inventory

A publication copy of the November 29, 2026 local acquisition inventory.
It describes sources, fields and cached counts, without distributing the raw
observations. Commands and packaging details are maintained in
[Reproduce and publish](reproduce.md).

## 2. Scope and clocks

- Portfolio evaluation: 2021-01-01 through 2025-12-31.
- Market/financial warmup request: 2016-01-01 through 2025-12-31.
- Signal formations: last trading session of each month, beginning 2020-12-31;
  last formation 2025-11-28. Execution is the following trading session close.
- Universe: historical S&P 500 common equities with unambiguous dated
  PERMNO–GVKEY–CIK links; Financials and Real Estate excluded.
- PERMNO is the traded-security key; GVKEY is the financial-entity key; CIK is
  the SEC filer key. They are not interchangeable, and tickers are labels.
- Market prices/returns are observation-date data. Compustat records have both
  accounting dates and availability-version intervals. SEC filings have
  report, filing and acceptance dates.
- The production financial cutoff is two trading sessions before each decision.
  Compustat `pitdate1 <= cutoff <= pitdate2` (open end allowed), `datadate <=
  cutoff` and available final statement date are required.
- SEC tone filings become eligible on the second trading session strictly
  after acceptance. The code uses original 10-K/10-Q forms, not amendments.
- Raw downloads include rows later excluded. A present-day download of a
  historical data product is not automatically point-in-time; those filters
  are applied downstream.

## 3. Core raw sources and their uses

| Resource | Fields/data pulled | Purpose |
| --- | --- | --- |
| `crsp_m_indexes.dsp500list_v2` | PERMNO, membership start/end | Reconstruct membership at each formation; avoid current-constituent filtering |
| `crsp.ccmxpf_linktable` | GVKEY, PERMNO, link type/priority and dates | Bridge security returns to company financials; LC/LU and P/C links |
| `wrdssec.wciklink_gvkey` | CIK, GVKEY, source, description, SEC/link validity dates | Historically appropriate SEC identity |
| `crsp_m_stock.stocknames_v2` | PERMNO, ticker, name interval, security eligibility flags | Historical labels and common-equity eligibility |
| `comp.company` | GVKEY, CIK, company name, country field | Company metadata; its current CIK is deliberately not used as the historical link |
| `comp.co_hgic` | GVKEY, `gsector`, effective start/end | Historical GICS sector screening and concentration; no detailed industry/sub-industry pull |
| `crsp_m_stock.dsf_v2` | Daily close, total/price return, shares, split factors, flags | Prices, beta histories, share checks, SPY benchmark, position accounting |
| `crsp_m_stock.wrds_dailyindexret_query` | Calendar date, `vwretd`, `sprtrn` | Trading calendar; index columns retained, but active beta and plotted benchmark use SPY |
| `ff.factors_daily` | `date`, `rf` only | Monthly excess-return beta, daily cash interest and Sharpe; other FF factors were not downloaded here |
| `comp_snapshot.wrds_csa_pit` | Annual standardized PIT financial records | Three annual flow observations plus prior balance sheet / revenue endpoint |
| `comp_snapshot.wrds_csq_pit` | Quarterly standardized PIT records, including YTD fields | Latest balance sheet/shares and current/prior-year YTD revenue bridge |
| SEC submissions endpoints | Accession, form, filing/report/acceptance dates, primary document name, older filing batches | Availability, comparable reports and download addresses |
| SEC Companyfacts endpoints | Full entity US-GAAP/DEI fact payload, units, contexts, accessions, periods | Auditable same-period financial fallbacks/reconciliation |
| SEC EDGAR Archives | Original filing HTML/inline-XBRL documents | MD&A text extraction; not a WRDS sentiment feed |
| FRED `DGS10` | Daily 10-year Treasury yield | DCF risk-free rate, using latest observation strictly before decision date |
| PyPI `pysentiment2` 0.1.1 archive | Embedded `pysentiment2/static/LM.csv` only | Checksum-pinned dictionary artifact published June 2, 2020; package code is not imported |

The current daily market cache has 447 distinct securities, including SPY.
The screened financial universe has 444 distinct GVKEYs. Some entities have
multiple dated identity records across the study; do not interpret universe
file rows as a distinct-company count.

## 4. Market column semantics

The daily CRSP SQL aliases `dlycaldt -> date`, `dlyprc -> prc`, `dlyret -> ret`,
`dlyretx -> retx`, `dlycumfacpr -> cfacpr`, and `dlycumfacshr -> cfacshr`.

| Column | Interpretation in this project |
| --- | --- |
| `prc` | Decision close for DCF upside and equity market capitalization; must be positive and an active closing trade |
| `ret` | Daily total return, including distributions; CIZ terminal rows already incorporate terminal return treatment |
| `retx` | Price-only return used to mark positions; `ret-retx` generates cash distribution accounting |
| `shrout` | CRSP shares outstanding in thousands, multiplied by 1,000 for comparison with financial shares |
| `cfacshr` | Adjust financial share counts across splits to decision-date units |
| `cfacpr`, `dlycap` | Downloaded for market context/audit; not the active share-adjustment denominator or equity-weight formula |
| `dlydelflg` | Terminal/delisting flag; terminal rows retained, not discarded |
| `dlyprcflg`, `tradingstatusflg`, `conditionaltype` | Execution eligibility checks |
| `dlyretmissflg`, `dlyretdurflg` | Retained vendor flags for audit; missing held returns are not replaced by zero |

We do not download and add a separate legacy `DLRET` series to these CIZ total
returns. `delists_full.csv.gz` is a locally selected subset of the price cache.

## 5. Financial field groups and actual active-model consumption

Financial downloads use INDL / STD / C / D vendor format filters. Units are
vendor millions for amounts and common shares; snapshots convert to dollars
and shares. Non-USD required financials fail validation.

| Inputs | Annual fields | Quarterly fields | Use |
| --- | --- | --- | --- |
| Version/availability | `pitdate1`, `pitdate2`, `datadate`, `fyear`, `pdate`, `fdate`, `rd` | PIT dates, `datadate`, `fyearq`, `fqtr`, `fyr`, `pdateq`, `fdateq`, `rdq` | Version selection, publication cutoff and fiscal alignment |
| Revenue | `sale`, `revt` | `saleq`, `revtq`, `saley`, `revty` | Active annual revenue uses `sale`; TTM bridge uses `saley`; other alternatives retained |
| Operating/cash earnings | `oiadp`, `ebit`, `ni`, `ib`, `txt`, `oancf` | `oiadpq`, `niq`, `ibq`, `txtq`, `oancfy` | Active cash margin uses annual `oancf`; EBIT/NI/tax support older variants and diagnostics |
| Reinvestment/addbacks | `capx`, `dp`, `dpc` | `capxy`, `dpq`, `dpy` | Active annual capex uses `capx`; archived EBIT-based FCFF uses cash-flow `dpc` |
| Financing cost | `xint` | `xintq` | Annual interest supports cash FCFF and historical cost of debt |
| Asset/current balances | `at`, `act`, `lct` | `atq`, `actq`, `lctq` | Accrual/NWC diagnostics and upstream baseline completeness |
| Cash/investments | `ch`, `che`, `ivst` | `chq`, `cheq`, `ivstq` | SEC cash-and-equivalents preferred, then `ch`; do not silently equate `che` with cash |
| Borrowings | `dlc`, `dltt` | `dlcq`, `dlttq` | WACC and EV-to-equity bridge after lease reconciliation |
| Operating leases | `llc`, `lllt` | `llcq`, `llltq` | Remove capitalized operating leases from debt; expenses remain operating |
| Common shares | `csho` | `cshoq` | Latest financial common-share count, then split adjustment and CRSP comparison |
| Other claims | `pstk`, `mib`, `mibt`, `pstkrv`, `pstkl`, `mibn` | `pstkq`, `mibq`, `mibtq`, `mibnq` | Active preferred/noncontrolling bridge primarily uses `pstk` and `mibt`, with SEC fallbacks |

The active model uses:

```text
annual FCFF = CFO + interest * (1 - 0.21) - capex
margin = median(latest 3 annual FCFF / revenue)
starting revenue = last FY revenue + current YTD revenue - prior-year YTD revenue
initial growth = clipped 3-year annual revenue CAGR
latest cash/debt/shares + market beta/price/yield -> WACC and equity bridge
```

No analyst consensus forecasts or externally supplied DCF target prices are
pulled. DCF prices are computed locally. Quarterly cash-flow fields are cached,
but the active FCFF margin is annual, not a quarterly-TTM FCFF margin. Annual
EBIT/NWC/D&A fields remain part of upstream completeness checks even though
only the cash variant feeds the current strategy.

## 6. SEC acquisition versus downstream extraction

Public request templates:

```text
https://data.sec.gov/submissions/CIK{cik}.json
https://data.sec.gov/submissions/{older_batch_filename}
https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json
https://www.sec.gov/Archives/edgar/data/{integer_cik}/{accession_without_dashes}/{primary_document}
```

Companyfacts is downloaded as a full entity payload. Downstream accessions,
filing/acceptance dates, currencies/units, period lengths and fiscal endpoints
select admissible facts. The bridge accepts a unique SEC fiscal endpoint within
seven days of the vendor endpoint. A few reviewed issuer-specific mappings
identify concept meanings; no hand-entered financial observations replace facts.

MD&A parsing is local, using original filing documents. Novel sentences are
compared with the prior-year comparable report; tone is positive-minus-negative
dictionary tokens divided by all novel-word tokens. At least three comparable
reports are normally needed to calculate the change in novel-text tone.
These derived sections and scores are not separate externally purchased data.

The global cache includes older pilot/review documents as well as those needed
by the latest portfolio. Its count therefore exceeds the 8,811 sections required
by the latest financial-eligibility/text preparation pass.

## 7. Public dictionaries and interest rates

- Active dictionary: June 2020 `pysentiment2` 0.1.1 embedded LM artifact, pinned
  archive and CSV SHA-256. Its upstream LM edition year is not asserted.
- A separate 1993–2025 LM master dictionary was downloaded for initial access
  checks. It is **not** the active historical backtest dictionary.
- FRED DGS10 is an annualized percentage yield; divide by 100 for the DCF.
- WRDS `ff.factors_daily.rf` is read as a decimal daily return in this pipeline;
  it is used for cash and excess returns, not substituted for DGS10 in WACC.
- No FinBERT/BERT weights, tokenizer or model inference are part of this setup.

## 8. Diagnostic-only downloads

These were acquired to investigate coverage, accounting definitions or access.
They are not active portfolio features:

- `comp_snapshot.wrds_csa_pit_dc` and `wrds_csq_pit_dc`: selected item-status/data
  codes to examine missingness; not substitutes for financial amounts.
- Apple annual debt/interest/D&A review: a small additional query supporting
  accounting reconciliation.
- WRDS library/table/column inventories: subscription and schema metadata, not
  full datasets from every listed library.
- Markit Americas equity-lending annual tables `amereqty2020`–`amereqty2025`:
  schema, one-row/year read tests and AAPL/MSFT coverage aggregates. Sample
  columns include indicative fees/rebates, availability and utilization.
  **No full universe lending-fee panel was pulled or joined to holdings.**
  The portfolio's 2% borrowing fee remains an assumption, not a Markit estimate.
- Older pilot price/universe caches: retained for earlier validation, not the
  source panel used by the current full-universe run.

Local files under `prepared/`, `mda_sections/`, `wrds_financials/`, `validation/`,
`outputs/` and `analytics/results/` are processed or validation artifacts.
Their disk size is not an additional volume of raw data downloaded from WRDS.

## 10. Cache census and exact field/query appendix

The following sections are generated directly from the current cached files
and their sidecar metadata. Metadata timestamps describe retrieval, not economic
availability. SQL aliases are preserved exactly. Broad catalogs intentionally
contain more firms than the eventual screened universe.
| Cache | Rows | Distinct key count | Retrieval UTC |
| --- | ---: | --- | --- |
| `cik_links.csv.gz` | 88,499 | gvkey: 37,704, cik: 41,617 | 2026-11-28T20:11:11.773812+00:00 |
| `companies.csv.gz` | 58,860 | gvkey: 58,860, cik: 37,684 | 2026-11-27T19:45:06.760136+00:00 |
| `compustat_apple_lease_review.csv.gz` | 25 | gvkey: 1 | 2026-11-28T22:48:22.596680+00:00 |
| `compustat_pit_annual_codes_full.csv.gz` | 6,535 | gvkey: 444 | 2026-11-28T22:16:58.798628+00:00 |
| `compustat_pit_annual_full.csv.gz` | 11,984 | gvkey: 444 | 2026-11-28T22:50:12.394329+00:00 |
| `compustat_pit_quarterly_codes_full.csv.gz` | 27,648 | gvkey: 444 | 2026-11-28T22:17:00.695555+00:00 |
| `compustat_pit_quarterly_full.csv.gz` | 38,344 | gvkey: 444 | 2026-11-28T22:50:27.643208+00:00 |
| `delists_full.csv.gz` | 27 | permno: 27 | 2026-11-28T20:11:45.520166+00:00 |
| `delists_pilot.csv.gz` | 3 | permno: 3 | 2026-11-27T19:30:46.953047+00:00 |
| `index.csv.gz` | 2,514 | — | 2026-11-27T19:45:07.448204+00:00 |
| `links.csv.gz` | 8,785 | permno: 8,556, gvkey: 8,531 | 2026-11-27T19:45:06.031309+00:00 |
| `membership.csv.gz` | 596 | permno: 596 | 2026-11-27T19:45:05.616371+00:00 |
| `names.csv.gz` | 21,026 | permno: 14,093 | 2026-11-27T19:50:30.877382+00:00 |
| `prices_full.csv.gz` | 1,060,516 | permno: 447 | 2026-11-28T20:11:45.432826+00:00 |
| `prices_pilot.csv.gz` | 123,564 | permno: 51 | 2026-11-27T19:30:46.945967+00:00 |
| `rf.csv.gz` | 2,514 | — | 2026-11-27T19:45:07.510166+00:00 |
| `sectors.csv.gz` | 16,635 | gvkey: 14,917 | 2026-11-27T19:45:06.968320+00:00 |
| `universe_full.csv.gz` | 448 | permno: 446, gvkey: 444, cik: 446 | 2026-11-28T20:19:27.044630+00:00 |
| `universe_pilot.csv.gz` | 50 | permno: 50, gvkey: 50, cik: 50 | 2026-11-27T19:50:30.991874+00:00 |

### SEC cache census

| Response type | Cached responses | Bytes |
| --- | ---: | ---: |
| Submissions JSON (current and historical batches) | 715 | 137,485,894 |
| Companyfacts JSON | 449 | 1,666,077,230 |
| Primary filing documents | 9,336 | 28,570,082,702 |

Counts include the broader project cache, not just the final selected portfolio.

