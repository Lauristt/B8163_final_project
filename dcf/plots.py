"""Parent-process plotting of auditable DCF sensitivity matrices."""

from pathlib import Path

import numpy as np


def sensitivity_values(grid):
    """Keep invalid cells missing rather than displaying a zero price.

    >>> sensitivity_values({'cells': [[{'share_price': None}]]}).tolist()
    [[nan]]
    """
    return np.array(
        [[cell["share_price"] for cell in row] for row in grid["cells"]],
        dtype=float,
    )


def compact_price(value):
    """Fit monetary labels without long scientific exponents.

    >>> compact_price(16300)
    '16.3k'
    >>> compact_price(-1250)
    '-1.25k'
    """
    for threshold, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "k")):
        if abs(value) >= threshold:
            return f"{value / threshold:.3g}{suffix}"
    return f"{value:.0f}" if abs(value) >= 100 else f"{value:.3g}"


def annotation_color(rgba):
    """Choose high-contrast text from the actual cell background luminance.

    >>> annotation_color((1, 1, 1, 1))
    '#171717'
    >>> annotation_color((0, 0, 0, 1))
    'white'
    """
    linear = [
        v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        for v in rgba[:3]
    ]
    luminance = sum(
        v * weight for v, weight in zip(linear, (0.2126, 0.7152, 0.0722))
    )
    return "white" if luminance < 0.179 else "#171717"


def plot_sensitivity(result, directory):
    """Write a PNG and SVG with actual rates, values and invalid cells.

    >>> plot_sensitivity({'status': 'error'}, '.')
    Traceback (most recent call last):
        ...
    ValueError: A successful calculation is required for plotting
    """
    if result["status"] != "ok":
        raise ValueError("A successful calculation is required for plotting")
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.figure import Figure
    from matplotlib.ticker import FuncFormatter

    grid = result["sensitivity"]
    values = sensitivity_values(grid)
    cmap = LinearSegmentedColormap.from_list(
        "dcf_teal", ["#F0F5F3", "#1F6F5F"]
    )
    cmap.set_bad("#E4E7E5")
    figure = Figure(figsize=(7.8, 6), facecolor="white")
    FigureCanvasAgg(figure)
    ax = figure.add_axes((0.12, 0.19, 0.71, 0.64))
    artist = ax.imshow(
        np.ma.masked_invalid(values), origin="lower", cmap=cmap, aspect="auto"
    )
    xticks = list(range(0, len(grid["growth_rates"]), 2))
    yticks = list(range(0, len(grid["discount_rates"]), 2))
    ax.set_xticks(
        xticks, [f'{grid["growth_rates"][i] * 100:.1f}' for i in xticks]
    )
    ax.set_yticks(
        yticks, [f'{grid["discount_rates"][i] * 100:.1f}' for i in yticks]
    )
    ax.set_xlabel("Annual revenue growth (%)", fontsize=11, labelpad=9)
    ax.set_ylabel("WACC (%)", fontsize=11, labelpad=9)
    ax.tick_params(length=0, labelsize=10, pad=6)
    for spine in ax.spines.values():
        spine.set_visible(False)
    for row in range(values.shape[0]):
        for col in range(values.shape[1]):
            value = values[row, col]
            valid = np.isfinite(value)
            color = (
                annotation_color(cmap(artist.norm(value)))
                if valid
                else ("#171717")
            )
            ax.text(
                col,
                row,
                compact_price(value) if valid else "×",
                ha="center",
                va="center",
                fontsize=8.5,
                color=color,
            )
    color_ax = figure.add_axes((0.86, 0.19, 0.025, 0.64))
    colorbar = figure.colorbar(artist, cax=color_ax)
    colorbar.set_label("Model value (USD/share)", fontsize=10, labelpad=9)
    colorbar.ax.tick_params(labelsize=9, length=0)
    colorbar.ax.yaxis.set_major_formatter(
        FuncFormatter(lambda value, position: compact_price(value))
    )
    colorbar.outline.set_visible(False)
    synthetic = result["source"] == "synthetic_test_fixture"
    title = f'{result["ticker"]}: value across growth and discount rates'
    subtitle = (
        "Synthetic inputs · calculation demonstration"
        if synthetic
        else "Current Yahoo snapshot · lecture baseline DCF"
    )
    figure.text(0.12, 0.94, title, fontsize=13, weight="bold", color="#171717")
    figure.text(0.12, 0.895, subtitle, fontsize=10, color="#5E6462")
    note = (
        f'Baseline: growth {result["growth_used"]:.1%}, '
        f'WACC {result["wacc_used"]:.1%}; '
        f'terminal growth {result["assumptions"]["terminal_growth"]:.1%}.'
    )
    figure.text(0.12, 0.075, note, fontsize=9, color="#5E6462")
    figure.text(
        0.12,
        0.035,
        "k = 1,000; M = 1,000,000; × = invalid. "
        "Scenarios are not confidence intervals.",
        fontsize=8.5,
        color="#5E6462",
    )
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for suffix in ("png", "svg"):
        figure.savefig(directory / f"sensitivity.{suffix}", dpi=200)
