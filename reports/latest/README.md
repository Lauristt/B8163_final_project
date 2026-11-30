# Latest independent-signal long/short figures

Tracked presentation figures for the 2021–2025 study, targeting 75% long and
25% short. These are generated outputs; downloaded inputs remain local.

- [Long/short/combined/SPY comparison](analytics/comparison.png)
- [Long-only](analytics/long_only.png) and [short-only](analytics/short_only.png)
- [Drawdowns](analytics/drawdowns.png)
- [Average sector concentration](analytics/sector_concentration.png)
- [Sector concentration through time](analytics/sector_concentration_time.png)
- [Monthly three largest losing positions, all periods](analytics/bleeding_all_periods.pdf)
- [Monthly loss figures](analytics/bleeding_by_period/)
- [Combined portfolio](portfolio/cumulative_returns.png)
- [Selection counts](portfolio/selection_counts.png)
- [Portfolio exposures](portfolio/exposures.png)

Each line/bar figure has PNG and editable SVG exports. Internal grayscale and
QA contact sheets are excluded. `figure_manifest.json` records each exported
file's SHA-256, run name, source manifest hash and strategy configuration.

Standalone long/short portfolios each use 100% gross exposure; they are not
additive NAV components of the combined portfolio. SPY is market context.
Monthly loss contributions include borrowing fees but exclude transaction
costs and cash interest. The cost/short-availability assumptions are explained
in [analytics methods](../../analytics/README.md).

To recreate from the local frozen source data, run the joint build/replay and
analytics commands in the methods document, then:

```sh
python -m analytics.publish
```

The publisher copies validated presentation files from the local result caches;
it does not recalculate performance. The numeric source CSVs and licensed data
are not included in this tracked figure directory.
