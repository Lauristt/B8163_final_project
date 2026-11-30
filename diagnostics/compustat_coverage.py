"""Reproducible, offline Compustat PIT / SEC financial-completeness audit.

Run after research.compustat.acquire(settings()['research']):
python -m diagnostics.compustat_coverage --run outputs/research/full-repaired
This writes a separate preflight report, never portfolios or production inputs.
"""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date
import json

from research.compustat import FinancialProbe
from research.config import data_root, local_path, settings, write_json
from research.facts import FactBook
from research.market import load_frame
from research.sec import SecClient

FIELD_MAP = {
    "sale": "revenue",
    "oiadp": "ebit",
    "ni": "net_income",
    "txt": "tax",
    "oancf": "cfo",
    "capx": "capex",
    "dp": "depreciation",
    "xint": "interest",
    "at": "assets",
    "act": "current_assets",
    "lct": "current_liabilities",
    "ch": "cash",
}
FLOWS = {"sale", "oiadp", "ni", "txt", "oancf", "capx", "dp", "xint"}


class SecFallback:
    """Only actual filed, same-fiscal-period, nonambiguous facts; no zeros."""

    def __init__(self, payload, filings, cutoff):
        r"""Execute init with explicit inputs.

        >>> probe = SecFallback({'facts': {}}, [], '2021-01-01')
        >>> probe.ends
        []
        """
        self.book = FactBook(
            payload,
            filings,
            {
                "filingDate": cutoff,
                "acceptanceDateTime": cutoff + "T23:59:59-05:00",
            },
        )
        self.ends = sorted(
            {
                r["end"]
                for item in self.book.data.values()
                for r in item.get("units", {}).get("USD", [])
                if r.get("accn") in self.book.allowed
                and r.get("filed", "9999") <= cutoff
            }
        )
        self.cache = {}

    def __call__(self, field, end, annual):
        r"""Execute call with explicit inputs.

        >>> probe = SecFallback({'facts': {}}, [], '2021-01-01')
        >>> probe('sale', '2020-12-31', True)
        Traceback (most recent call last):
        ...
        ValueError: No unique SEC fiscal endpoint within 7 days
        """
        key = (field, end, annual)
        if key in self.cache:
            result = self.cache[key]
            if result is None:
                raise ValueError("Missing cached fallback")
            return result
        self.cache[key] = None
        # Compustat normalizes 52/53-week fiscal endpoints to month end.
        # Require the unique nearest disclosed endpoint within seven days.
        near = [
            (abs((date.fromisoformat(e) - date.fromisoformat(end)).days), e)
            for e in self.ends
        ]
        near = sorted(pair for pair in near if pair[0] <= 7)
        if not near or (len(near) > 1 and near[0][0] == near[1][0]):
            raise ValueError("No unique SEC fiscal endpoint within 7 days")
        actual_end = near[0][1]
        begin = len(self.book.provenance)
        try:
            if field in ("dlc", "dltt"):
                if field == "dlc":
                    value = self.book.optional(
                        "debt_current", actual_end, tags=["DebtCurrent"]
                    )
                    if value is None:
                        value = self.book.debt(actual_end)[1]
                else:
                    value = self.book.pick("debt_noncurrent", actual_end)
            elif field in FIELD_MAP:
                if field in FLOWS:
                    if not annual:
                        raise ValueError("No quarterly flow fallback")
                    value = self.book.flow(FIELD_MAP[field], actual_end)
                else:
                    value = self.book.pick(FIELD_MAP[field], actual_end)
            else:
                raise ValueError("No reviewed fallback for " + field)
            result = value / 1e6, {
                "sec_period": actual_end,
                "facts": self.book.provenance[begin:].copy(),
            }
            self.cache[key] = result
            return result
        finally:
            del self.book.provenance[begin:]


def describe(rows, column):
    r"""Execute describe with explicit inputs.

    >>> describe([{}], 'ready')
    Traceback (most recent call last):
    ...
    KeyError: 'ready'
    """
    good = [r for r in rows if r[column]]
    monthly = Counter(r["decision"] for r in good)
    counts = [monthly[d] for d in sorted({r["decision"] for r in rows})]
    return {
        "issuers": len({r["gvkey"] for r in good}),
        "company_months": len(good),
        "monthly_min": min(counts),
        "monthly_max": max(counts),
        "monthly": dict(sorted(monthly.items())),
    }


def inspect(run, output):
    r"""Execute inspect with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     try:
    ...         inspect(p, p)
    ...     except FileNotFoundError:
    ...         print('Source artifacts are required')
    Source artifacts are required
    """
    config = settings()
    ledger = json.loads((run / "coverage.json").read_text())
    manifest = json.loads((run / "manifest.json").read_text())
    timeline = json.loads((run / "return_timeline.json").read_text())
    calendar = timeline["calendar"]
    annual = load_frame("compustat_pit_annual_full")
    quarterly = load_frame("compustat_pit_quarterly_full")
    aa = {g: f.to_dict("records") for g, f in annual.groupby("gvkey")}
    qq = {g: f.to_dict("records") for g, f in quarterly.groupby("gvkey")}
    groups = defaultdict(list)
    for row in ledger:
        groups[row["cik"]].append(row)
    rows, evidence_counts = [], Counter()
    client = SecClient(offline=True)
    try:
        for i, (cik, records) in enumerate(sorted(groups.items()), 1):
            prepared = json.loads(
                (
                    data_root()
                    / manifest["prepared_directory"]
                    / f"{cik}.json"
                ).read_text()
            )
            events = {
                e["filing"]["accessionNumber"]: e for e in prepared["events"]
            }
            filings, facts = client.issuer(
                cik,
                config["research"]["warmup_start"],
                config["research"]["end"],
            )
            proofs = []
            for record in records:
                g = record["gvkey"]
                index = bisect_left(calendar, record["decision"])
                if index < 2:
                    raise ValueError("Calendar cannot support two-session lag")
                cutoff = calendar[index - 2]
                event = events.get(record.get("accession"), {})
                old_ready = bool(event) and event.get("stage") != "financial"
                plain = FinancialProbe(
                    aa.get(g, []), qq.get(g, []), cutoff
                ).inspect()
                fallback = SecFallback(facts, filings, cutoff)
                hybrid = FinancialProbe(
                    aa.get(g, []), qq.get(g, []), cutoff, fallback
                ).inspect()
                strict_cash = FinancialProbe(
                    aa.get(g, []),
                    qq.get(g, []),
                    cutoff,
                    fallback,
                    sec_cash=True,
                ).inspect()
                filing_available = bool(event)
                row = {
                    k: record[k]
                    for k in ("key", "decision", "gvkey", "cik", "ticker")
                }
                row.update(
                    cutoff=cutoff,
                    filing_available=filing_available,
                    sec_ready=old_ready,
                    compustat_ch_ready=plain["ready"] and filing_available,
                    hybrid_ready=hybrid["ready"] and filing_available,
                    strict_sec_cash_ready=strict_cash["ready"]
                    and filing_available,
                    combined_ready=(hybrid["ready"] and filing_available)
                    or old_ready,
                    compustat_failures=plain["failures"],
                    hybrid_failures=hybrid["failures"],
                )
                for e in hybrid["evidence"]:
                    evidence_counts[e["source"]] += 1
                    if e["source"] == "compustat_pit":
                        assert e["pitdate1"] <= cutoff <= e["pitdate2"]
                    else:
                        assert all(
                            f["filed"] <= cutoff
                            and f["accn"] in fallback.book.allowed
                            for f in e["facts"]
                        )
                proofs.append({"key": row["key"], "cutoff": cutoff, **hybrid})
                rows.append(row)
            write_json(output / "evidence" / f"{cik}.json", proofs)
            if i % 25 == 0:
                print(
                    f"Coverage preflight: {i}/{len(groups)} issuers",
                    flush=True,
                )
    finally:
        client.close()
    summary = {
        c: describe(rows, c)
        for c in (
            "sec_ready",
            "compustat_ch_ready",
            "hybrid_ready",
            "strict_sec_cash_ready",
            "combined_ready",
        )
    }
    good = {r["gvkey"] for r in rows if r["combined_ready"]}
    excluded = []
    for g in sorted({r["gvkey"] for r in rows} - good):
        group = [r for r in rows if r["gvkey"] == g]
        excluded.append(
            {
                "gvkey": g,
                "ticker": group[-1]["ticker"],
                "company_months": len(group),
                "overlapping_failures": dict(
                    Counter(
                        f.split(":")[0]
                        for r in group
                        for f in set(r["hybrid_failures"])
                    ).most_common()
                ),
            }
        )
    report = {
        "scope": "financial completeness preflight; not portfolio eligibility",
        "production_model_changed": False,
        "cash_policy": "Compustat CH, with explicit SEC cash/equivalents "
        "fallback; CHE is never substituted. Strict SEC-only cash is also "
        "reported as a separate diagnostic.",
        "missing_policy": "no missing value is imputed as zero",
        "lag_sessions": 2,
        "source_records": {"annual": len(annual), "quarterly": len(quarterly)},
        "summary": summary,
        "never_complete": excluded,
        "evidence_checks": dict(evidence_counts),
        "rows": rows,
    }
    write_json(output / "coverage.json", report)
    print(
        json.dumps(
            {
                k: {n: v for n, v in s.items() if n != "monthly"}
                for k, s in summary.items()
            },
            indent=2,
        )
    )
    print("Never complete:", ", ".join(r["ticker"] for r in excluded))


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
    parser.add_argument("--run", default="outputs/research/full-repaired")
    parser.add_argument(
        "--output", default="outputs/research/compustat-coverage"
    )
    args = parser.parse_args()
    inspect(local_path(args.run), local_path(args.output))


if __name__ == "__main__":
    main()
