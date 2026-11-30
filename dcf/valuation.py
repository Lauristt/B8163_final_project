"""Discount cash flows, bridge to equity, and evaluate sensitivity cases."""

from .forecast import project_cashflows
from .validation import finite


def discount_cashflows(cashflows, wacc, terminal_growth, debt, cash, shares):
    """Return enterprise/equity value with a valid Gordon denominator.

    A flat perpetual cash flow has the same value with any explicit horizon.
    >>> result = discount_cashflows([10] * 5, 0.1, 0, 0, 0, 1)
    >>> round(result['share_price'], 8)
    100.0
    """
    finite("terminal_growth", terminal_growth, -1, strict=True)
    finite("wacc", wacc, terminal_growth, strict=True)
    finite("debt", debt, 0)
    finite("cash", cash, 0)
    finite("shares", shares, 0, strict=True)
    if not cashflows:
        raise ValueError("At least one explicit cash flow is required")
    for value in cashflows:
        finite("cash flow", value)
    terminal_value = cashflows[-1] * (1 + terminal_growth)
    terminal_value /= wacc - terminal_growth
    present_fcf = sum(
        value / (1 + wacc) ** year for year, value in enumerate(cashflows, 1)
    )
    present_terminal = terminal_value / (1 + wacc) ** len(cashflows)
    enterprise = present_fcf + present_terminal
    equity = enterprise - debt + cash
    result = {
        "enterprise_value": enterprise,
        "equity_value": equity,
        "share_price": equity / shares,
        "terminal_value": terminal_value,
        "pv_explicit_fcf": present_fcf,
        "pv_terminal_value": present_terminal,
    }
    for name, value in result.items():
        finite(name, value)
    result["terminal_value_share"] = (
        present_terminal / enterprise if enterprise != 0 else None
    )
    return result


def sensitivity_axes(wacc, growth, profile):
    """Expose the notebook grid and the literal code on lecture slide 60.

    >>> rates, growths = sensitivity_axes(0.1, 0.2, 'lecture_solution')
    >>> (rates[0], rates[-1], round(growths[0], 2), round(growths[-1], 2))
    (0.05, 0.15, -0.05, 0.45)
    """
    if profile == "lecture_solution":
        return (
            tuple(i / 100 for i in range(5, 16)),
            tuple(growth - 0.25 + 0.05 * i for i in range(11)),
        )
    if profile != "lecture_scaled":
        raise ValueError("Unknown sensitivity profile")
    factors = tuple(0.5 + 0.1 * i for i in range(11))
    return (
        tuple(wacc * factor for factor in factors),
        tuple(growth * factor for factor in factors),
    )


def sensitivity_grid(company, assumptions, wacc, growth):
    """Retain invalid scenarios as explicit missing cells with reasons.

    >>> from .fixtures import demo_companies
    >>> from .models import Assumptions
    >>> grid = sensitivity_grid(demo_companies()[0], Assumptions(), .06, .1)
    >>> grid['cells'][0][0]['status']
    'invalid'
    """
    discounts, growths = sensitivity_axes(
        wacc, growth, assumptions.sensitivity_profile
    )
    cells = []
    for discount in discounts:
        row = []
        for scenario_growth in growths:
            try:
                projection = project_cashflows(
                    company, assumptions, scenario_growth
                )
                result = discount_cashflows(
                    [r["fcf"] for r in projection],
                    discount,
                    assumptions.terminal_growth,
                    company.debt,
                    company.cash,
                    company.shares,
                )
                row.append(
                    {"status": "ok", "share_price": result["share_price"]}
                )
            except (ValueError, OverflowError) as exc:
                row.append(
                    {
                        "status": "invalid",
                        "share_price": None,
                        "reason": str(exc),
                    }
                )
        cells.append(row)
    return {
        "profile": assumptions.sensitivity_profile,
        "discount_rates": discounts,
        "growth_rates": growths,
        "cells": cells,
    }
