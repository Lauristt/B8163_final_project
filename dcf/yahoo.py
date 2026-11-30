"""Serial Yahoo acquisition for current examples, not historical backtests."""

from datetime import datetime, timezone
import math
import re
import time

import pandas as pd

from .models import AnnualFinancials, CompanyInputs, PriceHistory
from .validation import validate_company


def fix_statement(statement):
    """Put unique annual periods on rows, in chronological order.

    >>> frame = fix_statement(pd.DataFrame({'2024-12-31': {'Revenue': 10}}))
    >>> int(frame.iloc[0, 0])
    10
    """
    if statement.empty:
        raise ValueError("Annual statement is empty")
    frame = statement.T.copy()
    frame.index = pd.to_datetime(frame.index)
    if frame.index.has_duplicates or frame.columns.has_duplicates:
        raise ValueError("Duplicate statement dates or line items")
    return frame.sort_index()


def required_value(values, *names):
    """Choose a present, finite alias; never replace missing values with zero.

    >>> required_value({'Tax Provision': None, 'Income Tax Expense': 3},
    ...                'Tax Provision', 'Income Tax Expense')
    3.0
    >>> required_value({}, 'Tax Provision')
    Traceback (most recent call last):
        ...
    ValueError: Missing required input: Tax Provision
    """
    for name in names:
        value = values.get(name)
        if value is not None and math.isfinite(float(value)):
            return float(value)
    raise ValueError(f'Missing required input: {" / ".join(names)}')


def snapshot_from_frames(
    ticker,
    financials,
    cashflow,
    balance_sheet,
    info,
    closes,
    benchmark,
    retrieved_at,
):
    """Normalize consistent annual statements and matched price calendars.

    >>> from .fixtures import yahoo_fixture
    >>> inputs = snapshot_from_frames(**yahoo_fixture())
    >>> (inputs.ticker, len(inputs.history), inputs.currency)
    ('NVDA', 4, 'USD')
    """
    income = fix_statement(financials)
    cashflows = fix_statement(cashflow)
    balance = fix_statement(balance_sheet)
    latest = income.index[-1]
    if latest != cashflows.index[-1] or latest != balance.index[-1]:
        raise ValueError("Latest income, cash-flow and balance dates differ")
    if info.get("financialCurrency") != "USD" or info.get("currency") != "USD":
        raise ValueError("Require USD statements and USD equity quotation")
    if ticker not in closes or benchmark not in closes:
        raise ValueError("Stock or benchmark prices missing")
    history, notes = [], []
    for period in income.index:
        try:
            i = income.loc[period]
            c = cashflows.loc[period]
            history.append(
                AnnualFinancials(
                    period.date().isoformat(),
                    required_value(i, "Total Revenue"),
                    required_value(i, "EBIT"),
                    required_value(i, "Tax Provision", "Income Tax Expense"),
                    required_value(c, "Depreciation And Amortization"),
                    required_value(c, "Change In Working Capital"),
                    required_value(c, "Capital Expenditure"),
                )
            )
        except (KeyError, ValueError):
            if period == latest:
                raise ValueError("Latest annual financial inputs incomplete")
            notes.append(f"Incomplete older year omitted: {period.date()}")
    prices = closes[[ticker, benchmark]].copy()
    if ticker == benchmark:
        raise ValueError("Company and market benchmark must differ")
    prices = prices.dropna(how="all").sort_index()
    stock_prices = tuple(
        None if pd.isna(v) else float(v) for v in prices[ticker]
    )
    market_prices = tuple(
        None if pd.isna(v) else float(v) for v in prices[benchmark]
    )
    debt = required_value(balance.iloc[-1], "Total Debt")
    interest = (
        required_value(income.iloc[-1], "Interest Expense") if debt else None
    )
    snapshot = CompanyInputs(
        ticker,
        tuple(history),
        PriceHistory(
            tuple(d.date().isoformat() for d in prices.index),
            stock_prices,
            market_prices,
            benchmark,
        ),
        debt,
        required_value(balance.iloc[-1], "Cash And Cash Equivalents"),
        required_value(info, "sharesOutstanding"),
        required_value(info, "marketCap"),
        interest,
        required_value(info, "currentPrice", "regularMarketPrice"),
        "yahoo_current_snapshot_not_point_in_time",
        retrieved_at,
        notes=tuple(notes),
    )
    validate_company(snapshot)
    return snapshot


def fetch_yahoo(tickers, start, end, benchmark="^GSPC"):
    """Fetch one shared price panel and each company's statements serially.

    >>> fetch_yahoo(['../bad'], '2021-01-01', '2025-01-01')
    Traceback (most recent call last):
        ...
    ValueError: Invalid ticker
    """
    symbols = tuple(t.upper() for t in tickers)
    if any(
        not re.fullmatch(r"[A-Z0-9.^=-]{1,32}", t)
        for t in (*symbols, benchmark)
    ):
        raise ValueError("Invalid ticker")
    if len(set(symbols)) != len(symbols) or benchmark in symbols:
        raise ValueError(
            "Company tickers must be unique and differ " "from the market"
        )
    if pd.Timestamp(start) >= pd.Timestamp(end):
        raise ValueError("CAPM start must precede the exclusive end date")
    import yfinance as yf

    panel = yf.download(
        list(symbols) + [benchmark],
        start=start,
        end=end,
        auto_adjust=True,
        threads=False,
        progress=False,
        group_by="column",
        multi_level_index=True,
        timeout=30,
    )
    if panel is None or panel.empty or "Close" not in panel:
        raise ValueError("Yahoo returned no usable price panel")
    closes = panel["Close"]
    companies, errors = [], []
    for ticker in symbols:
        try:
            stock = yf.Ticker(ticker)
            company = snapshot_from_frames(
                ticker,
                stock.financials,
                stock.cashflow,
                stock.balance_sheet,
                stock.info,
                closes,
                benchmark,
                datetime.now(timezone.utc).isoformat(),
            )
            companies.append(company)
        except Exception as exc:
            errors.append(
                {
                    "key": ticker,
                    "ticker": ticker,
                    "status": "error",
                    "error_type": type(exc).__name__,
                    "reason": str(exc),
                }
            )
        time.sleep(0.25)
    return tuple(companies), errors
