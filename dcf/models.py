"""Immutable input contracts; monetary inputs use currency units."""

from dataclasses import dataclass


@dataclass(frozen=True)
class AnnualFinancials:
    """One complete fiscal year; CAPEX is a negative cash outflow."""

    period: str
    revenue: float
    ebit: float
    tax: float
    depreciation: float
    working_capital_cashflow: float
    capex: float


@dataclass(frozen=True)
class PriceHistory:
    """Closes on the union of dates; missing observations remain None."""

    dates: tuple[str, ...]
    stock: tuple[float | None, ...]
    market: tuple[float | None, ...]
    benchmark: str = '^GSPC'


@dataclass(frozen=True)
class CompanyInputs:
    """A company snapshot with explicit source provenance."""

    ticker: str
    history: tuple[AnnualFinancials, ...]
    prices: PriceHistory
    debt: float
    cash: float
    shares: float
    market_cap: float
    interest_expense: float | None
    market_price: float
    source: str
    retrieved_at: str
    currency: str = 'USD'
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Assumptions:
    """Lecture defaults; company-specific CAPEX overrides are opt-in."""

    forecast_years: int = 5
    terminal_growth: float = 0.04
    risk_free_annual: float = 0.04
    tax_shield_rate: float = 0.21
    trading_days: int = 252
    min_capm_observations: int = 60
    capex_policy: str = 'historical'
    sensitivity_profile: str = 'lecture_scaled'
    growth_override: float | None = None
    wacc_override: float | None = None


@dataclass(frozen=True)
class ValuationTask:
    """Unique key separates issuers, dates or model variants in a batch."""

    key: str
    company: CompanyInputs
    assumptions: Assumptions = Assumptions()


def company_from_dict(value):
    """Restore tuple-based snapshots without retaining mutable input lists.

    >>> company_from_dict({})
    Traceback (most recent call last):
        ...
    KeyError: 'history'
    """
    data = dict(value)
    data['history'] = tuple(AnnualFinancials(**row)
                            for row in data['history'])
    prices = dict(data['prices'])
    for field in ('dates', 'stock', 'market'):
        prices[field] = tuple(prices[field])
    data['prices'] = PriceHistory(**prices)
    data['notes'] = tuple(data.get('notes', ()))
    return CompanyInputs(**data)
