# Analytics

<p class="chapter-deck">Explain where the portfolio made and lost money, without changing its selections.</p>

## Separate views of the two sides

The long-only and short-only curves each simulate 100% gross exposure using the
same qualifying names and the source's cost/borrowing conventions. They answer
how each standalone rule performed; they are not two curves to average into
the combined strategy.

![Standalone long-only portfolio](_static/figures/analytics/long_only.png)

![Standalone short-only portfolio](_static/figures/analytics/short_only.png)

## Holding-period and attribution tables

`holdings_period_returns.csv` contains 4,673 selected and executable
holding-period records: dates, ticker, PERMNO/GVKEY, sector, signals, entry
weight, stock return, signed position return, borrow cost and NAV contribution.
A continuing security gets a new record after each monthly rebalance.

| Local table | Unit of observation | What it answers |
| --- | --- | --- |
| `holdings_period_returns.csv` | Security × holding period | Which names were held, at what weight, and with what result? |
| `position_daily_attribution.csv` | Security × trading day | Do position P&L and borrow costs reconcile to the book? |
| `period_attribution.csv` | Portfolio × period | How did long/short P&L, cash interest, borrow and trading costs add up? |
| `bleeding_all.csv` / `bleeding_top3.csv` | Losing position × period | Which positions lost the most portfolio capital? |
| `drawdown_episodes.csv` | Portfolio × drawdown episode | When did the decline start, bottom and recover? |
| `sector_concentration.csv` | Sector × formation | How concentrated was each side and the gross book? |
| `concentration_metrics.csv` | Formation | What were gross HHI and effective sector count? |

These tables stay local. This webbook publishes explanatory metadata and the
already-shared figures, not downloadable licensed security-level observations.

## Return definitions matter

`stock_total_return` compounds the underlying CRSP total returns. A signed
position return divides actual signed holding P&L by absolute entry notional;
distributions remain cash rather than being reinvested. A short position's
loss therefore has the opposite economic direction to the stock's gain.
After-borrow position return further deducts the accrued assumed borrow cost.

Periods begin just after execution-close rebalancing and end at the following
execution close, or an earlier terminal exit. Entry-day returns do not accrue
to new positions. Loss rankings include borrow costs but exclude trading costs
and cash interest, which remain separately reconciled portfolio components.
Contributions add within a period; they should not be compounded as standalone
returns across periods.

## Drawdown analysis

![Underwater paths for the four portfolios](_static/figures/analytics/drawdowns.png)

An initial NAV of 1 counts as a peak, so opening losses are included. Episodes
retain unrecovered end-of-sample declines; underwater-session counts exclude
the recovery session. A separate local table identifies the three largest
negative position contributions from each combined-portfolio peak to trough.

## Monthly largest losses

Each formation has a chart ranking its three largest losses by **after-borrow
contribution to entry portfolio NAV**, not by the stock's percentage return.
Ties break by PERMNO. The saved run contains 180 such records across 60 months.

[Open the monthly chart browser](gallery.md#monthly-loss-browser) or
[download all 60 charts as one PDF](_static/figures/analytics/bleeding_all_periods.pdf).

## Concentration uses historical sectors

![Average sector concentration](_static/figures/analytics/sector_concentration.png)

![Largest sector share through time](_static/figures/analytics/sector_concentration_time.png)

Labels use formation-date Compustat historical **GICS sectors**, not manual
classification from today's company descriptions. These are broad sectors,
not detailed industries or sub-industries. Opposite signs do not hide gross
concentration: the denominator is absolute long plus short exposure.

Gross HHI is the sum of squared sector shares; its inverse is the effective
sector count. Average concentration includes zero-exposure months. These are
formation-date weights rather than daily drifting sector exposures.

Source: [`analytics/attribution.py`](https://github.com/Lauristt/B8163_final_project/blob/main/analytics/attribution.py),
[`build.py`](https://github.com/Lauristt/B8163_final_project/blob/main/analytics/build.py)
and [`plots.py`](https://github.com/Lauristt/B8163_final_project/blob/main/analytics/plots.py).
[Read the full procedure](procedure.md).
