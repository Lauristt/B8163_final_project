"""Holding-period accounting tied to saved execution-close positions."""

from datetime import date

import numpy as np
import pandas as pd

SECTORS = {
    10: "Energy",
    15: "Materials",
    20: "Industrials",
    25: "Consumer Discretionary",
    30: "Consumer Staples",
    35: "Health Care",
    40: "Financials",
    45: "Information Technology",
    50: "Communication Services",
    55: "Utilities",
    60: "Real Estate",
}


def holding_periods(signals, monthly, daily, market, spec):
    r"""Distributions stay cash, matching the source simulation exactly.

    Period opens after entry-close costs; ends before next-close costs.
    Net position P&L includes borrowing but excludes trading/cash interest.

    >>> holding_periods(None, None, pd.DataFrame(), {}, {})
    Traceback (most recent call last):
    ...
    KeyError: "None of ['date'] are in the columns"
    """
    saved = daily.set_index("date")
    calendar = list(daily.date)
    rows, attribution = [], []
    for i, period in monthly.iterrows():
        start = period.execution
        end = (
            monthly.iloc[i + 1].execution
            if i + 1 < len(monthly)
            else calendar[-1]
        )
        nav = float(saved.loc[start, "nav"])
        days = [d for d in calendar if start < d <= end]
        selected = signals[
            (signals.decision == period.decision) & signals.target_weight.ne(0)
        ]
        for r in selected.to_dict("records"):
            permno = int(r["permno"])
            if not market[(start, permno)]["executable"]:
                continue
            initial = r["target_weight"] * nav
            value, pnl, borrow, total_factor = initial, 0.0, 0.0, 1.0
            previous = start
            settled, exit_day = False, end
            for day in days:
                q = market[(day, permno)]
                elapsed = (
                    date.fromisoformat(day) - date.fromisoformat(previous)
                ).days
                fee = max(-value, 0) * spec["borrow_rate"] * elapsed / 365
                change = value * q["ret"]
                pnl += change
                borrow += fee
                total_factor *= 1 + q["ret"]
                attribution.append(
                    {
                        "date": day,
                        "execution": start,
                        "permno": permno,
                        "side": r["signal"],
                        "pnl": change,
                        "borrow": fee,
                    }
                )
                if q["terminal"]:
                    settled, exit_day = True, day
                    break
                value *= 1 + q["retx"]
                if value == 0:
                    settled, exit_day = True, day
                    break
                previous = day
            rows.append(
                {
                    **r,
                    "sector": SECTORS.get(int(r["gsector"]), "Unclassified"),
                    "execution": start,
                    "period_end": end,
                    "position_end": exit_day,
                    "terminal_exit": settled,
                    "entry_nav": nav,
                    "signed_entry_notional": initial,
                    "stock_total_return": total_factor - 1,
                    "position_gross_return": pnl / abs(initial),
                    "position_net_borrow_return": (pnl - borrow)
                    / abs(initial),
                    "gross_pnl": pnl,
                    "borrow_cost": borrow,
                    "net_borrow_pnl": pnl - borrow,
                    "gross_contribution": pnl / nav,
                    "net_borrow_contribution": (pnl - borrow) / nav,
                }
            )
    detail = pd.DataFrame(rows)
    attribution = pd.DataFrame(attribution)
    for side in ["long", "short"]:
        actual = (
            attribution[attribution.side == side].groupby("date").pnl.sum()
        )
        np.testing.assert_allclose(
            actual.reindex(calendar, fill_value=0),
            daily[side + "_pnl"],
            atol=1e-12,
            rtol=1e-10,
        )
    actual = attribution.groupby("date").borrow.sum()
    np.testing.assert_allclose(
        actual.reindex(calendar, fill_value=0),
        daily.borrow_cost,
        atol=1e-12,
        rtol=1e-10,
    )
    return detail, attribution


def concentration(holdings):
    r"""Execute concentration with explicit inputs.

    >>> holdings = pd.DataFrame({'execution': ['2021-02-01'] * 2,
    ...     'sector': ['Tech', 'Tech'], 'target_weight': [.75, -.25]})
    >>> sectors, metrics = concentration(holdings)
    >>> sectors.net_weight_nav.tolist(), metrics.effective_sectors.tolist()
    ([0.5], [1.0])
    """
    result = []
    for day, group in holdings.groupby("execution"):
        for sector, selected in group.groupby("sector"):
            long = selected.loc[
                selected.target_weight > 0, "target_weight"
            ].sum()
            short = -selected.loc[
                selected.target_weight < 0, "target_weight"
            ].sum()
            gross = group.target_weight.abs().sum()
            longs = group.loc[group.target_weight > 0, "target_weight"].sum()
            shorts = -group.loc[group.target_weight < 0, "target_weight"].sum()
            result.append(
                {
                    "execution": day,
                    "sector": sector,
                    "long_weight_nav": long,
                    "short_weight_nav": short,
                    "net_weight_nav": long - short,
                    "gross_weight_nav": long + short,
                    "share_of_gross": (long + short) / gross,
                    "share_of_long": long / longs if longs else 0,
                    "share_of_short": short / shorts if shorts else 0,
                    "long_count": int((selected.target_weight > 0).sum()),
                    "short_count": int((selected.target_weight < 0).sum()),
                }
            )
    frame = pd.DataFrame(result)
    metrics = []
    for day, group in frame.groupby("execution"):
        hhi = (group.share_of_gross**2).sum()
        metrics.append(
            {
                "execution": day,
                "sector_hhi_gross": hhi,
                "effective_sectors": 1 / hhi,
                "largest_sector_share": group.share_of_gross.max(),
                "largest_sector": group.loc[
                    group.share_of_gross.idxmax(), "sector"
                ],
            }
        )
    return frame, pd.DataFrame(metrics)


def drawdown_episodes(frame, label):
    r"""Episodes include initial NAV=1 and unrecovered end-of-sample spells.

    >>> frame = pd.DataFrame({'date': ['a', 'b'], 'nav': [.8, 1.]})
    >>> result = drawdown_episodes(frame, 'test')[0]
    >>> round(result['max_drawdown'], 8), result['recovered']
    (-0.2, True)
    """
    peak, peak_day, trough, trough_day = 1.0, "initial", 1.0, "initial"
    active, underwater, rows = False, 0, []
    for r in frame.itertuples():
        if r.nav >= peak:
            if active:
                rows.append(
                    {
                        "strategy": label,
                        "peak_date": peak_day,
                        "trough_date": trough_day,
                        "recovery_date": r.date,
                        "max_drawdown": trough / peak - 1,
                        "underwater_sessions": underwater,
                        "recovered": True,
                    }
                )
            peak, peak_day, trough, trough_day = r.nav, r.date, r.nav, r.date
            active, underwater = False, 0
        else:
            active, underwater = True, underwater + 1
            if r.nav < trough:
                trough, trough_day = r.nav, r.date
    if active:
        rows.append(
            {
                "strategy": label,
                "peak_date": peak_day,
                "trough_date": trough_day,
                "recovery_date": None,
                "max_drawdown": trough / peak - 1,
                "underwater_sessions": underwater,
                "recovered": False,
            }
        )
    return rows
