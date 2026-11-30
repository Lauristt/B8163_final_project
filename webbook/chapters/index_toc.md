<div class="book-hero">
<p class="eyebrow">B8163 · Group 2 · Research webbook</p>
<p class="hero-title">From financial filings<br>to a testable portfolio.</p>
<p class="hero-deck">Follow the data, inspect the signals, and understand every step between a company filing and a portfolio return.</p>
<div class="hero-meta"><span>2021–2025 study</span><span>Dictionary tone</span><span>Independent cash DCF</span></div>
</div>

<div class="metric-strip">
<div><strong>444</strong><span>screened issuers</span></div>
<div><strong>15,455</strong><span>valid company-month valuations</span></div>
<div><strong>60</strong><span>monthly formations</span></div>
<div><strong>75 / 25</strong><span>long / short capital budgets</span></div>
</div>

## The research question

Can a simple agreement rule between changes in management's language and
cash-flow valuation form an interpretable portfolio? This book documents the
implemented experiment and its limitations. It is a record of an exploratory
course project, not evidence of a deployable trading edge.

Tone and valuation are evaluated **separately**. The active strategy does not
feed tone into growth forecasts. It holds all names that satisfy the fixed
positive or negative joint thresholds, with equal weights within each side.

```{toctree}
:maxdepth: 1
:caption: Research chapters
Data preparation <data_preparation>
Tone <tone>
DCF <dcf>
Strategy <strategy>
Backtest <backtest>
Analytics <analytics>
```

```{toctree}
:maxdepth: 1
:caption: Evidence and implementation
Chart gallery <gallery>
Data inventory <source_inventory>
Full procedure <procedure>
Reproduce and publish <reproduce>
DCF price interface <dcf_interface>
```

## Read the result in context

![Wealth paths for combined, long-only, short-only and SPY portfolios](_static/figures/analytics/comparison.png)

The combined portfolio returned **33.68%** over the study, versus **95.43%** for
SPY. Its daily excess-return Sharpe was **0.339**, versus **0.680** for SPY; its
maximum drawdown was **−11.52%**, versus **−24.50%**. SPY is market context, not
an exposure-matched benchmark: the combined strategy targets 50% net exposure.
The standalone sides in this chart are each 100% gross, so their wealth paths
are not additive components of the combined portfolio.

[Explore the backtest](backtest.md) · [Browse all figures](gallery.md) ·
[Review the source repository](https://github.com/Lauristt/B8163_final_project)
