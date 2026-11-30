# Strategy

<p class="chapter-deck">Two independent thresholds decide direction. Capital budgets decide size.</p>

## The joint rubric

| Tone change | DCF upside | Decision |
| --- | --- | --- |
| Greater than +0.001 | Greater than +15% | Long |
| Less than −0.001 | Less than −15% | Short |
| Anything else | Anything else | No position |

Both signals must be finite, the observed market price must be positive and
the estimated DCF price must be positive. A negative modeled equity value is
not automatically a short. The inequalities are strict: values exactly on the
boundary do not qualify.

## Why 75/25 does not determine the number of stocks

Every qualifying name is selected; there is no top-ten cutoff or sector cap.
With L qualifying longs and S qualifying shorts:

```text
weight of each long  = +0.75 / L
weight of each short = −0.25 / S
```

The counts emerge from the data. With 30 longs and 50 shorts, each long gets
+2.5% of NAV and each short −0.5%. This is an illustrative allocation, not a
specific saved month. A side without qualifying names leaves its budget as cash;
the strategy never loosens a threshold to fill a quota.

Long and short budgets, tone/DCF thresholds, borrowing assumptions and costs
are editable under `[joint_portfolio]` in `config/project.toml`. At a fully
invested 75/25 formation, gross target exposure is 100% and net exposure 50%.

## What the saved signals selected

| Stage after valid valuation | Company-months |
| --- | ---: |
| Numerically valid DCF | 15,455 |
| Excluded for nonpositive cash-DCF price | 1,633 |
| Positive price but no joint signal | 9,149 |
| Long signals | 2,296 |
| Short signals | 2,377 |

Across 60 formations, long counts range from 20–76 and short counts from 5–76.
There are 208 distinct long issuers and 231 distinct short issuers; the sets can
overlap across time. The 4,673 selected company-months become holding-period
records in the analytics.

![Monthly long and short selection counts](_static/figures/portfolio/selection_counts.png)

## Formation and execution

Use information eligible at the last trading session of the month. Execute
orders at the **next trading session's close**. The first formation is December
31, 2020, with execution January 4, 2021. The last formation is November 28,
2025, with execution December 1, 2025. Existing positions earn execution-day
returns before rebalancing; new positions start earning returns afterward.

![Daily gross and net exposure](_static/figures/portfolio/exposures.png)

Exposure drifts between rebalances. Cash includes short-sale proceeds; a 50%
accounting cash balance in a 75/25 book is not 50% freely investable cash.

## Active versus archived experiments

The old `[research]` configuration retains four valuation variants, a top-ten
rule and a tone-to-growth mapping for historical reproducibility. They are not
the active joint portfolio's selection rules. The current default entrypoint
uses `[joint_portfolio]` and the independent cash-price contract.

Source: [`research/signals.py`](https://github.com/Lauristt/B8163_final_project/blob/main/research/signals.py)
and [`joint.py`](https://github.com/Lauristt/B8163_final_project/blob/main/research/joint.py).
[Continue to backtest](backtest.md).
