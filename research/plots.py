"""Auditable publication-size portfolio figures; inputs remain local."""

import matplotlib
import json

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import write_json

matplotlib.use("Agg")


SERIES = {
    "baseline": ("Baseline DCF", "#171717", "-"),
    "cash": ("Cash forecast", "#5E6462", "--"),
    "tone": ("Tone adjustment", "#888888", ":"),
    "combined": ("Combined", "#1F6F5F", "-"),
    "spy": ("SPY total return", "#444444", "-."),
    "equal_weight_eligible": ("Equal-weight eligible", "#777777", "--"),
}


def plot_portfolios(frames, output, spec, scope):
    r"""Execute plot portfolios with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         plot_portfolios({}, p, {}, 'full')
    ...     except FileNotFoundError:
    ...         print('Missing frozen inputs')
    Missing frozen inputs
    """
    manifest = json.loads((output / "manifest.json").read_text())
    coverage = pd.read_csv(output / "coverage_by_month.csv")
    valued = coverage.get("ok", pd.Series([0]))
    coverage_label = (
        f"{manifest['companies']} candidate securities · "
        f"valued per month: median {valued.median():g}, "
        f"range {valued.min():g}–{valued.max():g}"
    )
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9,
            "axes.labelsize": 9,
            "axes.titlesize": 11,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "text.color": "#171717",
            "axes.labelcolor": "#171717",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": "#999999",
            "axes.linewidth": 0.6,
            "svg.fonttype": "none",
            "savefig.facecolor": "white",
        }
    )
    title_prefix = (
        f"{spec['pilot_size']}-company pilot"
        if scope == "pilot"
        else "Historical S&P 500"
    )
    specifications = [
        (
            "cumulative_returns",
            "Cumulative net returns",
            "Value of $1",
            ["baseline", "cash", "tone", "combined", "spy"],
            "nav",
        ),
        (
            "drawdowns",
            "Drawdowns from previous peak",
            "Drawdown (%)",
            ["baseline", "cash", "tone", "combined", "spy"],
            "drawdown",
        ),
        (
            "cash_exposure",
            "Cash exposure",
            "Portfolio in cash (%)",
            ["baseline", "cash", "tone", "combined"],
            "cash",
        ),
        (
            "turnover",
            "Monthly trading activity",
            "Traded notional / NAV (%)",
            ["baseline", "cash", "tone", "combined"],
            "turnover",
        ),
        (
            "benchmark_comparison",
            "Portfolio and benchmark comparison",
            "Value of $1",
            ["baseline", "combined", "equal_weight_eligible", "spy"],
            "nav",
        ),
    ]
    write_json(
        output / "visual_spec.json",
        {
            "claim": "Compare realized paths without significance claims.",
            "visual_form": "ordered time-series lines",
            "dimensions_inches": [7, 4.5],
            "source": "*_daily.csv in this run directory",
            "metrics": {
                "nav": "Compounded net wealth per initial dollar; higher",
                "drawdown": "Percent below running peak; closer to zero",
                "cash": "Percent of daily NAV in cash; descriptive",
                "turnover": "Monthly sum of traded notional / daily NAV; "
                "percent, descriptive",
            },
            "focal_series": "combined",
            "required_baselines": ["baseline", "spy"],
            "uncertainty": "One historical path; no confidence intervals.",
            "series_order": list(SERIES),
            "annotation_plan": "Coverage, costs, dictionary timing and "
            "the chronological evaluation split",
            "axis_tick_policy": "Annual dates; at most five major y ticks",
            "formats": ["png", "svg"],
            "raster_dpi": 300,
            "references": [
                "GPT-6 Astra governing grammar",
                "HealthBench reliability lines",
                "OpenAI reasoning scaling curves",
            ],
        },
    )
    for filename, title, ylabel, variants, metric in specifications:
        fig, ax = plt.subplots(figsize=(7, 4.5))
        fig.subplots_adjust(left=0.12, right=0.975, bottom=0.20, top=0.75)
        fig.text(
            0.12,
            0.96,
            f"{title_prefix}: {title.lower()}",
            fontsize=11,
            weight="bold",
            ha="left",
        )
        fig.text(0.12, 0.91, coverage_label, fontsize=8, color="#5E6462")
        for variant in variants:
            frame = frames[variant]
            dates = pd.to_datetime(frame.date)
            if metric == "drawdown":
                peaks = np.maximum.accumulate(np.r_[1.0, frame.nav])[1:]
                values = (frame.nav.to_numpy() / peaks - 1) * 100
            elif metric == "cash":
                values = frame.cash_weight * 100
            elif metric == "turnover":
                grouped = frame.set_index(dates).turnover.resample("ME").sum()
                dates, values = grouped.index, grouped * 100
            else:
                values = frame.nav
            label, color, linestyle = SERIES[variant]
            ax.plot(
                dates,
                values,
                label=label,
                color=color,
                linestyle=linestyle,
                linewidth=1.7 if variant == "combined" else 1.1,
            )
        ax.set_ylabel(ylabel)
        ax.xaxis.set_major_locator(mdates.YearLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.yaxis.set_major_locator(plt.MaxNLocator(5))
        ax.grid(axis="y", color="#E4E7E5", linewidth=0.5)
        ax.margins(x=0.01)
        if metric == "cash":
            ax.set_ylim(0, 105)
        if metric == "turnover":
            ax.set_ylim(bottom=0)
        ax.axvline(
            pd.Timestamp(spec["holdout_start"]),
            color="#999999",
            linestyle=":",
            linewidth=0.7,
        )
        handles, labels = ax.get_legend_handles_labels()
        # Preserve the predeclared order when reading the legend by rows.
        order = [
            row * 3 + column
            for column in range(3)
            for row in range(2)
            if row * 3 + column < len(handles)
        ]
        fig.legend(
            [handles[i] for i in order],
            [labels[i] for i in order],
            loc="upper left",
            bbox_to_anchor=(0.11, 0.885),
            frameon=False,
            ncol=3,
            fontsize=8,
            columnspacing=1.6,
        )
        fig.text(
            0.12,
            0.085,
            "2021–2025 · monthly rebalancing · 10 bps per side · "
            "dotted line: evaluation split",
            fontsize=8,
            color="#5E6462",
        )
        fig.text(
            0.12,
            0.045,
            "Dictionary frozen before 2021. One historical path; "
            "no statistical significance claimed.",
            fontsize=8,
            color="#5E6462",
        )
        fig.savefig(output / f"{filename}.png", dpi=300)
        fig.savefig(output / f"{filename}.svg")
        plt.close(fig)
