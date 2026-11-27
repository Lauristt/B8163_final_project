# FinBERT + DCF: first-pass backtest specification

> Superseded on 2026-11-27 by `official_guidance/Final Project Proposal - Group 2.docx`
> and the dictionary-only instruction. Retained as historical reference.
> Active engineering scope: `docs/ENGINEERING.md`. No settings below are active defaults.

Version: 1.0
Decision date: 2026-11-27
Status: research design only. Universe has not been populated, data access has not been tested, and no strategy returns have been computed.

## Purpose and scope
Test whether an improving annual MD&A tone signal adds to a simple numerical DCF screen among large Nasdaq companies in three themes. This is a fixed-cohort test of companies selected at the end of 2020, not a test of a dynamically reconstituted largest-company strategy.

The two entry conditions are:
- Numerical DCF value / observable decision price - 1 > 0.15.
- Current annual MD&A FinBERT tone - preceding annual MD&A tone > 0.01.

DCF inputs update from each new annual filing. Tone remains a separate filter and does not alter DCF forecasts in version 1. Numerical defaults below are research choices, not estimates of optimal or industry-standard parameters.

## 1. Dates and frozen model
- Universe formation: 2020-12-31, after the Nasdaq regular-session close.
- Event sample: original 10-K filings publicly accepted from 2021-01-01 through 2025-12-31 inclusive.
- Retrieve stock and benchmark returns through 2026-04-30 so late-2025 events have a complete 63-session holding horizon.
- Retrieve older filings and financial inputs as needed, generally from 2017 onward.
- Build and debug extraction/calculations on 2021-2023. Lock data-handling decisions, configuration, and code before examining 2024-2025 strategy results.
- 2024-2025 is a retrospective chronological holdout, not a live out-of-sample experiment.
- Model: ProsusAI/finbert.
- Model and tokenizer revision: 5fcfed04a2ca89adf4170ec0a4715103ed7745db.
- The publisher's history dates this first model-weight commit to 2020-12-24.
- Use the frozen checkpoint in evaluation mode, with no fine-tuning, dropout disabled, and all three class probabilities retained.
- Record hashes of the downloaded model, tokenizer and config, package versions, and source-document bytes. Do not load an unpinned main revision.
- Current model-card terms label the weights CC BY-NC-SA 4.0; commercial use needs its own license assessment.

## 2. Theme definitions and historical selection
Use the following funds as external theme definitions, without buying the funds as strategy positions:
- AI and robotics: ROBT, First Trust Nasdaq Artificial Intelligence and Robotics ETF.
- Medicine proxy: IBB, iShares Biotechnology ETF.
- Cybersecurity: CIBR, First Trust Nasdaq Cybersecurity ETF.

These proxies intentionally narrow/interpret the original themes: ROBT includes robotics and AI enablers; IBB represents biotechnology and related life sciences rather than all healthcare. Exposure to a theme need not be the issuer's sole business.

For each fund:
1. Identify the latest publicly disseminated N-PORT portfolio report available by 2020-12-31. Require both the public availability timestamp and portfolio holdings date to be no later than formation.
2. Use that report's actual holdings. Do not substitute today's holdings or a report published in 2021 describing December 2020 holdings.
3. Resolve holdings to historical issuer identifiers. Keep domestic ordinary common equity listed on Nasdaq at formation, ordinarily CRSP legacy share codes 10/11 and historical exchange code 3, with equivalent filters if using CIZ.
4. Exclude ADRs, funds, preferred stocks, warrants, SPAC units, and issuers without a publicly available original 10-K by formation.
5. Rank issuers by company-level common-equity market capitalization at the formation close. Aggregate economically distinct share classes carefully without counting the same issued shares twice. Prefer primary issuer common-share disclosures if a multi-class market-cap aggregation is ambiguous.
6. Keep one traded line per issuer: the eligible Nasdaq line with the largest trailing 60-session median daily dollar volume at formation. Resolve an exact tie by lowest PERMNO.
7. To keep buckets disjoint, select cybersecurity first, then medicine excluding selected issuers, then AI excluding selected issuers. In each bucket choose up to ten issuers by market cap, breaking exact market-cap ties by issuer identifier.
8. Freeze this membership. There is no annual reranking, IPO admission, or replacement of acquired, failed, renamed, or underperforming companies. If fewer than ten eligible issuers exist in a bucket, retain the smaller bucket.

Do not apply future profitability, future survival, or future data completeness when constructing the formation universe. Profitability is an event-time DCF eligibility rule below. Keep every formation constituent in the universe ledger even after it stops trading.

Each universe record must contain bucket, fund series identifier, source report accession, source public timestamp, holdings date, issuer CIK/GVKEY/PERMCO, traded PERMNO, formation market cap, rank, and any exclusion reason.

## 3. Point-in-time financial inputs
- CRSP supplies historical security identities, listings, prices, distributions and returns. Use valid-date identifier links.
- WRDS Compustat can help retrieve and reconcile financial data, but the source of truth is information publicly available by the event filing timestamp.
- For the small cohort, use the event's actual original 10-K/XBRL accession for the latest annual numbers and its comparatives; obtain older necessary values from filings already public then.
- Revisions appearing in the current 10-K are available for the current event. Revisions first published later are prohibited.
- If using Compustat Snapshot, respect effective/through dates and database delivery timing; do not assume any product called PIT automatically resolves every item and timestamp.
- Do not select the latest companyfacts value across all accessions. Preserve filing accession, financial period, units, concept and public timestamp for every input.
- Use consolidated USD accounts consistently. Exclude a fiscal-year transition or an unresolvable accounting/currency change for that event.
- No quarterly forecasting or seasonality adjustment in version 1. The annual DCF does not need a separate seasonal model.
- No analyst consensus, earnings-call text, alternative data or manual forecast overrides.

## 4. Annual event eligibility
A universe issuer generates an event only when:
- It files an original, regular annual 10-K during the event sample.
- It remains Nasdaq-listed at the event; no new entries after an exchange departure.
- The preceding original annual 10-K is available and the financial year ends are 300-430 calendar days apart.
- Current and prior MD&A extraction passes the rules below.
- Four consecutive annual revenue observations are available, with positive revenue in each.
- GAAP EBIT/operating income is available for each of the latest three fiscal years.
- Latest annual GAAP operating income is positive and the median of the last three GAAP EBIT/revenue ratios is positive.
- Cash, debt, other required equity-bridge claims and issuer share counts can be resolved from contemporaneously public information.
- An executable exchange close is available on the scheduled entry day.

Exclude 10-K/A and 10-KT as new events. Do not silently substitute an amendment for the original tone document. Missing data means skip that event and record the exact failure. Do not drop the issuer from the historical cohort.

Version 1 consequently evaluates profitable operating businesses. It does not evaluate a clinical-stage-biotech or loss-making-software turnaround strategy.

## 5. FinBERT extraction and tone
- Analyze Item 7, MD&A, only. End at Item 7A or Item 8, whichever follows Item 7 in the actual report body.
- Ignore the table of contents; resolve incorporated-by-reference MD&A to the actual contemporaneously public report. If unavailable, skip.
- Remove HTML/iXBRL markup, script/style content, financial tables, repeated page headers and footers. Keep ordinary prose, financial numbers in prose, negations and cautionary language.
- Normalize whitespace and split sentences using a fixed, recorded sentence-segmentation version.
- Discard fragments with fewer than five whitespace-delimited words.
- Require at least 50 retained sentences and 1,000 prose words in each compared MD&A. Record word/sentence counts and section offsets.
- Feed each sentence to FinBERT. For a sentence exceeding 510 WordPiece tokens, use consecutive nonoverlapping chunks of at most 510 content tokens plus special tokens; average chunk sentiment using content-token weights to obtain one sentence score. Never truncate the entire filing to BERT's first 512 tokens.
- For sentence j, score s_j = p_positive,j - p_negative,j. Read label mappings from the pinned config: Prosus labels 0=positive, 1=negative, 2=neutral.
- Document tone T = the unweighted mean of sentence scores. Neutral sentences remain in this mean.
- Annual tone change delta_T = T_current - T_previous_original_annual_10K.
- Positive: delta_T > 0.01.
- Negative: delta_T < -0.01.
- No meaningful change: -0.01 <= delta_T <= 0.01.
- A one-percentage-point change refers to this probability-difference score, not a predicted-return probability.
- No changed-sentences-only selection, sentence-importance weighting, alternate FinBERT models, or threshold optimization.

Before looking at returns, inspect both extracted sections for every issuer's first usable pair and a stratified sample of 60 sentence predictions from pre-2021 documents (20 per predicted class, fixed seed). Fix extraction and label-order errors; do not tune the investment threshold using these checks.

## 6. Numerical DCF
Use a ten-year free-cash-flow-to-firm model with revenue growth, a fixed normalized operating margin and a fixed sales-to-capital ratio. This avoids independently forecasting many accounting lines while charging for growth-related reinvestment.

Inputs at an event:
- R_0 = latest reported annual revenue.
- R_-3 = revenue three fiscal years earlier, as known at the event.
- g_0 = clip((R_0/R_-3)^(1/3) - 1, -0.05, 0.20).
- m = median of EBIT/revenue for fiscal years 0, -1, -2.
- Tax rate tau = 25%.
- Sales-to-capital ratio s = 2.0: each additional $2 of annual revenue requires $1 of net new operating investment.
- Nominal USD WACC w = 10%.
- Perpetual nominal growth g_inf = 2.5%.

For forecast years y=1,...,10:
- g_y = g_0 + (g_inf - g_0)*(y-1)/9.
- R_y = R_(y-1)*(1+g_y).
- EBIT_y = m*R_y.
- Reinvestment_y = (R_y-R_(y-1))/s.
- FCFF_y = EBIT_y*(1-tau) - Reinvestment_y.

For the terminal year:
- R_11 = R_10*(1+g_inf).
- FCFF_11 = m*R_11*(1-tau) - (R_11-R_10)/s.
- TV_10 = FCFF_11/(w-g_inf).
- EV = sum(FCFF_y/(1+w)^y for y=1,...,10) + TV_10/(1+w)^10.

Equity bridge:
- Equity value = max(0, EV + cash_and_short_term_nonoperating_investments - interest_bearing_debt - preferred_claims - noncontrolling_interests).
- Avoid double-counting short-term investments already included in the selected cash field.
- Include finance-lease debt where reported as borrowing. Keep ordinary operating lease expenses in GAAP EBIT and do not also capitalize/deduct operating lease obligations.
- Missing preferred/minority items may be zero only when source disclosures establish their absence or nonapplicability.
- Divide by the latest actual issuer-wide common shares outstanding publicly disclosed by the event, consistently aggregating share classes with equivalent economic claims.
- Adjust shares and price for splits occurring between the share observation and the decision date. Do not mix a split-adjusted price with an unadjusted share count.
- GAAP EBIT already includes recognized stock compensation: do not add SBC back or subtract it a second time. Explicit option-claim valuation is omitted, which is a model limitation.
- If equity classes have materially different economic claims that cannot be reconciled, skip the event.
- Treat year 1 as the next forecast year from the filing valuation date. No fiscal stub-period adjustment. This is an explicit timing approximation.

Save the ten-year forecast and terminal-value share of EV for every event. Fixed WACC, margins and capital efficiency are deliberate simplifications, not assertions of comparable risk or capital needs across businesses.

The model updates when a new 10-K arrives, but there is no condition requiring value to increase relative to the old DCF. The valuation condition is a level relative to price.

## 7. Decision and execution
Define calendar dates in America/New_York using the actual public acceptance timestamp.
- Day D is the exchange trading date containing a regular-hours/pre-open filing. A filing on an exchange nontrading day is assigned to the next exchange trading date.
- D1 is the first exchange trading date strictly after D.
- D2 is the second exchange trading date strictly after D.
- Example: Tuesday filing, whether before or after the close -> D1 Wednesday, D2 Thursday, absent holidays. Friday after-close filing -> D1 Monday and D2 Tuesday, absent holidays.
- This is a deliberately conservative D+2 calendar convention, not a claim that every case represents exactly two full sessions of information availability.
- Freeze DCF financial inputs and tone as of the event filing. Use corporate-action adjustments known through D1.
- At the D1 close, observe P_D1 and compute upside = DCF_value_per_share/P_D1 - 1.
- Combined entry flag = eligible AND upside > 0.15 AND delta_T > 0.01.
- Submit the entry for execution at the D2 regular-session close. Using the close makes daily CRSP data sufficient.
- Do not screen on the D2 closing price and assume execution at the same price.
- If the security cannot execute at the D2 close due to a halt or missing executable trade, cancel this event's entry. Do not assume a stale quote is an execution.
- Exit at the close 63 exchange sessions after entry. No stop-loss, take-profit, target-price exit, or quarterly signal refresh.
- Sell on the scheduled exit even if an intervening 10-Q changes the business outlook; this is a fixed-horizon research design.
- If a new eligible 10-K event arrives while the old position is still active, ignore that event for all comparable strategies. Ordinarily annual spacing makes this exceptional.

## 8. Portfolio accounting
- Three fixed theme capital budgets, each one-third of NAV.
- At an entry/expiry/corporate-action rebalance, let n_b be the number of active positions in bucket b after the scheduled changes.
- For n_b>0, each active name targets min(1/(3*n_b), 0.10) of total NAV.
- Unused capital remains cash. Do not reallocate an empty bucket's budget to another bucket.
- Rebalance active names at the same exchange close as the event changes; otherwise allow weights to drift. The 10% cap applies to rebalance targets, not intraday mark-to-market drift.
- Targets are decided before the execution auction using available information; numerical close-allocation bookkeeping is a small-account fractional-share approximation. Do not use execution-day closing information to decide whether the signal qualifies.
- No leverage, shorts, derivatives, or borrowing.
- Cash earns the lagged one-month Treasury return proxy supplied by the standard daily risk-free series; use the prior available daily observation. Keep this identical across comparisons.
- Apply 10 basis points to each stock purchase or sale on traded notional, including rebalances; apply 25 bp per side in the single predeclared cost stress test.
- Use total returns, dividends, split adjustments and realized corporate-action proceeds. Do not reinvest dividends a second time if the return series already includes them.
- Include delisting outcomes. With legacy CRSP, combine RET and DLRET where required; with CIZ, respect documented integrated delisting treatment and never add the delisting return twice.
- Do not put takeover target shares received in a stock merger into the universe as an unapproved new constituent. Liquidate such consideration at the first executable close and keep cash thereafter.
- For a missing delisting outcome, do not use a zero return or silently drop the event. Reconcile the corporate action; if unresolved, mark the resulting return series incomplete and report a conservative loss scenario separately.
- After universe formation, ticker changes follow PERMNO/issuer links; a changed ticker is not an exit or a new company.

## 9. Mandatory comparisons and benchmarks
Use one common complete-case, DCF-eligible event sample with valid tone for all four portfolio variants:
A. All eligible filing events; no valuation or tone filter.
B. DCF only: upside > 15%.
C. Tone only: delta_T > 0.01.
D. Combined: both conditions.

A-C use the same prices, execution dates, holding horizons, sizing rules, cash convention and costs as D. Each strategy's target weights depend only on its own active positions. Report how this changes cash exposure.

Benchmarks:
1. Fully invested one-third each in ROBT, IBB and CIBR, with quarterly rebalancing and the same cost convention.
2. For each strategy separately, a matched-exposure benchmark allocating its actual target capital in each bucket to that bucket's ETF and retaining identical cash exposure; rebalance on the same dates and charge the same notional cost assumption.
3. Per-event 63-session stock total return minus the corresponding ETF's total return over exactly the same entry/exit dates. This is benchmark-relative performance, not a dollar-neutral arbitrage return.
4. Because company weights drift between rebalances, also report realized beta/sector exposures; the matched benchmark is an approximate sector/cash control rather than proof of zero factor exposure.

## 10. Results and predetermined interpretation
Required outputs:
- Formation universe, holdings provenance and company exclusion ledger.
- All annual events, eligibility failures and coverage by year/theme.
- Every DCF forecast, tone score, decision price, signal flag and scheduled trade date.
- Trade ledger with quantities/notional, costs, dividends/corporate actions, and realized entry/exit values.
- Four net NAV series and their matched-exposure benchmark series.
- Counts of trades and unique companies; average capital invested, theme weights, turnover and costs.
- Average and median 63-session ETF-relative event return, hit rate, and results by theme/year.
- Annualized net return, excess Sharpe using the shared cash series, volatility and maximum drawdown. Keep portfolio Sharpe separate from per-event statistics.
- Difference between combined and DCF-only results, including their different cash allocations.
- Results for 2021-2023 and the frozen 2024-2025 chronological holdout separately.
- Leave-one-company-out results and the share of P&L contributed by the best company.
- Indicative 95% intervals from 2,000 synchronized moving-block bootstrap draws of paired daily portfolio/benchmark return vectors using 63-session blocks. Resample the common calendar jointly across variants. Five years is short; bootstrap intervals do not create independent filing events.

One diagnostic valuation sensitivity:
- Recompute DCF-only and combined variants at WACC 8% and 12%, leaving every other rule fixed.
- Report these alongside the main 10% case. Do not select and rename the best WACC as the main strategy.
- Also report the one cost stress at 25 bp per side.
- Do not search tone thresholds, growth caps, holding periods, theme definitions or margin filters after inspecting performance.

A promising result for further research would have positive combined benchmark-relative performance, incremental improvement over the DCF-only screen in the frozen 2024-2025 period, and no dependence on a single company or the most favorable WACC. This is a screening standard, not a statistical discovery claim.
If combined entries number fewer than 30 overall or fewer than 10 in 2024-2025, label the result a feasibility/small-sample result. Keep and report it rather than relaxing rules to manufacture trades.

## 11. Deliberate limits
- Fixed end-2020 cohort; later IPOs, changing market-cap leadership and a dynamically reconstituted strategy are outside the test.
- ETFs define broad themes; this is not a pure-play AI or an all-medicine universe.
- Profitable-company eligibility omits many emerging cybersecurity and biotech firms.
- Simple constant normalized margin, 10% WACC, 2x sales/capital and no explicit patent/clinical model.
- No attempt to isolate the 10-K's new information from earlier earnings releases in version 1. The four-way comparison measures incremental usefulness in this implementation, not a causal information effect.
- FinBERT sentence probabilities are text-classification scores, not calibrated probabilities of investment success.
- Pre-2021 filings may be scored as historical baseline inputs for post-release trades, but no pre-2021 trading track record is claimed for this checkpoint.
- The unrun specification cannot establish profitability or confirm subscriptions/data completeness.

## Primary sources consulted
1. Original Prosus FinBERT weight release, 2020-12-24:
https://huggingface.co/ProsusAI/finbert/commit/5fcfed04a2ca89adf4170ec0a4715103ed7745db
2. Pinned model configuration:
https://huggingface.co/ProsusAI/finbert/blob/5fcfed04a2ca89adf4170ec0a4715103ed7745db/config.json
3. Current Prosus model card, training, output labels and terms:
https://huggingface.co/ProsusAI/finbert/blob/main/README.md
4. FinBERT original research:
https://arxiv.org/abs/1908.10063
5. Alternate FinBERT model (reviewed but not selected):
https://huggingface.co/yiyanghkust/finbert-tone/blob/main/README.md
6. Official BERT documentation:
https://huggingface.co/docs/transformers/model_doc/bert
7. Feldman et al., Management's tone change, post earnings announcement drift and accruals:
https://bschool-en.huji.ac.il/sites/default/files/businesshe/files/managements_tone_change_post_earnings_announcement_drift_and_accruals_0.pdf
8. Damodaran, revenue growth, operating margins and reinvestment:
https://pages.stern.nyu.edu/~adamodar/pdfiles/valn2ed/ch23.pdf
https://pages.stern.nyu.edu/~adamodar/pdfiles/valn2ed/ch31b.pdf
9. Compustat restatement/version mechanics:
https://wrds-www.wharton.upenn.edu/documents/2180/WRDS_SP_Webinar_Feb_002.pdf
10. SEC EDGAR data APIs:
https://www.sec.gov/search-filings/edgar-application-programming-interfaces
11. SEC Form N-PORT datasets, public holdings history since 2019:
https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets
12. Theme-provider descriptions and fund inception:
https://www.ftportfolios.com/Retail/ETF/ETFsummary.aspx?Ticker=ROBT
https://www.ftportfolios.com/ETF/CIBR
https://www.blackrock.com/us/individual/literature/fact-sheet/ibb-ishares-biotechnology-etf-fund-fact-sheet-en-us.pdf
