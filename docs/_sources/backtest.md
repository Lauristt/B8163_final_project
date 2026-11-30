# Backtest

<p class="chapter-deck">Account for signed positions, distributions, cash and trading costs before interpreting performance.</p>

## Daily accounting

A position is a signed market value. Each day, `retx` marks that value; the
signed distribution component `ret − retx` is added to cash. Longs receive
distributions and shorts pay them. CRSP CIZ terminal returns settle a position
once—no separate legacy delisting return is added again.

Trading costs are **10 basis points per absolute traded notional**, including
closing or reversing positions. The rebalance solves for post-cost capital,
so target weights do not borrow cash simply to pay fees. There is no fictional
final liquidation fee; positions remain marked to market at sample end.

Short proceeds are restricted collateral at current liability value. Unrestricted
cash earns daily RF, while restricted collateral earns the configured fraction
of RF, currently zero. Borrowing costs accrue on prior short notional at an
assumed **2% annual rate using actual calendar days / 365**.

Unexecutable new entries remain cash without redistributing their allocation.
An unexecutable held rebalance or a missing held return stops the simulation;
returns are never filled with zero to keep a curve running.

## Results after modeled costs

| Portfolio | Total return | CAGR | Annual volatility | Excess-return Sharpe | Maximum drawdown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combined 75/25 | 33.68% | 6.00% | 8.61% | 0.339 | −11.52% |
| SPY | 95.43% | 14.40% | 17.12% | 0.680 | −24.50% |
| Standalone long | 60.22% | 9.93% | 15.69% | 0.473 | −20.03% |
| Standalone short | −35.56% | −8.45% | 19.28% | −0.531 | −41.89% |

The sample contains **1,255 trading sessions**. Annualized statistics use 252
trading days. Sharpe uses daily excess return over the same daily RF series.
The standalone portfolios each use 100% gross exposure; they are separately
simulated rather than extracted additive NAV sleeves.

![Portfolio wealth paths and SPY](_static/figures/analytics/comparison.png)

The combined strategy earns less than SPY and has a lower Sharpe. Its shallower
drawdown comes with substantially different market exposure. The comparison
alone is not an alpha estimate or proof that the tone signal adds value.

## Borrowing-cost sensitivity

Keeping selections and all other assumptions fixed, total combined return is
**37.05% at 0% borrow**, **33.68% at 2%**, and **28.79% at 5%**. These are
predeclared cost scenarios, not a fitted financing model. Markit access probes
were downloaded, but no universe-wide lending-fee or availability panel enters
the backtest. Unlimited short availability, no recalls and no broker margin
calls are assumed.

## Reproducibility and interpretation

Frozen inputs, market data and price records support offline replay. Serial and
spawned-process calculations must match. Source/code hashes identify the saved
run; accounting replay checks all daily numerical columns and trades to a
1e-12 tolerance and events exactly. The DCF refactor additionally preserved the
saved signals, orders, trades, daily returns and summaries exactly.

The historical path has already been examined. The former 2024–2025 evaluation
period is no longer an unseen holdout. Complete-case eligibility, valuation
model risk, dictionary limitations and assumed short execution all constrain
what can be inferred from these results.

Source: [`research/long_short.py`](https://github.com/Lauristt/B8163_final_project/blob/main/research/long_short.py)
and [`backtest.statistics`](https://github.com/Lauristt/B8163_final_project/blob/main/research/backtest.py).
[Continue to analytics](analytics.md).
