# Portfolio analytics

Open `results/joint-75-25/index.html` for the generated report, or open
`explore.ipynb` for pandas DataFrames and filters. Generated tables and figures
are local and Git-ignored because they derive from licensed source data.
Source code and the notebook are portable and shareable.

Run from the repository root with the existing environment:

```sh
python -m analytics.build --from-run outputs/research/joint-75-25 \
  --output-dir analytics/results/joint-75-25
```

Choose a new output directory for another run. The command uses frozen local
inputs, with no WRDS connection or extra credentials. To change portfolio
settings, construct a new portfolio first, then pass its directory here.
The analytics never changes signals or portfolio selection.

## What is included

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

## Return definitions and period boundaries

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

## Industry classification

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

## Validation

`manifest.json` records source/code hashes and assumptions. The builder fails
if position P&L/borrow fail daily reconciliation or if period P&L plus cash
interest less costs fails to equal the saved portfolio NAV change. Unit tests
cover entry-day exclusion, short dividends, terminal returns, calendar-day
borrowing, initial drawdowns and unrecovered episodes. Charts are exported in
SVG and 300-dpi PNG, with loss charts also in a multipage PDF.
