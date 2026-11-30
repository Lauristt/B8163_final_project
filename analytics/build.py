"""Build local analytics from a saved independent-signal portfolio."""

import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.backtest import statistics
from research.config import read_cached, write_json
from research.joint import market_lookup
from research.long_short import simulate
from .attribution import concentration, drawdown_episodes, holding_periods


def build(source, output):
    r"""Execute build with explicit inputs.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     try:
    ...         build(Path(folder)/'missing', Path(folder)/'out')
    ...     except FileNotFoundError:
    ...         print('Source inputs are required')
    Source inputs are required
    """
    output.mkdir(parents=True, exist_ok=False)
    tables = output / "tables"
    tables.mkdir()
    inputs = json.loads((source / "inputs.json").read_text())
    spec = inputs["spec"]
    daily = pd.read_csv(
        source / "joint_daily.csv", float_precision="round_trip"
    )
    spy = pd.read_csv(source / "spy_daily.csv", float_precision="round_trip")
    signals = pd.read_csv(
        source / "signal_ledger.csv",
        dtype={"gvkey": str},
        float_precision="round_trip",
    )
    monthly = pd.read_csv(source / "monthly_selection.csv")
    orders = json.loads((source / "orders.json").read_text())
    frame = pd.read_csv(
        io.BytesIO(read_cached(source / "market.csv.gz")),
        compression="gzip",
        float_precision="round_trip",
    )
    market = market_lookup(frame)
    results = {"Combined": daily, "SPY": spy}
    for name, sign in [("Long only", 1), ("Short only", -1)]:
        schedules = {}
        for day, weights in orders.items():
            side = {int(p): w for p, w in weights.items() if w * sign > 0}
            gross = sum(abs(w) for w in side.values())
            schedules[day] = {p: w / gross for p, w in side.items()}
        result, _, events = simulate(
            inputs["timeline"]["calendar"],
            market,
            schedules,
            inputs["timeline"]["rf"],
            inputs["period"],
            spec,
        )
        results[name] = result
        write_json(
            output / (name.replace(" ", "_").lower() + "_events.json"), events
        )
    holdings, attribution = holding_periods(
        signals, monthly, daily, market, spec
    )
    sectors, conc = concentration(holdings)
    losers = holdings[holdings.net_borrow_contribution < 0].sort_values(
        ["execution", "net_borrow_contribution", "permno"]
    )
    losers = losers.copy()
    losers["loss_rank"] = losers.groupby("execution").cumcount() + 1
    top3 = losers[losers.loss_rank <= 3].copy()
    periods = []
    indexed = daily.set_index("date")
    for start, group in holdings.groupby("execution"):
        end = group.period_end.iloc[0]
        interval = indexed[(indexed.index > start) & (indexed.index <= end)]
        nav = indexed.loc[start, "nav"]
        pnl = group.net_borrow_pnl.sum()
        interest = interval.cash_interest.sum()
        costs = interval.cost.sum()
        change = indexed.loc[end, "nav"] - nav
        np.testing.assert_allclose(change, pnl + interest - costs, atol=1e-12)
        periods.append(
            {
                "execution": start,
                "period_end": end,
                "long_contribution": group.loc[
                    group.signal == "long", "gross_pnl"
                ].sum()
                / nav,
                "short_contribution": group.loc[
                    group.signal == "short", "gross_pnl"
                ].sum()
                / nav,
                "borrow_contribution": -group.borrow_cost.sum() / nav,
                "cash_interest_contribution": interest / nav,
                "trading_cost_contribution": -costs / nav,
                "portfolio_period_return": change / nav,
            }
        )
    frames = {
        "holdings_period_returns": holdings,
        "position_daily_attribution": attribution,
        "bleeding_all": losers,
        "bleeding_top3": top3,
        "sector_concentration": sectors,
        "concentration_metrics": conc,
        "period_attribution": pd.DataFrame(periods),
        "monthly_selection": monthly,
    }
    episodes, summaries, series = [], [], []
    for name, result in results.items():
        frames[name.lower().replace(" ", "_") + "_daily"] = result
        dd = result.nav / result.nav.cummax().clip(lower=1) - 1
        series.append(
            pd.DataFrame(
                {
                    "date": result.date,
                    "strategy": name,
                    "nav": result.nav,
                    "drawdown": dd,
                }
            )
        )
        episodes.extend(drawdown_episodes(result, name))
        summaries.append(
            {"strategy": name, **statistics(result), "max_drawdown": dd.min()}
        )
    frames["drawdown_episodes"] = pd.DataFrame(episodes)
    dd_losses = []
    enriched = attribution.merge(
        holdings[["execution", "permno", "ticker", "sector"]],
        on=["execution", "permno"],
        validate="many_to_one",
    )
    for episode in episodes:
        if episode["strategy"] != "Combined":
            continue
        peak, trough = episode["peak_date"], episode["trough_date"]
        mask = enriched.date.le(trough)
        if peak != "initial":
            mask &= enriched.date.gt(peak)
        selected = enriched[mask].copy()
        selected["net_pnl"] = selected.pnl - selected.borrow
        losses = selected.groupby(
            ["permno", "ticker", "sector", "side"], as_index=False
        ).net_pnl.sum()
        losses = losses[losses.net_pnl < 0].sort_values("net_pnl").head(3)
        peak_nav = 1 if peak == "initial" else indexed.loc[peak, "nav"]
        for rank, row in enumerate(losses.to_dict("records"), 1):
            dd_losses.append(
                {
                    **row,
                    "peak_date": peak,
                    "trough_date": trough,
                    "loss_rank": rank,
                    "contribution_to_peak_nav": row["net_pnl"] / peak_nav,
                }
            )
    frames["drawdown_top3_positions"] = pd.DataFrame(dd_losses)
    frames["performance_summary"] = pd.DataFrame(summaries)
    frames["performance_daily"] = pd.concat(series, ignore_index=True)
    for name, data in frames.items():
        data.to_csv(tables / (name + ".csv"), index=False)
    write_json(
        output / "manifest.json",
        {
            "source_run": source.name,
            "spec": spec,
            "source_sha256": {
                n: hashlib.sha256((source / n).read_bytes()).hexdigest()
                for n in [
                    "inputs.json",
                    "joint_daily.csv",
                    "orders.json",
                    "signal_ledger.csv",
                    "market.csv.gz",
                    "spy_daily.csv",
                ]
            },
            "code_sha256": {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in Path(__file__).parent.glob("*.py")
            },
            "classification": (
                "Historical Compustat co_hgic GICS sector at formation"
            ),
            "classification_level": "Sector, not detailed industry",
            "classification_labels_source": (
                "https://www.spglobal.com/spdji/en/landing/topic/gics/"
            ),
            "holding_rows": len(holdings),
            "top3_rows": len(top3),
            "validation": (
                "Daily side P&L and borrow fees reconcile to saved run; "
                "period contributions reconcile to portfolio returns"
            ),
            "long_short_comparisons": (
                "Standalone gross 100% each, re-simulated; "
                "not additive components of combined NAV"
            ),
        },
    )
    from .plots import plot_all

    plot_all(output, frames, monthly, spec)
    print(
        frames["performance_summary"][
            ["strategy", "total_return", "max_drawdown"]
        ].to_string(index=False)
    )
    print(
        f"Saved {len(holdings)} holdings and {len(top3)} top losers "
        f"to {output}"
    )
    return frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--from-run", type=Path, default=Path("outputs/research/joint-75-25")
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("analytics/results/joint-75-25"),
    )
    args = parser.parse_args()
    build(args.from_run, args.output_dir)
