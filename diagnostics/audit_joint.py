"""Audit saved joint signals and daily wealth identities independently."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd


def audit(path):
    r"""Execute audit with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         audit(p)
    ...     except FileNotFoundError:
    ...         print('Source artifacts are required')
    Source artifacts are required
    """
    manifest = json.loads((path / "manifest.json").read_text())
    spec = manifest["spec"]
    rows = pd.read_csv(path / "signal_ledger.csv")
    monthly = pd.read_csv(path / "monthly_selection.csv")
    daily = pd.read_csv(path / "joint_daily.csv")
    assert not rows.duplicated(["decision", "permno"]).any()
    good = rows.dcf_price > 0
    long = (
        good
        & (rows.tone_change > spec["tone_threshold"])
        & (rows.upside > spec["dcf_threshold"])
    )
    short = (
        good
        & (rows.tone_change < -spec["tone_threshold"])
        & (rows.upside < -spec["dcf_threshold"])
    )
    assert (long == rows.signal.eq("long")).all()
    assert (short == rows.signal.eq("short")).all()
    for _, group in rows.groupby("decision"):
        for side, budget in [
            ("long", spec["long_weight"]),
            ("short", -spec["short_weight"]),
        ]:
            selected = group[group.signal == side]
            if len(selected):
                np.testing.assert_allclose(
                    selected.target_weight,
                    budget / len(selected),
                    rtol=1e-12,
                    atol=1e-12,
                )
        assert (
            group.loc[~group.signal.isin(["long", "short"]), "target_weight"]
            == 0
        ).all()
    inputs = json.loads((path / "inputs.json").read_text())
    calendar = inputs["timeline"]["calendar"]
    for r in monthly.itertuples():
        assert r.execution == next(d for d in calendar if d > r.decision)
    prior = daily.nav.shift(1, fill_value=1)
    expected = (
        prior
        + daily.long_pnl
        + daily.short_pnl
        + daily.cash_interest
        - daily.borrow_cost
        - daily.cost
    )
    np.testing.assert_allclose(daily.nav, expected, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(daily.cash_weight + daily.net_exposure, 1)
    np.testing.assert_allclose(
        daily.free_cash_weight + daily.collateral_weight, daily.cash_weight
    )
    root = Path(__file__).resolve().parents[1]
    for name, expected_hash in manifest["code_sha256"].items():
        assert (
            hashlib.sha256((root / "research" / name).read_bytes()).hexdigest()
            == expected_hash
        )
    result = {
        "status": "passed",
        "signal_rows": len(rows),
        "formations": len(monthly),
        "daily_rows": len(daily),
        "checks": [
            "joint gates",
            "equal within-side weights",
            "next-session execution",
            "daily wealth identities",
            "cash/collateral identities",
            "code hashes",
        ],
    }
    (path / "independent_audit.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    audit(parser.parse_args().run)
