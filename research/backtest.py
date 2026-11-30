"""Close-to-close accounting with delayed orders and explicit costs."""

import math

import numpy as np
import pandas as pd


def eligible_on(acceptance, calendar, lag=2):
    r"""Execute eligible on with explicit inputs.

    >>> eligible_on('2021-01-04T20:00:00Z',
    ...             ['2021-01-04', '2021-01-05', '2021-01-06'])
    '2021-01-06'
    """
    accepted = pd.Timestamp(acceptance).tz_convert("America/New_York")
    date = accepted.strftime("%Y-%m-%d")
    index = np.searchsorted(calendar, date, side="right") + lag - 1
    return calendar[index] if index < len(calendar) else None


def select_holdings(candidates, variant, spec):
    r"""Execute select holdings with explicit inputs.

    >>> select_holdings([], 'cash', {})
    {}
    """
    ordered = sorted(
        candidates,
        key=lambda r: (-r["variants"][variant]["upside"], r["permno"]),
    )
    selected, sectors = {}, {}
    for row in ordered:
        if row["variants"][variant]["upside"] < spec["minimum_upside"]:
            continue
        sector = row["gsector"]
        if sectors.get(sector, 0) >= spec["maximum_names_per_sector"]:
            continue
        selected[row["permno"]] = 1 / spec["holdings"]
        sectors[sector] = sectors.get(sector, 0) + 1
        if len(selected) == spec["holdings"]:
            break
    return selected


def rebalance_amounts(positions, cash, targets, cost_rate):
    r"""Solve post-cost capital exactly; weights do not borrow to pay fees.

    >>> positions, cash, fee, trades = rebalance_amounts({}, 1, {1: 1}, 0)
    >>> positions, cash, fee
    ({1: 1}, 0, 0)
    """
    if any(weight < 0 for weight in targets.values()):
        raise ValueError("Long-only accounting does not support short weights")
    wealth = cash + sum(positions.values())
    capital = wealth
    ids = set(positions) | set(targets)
    for _ in range(100):
        turnover = sum(
            abs(targets.get(p, 0) * capital - positions.get(p, 0)) for p in ids
        )
        updated = wealth - cost_rate * turnover
        if abs(updated - capital) < 1e-12 * max(1, wealth):
            capital = updated
            break
        capital = updated
    new = {p: w * capital for p, w in targets.items() if w > 0}
    costs = cost_rate * sum(
        abs(new.get(p, 0) - positions.get(p, 0)) for p in ids
    )
    cash = wealth - costs - sum(new.values())
    if cash < -1e-10 or sum(targets.values()) > 1 + 1e-12:
        raise ValueError("Rebalance would borrow cash")
    trades = [
        {"permno": p, "notional": new.get(p, 0) - positions.get(p, 0)}
        for p in sorted(ids)
        if abs(new.get(p, 0) - positions.get(p, 0)) > 1e-12
    ]
    return new, max(0, cash), costs, trades


def simulate(
    calendar,
    returns,
    executable,
    schedules,
    rf,
    spec,
    cost_bps=None,
    terminal_events=None,
):
    r"""Returns accrue to OLD holdings before orders execute at today's close.

    Missing held returns are fatal. Delisting proceeds become cash only after
    the documented terminal return. Unexecutable new buys leave cash slots.

    >>> simulate(['2021-01-04'], {}, {}, {}, {},
    ...          {'start': '2021-01-04', 'end': '2021-01-04', 'cost_bps': 0})
    Traceback (most recent call last):
    ...
    ValueError: Missing cash return 2021-01-04
    """
    rate = (spec["cost_bps"] if cost_bps is None else cost_bps) / 10000
    terminal_events = terminal_events or set()
    positions, cash, previous_nav = {}, 1.0, 1.0
    rows, trades = [], []
    for day in calendar:
        if day < spec["start"] or day > spec["end"]:
            continue
        if day not in rf or not math.isfinite(rf[day]):
            raise ValueError(f"Missing cash return {day}")
        cash *= 1 + rf[day]
        for permno in list(positions):
            value = returns.get((day, permno))
            if value is None or not math.isfinite(value) or value < -1:
                raise ValueError(f"Missing/invalid held return {day}/{permno}")
            positions[permno] *= 1 + value
            if (day, permno) in terminal_events:
                cash += positions.pop(permno)
        costs, turnover = 0.0, 0.0
        if day in schedules:
            target = dict(schedules[day])
            # Unexecutable exits cannot be sold at an invented price.
            for permno in positions:
                if not executable.get((day, permno), False):
                    raise ValueError(
                        f"Unexecutable held rebalance {day}/{permno}"
                    )
            target = {
                p: w
                for p, w in target.items()
                if executable.get((day, p), False)
            }
            before = cash + sum(positions.values())
            positions, cash, costs, transactions = rebalance_amounts(
                positions, cash, target, rate
            )
            turnover = sum(abs(t["notional"]) for t in transactions) / before
            trades.extend({"date": day, **trade} for trade in transactions)
        nav = cash + sum(positions.values())
        rows.append(
            {
                "date": day,
                "nav": nav,
                "return": nav / previous_nav - 1,
                "cash_weight": cash / nav,
                "holdings": len(positions),
                "turnover": turnover,
                "cost": costs,
                "rf": rf[day],
            }
        )
        previous_nav = nav
    return pd.DataFrame(rows), pd.DataFrame(trades)


def statistics(frame):
    r"""Execute statistics with explicit inputs.

    >>> statistics(pd.DataFrame())
    Traceback (most recent call last):
    ...
    KeyError: 'return'
    """
    ret = frame["return"].to_numpy()
    excess = ret - frame["rf"].to_numpy()
    years = len(ret) / 252
    nav = np.cumprod(1 + ret)
    peaks = np.maximum.accumulate(np.r_[1.0, nav])[1:]
    vol = np.std(ret, ddof=1) * np.sqrt(252) if len(ret) > 1 else 0
    ev = np.std(excess, ddof=1) if len(ret) > 1 else 0
    return {
        "sessions": len(ret),
        "total_return": float(nav[-1] - 1),
        "cagr": float(nav[-1] ** (1 / years) - 1),
        "volatility": float(vol),
        "sharpe_excess": (
            float(np.mean(excess) / ev * np.sqrt(252)) if ev else None
        ),
        "max_drawdown": float(np.min(nav / peaks - 1)),
        "annual_traded_notional": float(frame.turnover.sum() / years),
        "mean_cash_weight": float(frame.cash_weight.mean()),
        "mean_holdings": float(frame.holdings.mean()),
    }
