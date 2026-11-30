"""Figures and local report index, plotted from saved tables."""

from html import escape
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.dates as mdates  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
import pandas as pd  # noqa: E402

STYLES = {
    "Long only": ("#555555", "-"),
    "Short only": ("#888888", "--"),
    "Combined": ("#1F6F5F", "-"),
    "SPY": ("#111111", ":"),
}


def canvas(title, ylabel, note, size=(7, 4.5)):
    r"""Execute canvas with explicit inputs.

    >>> fig, ax = canvas('Title', 'NAV', 'Note')
    >>> ax.get_ylabel()
    'NAV'
    >>> plt.close(fig)
    """
    fig, ax = plt.subplots(figsize=size)
    fig.subplots_adjust(left=0.14, right=0.96, bottom=0.22, top=0.79)
    fig.text(0.14, 0.94, title, fontsize=11, weight="bold")
    fig.text(0.14, 0.04, note, fontsize=8, color="#555555")
    ax.set_ylabel(ylabel)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#E8E8E5", linewidth=0.5)
    ax.yaxis.set_major_locator(plt.MaxNLocator(5))
    return fig, ax


def save(fig, folder, name):
    r"""Execute save with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     fig, ax = canvas('Title', 'NAV', 'Note')
    ...     save(fig, p, 'chart')
    ...     sorted(x.suffix for x in p.iterdir())
    ['.png', '.svg']
    """
    fig.savefig(folder / (name + ".png"), dpi=300)
    fig.savefig(folder / (name + ".svg"))
    plt.close(fig)


def plot_all(output, frames, monthly, spec):
    r"""Execute plot all with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     plot_all(Path(folder), {}, None, {})
    Traceback (most recent call last):
    ...
    KeyError: 'cost_bps'
    """
    figures = output / "figures"
    figures.mkdir()
    bleeding = figures / "bleeding_by_period"
    bleeding.mkdir()
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "axes.linewidth": 0.6,
            "svg.fonttype": "none",
        }
    )
    note = (
        f"Monthly; {spec['cost_bps']:g} bps/trade; assumed borrow "
        f"{spec['borrow_rate']:.0%}/year.\n"
        "Standalone sides: 100% gross each. SPY: market context. "
        "Single historical path."
    )
    (output / "visual_spec.json").write_text(
        json.dumps(
            {
                "sources": "tables/*.csv",
                "forms": ["time series", "horizontal bars"],
                "focal": "Combined portfolio",
                "uncertainty": "Single historical path",
                "dimensions_inches": [7, 4.5],
                "formats": ["png", "svg", "pdf"],
                "loss_ranking": (
                    "Negative net-borrow P&L / entry portfolio NAV"
                ),
                "classification": (
                    "Historical GICS sectors, no manual inference"
                ),
            },
            indent=2,
        )
    )
    for name, labels in [
        ("long_only", ["Long only"]),
        ("short_only", ["Short only"]),
        ("comparison", ["Long only", "Short only", "Combined", "SPY"]),
        ("drawdowns", list(STYLES)),
    ]:
        dd = name == "drawdowns"
        title = (
            "Drawdowns from prior peaks"
            if dd
            else {
                "long_only": "Long-only portfolio",
                "short_only": "Short-only portfolio",
                "comparison": "Long, short and combined portfolios versus SPY",
            }[name]
        )
        fig, ax = canvas(title, "Drawdown (%)" if dd else "Value of $1", note)
        for label in labels:
            data = frames["performance_daily"].query("strategy == @label")
            y = data.drawdown * 100 if dd else data.nav
            color, style = STYLES[label]
            ax.plot(
                pd.to_datetime(data.date),
                y,
                label=label,
                color=color,
                linestyle=style,
                linewidth=1.7 if label == "Combined" else 1.1,
            )
        ax.xaxis.set_major_locator(mdates.YearLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.legend(
            loc="lower left",
            bbox_to_anchor=(0, 1.01),
            ncol=4,
            frameon=False,
            fontsize=8,
        )
        save(fig, figures, name)
    sectors = frames["sector_concentration"]
    means = (
        sectors.pivot(
            index="execution", columns="sector", values="share_of_gross"
        )
        .fillna(0)
        .mean()
        .sort_values()
    )
    fig, ax = canvas(
        "Average sector concentration",
        "GICS sector",
        "Equal average across formation months; denominator is gross "
        "long + short exposure.\nHistorical sector classification; "
        "not detailed industries.",
    )
    ax.barh(range(len(means)), means.values * 100, color="#1F6F5F")
    ax.set_yticks(range(len(means)), means.index)
    ax.grid(False)
    ax.xaxis.set_major_locator(plt.MaxNLocator(5))
    ax.set_xlabel("Share of gross exposure (%)")
    ax.set_ylabel("")
    fig.subplots_adjust(left=0.34)
    save(fig, figures, "sector_concentration")
    fig, ax = canvas(
        "Sector concentration through time",
        "Share of gross (%)",
        "Largest sector share; long and short absolute exposures "
        "combined.\nSector HHI and effective sector counts are in "
        "concentration_metrics.csv.",
    )
    metrics = frames["concentration_metrics"]
    ax.plot(
        pd.to_datetime(metrics.execution),
        metrics.largest_sector_share * 100,
        color="#1F6F5F",
    )
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    save(fig, figures, "sector_concentration_time")
    with PdfPages(figures / "bleeding_all_periods.pdf") as pdf:
        for period in monthly.itertuples():
            losers = frames["bleeding_top3"].query(
                "execution == @period.execution"
            )
            title = f"Largest losing positions: {period.execution[:7]}"
            fig, ax = canvas(
                title,
                "",
                "Loss contribution to entry portfolio NAV; borrowing "
                "included, trading costs excluded.\n"
                "Rebalance-close to next rebalance-close; final period "
                "ends at sample end.",
            )
            if len(losers):
                labels = [
                    f"{r.ticker} ({r.signal})" for r in losers.itertuples()
                ]
                ax.barh(
                    range(len(labels)),
                    losers.net_borrow_contribution * 100,
                    color="#B5473C",
                )
                ax.set_yticks(range(len(labels)), labels)
                ax.grid(False)
                ax.invert_yaxis()
                span = abs(losers.net_borrow_contribution.min() * 100)
                ax.set_xlim(left=-span * 1.65, right=0)
                for j, value in enumerate(
                    losers.net_borrow_contribution * 100
                ):
                    ax.text(
                        value - span * 0.04,
                        j,
                        f"{value:.2f} pp",
                        va="center",
                        ha="right",
                        fontsize=8,
                        color="#111111",
                    )
            else:
                ax.text(
                    0.5,
                    0.5,
                    "No losing positions",
                    transform=ax.transAxes,
                    ha="center",
                )
            ax.set_xlabel("Portfolio contribution (percentage points)")
            fig.subplots_adjust(left=0.24)
            pdf.savefig(fig)
            save(fig, bleeding, period.execution)
    links = "".join(
        f'<li><a href="tables/{p.name}">{escape(p.stem)}</a></li>'
        for p in sorted((output / "tables").glob("*.csv"))
    )
    pictures = "".join(
        f'<h2>{name.replace("_", " ").title()}</h2>'
        f'<img src="figures/{name}.png" alt="{name}">'
        for name in [
            "comparison",
            "long_only",
            "short_only",
            "drawdowns",
            "sector_concentration",
            "sector_concentration_time",
        ]
    )
    period_links = "".join(
        f'<li><a href="figures/bleeding_by_period/{d}.png">{d}</a></li>'
        for d in monthly.execution
    )
    (output / "index.html").write_text(
        '<!doctype html><meta charset="utf-8">'
        "<title>Portfolio analytics</title>"
        "<style>body{font:16px system-ui;max-width:1000px;margin:40px auto;"
        "padding:0 24px;color:#222}img{width:100%;max-width:900px}"
        "table{border-collapse:collapse}td,th{padding:8px;text-align:right;"
        "border-bottom:1px solid #ddd}a{color:#1f6f5f}</style>"
        "<h1>Portfolio analytics</h1><p>Independent tone and DCF signals. "
        f"Combined capital: {spec['long_weight']:.0%} long / "
        f"{spec['short_weight']:.0%} short. "
        "Standalone long and short portfolios each use 100% gross exposure; "
        "their NAVs are not additive. Short availability is assumed.</p>"
        + frames["performance_summary"][
            ["strategy", "total_return", "cagr", "max_drawdown"]
        ].to_html(index=False, float_format=lambda x: f"{x:.2%}", border=0)
        + pictures
        + "<h2>DataFrames (CSV)</h2><ul>"
        + links
        + "</ul>"
        "<h2>Three largest losing positions in every period</h2>"
        '<p><a href="figures/bleeding_all_periods.pdf">'
        "All periods as PDF</a></p>"
        "<ul>" + period_links + "</ul>"
    )
