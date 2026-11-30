"""Signed positions, separate distributions and explicit assumed borrowing.

Research accounting: short sale proceeds are restricted collateral, with
configurable rebate. Unlimited locate availability and no margin/recall
events are assumed; this is not a broker-executable simulation.
"""

from datetime import date
import math

import pandas as pd


def rebalance(positions, cash, targets, rate):
    r"""Execute rebalance with explicit inputs.

    >>> positions, cash, fee, trades = rebalance({}, 1, {1: .75, 2: -.25}, 0)
    >>> positions, cash, fee
    ({1: 0.75, 2: -0.25}, 0.5, 0.0)
    """
    if (
        any(not math.isfinite(w) for w in targets.values())
        or sum(abs(w) for w in targets.values()) > 1 + 1e-12
    ):
        raise ValueError("Targets require finite weights and gross <= 100%")
    wealth = cash + sum(positions.values())
    if wealth <= 0 or not 0 <= rate < 0.1:
        raise ValueError("Invalid wealth or transaction cost rate")
    capital = wealth
    ids = sorted(set(positions) | set(targets))
    for _ in range(100):
        costs = rate * sum(
            abs(targets.get(p, 0) * capital - positions.get(p, 0)) for p in ids
        )
        updated = wealth - costs
        if abs(updated - capital) < 1e-13 * max(1, wealth):
            capital = updated
            break
        capital = updated
    new = {p: w * capital for p, w in targets.items() if w != 0}
    trades = [
        {"permno": p, "notional": new.get(p, 0) - positions.get(p, 0)}
        for p in ids
        if abs(new.get(p, 0) - positions.get(p, 0)) > 1e-14
    ]
    costs = rate * sum(abs(t["notional"]) for t in trades)
    cash = wealth - costs - sum(new.values())
    if cash - sum(-v for v in new.values() if v < 0) < -1e-10:
        raise ValueError("Rebalance requires borrowing free cash")
    return new, cash, costs, trades


def simulate(calendar, market, schedules, rf, period, spec):
    r"""Execute simulate with explicit inputs.

    >>> simulate(['2021-01-04'], {}, {}, {},
    ...          {'start': '2021-01-04', 'end': '2021-01-04'}, {'cost_bps': 0})
    Traceback (most recent call last):
    ...
    ValueError: Missing cash return 2021-01-04
    """
    positions, cash, previous_nav = {}, 1.0, 1.0
    rows, trades, events = [], [], []
    previous_day = None
    rate = spec["cost_bps"] / 10000
    for day in calendar:
        if not period["start"] <= day <= period["end"]:
            continue
        cash_rate = rf.get(day)
        if cash_rate is None or not math.isfinite(cash_rate):
            raise ValueError(f"Missing cash return {day}")
        short_start = sum(-v for v in positions.values() if v < 0)
        free_start = cash - short_start
        if free_start < -1e-10:
            raise ValueError(f"Insufficient free cash collateral {day}")
        interest = (
            max(0, free_start)
            + short_start * spec["collateral_rebate_fraction"]
        ) * cash_rate
        days = (
            (date.fromisoformat(day) - date.fromisoformat(previous_day)).days
            if previous_day
            else 0
        )
        borrow = short_start * spec["borrow_rate"] * days / 365
        cash += interest - borrow
        long_pnl, short_pnl, distributions = 0.0, 0.0, 0.0
        for permno in sorted(list(positions)):
            quote = market.get((day, permno))
            if quote is None or not math.isfinite(quote["ret"]):
                raise ValueError(f"Missing held total return {day}/{permno}")
            ret = quote["ret"]
            if ret < -1:
                raise ValueError("Total return below -100%")
            old = positions[permno]
            if old > 0:
                long_pnl += old * ret
            else:
                short_pnl += old * ret
            if quote["terminal"]:
                # Integrated terminal return settles the asset or liability
                # once, including distributions. No additional DLRET.
                cash += old * (1 + ret)
                del positions[permno]
                events.append(
                    {
                        "date": day,
                        "permno": permno,
                        "event": "terminal_settlement",
                        "signed_proceeds": old * (1 + ret),
                    }
                )
            else:
                retx = quote["retx"]
                if not math.isfinite(retx) or retx < -1:
                    raise ValueError(
                        f"Missing held price return {day}/{permno}"
                    )
                payment = old * (ret - retx)
                cash += payment
                distributions += payment
                positions[permno] = old * (1 + retx)
                if positions[permno] == 0:
                    del positions[permno]
        turnover, costs = 0.0, 0.0
        if day in schedules:
            for permno in positions:
                if not market.get((day, permno), {}).get("executable", False):
                    raise ValueError(
                        f"Unexecutable held rebalance {day}/{permno}"
                    )
            targets = {}
            for permno, weight in schedules[day].items():
                if market.get((day, permno), {}).get("executable", False):
                    targets[permno] = weight
                else:
                    events.append(
                        {
                            "date": day,
                            "permno": permno,
                            "event": "unexecutable_entry",
                            "target_weight": weight,
                        }
                    )
            before = cash + sum(positions.values())
            positions, cash, costs, changes = rebalance(
                positions, cash, targets, rate
            )
            turnover = sum(abs(t["notional"]) for t in changes) / before
            trades.extend({"date": day, **t} for t in changes)
        nav = cash + sum(positions.values())
        if nav <= 0:
            raise ValueError(f"Portfolio insolvent {day}")
        expected = (
            previous_nav + long_pnl + short_pnl + interest - borrow - costs
        )
        if abs(nav - expected) > 1e-10 * max(1, nav):
            raise AssertionError("Daily wealth identity failed")
        longs = sum(v for v in positions.values() if v > 0)
        shorts = sum(-v for v in positions.values() if v < 0)
        rows.append(
            {
                "date": day,
                "nav": nav,
                "return": nav / previous_nav - 1,
                "rf": cash_rate,
                "cash_weight": cash / nav,
                "free_cash_weight": (cash - shorts) / nav,
                "collateral_weight": shorts / nav,
                "long_exposure": longs / nav,
                "short_exposure": shorts / nav,
                "net_exposure": (longs - shorts) / nav,
                "gross_exposure": (longs + shorts) / nav,
                "holdings": len(positions),
                "long_count": sum(v > 0 for v in positions.values()),
                "short_count": sum(v < 0 for v in positions.values()),
                "turnover": turnover,
                "cost": costs,
                "borrow_cost": borrow,
                "cash_interest": interest,
                "net_distributions": distributions,
                "long_pnl": long_pnl,
                "short_pnl": short_pnl,
            }
        )
        previous_nav, previous_day = nav, day
    return pd.DataFrame(rows), pd.DataFrame(trades), events
