"""Audit a completed WRDS portfolio rebuild and its retention funnel."""

import argparse
from bisect import bisect_left
from collections import Counter
import json

from research.backtest import eligible_on
from research.config import data_root, local_path, settings, write_json
from research.market import load_frame
from research.sec import SecClient


def vendor_index():
    r"""Index frozen vendor versions for an independent finalization check.

    >>> from unittest.mock import patch
    >>> with patch(__name__ + '.load_frame',
    ...            side_effect=FileNotFoundError('cache')):
    ...     vendor_index()
    Traceback (most recent call last):
    ...
    FileNotFoundError: cache
    """
    index = {}
    for kind, suffix in (("annual", ""), ("quarterly", "q")):
        for row in load_frame(f"compustat_pit_{kind}_full").to_dict("records"):
            key = (row["gvkey"], row["datadate"], row["pitdate1"])
            index.setdefault(key, []).append((row, suffix))
    return index


def check_vendor_proof(index, gvkey, cutoff, proof):
    r"""Execute check vendor proof with explicit inputs.

    >>> check_vendor_proof({}, '1', '2021-01-01', {})
    Traceback (most recent call last):
    ...
    KeyError: 'period'
    """
    candidates = index.get((gvkey, proof["period"], proof["pitdate1"]), [])
    for row, suffix in candidates:
        if row["pitdate2"] != proof["pitdate2"]:
            continue
        column = proof["column"]
        columns = [column, column + suffix] if suffix else [column]
        if not any(
            abs(row.get(c, float("nan")) - proof["value_millions"]) < 1e-7
            for c in columns
        ):
            continue
        final = row["fdate" + suffix]
        if isinstance(final, str) and final <= cutoff:
            assert row["curcd" + suffix] == "USD"
            return
    raise AssertionError(f"Unverified finalized vendor fact: {gvkey}/{proof}")


def inspect(run):
    r"""Execute inspect with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         inspect(p)
    ...     except FileNotFoundError:
    ...         print('Source artifacts are required')
    Source artifacts are required
    """
    settings()
    inputs = json.loads((run / "inputs.json").read_text())
    ledger = json.loads((run / "coverage.json").read_text())
    manifest = json.loads((run / "manifest.json").read_text())
    timeline = json.loads((run / "return_timeline.json").read_text())
    spec = inputs["config"]["research"]
    by_key = {r["key"]: r for r in ledger}
    stages = [
        "filing",
        "financial",
        "text",
        "price",
        "shares",
        "beta",
        "risk_inputs",
        "valuation",
    ]
    labels = [
        "Eligible filing",
        "Complete reconciled financial inputs",
        "Comparable dictionary tone",
        "Active closing price",
        "Shares/split bridge",
        "Sufficient beta history",
        "Risk inputs",
        "Numerically valid DCF",
    ]
    remaining = list(ledger)
    funnel = [
        {
            "requirement": "Screened universe",
            "companies": len({r["gvkey"] for r in remaining}),
            "company_months": len(remaining),
            "removed": 0,
        }
    ]
    reasons = {}
    for stage, label in zip(stages, labels):
        excluded = [
            r
            for r in remaining
            if r["status"] != "ok" and r.get("stage", "filing") == stage
        ]
        keys = {r["key"] for r in excluded}
        remaining = [r for r in remaining if r["key"] not in keys]
        funnel.append(
            {
                "requirement": label,
                "companies": len({r["gvkey"] for r in remaining}),
                "company_months": len(remaining),
                "removed": len(excluded),
            }
        )
        reasons[stage] = dict(Counter(r["reason"] for r in excluded))
    assert all(r["status"] == "ok" for r in remaining)
    assert len(remaining) == manifest["valid_valuations"]
    prepared = data_root() / manifest["prepared_directory"]
    filings, events = {}, {}
    client = SecClient(offline=True)
    checks = Counter()
    source_counts = Counter()
    lease_methods, absent_claims = Counter(), Counter()
    vendor = vendor_index()
    try:
        for key, snapshot, risk, _ in inputs["tasks"]:
            meta = by_key[key]
            cik, decision = meta["cik"], meta["decision"]
            if cik not in filings:
                ff, _ = client.issuer(cik, spec["warmup_start"], spec["end"])
                filings[cik] = {f["accessionNumber"]: f for f in ff}
                p = json.loads((prepared / f"{cik}.json").read_text())
                events[cik] = {
                    e["filing"]["accessionNumber"]: e for e in p["events"]
                }
            event = events[cik][meta["accession"]]
            available = eligible_on(
                event["filing"]["acceptanceDateTime"],
                timeline["calendar"],
                spec["filing_lag_sessions"],
            )
            assert available <= decision
            source_counts[snapshot["financial_source"]] += 1
            for category in snapshot.get("unidentified_claim_categories", []):
                absent_claims[category] += 1
            cutoff = snapshot["financial_cutoff"]
            for proof in snapshot["provenance"]:
                source = proof.get("source", "sec_original")
                if source == "compustat_pit":
                    assert proof["pitdate1"] <= cutoff <= proof["pitdate2"]
                    assert proof["period"] <= cutoff
                    check_vendor_proof(vendor, meta["gvkey"], cutoff, proof)
                    checks["vendor_pit_fields"] += 1
                    checks["vendor_finalization_and_units"] += 1
                elif source in (
                    "pre_asc842_off_balance_sheet",
                    "reported_zero_debt_identity",
                ):
                    lease_methods[source] += 1
                else:
                    facts = proof.get("facts", [proof])
                    for fact in facts:
                        assert fact["filed"] <= cutoff
                        filing = filings[cik][fact["accn"]]
                        assert filing["filingDate"] <= cutoff
                        checks["sec_facts"] += 1
                if proof.get("field", "").startswith(
                    "operating_lease_adjustment_"
                ):
                    assert proof["adjusted_debt_millions"] >= 0
                    assert (
                        abs(
                            proof["reported_debt_millions"]
                            - proof["value_millions"]
                            - proof["adjusted_debt_millions"]
                        )
                        < 0.011
                    )
                    checks["lease_adjustments"] += 1
            # Independent identity on each frozen annual observation.
            for h in snapshot["history"]:
                assert h["revenue"] > 0 and h["debt"] >= 0
            assert risk["adjusted_shares"] > 0
            assert risk["beta_observations"] >= spec["minimum_beta_months"]
            checks["monthly_tasks"] += 1
    finally:
        client.close()
    monthly = Counter(r["decision"] for r in remaining)
    selections = {}
    orders = json.loads((run / "orders.json").read_text())
    valuations = {
        r["key"]: r
        for r in json.loads((run / "valuations.json").read_text())
        if r["status"] == "ok"
    }
    for variant in spec["variants"]:
        holdings = orders[variant]
        for execution, positions in holdings.items():
            index = bisect_left(timeline["calendar"], execution)
            decision = timeline["calendar"][index - 1]
            assert decision in timeline["formation_dates"]
            assert len(positions) <= spec["holdings"]
            assert sum(positions.values()) <= 1 + 1e-12
            sectors = Counter()
            for permno, weight in positions.items():
                key = f"{decision}/{permno}"
                assert abs(weight - 1 / spec["holdings"]) < 1e-12
                assert (
                    valuations[key]["variants"][variant]["upside"]
                    >= spec["minimum_upside"]
                )
                sectors[by_key[key]["gsector"]] += 1
                checks["selected_positions"] += 1
            assert all(
                n <= spec["maximum_names_per_sector"] for n in sectors.values()
            )
        selections[variant] = {
            "selection_months": sum(len(h) for h in holdings.values()),
            "distinct_securities": len(
                {p for h in holdings.values() for p in h}
            ),
            "months_below_ten": sum(
                len(h) < spec["holdings"] for h in holdings.values()
            ),
        }
    result = {
        "funnel": funnel,
        "exclusion_reasons": reasons,
        "financial_sources_in_tasks": dict(source_counts),
        "timing_and_accounting_checks": dict(checks),
        "lease_identity_methods": dict(lease_methods),
        "undiscovered_claim_categories_in_tasks": dict(absent_claims),
        "monthly_valid": dict(sorted(monthly.items())),
        "selections": selections,
    }
    write_json(run / "rebuild_audit.json", result)
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k not in ("exclusion_reasons", "monthly_valid")
            },
            indent=2,
        )
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    inspect(local_path(parser.parse_args().run))
