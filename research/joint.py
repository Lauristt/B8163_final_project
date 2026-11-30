"""Build and replay a simple joint-signal course portfolio from frozen DCFs."""

from bisect import bisect_right
from collections import Counter
import gzip
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .backtest import statistics
from .config import (
    cache_bytes,
    data_root,
    digest,
    now,
    read_cached,
    write_json,
)
from .long_short import simulate
from .market import load_frame
from .signals import construct, validate


def market_lookup(frame):
    r"""Execute market lookup with explicit inputs.

    >>> market_lookup(pd.DataFrame())
    {}
    """
    return {
        (r.date, int(r.permno)): {
            "ret": float(r.ret),
            "retx": float(r.retx),
            "executable": bool(r.executable),
            "terminal": bool(r.terminal),
        }
        for r in frame.itertuples()
    }


def schedules_from(months, calendar):
    r"""Execute schedules from with explicit inputs.

    >>> schedules_from([{'decision': '2021-01-29', 'weights': {1: .75}}],
    ...                ['2021-01-29', '2021-02-01'])
    {'2021-02-01': {1: 0.75}}
    """
    orders = {}
    for month in months:
        index = bisect_right(calendar, month["decision"])
        if index >= len(calendar):
            raise ValueError("No next-session execution date")
        orders[calendar[index]] = month["weights"]
    return orders


def build(
    source, output, spec, workers=2, verify=True, plot=True, dcf_prices=None
):
    r"""Execute build with explicit inputs.

    >>> build(Path('.'), Path('.'), {})
    Traceback (most recent call last):
    ...
    KeyError: 'long_weight'
    """
    validate(spec)
    names = [
        "manifest.json",
        "coverage.json",
        "return_timeline.json",
    ]
    source_hashes = {n: digest((source / n).read_bytes()) for n in names}
    manifest, coverage, timeline = [
        json.loads((source / n).read_text()) for n in names
    ]
    source_hashes["inputs.json"] = digest(
        (source / "inputs.json").read_bytes()
    )
    original = manifest["config"]["research"]
    price_name = "prices_" + manifest["scope"]
    price_meta = f"wrds/{price_name}.csv.gz.meta.json"
    meta = json.loads((data_root() / price_meta).read_text())
    if meta["sha256"] != manifest["source_hashes"][price_meta]:
        raise ValueError("Market cache changed since the source DCF run")
    prices = load_frame(price_name)
    quotes = prices.set_index(["date", "permno"]).prc.to_dict()
    if prices.duplicated(["date", "permno"]).any():
        raise ValueError("Duplicate market security/date")
    ledger = {r["key"]: r for r in coverage}
    by_date = {d: [] for d in timeline["formation_dates"]}
    from dcf.interface import load_prices, validate_prices

    frozen_inputs = json.loads((source / "inputs.json").read_text())
    snapshots = {t[0]: t[1] for t in frozen_inputs["tasks"]}
    if dcf_prices is not None:
        price_records = load_prices(dcf_prices, set(snapshots))
    else:
        # Backwards-compatible adapter; portfolio code only sees price records.
        source_hashes["valuations.json"] = digest(
            (source / "valuations.json").read_bytes()
        )
        values = json.loads((source / "valuations.json").read_text())
        price_records = legacy_prices(values, snapshots)
        price_records = validate_prices(price_records, set(snapshots))
    for key, valuation in price_records.items():
        if valuation["status"] != "ok":
            continue
        record = ledger[key]
        price = quotes[(record["decision"], record["permno"])]
        dcf_price = valuation["dcf_price"]
        by_date[record["decision"]].append(
            {
                **{
                    k: record[k]
                    for k in (
                        "key",
                        "decision",
                        "permno",
                        "gvkey",
                        "ticker",
                        "gsector",
                        "accession",
                    )
                },
                "tone_change": snapshots[key]["tone_change"],
                "dcf_price": dcf_price,
                "market_price": price,
                "upside": dcf_price / price - 1,
            }
        )
    tasks = [(d, candidates, spec) for d, candidates in by_date.items()]
    months = construct(tasks, workers, verify)
    orders = schedules_from(months, timeline["calendar"])
    period = {k: original[k] for k in ("start", "end")}
    frozen = prices[
        (prices.date >= period["start"]) & (prices.date <= period["end"])
    ].copy()
    frozen["executable"] = (
        (frozen.dlyprcflg == "TR")
        & (frozen.prc > 0)
        & (frozen.tradingstatusflg == "A")
        & (frozen.conditionaltype == "RW")
    )
    frozen["terminal"] = frozen.dlydelflg == "Y"
    frozen = frozen[
        ["date", "permno", "ret", "retx", "executable", "terminal"]
    ]
    output.mkdir(parents=True, exist_ok=False)
    write_json(
        output / "dcf_prices.json",
        {"schema_version": 1, "prices": list(price_records.values())},
    )
    cache_bytes(
        output / "market.csv.gz",
        gzip.compress(frozen.to_csv(index=False).encode(), mtime=0),
        "Frozen CRSP CIZ total/price-only returns and "
        "execution/terminal flags",
    )
    write_json(
        output / "inputs.json",
        {
            "tasks": tasks,
            "timeline": timeline,
            "period": period,
            "spec": spec,
        },
    )
    write_json(output / "signals.json", months)
    write_json(output / "orders.json", orders)
    pd.DataFrame([r for m in months for r in m["rows"]]).to_csv(
        output / "signal_ledger.csv", index=False
    )
    monthly = pd.DataFrame(
        [
            {
                "decision": m["decision"],
                "execution": timeline["calendar"][
                    bisect_right(timeline["calendar"], m["decision"])
                ],
                "eligible": len(m["rows"]),
                "longs": m["long_count"],
                "shorts": m["short_count"],
                "long_weight": sum(w for w in m["weights"].values() if w > 0),
                "short_weight": -sum(
                    w for w in m["weights"].values() if w < 0
                ),
                "nonpositive_dcf": sum(
                    r["signal"] == "nonpositive_dcf" for r in m["rows"]
                ),
            }
            for m in months
        ]
    )
    monthly.to_csv(output / "monthly_selection.csv", index=False)
    market = market_lookup(frozen)
    daily, trades, events = simulate(
        timeline["calendar"], market, orders, timeline["rf"], period, spec
    )
    daily.to_csv(output / "joint_daily.csv", index=False)
    trades.to_csv(output / "joint_trades.csv", index=False)
    write_json(output / "execution_events.json", events)
    summary = {"joint": statistics(daily)}
    spy = pd.read_csv(source / "spy_daily.csv", float_precision="round_trip")
    spy.to_csv(output / "spy_daily.csv", index=False)
    summary["spy_context_only"] = statistics(spy)
    # A predeclared cost sensitivity; never select the best fee assumption.
    for fee in (0.0, 0.05):
        stressed, _, _ = simulate(
            timeline["calendar"],
            market,
            orders,
            timeline["rf"],
            period,
            {**spec, "borrow_rate": fee},
        )
        summary[f"borrow_rate_{fee:g}"] = statistics(stressed)
    summary["selection"] = {
        "formation_months": len(months),
        "signal_counts": dict(
            Counter(r["signal"] for m in months for r in m["rows"])
        ),
        "long_count_range": [
            int(monthly.longs.min()),
            int(monthly.longs.max()),
        ],
        "short_count_range": [
            int(monthly.shorts.min()),
            int(monthly.shorts.max()),
        ],
        "distinct_longs": len(
            {
                r["gvkey"]
                for m in months
                for r in m["rows"]
                if r["signal"] == "long"
            }
        ),
        "distinct_shorts": len(
            {
                r["gvkey"]
                for m in months
                for r in m["rows"]
                if r["signal"] == "short"
            }
        ),
    }
    write_json(output / "summary.json", summary)
    write_json(
        output / "manifest.json",
        {
            "created_at": now(),
            "strategy": "independent_joint_signals",
            "valuation_contract": "dcf-prices/v1",
            "dcf_prices_sha256": digest(
                (output / "dcf_prices.json").read_bytes()
            ),
            "spec": spec,
            "period": period,
            "source_run_name": source.name,
            "source_sha256": source_hashes,
            "market_source_sha256": meta["sha256"],
            "source_valuation_concurrency_verified": manifest[
                "concurrency_verified"
            ],
            "selection_concurrency_verified": verify,
            "source_preparation_hash": manifest["preparation_hash"],
            "code_sha256": {
                n: digest((Path(__file__).parent / n).read_bytes())
                for n in (
                    "joint.py",
                    "signals.py",
                    "long_short.py",
                    "joint_plots.py",
                )
            },
            "assumptions": [
                "All qualifying names equally weighted within "
                "each side; no top-ten or sector cap",
                "Missing side's budget remains cash; thresholds "
                "do not change to fill quotas",
                "Positive cash-DCF value required; strict tone "
                "and upside inequalities",
                "Monthly next-session close execution; inherited "
                "dated financial/tone eligibility",
                "Short sale proceeds restricted at current "
                "liability value; configurable RF rebate",
                "Unrestricted cash earns RF; borrow fee uses "
                "ACT/365 calendar days",
                "Price-only returns mark positions; signed "
                "distributions are total minus price-only returns",
                "Unlimited short availability; no margin calls, "
                "recalls or broker-specific financing",
                "Borrow rate is an assumption, not observed "
                "Markit fees; research simulation only",
                "SPY is market context, not an exposure-matched "
                "or alpha benchmark",
                "Historical evaluation already viewed; not an unseen holdout",
            ],
        },
    )
    if plot:
        from .joint_plots import plot_run

        plot_run(output, daily, spy, monthly, spec)
    return summary


def replay(path, workers=2, verify=True):
    r"""Execute replay with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         replay(p)
    ...     except FileNotFoundError:
    ...         print('Missing frozen inputs')
    Missing frozen inputs
    """
    saved = json.loads((path / "inputs.json").read_text())
    months = construct(saved["tasks"], workers, verify)
    expected = json.loads((path / "signals.json").read_text())
    # JSON changes integer dictionary keys into strings.
    if json.loads(json.dumps(months)) != expected:
        raise AssertionError("Signal replay differs")
    orders = schedules_from(months, saved["timeline"]["calendar"])
    if json.loads(json.dumps(orders)) != json.loads(
        (path / "orders.json").read_text()
    ):
        raise AssertionError("Order replay differs")
    frame = pd.read_csv(
        io.BytesIO(read_cached(path / "market.csv.gz")),
        compression="gzip",
        float_precision="round_trip",
    )
    daily, trades, events = simulate(
        saved["timeline"]["calendar"],
        market_lookup(frame),
        orders,
        saved["timeline"]["rf"],
        saved["period"],
        saved["spec"],
    )
    expected = pd.read_csv(
        path / "joint_daily.csv", float_precision="round_trip"
    )
    assert daily.date.tolist() == expected.date.tolist()
    np.testing.assert_allclose(
        daily.drop(columns="date"),
        expected.drop(columns="date"),
        rtol=1e-12,
        atol=1e-12,
    )
    expected_trades = pd.read_csv(
        path / "joint_trades.csv", float_precision="round_trip"
    )
    assert trades.date.tolist() == expected_trades.date.tolist()
    np.testing.assert_allclose(
        trades.drop(columns="date"),
        expected_trades.drop(columns="date"),
        rtol=1e-12,
        atol=1e-12,
    )
    assert events == json.loads((path / "execution_events.json").read_text())
    result = {
        "status": "passed",
        "network_requests": 0,
        "months": len(months),
        "daily_rows": len(daily),
        "relative_tolerance": 1e-12,
        "parallel_selection_verified": verify,
    }
    write_json(path / "replay_validation.json", result)
    return result


def legacy_prices(values, snapshots):
    """Adapt archived cash valuations to the independent price interface.

    >>> row = {'key': '2021-01-29/1',
    ...        'status': 'excluded', 'reason': 'missing'}
    >>> legacy_prices([row], {row['key']: {}})[0]['dcf_price'] is None
    True
    """
    result = []
    for value in values:
        key = value["key"]
        if key not in snapshots:
            raise ValueError("Unknown archived valuation key")
        decision, permno = key.split("/")
        price = None
        if value["status"] == "ok":
            cash = value["variants"]["cash"]
            if cash["growth"] != value["growth"]:
                raise ValueError(
                    "Source cash DCF contains a growth adjustment"
                )
            price = cash["share_price"]
        result.append(
            dict(
                decision=decision,
                permno=int(permno),
                available_on=decision,
                price_basis_date=decision,
                currency="USD",
                model_id="archived-cash-v1",
                status=value["status"],
                dcf_price=price,
                reason=value.get("reason", ""),
            )
        )
    return result
