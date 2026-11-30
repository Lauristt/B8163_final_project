"""Process-isolated calculations; acquisition and file writes stay outside."""

from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
import multiprocessing

from .capital import compute_wacc, estimate_capm
from .forecast import historical_parameters, project_cashflows
from .validation import validate_assumptions, validate_company
from .valuation import discount_cashflows, sensitivity_grid


def calculate_task(task):
    """Calculate one company and retain an explicit per-company error.

    >>> from .fixtures import demo_companies
    >>> from .models import ValuationTask
    >>> calculate_task(ValuationTask('demo', demo_companies()[0]))['status']
    'ok'
    """
    company, assumptions = task.company, task.assumptions
    try:
        validate_company(company)
        validate_assumptions(assumptions)
        capm = estimate_capm(company.prices, assumptions)
        capital = compute_wacc(
            company.debt,
            company.market_cap,
            company.interest_expense,
            capm["cost_of_equity"],
            assumptions.tax_shield_rate,
        )
        historical = historical_parameters(company.history)
        growth = (
            historical["growth"]
            if assumptions.growth_override is None
            else assumptions.growth_override
        )
        wacc = (
            capital["wacc"]
            if assumptions.wacc_override is None
            else assumptions.wacc_override
        )
        forecast = project_cashflows(company, assumptions, growth)
        valuation = discount_cashflows(
            [r["fcf"] for r in forecast],
            wacc,
            assumptions.terminal_growth,
            company.debt,
            company.cash,
            company.shares,
        )
        grid = sensitivity_grid(company, assumptions, wacc, growth)
        return {
            "key": task.key,
            "ticker": company.ticker,
            "status": "ok",
            "source": company.source,
            "retrieved_at": company.retrieved_at,
            "currency": company.currency,
            "notes": company.notes,
            "last_fiscal_period": company.history[-1].period,
            "assumptions": asdict(assumptions),
            "capm": capm,
            "capital": capital,
            "historical": historical,
            "growth_used": growth,
            "wacc_used": wacc,
            "market_price": company.market_price,
            "forecast": forecast,
            "valuation": valuation,
            "sensitivity": grid,
        }
    except (ValueError, TypeError, OverflowError, ZeroDivisionError) as exc:
        return {
            "key": task.key,
            "ticker": company.ticker,
            "status": "error",
            "error_type": type(exc).__name__,
            "reason": str(exc),
        }


def run_batch(tasks, workers=1):
    """Return input-ordered results; each task owns immutable input data.

    >>> run_batch([], workers=0)
    Traceback (most recent call last):
        ...
    ValueError: workers must be an integer between 1 and 61
    >>> run_batch([], workers=2)
    []
    """
    if type(workers) is not int or not 1 <= workers <= 61:
        raise ValueError("workers must be an integer between 1 and 61")
    tasks = tuple(tasks)
    keys = [task.key for task in tasks]
    if len(keys) != len(set(keys)) or any(not key for key in keys):
        raise ValueError("Batch keys must be nonempty and unique")
    if workers == 1 or len(tasks) < 2:
        return [calculate_task(task) for task in tasks]
    with ProcessPoolExecutor(
        max_workers=min(workers, len(tasks)),
        mp_context=multiprocessing.get_context("spawn"),
    ) as executor:
        return list(executor.map(calculate_task, tasks))
