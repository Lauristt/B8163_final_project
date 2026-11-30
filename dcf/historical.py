"""Pure historical DCF engine, independent of tone and portfolios."""

from statistics import fmean, median
import numpy as np

from .valuation import discount_cashflows


def parameters(snapshot, risk, spec):
    """Estimate unchanged historical growth, margins and discount rate.

    >>> parameters({'history': []}, {}, {})
    Traceback (most recent call last):
    ...
    KeyError: 'history_years'
    """
    history = snapshot["history"][-spec["history_years"] :]
    tax = spec["tax_rate"]
    growth = float(
        np.clip(
            snapshot["initial_growth"], spec["growth_min"], spec["growth_max"]
        )
    )
    latest = history[-1]
    avg_debt = (latest["debt"] + latest["previous_debt"]) / 2
    debt_cost = latest["interest"] / avg_debt if avg_debt > 0 else 0
    equity_cost = (
        risk["risk_free"] + risk["beta"] * spec["equity_risk_premium"]
    )
    debt, equity = snapshot["debt"], risk["market_cap"]
    if equity <= 0 or debt < 0:
        raise ValueError("Invalid capital weights")
    wacc = (equity * equity_cost + debt * debt_cost * (1 - tax)) / (
        equity + debt
    )
    baseline = fmean(
        (
            r["ebit"] * (1 - tax)
            + r["depreciation"]
            + r["working_capital_cashflow"]
            - r["capex"]
        )
        / r["revenue"]
        for r in history
    )
    cash = median(
        (r["cfo"] + r["interest"] * (1 - tax) - r["capex"]) / r["revenue"]
        for r in history
    )
    return growth, wacc, baseline, cash


def value(snapshot, risk, spec, growth, wacc, margin):
    """Discount a revenue/margin forecast using the existing cash-flow kernel.

    >>> snapshot = {'revenue': 100, 'debt': 0, 'cash': 0}
    >>> risk = {'adjusted_shares': 10, 'price': 10}
    >>> spec = {'terminal_growth': 0, 'forecast_years': 5}
    >>> float(round(value(snapshot, risk, spec, 0, .1, .1)['share_price'], 8))
    10.0
    """
    revenue, projection = snapshot["revenue"], []
    for year, rate in enumerate(
        np.linspace(growth, spec["terminal_growth"], spec["forecast_years"]), 1
    ):
        revenue *= 1 + rate
        projection.append(
            {
                "year": year,
                "growth": float(rate),
                "revenue": revenue,
                "fcff": revenue * margin,
            }
        )
    result = discount_cashflows(
        [r["fcff"] for r in projection],
        wacc,
        spec["terminal_growth"],
        snapshot["debt"],
        snapshot["cash"],
        risk["adjusted_shares"],
    )
    result["other_claims"] = snapshot.get("other_claims", 0.0)
    result["equity_value"] -= result["other_claims"]
    result["share_price"] = result["equity_value"] / risk["adjusted_shares"]
    return {
        **result,
        "growth": growth,
        "fcff_margin": margin,
        "forecast": projection,
        "upside": result["share_price"] / risk["price"] - 1,
    }


def cash_price(snapshot, risk, spec):
    """Provider interface: return a USD share price from one frozen snapshot.

    >>> cash_price({'history': []}, {}, {})
    Traceback (most recent call last):
    ...
    KeyError: 'history_years'
    """
    growth, wacc, _, margin = parameters(snapshot, risk, spec)
    return value(snapshot, risk, spec, growth, wacc, margin)["share_price"]
