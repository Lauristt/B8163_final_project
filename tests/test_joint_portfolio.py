"""Independent rubric and signed-accounting regressions."""

import math

import pytest

from research.long_short import rebalance, simulate
from research.signals import select_month, validate

SPEC = {
    "long_weight": 0.75,
    "short_weight": 0.25,
    "tone_threshold": 0.001,
    "dcf_threshold": 0.15,
    "borrow_rate": 0.02,
    "cost_bps": 10,
    "collateral_rebate_fraction": 0,
    "valuation_variant": "cash",
}


def candidate(permno, tone, upside, value=10):
    return {
        "permno": permno,
        "tone_change": tone,
        "upside": upside,
        "dcf_price": value,
        "market_price": 10,
    }


def test_joint_gates_strict_boundaries_mixed_signs_and_invalid_values():
    rows = [
        candidate(1, 0.002, 0.2),
        candidate(2, -0.002, -0.2),
        candidate(3, -0.002, 0.2),
        candidate(4, 0.002, -0.2),
        candidate(5, 0.001, 0.3),
        candidate(6, -0.002, -0.15),
        candidate(7, -0.003, -2, -10),
        candidate(8, math.nan, 0.3),
    ]
    m = select_month(("2021-01-29", rows, SPEC))
    assert m["weights"] == {1: 0.75, 2: -0.25}
    assert [r["signal"] for r in m["rows"]] == [
        "long",
        "short",
        "no_position",
        "no_position",
        "no_position",
        "no_position",
        "nonpositive_dcf",
        "invalid_input",
    ]


def test_budget_does_not_change_qualifiers_or_force_equal_counts():
    rows = [candidate(i, 0.002, 0.2) for i in range(3)] + [
        candidate(4, -0.002, -0.2)
    ]
    a = select_month(("2021-01-29", rows, SPEC))
    b = select_month(
        ("2021-01-29", rows, {**SPEC, "long_weight": 0.6, "short_weight": 0.4})
    )
    assert a["weights"] == {0: 0.25, 1: 0.25, 2: 0.25, 4: -0.25}
    assert a["long_count"] == b["long_count"] == 3
    assert a["short_count"] == b["short_count"] == 1
    assert b["weights"][4] == -0.4


def test_absent_side_keeps_its_budget_unallocated():
    assert select_month(("d", [candidate(1, 0.002, 0.2)], SPEC))[
        "weights"
    ] == {1: 0.75}
    assert select_month(("d", [], SPEC))["weights"] == {}
    with pytest.raises(ValueError):
        validate({**SPEC, "long_weight": 0.8})


def test_signed_rebalance_fees_and_cash_identity():
    positions, cash, fees, trades = rebalance(
        {}, 1, {1: 0.75, 2: -0.25}, 0.001
    )
    nav = 1 / 1.001
    assert positions[1] == pytest.approx(0.75 * nav)
    assert positions[2] == pytest.approx(-0.25 * nav)
    assert cash == pytest.approx(0.5 * nav)
    assert cash + sum(positions.values()) == pytest.approx(1 - fees)
    assert sum(abs(t["notional"]) for t in trades) == pytest.approx(nav)


def run_case(returns, orders, spec=None, rf=None):
    days = sorted(returns)
    market = {
        (d, p): {"ret": r, "retx": x, "executable": True, "terminal": terminal}
        for d, stocks in returns.items()
        for p, (r, x, terminal) in stocks.items()
    }
    return simulate(
        days,
        market,
        orders,
        rf or {d: 0 for d in days},
        {"start": days[0], "end": days[-1]},
        {**SPEC, "cost_bps": 0, "borrow_rate": 0, **(spec or {})},
    )


def test_price_and_distribution_accounting_short_dividend_is_paid():
    data = {
        "2021-01-04": {1: (0.5, 0.5, False), 2: (0.5, 0.5, False)},
        "2021-01-05": {1: (0.02, 0, False), 2: (0.02, 0, False)},
        "2021-01-06": {1: (0.1, 0.1, False), 2: (0.1, 0.1, False)},
    }
    f, _, _ = run_case(data, {"2021-01-04": {1: 0.75, 2: -0.25}})
    assert f.nav.tolist() == pytest.approx([1, 1.01, 1.06])
    assert f.net_distributions.iloc[1] == pytest.approx(0.01)
    assert f.short_pnl.iloc[1] == pytest.approx(-0.005)
    # Price-only exposure stays unchanged on the dividend day.
    assert f.short_exposure.iloc[1] * f.nav.iloc[1] == pytest.approx(0.25)


def test_borrow_uses_calendar_days_and_restricted_cash_earns_no_rf():
    data = {
        "2021-01-08": {1: (0, 0, False), 2: (0, 0, False)},
        "2021-01-11": {1: (0, 0, False), 2: (0, 0, False)},
    }
    f, _, _ = run_case(
        data,
        {"2021-01-08": {1: 0.75, 2: -0.25}},
        {"borrow_rate": 0.02},
        {"2021-01-08": 0, "2021-01-11": 0.001},
    )
    assert f.borrow_cost.iloc[1] == pytest.approx(0.25 * 0.02 * 3 / 365)
    assert f.cash_interest.iloc[1] == pytest.approx(0.25 * 0.001)


def test_terminal_short_settles_once_without_retx():
    data = {
        "2021-01-04": {1: (0, 0, False)},
        "2021-01-05": {1: (-0.5, math.nan, True)},
        "2021-01-06": {},
    }
    f, _, events = run_case(data, {"2021-01-04": {1: -0.25}})
    assert f.nav.tolist() == pytest.approx([1, 1.125, 1.125])
    assert f.holdings.tolist() == [1, 0, 0]
    assert len(events) == 1


def test_missing_held_price_return_fails_instead_of_imputing():
    data = {
        "2021-01-04": {1: (0, 0, False)},
        "2021-01-05": {1: (0, math.nan, False)},
    }
    with pytest.raises(ValueError, match="Missing held price return"):
        run_case(data, {"2021-01-04": {1: -0.25}})
