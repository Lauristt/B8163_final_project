"""Pure historical DCF calculations; safe for spawned process workers."""

from concurrent.futures import ProcessPoolExecutor
import math
import multiprocessing
from statistics import fmean, median

import numpy as np

from dcf.valuation import discount_cashflows


def calculate(task):
    """One frozen issuer/date input produces all four matched variants."""
    key, snapshot, risk, spec = task
    try:
        history = snapshot["history"][-spec["history_years"] :]
        tax = spec["tax_rate"]
        growth = float(
            np.clip(
                snapshot["initial_growth"],
                spec["growth_min"],
                spec["growth_max"],
            )
        )
        adjustment = float(
            np.clip(
                spec["tone_growth_multiplier"] * snapshot["tone_change"],
                -spec["tone_growth_cap"],
                spec["tone_growth_cap"],
            )
        )
        adjusted = float(
            np.clip(
                growth + adjustment, spec["growth_min"], spec["growth_max"]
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
        baseline_margin = fmean(
            (
                r["ebit"] * (1 - tax)
                + r["depreciation"]
                + r["working_capital_cashflow"]
                - r["capex"]
            )
            / r["revenue"]
            for r in history
        )
        cash_margin = median(
            (r["cfo"] + r["interest"] * (1 - tax) - r["capex"]) / r["revenue"]
            for r in history
        )
        if not all(
            math.isfinite(x)
            for x in [wacc, baseline_margin, cash_margin, adjusted]
        ):
            raise ValueError("Nonfinite forecast inputs")
        variants = {}
        for variant in spec["variants"]:
            initial = adjusted if variant in ("tone", "combined") else growth
            margin = (
                cash_margin
                if variant in ("cash", "combined")
                else baseline_margin
            )
            revenue = snapshot["revenue"]
            projection = []
            for year, rate in enumerate(
                np.linspace(
                    initial, spec["terminal_growth"], spec["forecast_years"]
                ),
                1,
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
            value = discount_cashflows(
                [r["fcff"] for r in projection],
                wacc,
                spec["terminal_growth"],
                debt,
                snapshot["cash"],
                risk["adjusted_shares"],
            )
            value["other_claims"] = snapshot.get("other_claims", 0.0)
            value["equity_value"] -= value["other_claims"]
            value["share_price"] = (
                value["equity_value"] / risk["adjusted_shares"]
            )
            variants[variant] = {
                **value,
                "growth": initial,
                "fcff_margin": margin,
                "forecast": projection,
                "upside": value["share_price"] / risk["price"] - 1,
            }
        return {
            "key": key,
            "status": "ok",
            "wacc": wacc,
            "beta": risk["beta"],
            "risk_free": risk["risk_free"],
            "growth": growth,
            "tone_change": snapshot["tone_change"],
            "growth_adjustment": adjustment,
            "accrual_ratio": latest["accrual_ratio"],
            "variants": variants,
        }
    except (ValueError, ZeroDivisionError, OverflowError, KeyError) as exc:
        return {"key": key, "status": "excluded", "reason": str(exc)}


def run_tasks(tasks, workers=1, verify=False):
    if len({t[0] for t in tasks}) != len(tasks):
        raise ValueError("Duplicate issuer/decision task keys")
    if workers < 1:
        raise ValueError("workers must be positive")
    if workers == 1:
        results = list(map(calculate, tasks))
    else:
        with ProcessPoolExecutor(
            max_workers=workers,
            mp_context=multiprocessing.get_context("spawn"),
        ) as pool:
            results = list(pool.map(calculate, tasks))
    if verify:
        if workers < 2:
            raise ValueError("Concurrency verification requires >=2 workers")
        if results != list(map(calculate, tasks)):
            raise AssertionError("Sequential/parallel research DCF mismatch")
    return results
