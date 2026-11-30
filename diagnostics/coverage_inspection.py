"""Read-only coverage audit and isolated interest-tag case experiment.

Run from the checkout with ``python -m diagnostics.coverage_inspection``.
Production sources, prepared inputs and portfolios are untouched.
"""

import argparse
from collections import Counter
import json

import pandas as pd

from research.config import data_root, local_path, settings, write_json
from research.facts import FactBook, TAGS
from research.sec import SecClient

TEXT_ERRORS = {
    "Comparable MD&A pair unavailable",
    "No bounded MD&A section with sufficient narrative",
    "Insufficient current/prior new-text tone",
}


def reason(event):
    r"""Execute reason with explicit inputs.

    >>> reason({'reason': 'Missing debt at 2020-12-31'})
    'Missing debt'
    """
    return event.get("reason", "ok").split(" at ")[0]


def financial_pass(event):
    r"""Execute financial pass with explicit inputs.

    >>> financial_pass({'stage': 'financial'})
    False
    >>> financial_pass({'status': 'ok'})
    True
    """
    if "stage" in event:
        return event["stage"] != "financial"
    return event["status"] == "ok" or reason(event) in TEXT_ERRORS


class CachedFactBook(FactBook):
    """Memoize candidate filtering without changing selection rules."""

    def __init__(self, *args):
        r"""Execute init with explicit inputs.

        >>> book = CachedFactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z'})
        >>> book._candidate_cache
        {}
        """
        super().__init__(*args)
        self._candidate_cache = {}

    def candidates(self, tag, unit="USD", taxonomy=None):
        r"""Execute candidates with explicit inputs.

        >>> book = CachedFactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z'})
        >>> book.candidates('Revenues')
        []
        >>> book.candidates('Revenues')
        []
        """
        key = (tag, unit, id(taxonomy))
        if key not in self._candidate_cache:
            self._candidate_cache[key] = super().candidates(
                tag, unit, taxonomy
            )
        return self._candidate_cache[key]


def audit(run, output, probe=False):
    r"""Execute audit with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         audit(p, p)
    ...     except FileNotFoundError:
    ...         print('Source artifacts are required')
    Source artifacts are required
    """
    settings()
    ledger = json.loads((run / "coverage.json").read_text())
    inputs = json.loads((run / "inputs.json").read_text())
    manifest = json.loads((run / "manifest.json").read_text())
    prepared_dir = data_root() / manifest.get("prepared_directory", "prepared")
    coverage = pd.read_csv(run / "issuer_coverage.csv", dtype={"cik": str})
    issuers, stages, dominant = [], Counter(), Counter()
    prepared = {}
    for cik in coverage.cik:
        raw = json.loads((prepared_dir / f"{cik}.json").read_text())
        events = raw["events"]
        monthly = [r for r in ledger if r["cik"] == cik]
        has_financials = any(financial_pass(e) for e in events)
        has_text = any(e["status"] == "ok" for e in events)
        stage = (
            "valid_monthly"
            if any(r["status"] == "ok" for r in monthly)
            else (
                "no_monthly"
                if has_text
                else (
                    "text_gate"
                    if has_financials
                    else "no_events" if not events else "financial_gate"
                )
            )
        )
        stages[stage] += 1
        reasons = Counter(reason(e) for e in events)
        if stage == "financial_gate":
            dominant[reasons.most_common(1)[0][0]] += 1
        row = {
            "cik": cik,
            "ticker": raw["company"]["ticker"],
            "stage": stage,
            "financial_events": sum(financial_pass(e) for e in events),
            "usable_events": sum(e["status"] == "ok" for e in events),
            "monthly_records": len(monthly),
            "valid_months": sum(r["status"] == "ok" for r in monthly),
            "first_reported_failures": dict(reasons.most_common()),
            "monthly_failures": dict(
                Counter(reason(r) for r in monthly).most_common()
            ),
        }
        if stage in {"no_monthly", "text_gate", "no_events"}:
            row["usable_filing_dates"] = [
                e["filing"]["filingDate"]
                for e in events
                if e["status"] == "ok"
            ]
            row["first_eligible_month"] = (
                min(r["decision"] for r in monthly) if monthly else None
            )
            row["last_eligible_month"] = (
                max(r["decision"] for r in monthly) if monthly else None
            )
        issuers.append(row)
        prepared[cik] = {
            "company": raw["company"],
            "events": events,
        }
    sector_rows = pd.DataFrame(ledger)
    sector_rows["valid"] = sector_rows.status.eq("ok")
    sectors = sector_rows.groupby("gsector").agg(
        issuer_months=("key", "count"),
        valid_issuer_months=("valid", "sum"),
    )
    sectors["coverage_rate"] = (
        sectors.valid_issuer_months / sectors.issuer_months
    )
    report = {
        "run": str(run.name),
        "stage_counts": dict(stages),
        "financial_gate_dominant_first_failure": dict(dominant.most_common()),
        "monthly_first_failures": dict(
            Counter(reason(r) for r in ledger).most_common()
        ),
        "event_first_failures": dict(
            Counter(
                reason(e) for d in prepared.values() for e in d["events"]
            ).most_common()
        ),
        "financial_events": sum(r["financial_events"] for r in issuers),
        "sectors": sectors.reset_index().to_dict("records"),
        "issuers": issuers,
        "note": "First reported failures hide later failures. "
        "Dominant issuer reasons are descriptive classifications, "
        "not counts of all jointly missing fields.",
    }
    write_json(output / "coverage_audit.json", report)
    print(
        json.dumps(
            {
                k: report[k]
                for k in ("stage_counts", "financial_events", "sectors")
            }
        ),
        flush=True,
    )
    if not probe:
        return
    # Change only this diagnostic process's dictionary, never the source.
    original = list(TAGS["interest"])
    TAGS["interest"] = [
        (
            "InterestExpenseNonoperating"
            if t == "InterestExpenseNonOperating"
            else t
        )
        for t in original
    ]
    client = SecClient(offline=True)
    results, inventory = [], Counter()
    try:
        for number, (cik, item) in enumerate(prepared.items(), 1):
            filings, facts = client.issuer(
                cik,
                inputs["config"]["research"]["warmup_start"],
                inputs["config"]["research"]["end"],
            )
            inventory.update(facts["facts"].get("us-gaap", {}).keys())
            rows = []
            for event in item["events"]:
                try:
                    CachedFactBook(facts, filings, event["filing"]).snapshot()
                    status = "ok"
                except ValueError as exc:
                    status = str(exc)
                rows.append(
                    {
                        "accession": event["filing"]["accessionNumber"],
                        "filing_date": event["filing"]["filingDate"],
                        "original_financial_pass": financial_pass(event),
                        "original_reason": reason(event),
                        "corrected_case_result": status,
                    }
                )
            results.append(
                {
                    "cik": cik,
                    "ticker": item["company"]["ticker"],
                    "events": rows,
                }
            )
            if number % 25 == 0:
                print(f"Interest-case diagnostic {number}/444", flush=True)
    finally:
        TAGS["interest"] = original
        client.close()
    write_json(
        output / "interest_case_probe.json",
        {
            "interpretation": "Financial gate only; additional recovered "
            "events still require MD&A, monthly eligibility "
            "and valuation checks. "
            "No portfolio is recalculated and no backtest is changed.",
            "tag_inventory": dict(inventory),
            "issuers": results,
        },
    )
    print("Saved isolated case-correction diagnostic", flush=True)


def probe_fields(run, output):
    r"""Check fields independently in each issuer's latest study-window 10-K.

    Alternatives are evidence for investigation, never assumed equivalent.
    This is a diagnostic cross-section, not a replacement backtest universe.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         probe_fields(p, p)
    ...     except FileNotFoundError:
    ...         print('Source artifacts are required')
    Source artifacts are required
    """
    settings()
    coverage = pd.read_csv(run / "issuer_coverage.csv", dtype={"cik": str})
    client = SecClient(offline=True)
    records, missing_counts, alternative_counts = [], Counter(), Counter()
    alternatives = {
        "interest": ["InterestExpenseNonoperating", "InterestExpenseDebt"],
        "depreciation": ["Depreciation", "AmortizationOfIntangibleAssets"],
        "cfo": [
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"
        ],
        "ebit": [
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxes"
            "ExtraordinaryItemsNoncontrollingInterest",
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxes"
            "MinorityInterestAndIncomeLossFromEquityMethodInvestments",
        ],
        "capex": [
            "PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets"
        ],
    }
    try:
        for number, company in enumerate(coverage.to_dict("records"), 1):
            filings, facts = client.issuer(
                company["cik"], "2016-01-01", "2025-12-31"
            )
            annuals = [
                f
                for f in filings
                if f["form"] == "10-K" and f["filingDate"] >= "2020-01-01"
            ]
            if not annuals:
                continue
            event = annuals[-1]
            book = CachedFactBook(facts, filings, event)
            periods = book.annual_periods()[-4:]
            failures = []
            if len(periods) < 4:
                failures.append({"field": "four_annual_periods"})
            else:
                queries = [
                    (field, end, True)
                    for end in periods[1:]
                    for field in (
                        "revenue",
                        "ebit",
                        "net_income",
                        "tax",
                        "cfo",
                        "capex",
                        "depreciation",
                        "interest",
                    )
                ] + [
                    (field, end, False)
                    for end in periods
                    for field in (
                        "debt",
                        "assets",
                        "cash",
                        "current_assets",
                        "current_liabilities",
                    )
                ]
                for field, end, annual in queries:
                    try:
                        if field == "debt":
                            book.debt(end)
                        else:
                            book.pick(field, end, annual=annual)
                    except ValueError as exc:
                        found = []
                        for tag in alternatives.get(field, []):
                            try:
                                value = book.pick(
                                    field, end, annual=annual, tags=[tag]
                                )
                                found.append({"tag": tag, "value": value})
                            except ValueError:
                                pass
                        failures.append(
                            {
                                "field": field,
                                "period_end": end,
                                "reason": str(exc),
                                "candidate_facts": found,
                            }
                        )
            missing_counts.update({r["field"] for r in failures})
            alternative_counts.update(
                {
                    (r["field"], a["tag"])
                    for r in failures
                    for a in r.get("candidate_facts", [])
                }
            )
            records.append(
                {
                    "ticker": company["ticker"],
                    "cik": company["cik"],
                    "filing": event,
                    "periods": periods,
                    "failures": failures,
                }
            )
            if number % 50 == 0:
                print(f"Independent field audit {number}/444", flush=True)
    finally:
        client.close()
    write_json(
        output / "independent_field_probe.json",
        {
            "scope": "Latest original 10-K in 2020–2025 per issuer; "
            "fields checked independently under the unchanged production tags",
            "warning": "Candidate facts are not assumed "
            "semantically equivalent. "
            "Counts overlap and do not predict fully recovered issuers.",
            "issuers_assessed": len(records),
            "issuers_missing_each_field": dict(missing_counts.most_common()),
            "candidate_fact_counts": [
                {"field": k[0], "tag": k[1], "issuers": n}
                for k, n in alternative_counts.most_common()
            ],
            "issuers": records,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", default="outputs/research/full-final")
    parser.add_argument(
        "--output", default="outputs/research/coverage-inspection"
    )
    parser.add_argument("--probe-interest-case", action="store_true")
    parser.add_argument("--probe-fields", action="store_true")
    args = parser.parse_args()
    audit(
        local_path(args.run), local_path(args.output), args.probe_interest_case
    )
    if args.probe_fields:
        probe_fields(local_path(args.run), local_path(args.output))
