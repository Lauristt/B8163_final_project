"""Fixed-source figures for the independent joint-signal course portfolio."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .config import write_json  # noqa: E402


def plot_run(output, daily, spy, monthly, spec):
    r"""Execute plot run with explicit inputs.

    >>> from unittest.mock import patch
    >>> with patch(__name__ + '.write_json', side_effect=OSError('read only')):
    ...     plot_run(None, None, None, None, {})
    Traceback (most recent call last):
    ...
    TypeError: unsupported operand type(s) for /: 'NoneType' and 'str'
    """
    write_json(
        output / "visual_spec.json",
        {
            "claim": "Historical wealth and signal counts under fixed rubrics",
            "sources": [
                "joint_daily.csv",
                "spy_daily.csv",
                "monthly_selection.csv",
            ],
            "form": "ordered time-series lines",
            "dimensions_inches": [7, 4.5],
            "focal": "Joint signals",
            "context": "SPY, different net exposure",
            "uncertainty": "Single historical path; no significance claim",
            "formats": ["png", "svg"],
            "dpi": 300,
            "references": [
                "GPT-6 Astra grammar",
                "HealthBench reliability lines",
                "OpenAI reasoning scaling curves",
            ],
        },
    )
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": "#999999",
            "axes.linewidth": 0.6,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "svg.fonttype": "none",
            "savefig.facecolor": "white",
        }
    )
    allocation = (
        f"Target capital: {spec['long_weight']:.0%} long / "
        f"{spec['short_weight']:.0%} short"
    )
    for name, title, ylabel in (
        ("cumulative_returns", "Joint tone and DCF signals", "Value of $1"),
        (
            "selection_counts",
            "Stocks passing the independent rubrics",
            "Companies",
        ),
        (
            "exposures",
            "Realized long and short exposure",
            "Exposure / NAV (%)",
        ),
    ):
        fig, ax = plt.subplots(figsize=(7, 4.5))
        fig.subplots_adjust(left=0.12, right=0.97, bottom=0.22, top=0.76)
        fig.text(0.12, 0.95, title, fontsize=11, weight="bold")
        fig.text(0.12, 0.90, allocation, fontsize=9, color="#5E6462")
        if name == "cumulative_returns":
            series = [
                (daily.date, daily.nav, "Joint signals", "#1F6F5F", "-"),
                (spy.date, spy.nav, "SPY (market context)", "#555555", "--"),
            ]
        elif name == "selection_counts":
            series = [
                (monthly.execution, monthly.longs, "Long", "#1F6F5F", "-"),
                (monthly.execution, monthly.shorts, "Short", "#555555", "--"),
            ]
        else:
            series = [
                (
                    daily.date,
                    daily.long_exposure * 100,
                    "Long",
                    "#1F6F5F",
                    "-",
                ),
                (
                    daily.date,
                    daily.short_exposure * 100,
                    "Short (absolute)",
                    "#555555",
                    "--",
                ),
                (daily.date, daily.net_exposure * 100, "Net", "#111111", ":"),
            ]
        for dates, values, label, color, style in series:
            ax.plot(
                pd.to_datetime(dates),
                values,
                label=label,
                color=color,
                linestyle=style,
                linewidth=1.7 if color == "#1F6F5F" else 1.1,
            )
        if name == "selection_counts" or (
            name == "exposures" and daily.net_exposure.min() >= 0
        ):
            ax.set_ylim(bottom=0)
        elif name == "exposures":
            ax.axhline(0, color="#999999", linewidth=0.6)
        ax.set_ylabel(ylabel)
        ax.xaxis.set_major_locator(mdates.YearLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.yaxis.set_major_locator(plt.MaxNLocator(5))
        ax.grid(axis="y", color="#E4E7E5", linewidth=0.5)
        ax.margins(x=0.01)
        fig.legend(
            *ax.get_legend_handles_labels(),
            loc="upper left",
            bbox_to_anchor=(0.11, 0.865),
            frameon=False,
            ncol=3,
            fontsize=8,
        )
        fig.text(
            0.12,
            0.11,
            f"Monthly · tone ±{spec['tone_threshold']:g} · "
            f"DCF gap ±{spec['dcf_threshold']:.0%} · no growth adjustment",
            fontsize=8,
            color="#5E6462",
        )
        fig.text(
            0.12,
            0.065,
            f"{spec['cost_bps']:g} bps per side; assumed borrow cost "
            f"{spec['borrow_rate']:.0%}/year; rebate "
            f"{spec['collateral_rebate_fraction']:.0%} of RF.",
            fontsize=8,
            color="#5E6462",
        )
        fig.text(
            0.12,
            0.025,
            "Research simulation; unlimited borrowing assumed. "
            "One historical path.",
            fontsize=8,
            color="#5E6462",
        )
        fig.savefig(output / f"{name}.png", dpi=300)
        fig.savefig(output / f"{name}.svg")
        plt.close(fig)
