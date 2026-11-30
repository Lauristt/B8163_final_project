"""Portable acquisition of WRDS Compustat point-in-time financial records.

Amounts and common shares are vendor-reported millions. No missing item is
filled with zero. The historical snapshot cache is separate from SEC inputs.
"""

import json
import math
from datetime import date

import pandas as pd

from .config import data_root
from .market import connection, load_frame, save_frame


def available_rows(rows, cutoff):
    r"""PIT end dates are inclusive; a future revision is never backfilled.

    >>> row = {'pitdate1': '2021-02-01', 'pitdate2': None,
    ...        'datadate': '2020-12-31'}
    >>> available_rows([row], '2021-01-31')
    []
    >>> available_rows([row], '2021-02-01') == [row]
    True
    """
    return [
        row
        for row in rows
        if row["pitdate1"] <= cutoff
        and (pd.isna(row["pitdate2"]) or cutoff <= row["pitdate2"])
        and row["datadate"] <= cutoff
    ]


def period_row(rows, end):
    r"""Execute period row with explicit inputs.

    >>> period_row([], '2020-12-31')
    Traceback (most recent call last):
    ...
    ValueError: Ambiguous/missing period: 2020-12-31
    """
    candidates = [r for r in rows if r["datadate"] == end]
    if len(candidates) != 1:
        raise ValueError(f"Ambiguous/missing period: {end}")
    return candidates[0]


def finite(value):
    r"""Execute finite with explicit inputs.

    >>> [finite(x) for x in [None, float('nan'), float('inf'), 0]]
    [False, False, False, True]
    """
    return value is not None and math.isfinite(float(value))


class FinancialProbe:
    """Audit input completeness without changing the production DCF source.

    `fallback(field, end, annual)` returns a USD-million value and evidence,
    or raises ValueError. With sec_cash=True, cash must come from the exact
    SEC cash-and-equivalents concept; CH/CHE are not treated as synonyms.
    This preflight does not certify vendor accounting comparability, claims,
    stock splits, tone, risk inputs, or portfolio eligibility.
    """

    def __init__(
        self, annual, quarterly, cutoff, fallback=None, sec_cash=False
    ):
        r"""Execute init with explicit inputs.

        >>> FinancialProbe([], [], '2021-01-01').evidence
        []
        """
        self.annual = available_rows(annual, cutoff)
        self.quarterly = available_rows(quarterly, cutoff)
        self.cutoff = cutoff
        self.fallback = fallback
        self.sec_cash = sec_cash
        self.failures = []
        self.evidence = []

    def read(self, row, field, annual=True):
        r"""Execute read with explicit inputs.

        >>> probe = FinancialProbe([], [], '2021-01-01')
        >>> probe.read({'datadate': '2020-12-31', 'curcd': 'EUR'}, 'sale')
        >>> probe.failures
        ['non_usd:2020-12-31']
        """
        end = row["datadate"]
        column = field if annual else field + "q"
        currency = row["curcd" if annual else "curcdq"]
        if currency != "USD":
            self.failures.append(f"non_usd:{end}")
            return None
        value = row.get(column)
        if self.sec_cash and field == "ch":
            value = None
        source = row
        # Q4 balance-sheet items may be in the available annual record.
        if (
            not annual
            and not finite(value)
            and not (self.sec_cash and field == "ch")
        ):
            candidates = [r for r in self.annual if r["datadate"] == end]
            if len(candidates) == 1 and candidates[0]["curcd"] == "USD":
                value = candidates[0].get(field)
                source = candidates[0]
                column = field
        if finite(value):
            self.evidence.append(
                {
                    "field": field,
                    "period": end,
                    "source": "compustat_pit",
                    "column": column,
                    "value_millions": float(value),
                    "pitdate1": source["pitdate1"],
                    "pitdate2": source["pitdate2"],
                }
            )
            return float(value)
        if self.fallback:
            try:
                value, evidence = self.fallback(field, end, annual)
                if finite(value):
                    self.evidence.append(
                        {
                            "field": field,
                            "period": end,
                            "source": "sec_fallback",
                            "value_millions": value,
                            **evidence,
                        }
                    )
                    return value
            except ValueError:
                pass
        self.failures.append(
            f"{'annual' if annual else 'latest'}_{field}:{end}"
        )
        return None

    def inspect(self):
        r"""Execute inspect with explicit inputs.

        >>> result = FinancialProbe([], [], '2021-01-01').inspect()
        >>> result['ready'], 'annual_history_lt4' in result['failures']
        (False, True)
        """
        ends = sorted({r["datadate"] for r in self.annual})[-4:]
        if len(ends) != 4:
            self.failures.append("annual_history_lt4")
        if any(
            not 330
            <= (date.fromisoformat(b) - date.fromisoformat(a)).days
            <= 400
            for a, b in zip(ends, ends[1:])
        ):
            self.failures.append("annual_history_gap")
        history = []
        for end in ends:
            try:
                row = period_row(self.annual, end)
            except ValueError:
                self.failures.append("ambiguous_annual:" + end)
                continue
            fields = ["sale", "at", "act", "lct", "ch", "dlc", "dltt"]
            if end in ends[-3:]:
                fields += ["oiadp", "ni", "txt", "oancf", "capx", "dp", "xint"]
            values = {f: self.read(row, f) for f in fields}
            for field in ("sale", "at"):
                if values.get(field) is not None and values[field] <= 0:
                    self.failures.append(f"invalid_{field}:{end}")
            for field in ("ch", "dlc", "dltt", "capx", "xint"):
                if values.get(field) is not None and values[field] < 0:
                    self.failures.append(f"invalid_{field}:{end}")
            history.append({"period": end, **values})
        latest = {}
        if not self.quarterly:
            self.failures.append("no_quarterly")
        else:
            end = max(r["datadate"] for r in self.quarterly)
            try:
                q = period_row(self.quarterly, end)
                latest = {
                    f: self.read(q, f, annual=False)
                    for f in ("ch", "dlc", "dltt", "csho")
                }
                latest["period"] = end
                if (
                    date.fromisoformat(self.cutoff) - date.fromisoformat(end)
                ).days > 190:
                    self.failures.append("quarter_stale")
                for f in ("ch", "dlc", "dltt", "csho"):
                    if latest[f] is not None and (
                        latest[f] < 0 or (f == "csho" and latest[f] == 0)
                    ):
                        self.failures.append("invalid_latest_" + f)
                if ends and end > ends[-1]:
                    base = period_row(self.annual, ends[-1])
                    if base["fyear"] != q["fyearq"] - 1:
                        self.failures.append("ttm_annual_base_mismatch")
                    prior = [
                        r
                        for r in self.quarterly
                        if r["fqtr"] == q["fqtr"]
                        and r["fyearq"] == q["fyearq"] - 1
                    ]
                    if len(prior) != 1:
                        self.failures.append("prior_ytd_missing_or_ambiguous")
                    elif not all(finite(r["saley"]) for r in (q, prior[0])):
                        self.failures.append("ytd_revenue_missing")
                    elif prior[0]["curcdq"] != "USD":
                        self.failures.append("non_usd_prior_ytd")
                    elif (
                        not 330
                        <= (
                            date.fromisoformat(end)
                            - date.fromisoformat(prior[0]["datadate"])
                        ).days
                        <= 400
                    ):
                        self.failures.append("prior_ytd_period_mismatch")
                    else:
                        latest["current_ytd_revenue"] = float(q["saley"])
                        latest["prior_ytd_revenue"] = float(prior[0]["saley"])
                        for r in (q, prior[0]):
                            self.evidence.append(
                                {
                                    "field": "saley",
                                    "period": r["datadate"],
                                    "source": "compustat_pit",
                                    "column": "saley",
                                    "value_millions": float(r["saley"]),
                                    "pitdate1": r["pitdate1"],
                                    "pitdate2": r["pitdate2"],
                                }
                            )
                        if history and history[-1].get("sale") is not None:
                            revenue = (
                                history[-1]["sale"]
                                + q["saley"]
                                - prior[0]["saley"]
                            )
                            if revenue <= 0:
                                self.failures.append("nonpositive_ttm_revenue")
                elif ends and end < ends[-1]:
                    self.failures.append("quarter_precedes_latest_annual")
            except ValueError:
                self.failures.append("ambiguous_latest_quarter")
        return {
            "ready": not self.failures,
            "failures": sorted(set(self.failures)),
            "history_millions": history,
            "latest_millions": latest,
            "evidence": self.evidence,
        }


ANNUAL = [
    "pitdate1",
    "pitdate2",
    "gvkey",
    "coafnd_id",
    "datadate",
    "fyear",
    "curcd",
    "pdate",
    "fdate",
    "rd",
    "sale",
    "revt",
    "oiadp",
    "ebit",
    "ni",
    "ib",
    "txt",
    "oancf",
    "capx",
    "dp",
    "xint",
    "at",
    "act",
    "lct",
    "ch",
    "che",
    "ivst",
    "dlc",
    "dltt",
    "csho",
    "pstk",
    "mib",
    "mibt",
    "pstkrv",
    "pstkl",
    "llc",
    "lllt",
    "dpc",
    "mibn",
]
QUARTERLY = [
    "pitdate1",
    "pitdate2",
    "gvkey",
    "coifnd_id",
    "datadate",
    "fyearq",
    "fqtr",
    "fyr",
    "curcdq",
    "pdateq",
    "fdateq",
    "rdq",
    "saleq",
    "revtq",
    "saley",
    "revty",
    "oiadpq",
    "niq",
    "ibq",
    "txtq",
    "oancfy",
    "capxy",
    "dpq",
    "dpy",
    "xintq",
    "atq",
    "actq",
    "lctq",
    "chq",
    "cheq",
    "ivstq",
    "dlcq",
    "dlttq",
    "cshoq",
    "pstkq",
    "mibq",
    "mibtq",
    "llcq",
    "llltq",
    "mibnq",
]


def acquire(spec, scope="full"):
    r"""Download selected fields for the entire screened issuer set.

    >>> from unittest.mock import patch
    >>> with patch(__name__ + '.load_frame',
    ...            side_effect=ValueError('no universe')):
    ...     acquire({})
    Traceback (most recent call last):
    ...
    ValueError: no universe
    """
    gvkeys = sorted(load_frame(f"universe_{scope}").gvkey.unique())
    result = {}
    with connection() as db:
        for kind, table, columns in (
            ("annual", "wrds_csa_pit", ANNUAL),
            ("quarterly", "wrds_csq_pit", QUARTERLY),
        ):
            name = f"compustat_pit_{kind}_{scope}"
            query = f"""SELECT {', '.join(columns)}
                FROM comp_snapshot.{table}
                WHERE gvkey IN %(gvkeys)s
                AND datadate BETWEEN %(history)s AND %(end)s
                AND pitdate1 <= %(end)s
                AND (pitdate2 IS NULL OR pitdate2 >= '2020-12-31')
                AND indfmt='INDL' AND datafmt='STD'
                AND consol='C' AND popsrc='D'"""
            source = {
                "query": query,
                "gvkeys": gvkeys,
                "history": spec["warmup_start"],
                "end": spec["end"],
            }
            meta = data_root() / "wrds" / f"{name}.csv.gz.meta.json"
            if meta.exists() and json.loads(meta.read_text())["source"] == (
                source
            ):
                result[kind] = load_frame(name)
                continue
            parts = []
            for start in range(0, len(gvkeys), 50):
                print(
                    f"Compustat PIT {kind}: {start + 1}/{len(gvkeys)}",
                    flush=True,
                )
                part = db.raw_sql(
                    query,
                    params={
                        "gvkeys": tuple(gvkeys[start : start + 50]),
                        "history": spec["warmup_start"],
                        "end": spec["end"],
                    },
                )
                parts.append(part)
            frame = pd.concat(parts, ignore_index=True)
            save_frame(name, frame, source)
            result[kind] = frame
            print(
                f"Saved {kind}: {len(frame):,} records; "
                f"{frame.gvkey.nunique()} issuers",
                flush=True,
            )
    return result
