"""Audit saved DCF extremes and actual baseline/tone order overlap.

No estimation parameters, selections, or historical returns are changed.
Usage: python -m diagnostics.valuation_sensitivity --run RUN_DIRECTORY
"""

import argparse
from bisect import bisect_right
from collections import Counter
import json

import numpy as np
import pandas as pd

from research.config import local_path, write_json


def distribution(values):
    r"""Execute distribution with explicit inputs.

    >>> distribution([1, 2, 3])['median']
    2.0
    """
    return {
        label: float(value)
        for label, value in zip(
            ("min", "p01", "p05", "median", "p90", "p95", "p99", "max"),
            np.quantile(values, [0, 0.01, 0.05, 0.5, 0.9, 0.95, 0.99, 1]),
        )
    }


def inspect(run):
    r"""Execute inspect with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         inspect(p)
    ...     except FileNotFoundError:
    ...         print('Source artifacts are required')
    Source artifacts are required
    """
    values, orders, inputs = (
        read(run, "valuations"),
        read(run, "orders"),
        read(run, "inputs"),
    )
    calendar = read(run, "return_timeline")["calendar"]
    tasks = {t[0]: t for t in inputs["tasks"]}
    spec = inputs["config"]["research"]
    records = []
    for value in values:
        if value["status"] != "ok":
            continue
        key = value["key"]
        decision, permno = key.split("/")
        execution = calendar[bisect_right(calendar, decision)]
        base = value["variants"]["baseline"]
        history = tasks[key][1]["history"][-spec["history_years"] :]
        records.append(
            {
                "key": key,
                "decision_year": decision[:4],
                "holding_year": execution[:4],
                "execution": execution,
                "selected": permno in orders["baseline"].get(execution, {}),
                "upside": base["upside"],
                "beta": value["beta"],
                "wacc": value["wacc"],
                "wacc_minus_g": value["wacc"] - spec["terminal_growth"],
                "terminal_value_share": base["terminal_value_share"],
                "fcff_margin": base["fcff_margin"],
                "nwc_cashflow_margin": float(
                    np.mean(
                        [
                            h["working_capital_cashflow"] / h["revenue"]
                            for h in history
                        ]
                    )
                ),
                "tone_cap_hit": abs(value["growth_adjustment"])
                >= spec["tone_growth_cap"] - 1e-12,
            }
        )
    frame = pd.DataFrame(records)
    selected = frame[frame.selected]
    columns = (
        "upside",
        "beta",
        "wacc",
        "wacc_minus_g",
        "terminal_value_share",
        "fcff_margin",
        "nwc_cashflow_margin",
    )
    summary = {
        "valid_valuations": len(frame),
        "excluded": dict(
            Counter(r["reason"] for r in values if r["status"] != "ok")
        ),
        "all": {c: distribution(frame[c]) for c in columns},
        "baseline_selected": {c: distribution(selected[c]) for c in columns},
        "wacc_minus_g_below_2pp": float((frame.wacc_minus_g < 0.02).mean()),
        "beta_below_03": float((frame.beta < 0.3).mean()),
        "tone_cap_share": float(frame.tone_cap_hit.mean()),
        "negative_equity_value_share": float((frame.upside < -1).mean()),
        "by_decision_year": {},
        "by_holding_year": {},
    }
    for grouping in ("decision_year", "holding_year"):
        for year, f in frame.groupby(grouping):
            summary["by_" + grouping][year] = {
                "valuations": len(f),
                "median_wacc": float(f.wacc.median()),
                "wacc_minus_g_below_2pp": float(
                    (f.wacc_minus_g < 0.02).mean()
                ),
            }
    overlap = []
    for execution in sorted(set(orders["baseline"]) | set(orders["tone"])):
        base = set(orders["baseline"].get(execution, {}))
        tone = set(orders["tone"].get(execution, {}))
        overlap.append(
            {
                "execution": execution,
                "baseline": len(base),
                "tone": len(tone),
                "common": len(base & tone),
                "baseline_only": sorted(base - tone),
                "tone_only": sorted(tone - base),
                "identical": base == tone,
            }
        )
    n_base = sum(r["baseline"] for r in overlap)
    n_tone = sum(r["tone"] for r in overlap)
    common = sum(r["common"] for r in overlap)
    assert n_base == len(selected)
    performance = read(run, "summary")
    summary["tone_overlap"] = {
        "baseline_selection_months": n_base,
        "tone_selection_months": n_tone,
        "common_selection_months": common,
        "common_fraction": common / n_base,
        "baseline_only": n_base - common,
        "tone_only": n_tone - common,
        "identical_months": sum(r["identical"] for r in overlap),
        "total_months": len(overlap),
        "baseline_total_return": (
            performance["baseline"]["full"]["total_return"]
        ),
        "tone_total_return": performance["tone"]["full"]["total_return"],
        "tone_minus_baseline_return_pp": 100
        * (
            performance["tone"]["full"]["total_return"]
            - performance["baseline"]["full"]["total_return"]
        ),
    }
    result = {"summary": summary, "overlap_by_month": overlap}
    write_json(run / "valuation_sensitivity_audit.json", result)
    print(json.dumps(summary, indent=2))
    return result


def main():
    r"""Execute main with explicit inputs.

    >>> import contextlib, io
    >>> from unittest.mock import patch
    >>> with patch('sys.argv', ['project', '--help']), \
    ...      contextlib.redirect_stdout(io.StringIO()):
    ...     main()
    Traceback (most recent call last):
    ...
    SystemExit: 0
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    inspect(local_path(args.run))


def read(run, name):
    r"""Execute read with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     _ = (p/'x.json').write_text('[1]')
    ...     read(p, 'x')
    [1]
    """
    return json.loads((run / f"{name}.json").read_text())


if __name__ == "__main__":
    main()
