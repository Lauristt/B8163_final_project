"""Pure historical DCF calculations; safe for spawned process workers."""

from concurrent.futures import ProcessPoolExecutor
import math
import multiprocessing

import numpy as np

from dcf.historical import parameters, value


def calculate(task):
    r"""One frozen issuer/date input produces all four matched variants.

    >>> calculate(('date/1', {}, {}, {}))['status']
    'excluded'
    """
    key, snapshot, risk, spec = task
    try:
        growth, wacc, baseline_margin, cash_margin = parameters(
            snapshot, risk, spec
        )
        latest = snapshot["history"][-1]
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
            variants[variant] = value(
                snapshot, risk, spec, initial, wacc, margin
            )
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
    r"""Execute run tasks with explicit inputs.

    >>> run_tasks([], 1)
    []
    >>> run_tasks([], 0)
    Traceback (most recent call last):
    ...
    ValueError: workers must be positive
    """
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
