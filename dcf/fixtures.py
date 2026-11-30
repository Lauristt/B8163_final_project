"""Synthetic inputs for offline demonstrations and regression tests."""

from dataclasses import replace
from datetime import date, timedelta
import math

from .models import AnnualFinancials, CompanyInputs, PriceHistory


def demo_companies():
    """Return two fictional firms with different size, leverage and beta.

    >>> [c.ticker for c in demo_companies()]
    ['DEMO_A', 'DEMO_B']
    """
    dates = []
    day = date(2024, 1, 2)
    while len(dates) < 301:
        if day.weekday() < 5:
            dates.append(day.isoformat())
        day += timedelta(days=1)
    market, stock = [100.0], [100.0]
    for i in range(300):
        change = 0.00065 + 0.007 * math.sin(i / 4)
        market.append(market[-1] * (1 + change))
        stock.append(stock[-1] * (1 + 1.5 * change + 0.0001))
    history = []
    for i in range(4):
        revenue = 1_000_000_000 * 1.1**i
        history.append(
            AnnualFinancials(
                f"{2021 + i}-12-31",
                revenue,
                revenue * 0.25,
                revenue * 0.05,
                revenue * 0.03,
                revenue * -0.02,
                revenue * -0.06,
            )
        )
    first = CompanyInputs(
        "DEMO_A",
        tuple(history),
        PriceHistory(tuple(dates), tuple(stock), tuple(market), "SYNTHETIC"),
        200_000_000,
        100_000_000,
        100_000_000,
        2_000_000_000,
        10_000_000,
        20.0,
        "synthetic_test_fixture",
        "2025-03-01T00:00:00Z",
    )
    second = replace(
        first,
        ticker="DEMO_B",
        debt=0,
        interest_expense=None,
        shares=50_000_000,
        market_cap=1_000_000_000,
        prices=replace(first.prices, stock=tuple(market)),
    )
    return (first, second)


def yahoo_fixture():
    """Build deterministic Yahoo-shaped inputs, without a network request.

    >>> yahoo_fixture()['financials'].shape
    (4, 4)
    """
    import pandas as pd

    company = replace(demo_companies()[0], ticker="NVDA")
    periods = [pd.Timestamp(r.period) for r in company.history]
    financials = pd.DataFrame(
        {
            p: {
                "Total Revenue": r.revenue,
                "EBIT": r.ebit,
                "Tax Provision": r.tax,
                "Interest Expense": company.interest_expense,
            }
            for p, r in zip(periods, company.history)
        }
    )
    cashflow = pd.DataFrame(
        {
            p: {
                "Depreciation And Amortization": r.depreciation,
                "Change In Working Capital": r.working_capital_cashflow,
                "Capital Expenditure": r.capex,
            }
            for p, r in zip(periods, company.history)
        }
    )
    balance = pd.DataFrame(
        {
            p: {
                "Total Debt": company.debt,
                "Cash And Cash Equivalents": company.cash,
            }
            for p in periods
        }
    )
    info = {
        "sharesOutstanding": company.shares,
        "marketCap": company.market_cap,
        "currentPrice": company.market_price,
        "financialCurrency": "USD",
        "currency": "USD",
    }
    closes = pd.DataFrame(
        {"NVDA": company.prices.stock, "^GSPC": company.prices.market},
        index=pd.to_datetime(company.prices.dates),
    )
    return {
        "ticker": "NVDA",
        "financials": financials,
        "cashflow": cashflow,
        "balance_sheet": balance,
        "info": info,
        "closes": closes,
        "benchmark": "^GSPC",
        "retrieved_at": company.retrieved_at,
    }
