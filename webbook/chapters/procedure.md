# Full procedure

This appendix assembles the existing method documents for the **active**
independent-signal portfolio. The six chapters provide the guided explanation;
this page retains the detailed operational and accounting conventions.

## Portfolio rules and timing

[Canonical source](https://github.com/Lauristt/B8163_final_project/blob/main/references/JOINT_SIGNAL_PORTFOLIO.md)


The active course strategy uses two separate signals, with no tone adjustment
to DCF growth. The earlier four-variant experiment remains an archive.

### Rules and editable settings

Edit `[joint_portfolio]` in `config/project.toml`:

| Setting | Current value | Meaning |
| --- | --- | --- |
| `long_weight` | 0.75 | Long notional / portfolio NAV at rebalance |
| `short_weight` | 0.25 | Absolute short notional / NAV at rebalance |
| `tone_threshold` | 0.001 | Dictionary tone change, 0.1 percentage point |
| `dcf_threshold` | 0.15 | DCF value / market price minus one |
| `borrow_rate` | 0.02 | Assumed annual short borrowing charge |
| `cost_bps` | 10.0 | Cost per traded notional, on each buy/sell |
| `collateral_rebate_fraction` | 0.0 | Fraction of RF earned on restricted collateral |

Long when tone change **exceeds +0.001** AND DCF upside **exceeds +15%**.
Short when tone change **is below −0.001** AND DCF upside **is below −15%**.
Both signals must be finite, market price positive and estimated DCF price
positive. Nonpositive DCF values are excluded, rather than treated as shorts.
Boundary values, neutral signals and conflicting signals produce no position.
The dictionary, sentence comparison and dated financial eligibility are
inherited from the WRDS rebuild. The cash DCF variant has unadjusted growth;
no tone or combined valuation variant enters selection.

All qualifying names are held, equally weighted within each side. With L longs
and S shorts, weights are +0.75/L and −0.25/S. Counts are determined by signals,
not by the capital split. No top-ten ranking or sector cap applies. If a side
has no qualifying names, its budget stays cash. Weights must sum to 1 in
absolute target exposure; changing them never changes the signal thresholds.

### Run and reproduce

From the repository root, after producing the saved WRDS valuation run:

```sh
python project.py research joint --from-run outputs/research/full-wrds \
  --long-weight 0.75 --short-weight 0.25 \
  --tone-threshold 0.001 --dcf-threshold 0.15 --borrow-rate 0.02 \
  --workers 2 --verify-concurrency --plot \
  --output-dir outputs/research/joint-75-25
```

Use a new output directory for each experiment, or omit `--output-dir` for a
unique timestamped directory. Omit parameter overrides to use the TOML file.
Supplying only `--long-weight 0.60` automatically sets short weight to 0.40;
supplying both requires their sum to equal 1.

Replay the frozen inputs without network access or WRDS credentials:

```sh
python project.py research joint-replay \
  --from-run outputs/research/joint-75-25 --workers 2 --verify-concurrency
```

A fresh data acquisition still requires each collaborator's own credentials.
Outputs, market data and credentials stay local and are excluded from Git.
`research/signals.py` selects names; `research/long_short.py` accounts for
positions; `research/joint.py` builds and replays; `research/joint_plots.py`
exports figures. Serial and parallel selection must agree exactly.

### Timing and accounting

Signals use month-end information. Orders execute at the next trading session's
close; new positions do not earn that execution day's return. Existing holdings
earn returns before rebalancing. Unexecutable new entries remain cash, without
rescaling other names. An unexecutable held rebalance or missing held return
stops the simulation. Positions remain marked to market at the study end;
there is no final liquidation charge.

Price-only returns mark signed positions. Total return minus price-only return
is paid into cash for longs and deducted for shorts. Terminal total returns
settle a position once, without adding a second delisting return. Trading costs
apply to absolute signed changes, including closing/reversing positions.
Borrow fees accrue on prior short notional using actual calendar days / 365.

At a 75/25 rebalance, gross exposure is 100% and net exposure 50%. Accounting
cash is 50% of NAV: 25% restricted against short liabilities and 25% unrestricted.
The latter earns RF; collateral earns the configured RF fraction. Cash balance
includes short proceeds and must not be interpreted as entirely unused capital.
Exposures drift between monthly rebalances. Daily wealth identities are checked.

This is a course simulation assuming unlimited short availability, with no
recalls, broker margin calls or security-specific financing. The 2% borrowing
fee is an assumption, not observed securities-lending data. Previously viewed
historical results are exploratory; SPY is market context with different net
exposure, not an exposure-matched alpha benchmark.

### Saved 75/25 result, January 2021–December 2025

The source universe contains 444 companies. Financial, tone, market and DCF
eligibility yield 15,455 valid monthly valuations across 386 companies.
Of these, 1,633 nonpositive cash-DCF observations are excluded; 9,149 fail the
joint rubrics; 2,296 are long signals and 2,377 short signals. These are
company-month counts, not distinct companies. Across 60 formations, longs
range from 20 to 76 and shorts from 5 to 76. There are 208 distinct long issuers
and 231 distinct short issuers; an issuer can appear on both sides over time.

| Result after costs | Value |
| --- | ---: |
| Cumulative return | 33.68% |
| Annualized return | 6.00% |
| Annualized volatility | 8.61% |
| Maximum drawdown | −11.52% |
| Return with 0% assumed borrow fee | 37.05% |
| Return with 5% assumed borrow fee | 28.79% |

The 0% and 5% cases are cost sensitivity checks, not a search for the best fee.
Inspect `signal_ledger.csv` for every eligible observation and exclusion,
`monthly_selection.csv` for counts/weights, `joint_trades.csv` for executed
trades, and `joint_daily.csv` for daily performance and exposures. Source and
code hashes are in `manifest.json`; offline replay checks all daily numeric
columns and trades to 1e-12 tolerance and events exactly.
## Analytics definitions and reconciliation

[Canonical source](https://github.com/Lauristt/B8163_final_project/blob/main/analytics/README.md)


Open `results/joint-75-25/index.html` for the generated report, or open
`explore.ipynb` for pandas DataFrames and filters. Generated tables and figures
are local and Git-ignored because they derive from licensed source data.
Source code and the notebook are portable and shareable.
Selected presentation figures are now tracked in `reports/latest` and embedded
in this webbook; the underlying data tables remain local.

Run from the repository root with the existing environment:

```sh
python -m analytics.build --from-run outputs/research/joint-75-25 \
  --output-dir analytics/results/joint-75-25
```

Choose a new output directory for another run. The command uses frozen local
inputs, with no WRDS connection or extra credentials. To change portfolio
settings, construct a new portfolio first, then pass its directory here.
The analytics never changes signals or portfolio selection.

### What is included

- `figures/long_only.*`, `short_only.*`: independently simulated, 100% gross
  long-only and 100% gross short-only portfolios with the same qualifying names.
- `figures/comparison.*`: both standalone portfolios, actual 75/25 combined
  portfolio, and SPY on one graph. Standalone NAVs are not additive components
  of combined NAV. SPY has different exposure and is only market context.
- `tables/holdings_period_returns.csv`: every selected and executable position,
  entry/period-end/actual-exit dates, ticker, PERMNO, GVKEY, sector, signal values,
  weight, underlying stock total return, signed position return, borrowing fee
  and contribution to portfolio NAV. A continuing stock gets a new observation
  each monthly rebalance. Terminal settlements stop further P&L and fees.
- `tables/period_attribution.csv`: actual portfolio long/short P&L, borrow,
  cash interest and trading-cost contributions; these sum to period return.
- `tables/position_daily_attribution.csv`: daily position P&L and borrowing
  expense, reconciled separately to the saved portfolio's daily long and short
  P&L and borrowing costs. Dollar-like values are in units of initial NAV=$1.
- `tables/bleeding_all.csv`: every position with negative after-borrow P&L.
- `tables/bleeding_top3.csv`: worst three per period by contribution to entry
  portfolio NAV, not by the stock's percentage return. Short losses have the
  economically correct sign. Ties break by PERMNO. If fewer than three positions
  lose, only those losses are included.
- `figures/bleeding_by_period/`: one labeled bar plot per formation period;
  `figures/bleeding_all_periods.pdf` collects all 60 monthly plots.
- `figures/drawdowns.*`, `tables/drawdown_episodes.csv`: underwater paths and
  peak/trough/recovery episodes for all four strategies, including unrecovered
  episodes. Initial NAV=1 counts as a peak, so initial trading losses are kept.
  Underwater duration counts below-peak trading sessions, excluding recovery.
- `tables/drawdown_top3_positions.csv`: three largest negative position
  contributions from each combined-portfolio peak through its trough.
- `tables/sector_concentration.csv`: long, short, gross and net sector weights
  at each entry close; shares within each side and within gross exposure.
- `tables/concentration_metrics.csv`: largest sector, gross-exposure sector HHI
  (sum of squared shares), and effective sector count (1/HHI).
- `figures/sector_concentration.*`: mean sector shares across all 60 formations,
  explicitly counting zero exposure when a sector is absent in a month.
- `figures/sector_concentration_time.*`: largest sector share through time.
- `tables/performance_summary.csv` and daily tables: underlying performance
  DataFrames for the plots. CSV returns/weights are decimals: 0.10 means 10%.

### Return definitions and period boundaries

Each period starts just after execution-close rebalancing and finishes at the
next execution close; the final period finishes at the sample end. New positions
do not earn entry-day returns. The prior period's holdings earn next-execution
-day returns before rebalance. `position_end` records an earlier terminal exit.

`stock_total_return` compounds CRSP total returns (dividends reinvested).
`position_gross_return` is signed holding P&L / absolute entry notional, with
cash distributions not reinvested, matching portfolio accounting. These can
differ. A short's position return is economically opposite the underlying
stock move, with dividends paid. `position_net_borrow_return` additionally
subtracts actual accrued assumed borrow charges.

Position loss rankings include borrowing but exclude trading costs and cash
interest, which have no unique allocation to individual continuing positions.
Those are explicit separate rows/columns in portfolio attribution. Period
portfolio return includes costs at the ending rebalance, excludes costs at its
starting rebalance. Consequently the first opening cost is outside this
close-to-close period series; full daily performance includes it. There is no
hypothetical liquidation at sample end. Position contributions are additive
within a period, not directly compoundable across periods.

Standalone portfolios retain the source's trading cost, borrowing and collateral
assumptions. The source defaults are 10 bps per traded notional, 2% annual
borrowing on shorts and zero rebate on restricted collateral. Unlimited short
availability is assumed. This is a historical course simulation.

### Industry classification

The saved run includes **historical GICS sectors** from Compustat `co_hgic`,
selected at the formation date. We retain those codes rather than assigning
companies to industries by reading their current descriptions. Labels follow
[S&P's GICS sector classification](https://www.spglobal.com/spdji/en/landing/topic/gics/).
GICS sectors are the broadest classification level; these are **sector**
concentrations, not detailed GICS industries or sub-industries. No finer
classification is invented. Unknown codes remain `Unclassified`.

Concentration uses absolute long plus short exposures as the denominator, so
opposite positions cannot hide a concentrated gross book. Separate net weights
show offsets. Within-side weights use that side's actual invested notional.
These are formation-date concentrations; they do not claim daily drifting
sector exposures or attribution to sector benchmarks.

### Validation

`manifest.json` records source/code hashes and assumptions. The builder fails
if position P&L/borrow fail daily reconciliation or if period P&L plus cash
interest less costs fails to equal the saved portfolio NAV change. Unit tests
cover entry-day exclusion, short dividends, terminal returns, calendar-day
borrowing, initial drawdowns and unrecovered episodes. Charts are exported in
SVG and 300-dpi PNG, with loss charts also in a multipage PDF.
