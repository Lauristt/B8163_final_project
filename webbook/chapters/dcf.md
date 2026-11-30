# DCF

<p class="chapter-deck">A deterministic mapping from a dated financial snapshot and market inputs to a per-share value.</p>

## The active cash-flow model

For each of the latest three admissible annual observations:

```text
annual FCFF = CFO + interest expense × (1 − 0.21) − capital expenditure
cash margin = median(annual FCFF / annual revenue)
```

CFO already incorporates operating working-capital movements. The active cash
variant therefore does **not** add the separate NWC cash-flow adjustment again.
Accruals `(net income − CFO) / average assets` are recorded as diagnostics;
there is no additional accrual penalty or stock-selection threshold.

Starting revenue is last fiscal-year revenue, updated by current YTD minus
prior-year YTD when a compatible bridge exists. Initial growth is the three-year
annual revenue CAGR, clipped to **−5% to +20%**. Five forecast growth rates move
linearly from that initial rate to **2.5%** terminal growth. Revenue compounds
at each rate; projected FCFF equals projected revenue times the fixed margin.
**Tone never changes this growth path.**

## Discount rate and equity bridge

```text
cost of equity = lagged 10-year Treasury yield + beta × 5%
cost of debt = latest annual interest / average current-and-prior annual debt
WACC = [market equity × cost of equity
        + debt × cost of debt × (1 − 21%)] / (market equity + debt)

terminal value = FCFF(year 5) × (1 + 2.5%) / (WACC − 2.5%)
enterprise value = PV(five explicit FCFFs) + PV(terminal value)
equity value = enterprise value − debt + cash − other disclosed claims
DCF price = equity value / decision-date split-adjusted common shares
upside = DCF price / decision market price − 1
```

Beta uses up to 60 complete monthly excess-return observations against SPY,
with at least 36 observations. DGS10 uses the latest valid observation strictly
before the decision; daily Fama–French RF serves a different purpose in excess
returns and cash accounting. WACC must exceed terminal growth. Negative
calculated prices remain recorded but are excluded by portfolio selection.

## What differs from the classroom example

| Component | Lecture-compatible demonstration | Active historical research model |
| --- | --- | --- |
| Financial data | Current Yahoo inputs | Dated Compustat PIT with SEC reconciliation |
| Forecast cash flow | Mean historical component ratios | Median of three annual cash-FCFF margins |
| Growth | Mean historical year-on-year growth | Clipped three-year CAGR, fading to terminal growth |
| Risk-free rate | Fixed 4% | Lagged historical DGS10 |
| Terminal growth | 4% | 2.5% |
| Beta / premium | Daily benchmark calculation against `^GSPC` | Monthly SPY excess-return beta; fixed 5% premium |
| Claims and shares | Lecture bridge | Dated cash/debt/other claims and reconciled share basis |

The common core is discounted FCFF plus a perpetual terminal value, followed
by an enterprise-to-equity bridge. The historical model is an adaptation of
that framework, not identical classroom parameterization.

## An independent price interface

`dcf/historical.py` contains the pure historical estimation functions.
A colleague may implement `price(snapshot, risk, spec)` or supply a versioned
JSON/CSV price file keyed by `(decision, permno)`. Portfolio construction reads
that price, calculates upside and applies its independent rules.

The contract requires complete keys, an availability date no later than the
decision, USD currency, the matching per-share date basis, a model identifier
and explicit exclusions. It rejects duplicate or missing keys. The exporter
stamps availability under the provider's declared contract; it does not prove
that a custom model avoided future information.

[Read the complete interface and commands](dcf_interface.md).
The refactor reproduced all **15,490** saved valuation records exactly.

## Model limits that remain

There is no beta shrinkage/floor, minimum WACC–growth spread beyond positivity,
or economic cap on modeled upside. A fixed historical margin may extrapolate
unusual cash flows; terminal values can dominate enterprise value. Numerical
validity is not economic plausibility. The current strategy uses fixed
thresholds, not a top-ten ranking of raw upside, but it still inherits these
valuation errors. Improving those assumptions is a future model experiment,
not part of this documented baseline.

Source: [`dcf/historical.py`](https://github.com/Lauristt/B8163_final_project/blob/main/dcf/historical.py),
[`dcf/interface.py`](https://github.com/Lauristt/B8163_final_project/blob/main/dcf/interface.py).
[Continue to strategy](strategy.md).
