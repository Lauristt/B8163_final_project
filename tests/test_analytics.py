"""Independent financial definition checks for portfolio analytics."""

import pandas as pd
import pytest

from analytics.attribution import drawdown_episodes, holding_periods
from research.long_short import simulate


def test_period_return_excludes_entry_day_and_handles_short_terminal():
    days = ["2021-01-08", "2021-01-11", "2021-01-12"]
    market = {
        (days[0], 1): dict(ret=0.5, retx=0.5, executable=True, terminal=False),
        (days[1], 1): dict(ret=0.1, retx=0.0, executable=True, terminal=False),
        (days[2], 1): dict(
            ret=-0.5, retx=float("nan"), executable=True, terminal=True
        ),
    }
    spec = dict(cost_bps=0, borrow_rate=0.02, collateral_rebate_fraction=0)
    daily, _, _ = simulate(
        days,
        market,
        {days[0]: {1: -0.25}},
        dict.fromkeys(days, 0),
        dict(start=days[0], end=days[-1]),
        spec,
    )
    signals = pd.DataFrame(
        [
            dict(
                decision="2020-12-31",
                permno=1,
                target_weight=-0.25,
                signal="short",
                gsector=45,
            )
        ]
    )
    monthly = pd.DataFrame([dict(decision="2020-12-31", execution=days[0])])
    result, _ = holding_periods(signals, monthly, daily, market, spec)
    r = result.iloc[0]
    assert r.stock_total_return == pytest.approx(-0.45)
    # Unreinvested dividend paid on short; terminal liability falls 50%.
    assert r.position_gross_return == pytest.approx(0.4)
    assert r.borrow_cost == pytest.approx(0.25 * 0.02 * 4 / 365)
    assert r.terminal_exit


def test_initial_loss_and_unrecovered_drawdown_are_not_dropped():
    daily = pd.DataFrame(
        dict(date=["a", "b", "c", "d"], nav=[0.9, 1.0, 0.8, 0.85])
    )
    rows = drawdown_episodes(daily, "test")
    assert rows[0]["peak_date"] == "initial"
    assert rows[0]["max_drawdown"] == pytest.approx(-0.1)
    assert rows[0]["recovery_date"] == "b"
    assert rows[1]["max_drawdown"] == pytest.approx(-0.2)
    assert not rows[1]["recovered"]
    assert rows[1]["underwater_sessions"] == 2
