"""Fail explicitly on invalid inputs instead of manufacturing valuations."""

from dataclasses import fields
from datetime import date
import math


def finite(name, value, minimum=None, strict=False):
    """Require a finite number and an optional lower bound.

    >>> finite('shares', 0, 0, strict=True)
    Traceback (most recent call last):
        ...
    ValueError: shares must be greater than 0
    """
    if value is None or not math.isfinite(value):
        raise ValueError(f"{name} must be finite and present")
    if minimum is not None:
        invalid = value <= minimum if strict else value < minimum
        if invalid:
            relation = "greater than" if strict else "at least"
            raise ValueError(f"{name} must be {relation} {minimum}")


def validate_company(company):
    """Validate units, aligned annual periods, signs and equity-bridge fields.

    >>> from .fixtures import demo_companies
    >>> validate_company(demo_companies()[0])
    """
    if not company.ticker or company.currency != "USD":
        raise ValueError("The current baseline requires a ticker and USD data")
    if len(company.history) < 2:
        raise ValueError("At least two complete annual observations required")
    periods = [date.fromisoformat(row.period) for row in company.history]
    if periods != sorted(set(periods)):
        raise ValueError("Annual periods must be unique and chronological")
    if any(
        not 300 <= (b - a).days <= 430 for a, b in zip(periods, periods[1:])
    ):
        raise ValueError("Annual periods must be consecutive regular years")
    for row in company.history:
        for field in fields(row):
            if field.name != "period":
                finite(field.name, getattr(row, field.name))
        finite("revenue", row.revenue, 0, strict=True)
        if row.capex > 0:
            raise ValueError("CAPEX must use a negative cash-outflow sign")
    for name in ("debt", "cash"):
        finite(name, getattr(company, name), 0)
    for name in ("shares", "market_cap", "market_price"):
        finite(name, getattr(company, name), 0, strict=True)
    if company.debt > 0:
        finite("interest_expense", company.interest_expense)


def validate_assumptions(assumptions):
    """Check ranges and supported policy names before calculation.

    >>> from .models import Assumptions
    >>> validate_assumptions(Assumptions(forecast_years=0))
    Traceback (most recent call last):
        ...
    ValueError: forecast_years must be a positive integer
    """
    for name in ("forecast_years", "trading_days", "min_capm_observations"):
        value = getattr(assumptions, name)
        if type(value) is not int or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    if assumptions.min_capm_observations < 3:
        raise ValueError("CAPM requires at least three return observations")
    for name in ("terminal_growth", "risk_free_annual"):
        finite(name, getattr(assumptions, name), -1, strict=True)
    finite("tax_shield_rate", assumptions.tax_shield_rate, 0)
    if assumptions.tax_shield_rate > 1:
        raise ValueError("tax_shield_rate cannot exceed one")
    if assumptions.capex_policy not in ("historical", "lecture_nvda"):
        raise ValueError("Unknown CAPEX policy")
    if assumptions.sensitivity_profile not in (
        "lecture_scaled",
        "lecture_solution",
    ):
        raise ValueError("Unknown sensitivity profile")
    for name in ("growth_override", "wacc_override"):
        value = getattr(assumptions, name)
        if value is not None:
            finite(name, value, -1, strict=True)
