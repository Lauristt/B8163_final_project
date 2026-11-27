"""Date-aligned CAPM and the lecture's book-debt/market-equity WACC."""

import numpy as np
import pandas as pd

from .validation import finite


def convert_rate(rate, periods_from, periods_to):
    """Convert compounded rates between periods.

    >>> round(convert_rate(0.21, 2, 1), 10)
    0.1
    """
    finite('rate', rate, -1, strict=True)
    finite('periods_from', periods_from, 0, strict=True)
    finite('periods_to', periods_to, 0, strict=True)
    return (1 + rate) ** (periods_to / periods_from) - 1


def estimate_capm(prices, assumptions):
    """Align closes before returns; never forward-fill a missing quote.

    >>> from .fixtures import demo_companies
    >>> from .models import Assumptions
    >>> round(estimate_capm(demo_companies()[0].prices,
    ...                     Assumptions())['beta'], 6)
    1.5
    """
    if not (len(prices.dates) == len(prices.stock) == len(prices.market)):
        raise ValueError('CAPM date and price lengths differ')
    index = pd.to_datetime(prices.dates, errors='raise')
    if index.hasnans or index.has_duplicates:
        raise ValueError('CAPM dates must be present and unique')
    frame = pd.DataFrame({'stock': prices.stock, 'market': prices.market},
                         index=index, dtype=float).sort_index()
    if ((frame <= 0) | np.isinf(frame)).any().any():
        raise ValueError('Observed prices must be finite and positive')
    returns = frame.pct_change(fill_method=None).dropna()
    if len(returns) < assumptions.min_capm_observations:
        raise ValueError('Insufficient common daily returns for CAPM')
    daily_rf = convert_rate(assumptions.risk_free_annual,
                            assumptions.trading_days, 1)
    excess = returns - daily_rf
    x = excess['market'].to_numpy()
    y = excess['stock'].to_numpy()
    centered_x = x - x.mean()
    variance_sum = float(centered_x @ centered_x)
    if variance_sum <= np.finfo(float).eps:
        raise ValueError('Market returns have no usable variance')
    beta = float(centered_x @ (y - y.mean()) / variance_sum)
    premium = convert_rate(float(x.mean()), 1, assumptions.trading_days)
    cost = assumptions.risk_free_annual + beta * premium
    finite('cost_of_equity', cost)
    return {'beta': beta, 'market_excess_annual': premium,
            'cost_of_equity': cost, 'observations': len(returns),
            'return_start': returns.index[0].date().isoformat(),
            'return_end': returns.index[-1].date().isoformat(),
            'benchmark': prices.benchmark}


def compute_wacc(debt, market_cap, interest_expense, cost_of_equity,
                 tax_shield_rate):
    """Weight book debt and market equity; zero debt needs no debt rate.

    >>> compute_wacc(0, 100, None, 0.1, 0.21)
    {'cost_of_debt': 0.0, 'wacc': 0.1}
    """
    finite('debt', debt, 0)
    finite('market_cap', market_cap, 0, strict=True)
    finite('cost_of_equity', cost_of_equity)
    finite('tax_shield_rate', tax_shield_rate, 0)
    if tax_shield_rate > 1:
        raise ValueError('Tax shield rate cannot exceed one')
    if debt:
        finite('interest_expense', interest_expense)
    cost_of_debt = abs(interest_expense) / debt if debt else 0.0
    value = ((market_cap * cost_of_equity
              + debt * cost_of_debt * (1 - tax_shield_rate))
             / (market_cap + debt))
    return {'cost_of_debt': cost_of_debt, 'wacc': value}
