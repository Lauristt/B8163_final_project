"""Compare saved runs on stable issuer/security keys and audit fact timing.

Use ``python -m diagnostics.coverage_comparison --before RUN --after RUN``.
Only local, frozen inputs and checked SEC caches are read.
"""

import argparse
from bisect import bisect_right
from collections import Counter
import json
from statistics import median

import pandas as pd

from research.config import data_root, local_path, settings, write_json
from research.sec import SecClient
from .coverage_inspection import financial_pass


def read(path):
    r"""Execute read with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)/'x.json'
    ...     _ = p.write_text('[1]')
    ...     read(p)
    [1]
    """
    return json.loads(path.read_text())


def describe(run):
    r"""Execute describe with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         describe(p)
    ...     except FileNotFoundError:
    ...         print('Source artifacts are required')
    Source artifacts are required
    """
    manifest = read(run / "manifest.json")
    ledger = read(run / "coverage.json")
    values = read(run / "valuations.json")
    prepared_dir = data_root() / manifest.get("prepared_directory", "prepared")
    coverage = pd.read_csv(run / "issuer_coverage.csv", dtype={"cik": str})
    identities, financial, usable = {}, set(), set()
    n_financial, n_usable = 0, 0
    for cik in coverage.cik:
        prepared = read(prepared_dir / f"{cik}.json")
        identities[cik] = prepared["company"]["gvkey"]
        for event in prepared["events"]:
            ready = (
                event["stage"] != "financial"
                if "stage" in event
                else financial_pass(event)
            )
            if ready:
                financial.add(identities[cik])
                n_financial += 1
            if event["status"] == "ok":
                usable.add(identities[cik])
                n_usable += 1
    for row in ledger:
        row["gvkey"] = identities[row["cik"]]
    good = {r["key"] for r in values if r["status"] == "ok"}
    records = {r["key"]: r for r in ledger}
    valid = [records[k] for k in good]
    monthly = Counter(r["decision"] for r in valid)
    counts = [monthly[d] for d in sorted({r["decision"] for r in ledger})]
    summary = {
        "candidate_securities": len({r["permno"] for r in ledger}),
        "candidate_issuers_gvkey": len({r["gvkey"] for r in ledger}),
        "candidate_ciks": len(identities),
        "monthly_candidates": len(ledger),
        "financial_ready_issuers_gvkey": len(financial),
        "financial_ready_events": n_financial,
        "combined_ready_issuers_gvkey": len(usable),
        "combined_ready_events": n_usable,
        "valuation_tasks": len(values),
        "valid_valuations": len(valid),
        "valid_issuers_gvkey": len({r["gvkey"] for r in valid}),
        "valid_securities": len({r["permno"] for r in valid}),
        "valid_ciks": len({r["cik"] for r in valid}),
        "monthly_eligible_min": min(counts),
        "monthly_eligible_median": median(counts),
        "monthly_eligible_max": max(counts),
    }
    return summary, records, good


def audit_facts(run):
    r"""Check each used fact against the original event's availability.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         audit_facts(p)
    ...     except FileNotFoundError:
    ...         print('Source artifacts are required')
    Source artifacts are required
    """
    inputs = read(run / "inputs.json")
    manifest = read(run / "manifest.json")
    spec = inputs["config"]["research"]
    directory = data_root() / manifest["prepared_directory"]
    calendar = read(run / "return_timeline.json")["calendar"]
    events, filings = {}, {}
    checks = 0
    with_client = SecClient(offline=True)
    try:
        for key, snapshot, risk, _ in inputs["tasks"]:
            meta = inputs["metadata"][key]
            cik = meta["cik"]
            if cik not in events:
                events[cik] = {
                    e["filing"]["accessionNumber"]: e["filing"]
                    for e in read(directory / f"{cik}.json")["events"]
                }
                rows, _ = with_client.issuer(
                    cik, spec["warmup_start"], spec["end"]
                )
                filings[cik] = {r["accessionNumber"]: r for r in rows}
            event = events[cik][meta["accession"]]
            cutoff = pd.Timestamp(event["acceptanceDateTime"])
            public_date = cutoff.tz_convert("America/New_York").strftime(
                "%Y-%m-%d"
            )
            elapsed = bisect_right(calendar, meta["decision"]) - bisect_right(
                calendar, public_date
            )
            assert elapsed >= spec["filing_lag_sessions"]
            assert event["filingDate"] <= meta["decision"]
            assert snapshot["shares_date"] <= event["filingDate"]
            for fact in snapshot["provenance"]:
                source = filings[cik][fact["accn"]]
                assert pd.Timestamp(source["acceptanceDateTime"]) <= cutoff
                assert fact["filed"] <= event["filingDate"]
                assert fact["end"] <= event["filingDate"]
                checks += 1
    finally:
        with_client.close()
    return {
        "status": "passed",
        "fact_availability_checks": checks,
        "valuation_inputs": len(inputs["tasks"]),
        "network_requests": 0,
    }


def audit_orders(run):
    r"""Execute audit orders with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         audit_orders(p)
    ...     except FileNotFoundError:
    ...         print('Source artifacts are required')
    Source artifacts are required
    """
    inputs = read(run / "inputs.json")
    spec = inputs["config"]["research"]
    timeline = read(run / "return_timeline.json")
    calendar = timeline["calendar"]
    values = {r["key"]: r for r in read(run / "valuations.json")}
    orders = read(run / "orders.json")
    execution_to_decision = {
        calendar[bisect_right(calendar, d)]: d
        for d in timeline["formation_dates"]
        if bisect_right(calendar, d) < len(calendar)
    }
    positions = 0
    for variant in spec["variants"]:
        for execution, holdings in orders[variant].items():
            decision = execution_to_decision[execution]
            assert len(holdings) <= spec["holdings"]
            assert sum(holdings.values()) <= 1 + 1e-12
            sectors = Counter()
            for permno, weight in holdings.items():
                key = f"{decision}/{permno}"
                assert values[key]["status"] == "ok"
                upside = values[key]["variants"][variant]["upside"]
                assert upside >= spec["minimum_upside"]
                assert abs(weight - 1 / spec["holdings"]) < 1e-12
                sectors[inputs["metadata"][key]["gsector"]] += 1
                positions += 1
            assert all(
                n <= spec["maximum_names_per_sector"] for n in sectors.values()
            )
    return {"status": "passed", "selected_positions_checked": positions}


def compare(before, after):
    r"""Execute compare with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         compare(p, p)
    ...     except FileNotFoundError:
    ...         print('Source artifacts are required')
    Source artifacts are required
    """
    old, old_rows, old_good = describe(before)
    new, new_rows, new_good = describe(after)
    old_manifest = read(before / "manifest.json")
    new_manifest = read(after / "manifest.json")
    unchanged_sources = {}
    for name in (
        "prices_full",
        "index",
        "rf",
        "membership",
        "links",
        "sectors",
        "names",
        "companies",
    ):
        path = f"wrds/{name}.csv.gz.meta.json"
        unchanged_sources[name] = old_manifest["source_hashes"].get(
            path
        ) == new_manifest["source_hashes"].get(path)
    assert (
        read(before / "inputs.json")["config"]
        == read(after / "inputs.json")["config"]
    ), "Economic specification changed"
    old_ids = {old_rows[k]["gvkey"] for k in old_good}
    new_ids = {new_rows[k]["gvkey"] for k in new_good}
    added, lost = new_ids - old_ids, old_ids - new_ids
    added_names = sorted(
        {
            r["ticker"]
            for k, r in new_rows.items()
            if k in new_good and r["gvkey"] in added
        }
    )
    lost_names = sorted(
        {
            r["ticker"]
            for k, r in old_rows.items()
            if k in old_good and r["gvkey"] in lost
        }
    )
    losses = Counter(
        new_rows.get(k, {})
        .get("reason", "Changed universe or DCF failure")
        .split(" at ")[0]
        for k in old_good - new_good
    )
    recoveries = Counter(
        old_rows.get(k, {})
        .get("reason", "New universe observation")
        .split(" at ")[0]
        for k in new_good - old_good
    )
    remaining = Counter(
        r.get("reason", "Unspecified").split(" at ")[0]
        for k, r in new_rows.items()
        if k not in new_good
    )
    result = {
        "before": old,
        "after": new,
        "economic_specification_unchanged": True,
        "original_wrds_sources_unchanged": unchanged_sources,
        "added_issuers": added_names,
        "lost_issuers": lost_names,
        "added_monthly_valid_keys": len(new_good - old_good),
        "lost_monthly_valid_keys": len(old_good - new_good),
        "lost_monthly_reasons": dict(losses.most_common()),
        "recovered_monthly_previous_reasons": dict(recoveries.most_common()),
        "remaining_monthly_first_failures": dict(remaining.most_common()),
        "added_universe_keys": len(set(new_rows) - set(old_rows)),
        "lost_universe_keys": len(set(old_rows) - set(new_rows)),
        "changed_cik_keys": sum(
            old_rows[k]["cik"] != new_rows[k]["cik"]
            for k in set(old_rows) & set(new_rows)
        ),
        "as_of_audit": audit_facts(after),
        "portfolio_audit": audit_orders(after),
    }
    write_json(after / "coverage_comparison.json", result)
    return result


def main():
    r"""Execute main with explicit inputs.

    >>> import contextlib, io
    >>> from unittest.mock import patch
    >>> with patch('sys.argv', ['project', '--help']), \
    ...      contextlib.redirect_stdout(io.StringIO()):
    ...     main()
    Traceback (most recent call last):
    ...
    SystemExit: 0
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    args = parser.parse_args()
    settings()
    print(
        json.dumps(
            compare(local_path(args.before), local_path(args.after)), indent=2
        )
    )


if __name__ == "__main__":
    main()
