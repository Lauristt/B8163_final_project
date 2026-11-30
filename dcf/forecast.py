"""Revenue, historical ratios and signed-cash-flow projections."""

from statistics import fmean

from .validation import finite

COMPONENTS = (
    "ebit",
    "tax",
    "depreciation",
    "working_capital_cashflow",
    "capex",
)


def historical_parameters(history):
    """Use arithmetic mean ratios and mean year-over-year revenue growth.

    >>> from .fixtures import demo_companies
    >>> round(historical_parameters(demo_companies()[0].history)[
    ...     'growth'], 6)
    0.1
    """
    ratios = {
        name: fmean(getattr(row, name) / row.revenue for row in history)
        for name in COMPONENTS
    }
    growth = fmean(
        b.revenue / a.revenue - 1 for a, b in zip(history, history[1:])
    )
    return {"ratios": ratios, "growth": growth}


def project_cashflows(company, assumptions, growth):
    """Forecast components, preserving the notebook's cash-flow signs.

    >>> from .fixtures import demo_companies
    >>> from .models import Assumptions
    >>> rows = project_cashflows(demo_companies()[0], Assumptions(), 0)
    >>> round(rows[0]['fcf'] / rows[0]['revenue'], 6)
    0.15
    """
    finite("revenue growth", growth, -1, strict=True)
    ratios = historical_parameters(company.history)["ratios"]
    capex = [ratios["capex"]] * assumptions.forecast_years
    if assumptions.capex_policy == "lecture_nvda":
        if company.ticker != "NVDA":
            raise ValueError("lecture_nvda CAPEX policy is only for NVDA")
        capex[0] = -0.30
        if len(capex) > 1:
            capex[1] = fmean(
                row.capex / row.revenue for row in company.history[-2:]
            )
    rows = []
    for year in range(1, assumptions.forecast_years + 1):
        revenue = company.history[-1].revenue * (1 + growth) ** year
        row = {"year": year, "revenue": revenue}
        row.update({name: ratio * revenue for name, ratio in ratios.items()})
        row["capex"] = capex[year - 1] * revenue
        row["fcf"] = (
            row["ebit"]
            - row["tax"]
            + row["depreciation"]
            + row["working_capital_cashflow"]
            + row["capex"]
        )
        for name, value in row.items():
            finite(name, value)
        rows.append(row)
    return rows
