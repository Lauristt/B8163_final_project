"""Verify frozen valuations and trades without credentials or network."""

import io
import json

import numpy as np
import pandas as pd

from .backtest import select_holdings, simulate
from .config import read_cached
from .valuation import run_tasks


def replay_run(path, workers=2, verify=True):
    r"""Execute replay run with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         replay_run(p)
    ...     except FileNotFoundError:
    ...         print('Missing frozen inputs')
    Missing frozen inputs
    """
    inputs = json.loads((path / "inputs.json").read_text())
    expected = json.loads((path / "valuations.json").read_text())
    spec = inputs["config"]["research"]
    actual = run_tasks(inputs["tasks"], workers, verify)
    if actual != expected:
        raise AssertionError("Frozen valuation replay differs")
    market = pd.read_csv(
        io.BytesIO(read_cached(path / "return_inputs.csv.gz")),
        compression="gzip",
        float_precision="round_trip",
    )
    timeline = json.loads((path / "return_timeline.json").read_text())
    returns = {
        (r.date, int(r.permno)): float(r.ret)
        for r in market.itertuples()
        if pd.notna(r.ret)
    }
    executable = {
        (r.date, int(r.permno)): bool(r.executable)
        for r in market.itertuples()
    }
    terminal = {
        (r.date, int(r.permno)) for r in market.itertuples() if r.terminal
    }
    candidates = {}
    for result in actual:
        if result["status"] == "ok":
            row = {**result, **inputs["metadata"][result["key"]]}
            candidates.setdefault(row["decision"], []).append(row)
    saved_orders = json.loads((path / "orders.json").read_text())
    for variant in spec["variants"]:
        orders = {}
        for decision in timeline["formation_dates"]:
            index = np.searchsorted(
                timeline["calendar"], decision, side="right"
            )
            if index < len(timeline["calendar"]):
                execution = timeline["calendar"][index]
                orders[execution] = select_holdings(
                    candidates.get(decision, []), variant, spec
                )
        expected_orders = {
            d: {int(p): w for p, w in holdings.items()}
            for d, holdings in saved_orders[variant].items()
        }
        if orders != expected_orders:
            raise AssertionError(f"Frozen order replay differs: {variant}")
        daily, _ = simulate(
            timeline["calendar"],
            returns,
            executable,
            orders,
            timeline["rf"],
            spec,
            terminal_events=terminal,
        )
        original = pd.read_csv(
            path / f"{variant}_daily.csv", float_precision="round_trip"
        )
        for column in ["nav", "return", "cash_weight", "turnover", "cost"]:
            np.testing.assert_allclose(
                daily[column], original[column], rtol=1e-12, atol=1e-12
            )
    return {
        "status": "passed",
        "valuation_tasks": len(actual),
        "portfolio_variants": len(spec["variants"]),
        "network_requests": 0,
        "relative_tolerance": 1e-12,
    }
