"""Independent tone/valuation gates and configurable capital budgets."""

from concurrent.futures import ProcessPoolExecutor
import math
import multiprocessing


def validate(spec):
    r"""Execute validate with explicit inputs.

    >>> from research.config import settings
    >>> validate(settings()['joint_portfolio'])
    >>> validate(dict(settings()['joint_portfolio'], long_weight=2))
    Traceback (most recent call last):
    ...
    ValueError: Long and short capital weights must sum to 1
    """
    for name in (
        "long_weight",
        "short_weight",
        "tone_threshold",
        "dcf_threshold",
        "borrow_rate",
        "cost_bps",
        "collateral_rebate_fraction",
    ):
        value = spec[name]
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and nonnegative")
    if abs(spec["long_weight"] + spec["short_weight"] - 1) > 1e-12:
        raise ValueError("Long and short capital weights must sum to 1")
    if spec["collateral_rebate_fraction"] > 1:
        raise ValueError("Collateral rebate fraction must be between 0 and 1")
    if spec["valuation_variant"] != "cash":
        raise ValueError(
            "Joint strategy uses cash DCF without tone adjustment"
        )


def select_month(task):
    r"""Execute select month with explicit inputs.

    >>> from research.config import settings
    >>> task = ('2021-01-29', [], settings()['joint_portfolio'])
    >>> select_month(task)['weights']
    {}
    """
    decision, candidates, spec = task
    validate(spec)
    rows, longs, shorts = [], [], []
    for candidate in sorted(candidates, key=lambda r: r["permno"]):
        row = dict(candidate)
        tone, upside = row["tone_change"], row["upside"]
        if (
            not all(
                math.isfinite(row[k])
                for k in ("tone_change", "upside", "dcf_price", "market_price")
            )
            or row["market_price"] <= 0
        ):
            row["signal"] = "invalid_input"
        elif row["dcf_price"] <= 0:
            row["signal"] = "nonpositive_dcf"
        elif tone > spec["tone_threshold"] and upside > spec["dcf_threshold"]:
            row["signal"] = "long"
            longs.append(row["permno"])
        elif (
            tone < -spec["tone_threshold"] and upside < -spec["dcf_threshold"]
        ):
            row["signal"] = "short"
            shorts.append(row["permno"])
        else:
            row["signal"] = "no_position"
        rows.append(row)
    weights = {
        p: spec["long_weight"] / len(longs)
        for p in longs
        if spec["long_weight"] > 0
    }
    weights.update(
        {
            p: -spec["short_weight"] / len(shorts)
            for p in shorts
            if spec["short_weight"] > 0
        }
    )
    for row in rows:
        row["target_weight"] = weights.get(row["permno"], 0.0)
    return {
        "decision": decision,
        "rows": rows,
        "weights": weights,
        "long_count": len(longs),
        "short_count": len(shorts),
    }


def construct(tasks, workers=1, verify=False):
    r"""Execute construct with explicit inputs.

    >>> construct([], workers=1)
    []
    >>> construct([], workers=0)
    Traceback (most recent call last):
    ...
    ValueError: workers must be positive
    """
    if workers < 1:
        raise ValueError("workers must be positive")
    if workers == 1:
        result = list(map(select_month, tasks))
    else:
        with ProcessPoolExecutor(
            max_workers=workers,
            mp_context=multiprocessing.get_context("spawn"),
        ) as pool:
            result = list(pool.map(select_month, tasks))
    if verify:
        if workers < 2:
            raise ValueError("Concurrency verification requires two workers")
        if result != list(map(select_month, tasks)):
            raise AssertionError("Parallel/serial signal construction differs")
    return result
