"""Accession- and availability-filtered SEC financial inputs, in USD units.

Companyfacts contains entity-wide standard-taxonomy facts only. Missing/custom
tags and conflicting contexts fail visibly; no missing financial item is zero.
"""

from datetime import date
import math

from .financial_rules import reviewed_aliases

TAGS = {
    "revenue": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "SalesRevenueGoodsNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
    ],
    "ebit": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "tax": ["IncomeTaxExpenseBenefit"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": [
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
    ],
    "depreciation": [
        "DepreciationDepletionAndAmortization",
        "DepreciationDepletionAndAmortizationPropertyPlantAndEquipment",
        "DepreciationAmortizationAndAccretionNet",
        "DepreciationAndAmortization",
    ],
    "interest": [
        "InterestExpenseNonoperating",
        "InterestAndDebtExpense",
        "InterestExpense",
    ],
    "assets": ["Assets"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "debt_current": [
        "LongTermDebtCurrent",
        "LongTermDebtAndCapitalLeaseObligationsCurrent",
    ],
    "debt_noncurrent": [
        "LongTermDebtNoncurrent",
        "LongTermDebtAndCapitalLeaseObligations",
    ],
    "current_assets": ["AssetsCurrent"],
    "current_liabilities": ["LiabilitiesCurrent"],
}


class MissingFact(ValueError):
    pass


class AmbiguousFact(MissingFact):
    pass


class FactBook:
    def __init__(self, payload, filings, event):
        r"""Execute init with explicit inputs.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.allowed, book.provenance
        (set(), [])
        """
        self.data = payload["facts"].get("us-gaap", {})
        self.dei = payload["facts"].get("dei", {})
        self.cik = str(payload.get("cik", "")).zfill(10)
        self._candidates = {}
        import pandas as pd

        cutoff = pd.Timestamp(event["acceptanceDateTime"])
        self.allowed = {
            row["accessionNumber"]
            for row in filings
            if pd.Timestamp(row["acceptanceDateTime"]) <= cutoff
        }
        self.event = event
        self.provenance = []

    def candidates(self, tag, unit="USD", taxonomy=None):
        r"""Execute candidates with explicit inputs.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.candidates('Revenues')
        []
        """
        key = (tag, unit, id(taxonomy))
        if key in self._candidates:
            return self._candidates[key]
        data = taxonomy if taxonomy is not None else self.data
        result = [
            r
            for r in data.get(tag, {}).get("units", {}).get(unit, [])
            if r.get("accn") in self.allowed
            and r.get("form") in ("10-K", "10-Q")
            and r.get("filed", "9999") <= self.event["filingDate"]
            and r.get("end", "9999") <= self.event["filingDate"]
            and math.isfinite(float(r["val"]))
        ]
        self._candidates[key] = result
        return result

    def pick(
        self,
        field,
        end,
        annual=False,
        start=None,
        tags=None,
        unit="USD",
        taxonomy=None,
    ):
        r"""Execute pick with explicit inputs.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.pick('revenue', '2020-12-31')
        Traceback (most recent call last):
        ...
        research.facts.MissingFact: Missing revenue at 2020-12-31
        """
        rules = reviewed_aliases(self.cik, field, end) if tags is None else []
        for tag in tags or (TAGS[field] + [r["tag"] for r in rules]):
            rows = []
            for row in self.candidates(tag, unit, taxonomy):
                if row["end"] != end:
                    continue
                if annual:
                    if "start" not in row:
                        continue
                    duration = (
                        date.fromisoformat(end)
                        - date.fromisoformat(row["start"])
                    ).days + 1
                    if not 330 <= duration <= 400:
                        continue
                elif start is not None:
                    if row.get("start") != start:
                        continue
                elif "start" in row:
                    continue
                rows.append(row)
            if not rows:
                continue
            latest = max(r["filed"] for r in rows)
            rows = [r for r in rows if r["filed"] == latest]
            values = {float(r["val"]) for r in rows}
            if len(values) != 1:
                raise AmbiguousFact(f"Ambiguous {field} at {end}: {tag}")
            row = sorted(rows, key=lambda x: x["accn"])[0]
            self.provenance.append(
                {"field": field, "tag": tag, "unit": unit, **row}
            )
            for rule in rules:
                if rule["tag"] == tag:
                    self.provenance[-1]["mapping_evidence"] = rule
            return float(row["val"])
        raise MissingFact(f"Missing {field} at {end}")

    def annual_periods(self):
        r"""Execute annual periods with explicit inputs.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.annual_periods()
        []
        """
        periods = set()
        for tag in TAGS["revenue"]:
            for row in self.candidates(tag):
                if "start" in row and row.get("form") == "10-K":
                    days = (
                        date.fromisoformat(row["end"])
                        - date.fromisoformat(row["start"])
                    ).days + 1
                    if 330 <= days <= 400:
                        periods.add(row["end"])
        return sorted(periods)

    def diagnose(self):
        r"""Collect overlapping input failures without imputing any values.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.diagnose()[0]['field']
        'history'
        """
        begin = len(self.provenance)
        failures = []
        periods = self.annual_periods()[-4:]
        if len(periods) < 4:
            failures.append(
                {
                    "field": "history",
                    "reason": "Four annual revenue endpoints are required",
                }
            )
        try:
            queries = (
                [
                    (field, end, True)
                    for end in periods[-3:]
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
                ]
                + [
                    (field, end, False)
                    for end in periods
                    for field in (
                        "debt",
                        "cash",
                        "assets",
                        "current_assets",
                        "current_liabilities",
                    )
                ]
                + [
                    (field, self.event["reportDate"], False)
                    for field in ("debt", "cash")
                    if self.event["reportDate"] not in periods
                ]
            )
            for field, end, annual in sorted(queries):
                try:
                    if field == "debt":
                        self.debt(end)
                    elif annual:
                        self.flow(field, end)
                    else:
                        self.pick(field, end)
                except ValueError as exc:
                    failures.append(
                        {"field": field, "period_end": end, "reason": str(exc)}
                    )
        finally:
            del self.provenance[begin:]
        return failures

    def optional(self, field, end, **kwargs):
        r"""Execute optional with explicit inputs.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.optional('revenue', '2020-12-31') is None
        True
        """
        try:
            return self.pick(field, end, **kwargs)
        except AmbiguousFact:
            raise
        except MissingFact:
            return None

    def component_sum(self, field, end, tags):
        r"""Sum explicit, same-accession and same-period components only.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.component_sum('depreciation', '2020-12-31', ['X'])
        Traceback (most recent call last):
        ...
        research.facts.MissingFact: Missing depreciation at 2020-12-31
        """
        begin = len(self.provenance)
        try:
            values = [
                self.pick(field, end, annual=True, tags=[tag]) for tag in tags
            ]
            rows = self.provenance[begin:]
            contexts = {(r["accn"], r["start"], r["end"]) for r in rows}
            if len(contexts) != 1:
                raise MissingFact(f"Incompatible {field} component contexts")
            value = sum(values)
            self.provenance.append(
                {
                    **rows[0],
                    "field": field,
                    "tag": "derived:component_sum",
                    "val": value,
                    "components": list(tags),
                    "derived": True,
                }
            )
            return value
        except ValueError:
            del self.provenance[begin:]
            raise

    def flow(self, field, end):
        r"""Execute flow with explicit inputs.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.flow('revenue', '2020-12-31')
        Traceback (most recent call last):
        ...
        research.facts.MissingFact: Missing revenue at 2020-12-31
        """
        value = self.optional(field, end, annual=True)
        if value is not None:
            return value
        components = {
            "depreciation": ["Depreciation", "AmortizationOfIntangibleAssets"],
            "cfo": [
                "NetCashProvidedByUsedInOperatingActivities"
                "ContinuingOperations",
                "CashProvidedByUsedInOperatingActivities"
                "DiscontinuedOperations",
            ],
        }
        if field in components:
            return self.component_sum(field, end, components[field])
        raise MissingFact(f"Missing {field} at {end}")

    def debt(self, end):
        # DebtCurrent includes short-term borrowings and current maturities.
        # Otherwise short-term borrowings must be explicitly disclosed, too.
        r"""Execute debt with explicit inputs.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.debt('2020-12-31')
        Traceback (most recent call last):
        ...
        research.facts.MissingFact: Missing debt_noncurrent at 2020-12-31
        """
        noncurrent = self.optional("debt_noncurrent", end)
        total = self.optional(
            "total_debt", end, tags=["DebtLongtermAndShorttermCombinedAmount"]
        )
        current = self.optional("debt_current", end, tags=["DebtCurrent"])
        if total is not None and noncurrent is not None:
            if total < noncurrent:
                raise MissingFact("Total debt is below noncurrent debt")
            return total, total - noncurrent
        if total is not None and current is not None:
            if not 0 <= current <= total:
                raise MissingFact("Current debt is outside total debt")
            return total, current
        if noncurrent is None:
            raise MissingFact(f"Missing debt_noncurrent at {end}")
        if current is None:
            current = self.pick("debt_current", end)
            rules = reviewed_aliases(self.cik, "short_term_borrowings", end)
            short = self.pick(
                "short_term_borrowings",
                end,
                tags=[
                    "ShortTermBorrowings",
                    "CommercialPaper",
                    "ShortTermBorrowingsAndCurrentPortionOfLongTermDebt",
                ]
                + [r["tag"] for r in rules],
            )
            for rule in rules:
                if self.provenance[-1]["tag"] == rule["tag"]:
                    self.provenance[-1]["mapping_evidence"] = rule
            if self.provenance[-1]["tag"].endswith("LongTermDebt"):
                current = short
            else:
                current += short
        return current + noncurrent, current

    def annual(self, end, previous_end):
        r"""Execute annual with explicit inputs.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.annual('2020-12-31', '2019-12-31')
        Traceback (most recent call last):
        ...
        research.facts.MissingFact: Missing revenue at 2020-12-31
        """
        row = {
            name: self.flow(name, end)
            for name in (
                "revenue",
                "ebit",
                "net_income",
                "tax",
                "cfo",
                "capex",
                "depreciation",
                "interest",
            )
        }
        row["period"] = end
        row["debt"] = self.debt(end)[0]
        row["previous_debt"] = self.debt(previous_end)[0]
        row["assets"] = self.pick("assets", end)
        previous_assets = self.pick("assets", previous_end)
        if min(row["assets"], previous_assets) <= 0:
            raise MissingFact("Nonpositive assets")
        row["accrual_ratio"] = (row["net_income"] - row["cfo"]) / (
            (row["assets"] + previous_assets) / 2
        )

        # Balance-sheet operating working capital supplies a consistent
        # historical adapter where the lecture's Yahoo aggregate is absent.
        row["working_capital_cashflow"] = self.nwc(previous_end) - self.nwc(
            end
        )
        if row["revenue"] <= 0 or row["capex"] < 0 or row["interest"] < 0:
            raise MissingFact("Invalid revenue, CAPEX or interest sign")
        return row

    def ttm_revenue(self, annual_end):
        r"""Execute ttm revenue with explicit inputs.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.ttm_revenue('2020-12-31')
        Traceback (most recent call last):
        ...
        research.facts.MissingFact: Missing revenue at 2020-12-31
        """
        end = self.event["reportDate"]
        annual_revenue = self.pick("revenue", annual_end, annual=True)
        if self.event["form"] == "10-K" or end == annual_end:
            return annual_revenue
        # TTM = last FY + current YTD - comparable prior YTD. Select the
        # longest current duration, not a single-quarter observation.
        for tag in TAGS["revenue"]:
            rows = [
                r
                for r in self.candidates(tag)
                if r["end"] == end and r.get("start", "") > annual_end
            ]
            if not rows:
                continue
            start = min(r["start"] for r in rows)
            current = self.pick("revenue", end, start=start, tags=[tag])
            duration = (
                date.fromisoformat(end) - date.fromisoformat(start)
            ).days
            prior = [
                r
                for r in self.candidates(tag)
                if r.get("start")
                and 330
                <= (
                    date.fromisoformat(end) - date.fromisoformat(r["end"])
                ).days
                <= 400
                and abs(
                    (
                        date.fromisoformat(r["end"])
                        - date.fromisoformat(r["start"])
                    ).days
                    - duration
                )
                <= 10
            ]
            if not prior:
                continue
            # Nearest fiscal anniversary, then most recently filed.
            prior.sort(
                key=lambda r: (
                    abs(
                        (
                            date.fromisoformat(end)
                            - date.fromisoformat(r["end"])
                        ).days
                        - 365
                    ),
                    -int(r["filed"].replace("-", "")),
                )
            )
            previous = self.pick(
                "revenue", prior[0]["end"], start=prior[0]["start"], tags=[tag]
            )
            return annual_revenue + current - previous
        raise MissingFact("No compatible current/prior YTD revenue")

    def snapshot(self):
        r"""Execute snapshot with explicit inputs.

        >>> book = FactBook({'facts': {}}, [],
        ...     {'acceptanceDateTime': '2021-01-01T00:00:00Z',
        ...      'reportDate': '2020-12-31', 'filingDate': '2021-01-01'})
        >>> book.snapshot()
        Traceback (most recent call last):
        ...
        research.facts.MissingFact: Four annual revenue endpoints are required
        """
        periods = self.annual_periods()
        if len(periods) < 4:
            raise MissingFact("Four annual revenue endpoints are required")
        periods = periods[-4:]
        for a, b in zip(periods, periods[1:]):
            if (
                not 330
                <= (date.fromisoformat(b) - date.fromisoformat(a)).days
                <= 400
            ):
                raise MissingFact("Nonconsecutive annual financial history")
        history = [self.annual(b, a) for a, b in zip(periods, periods[1:])]
        oldest_revenue = self.pick("revenue", periods[0], annual=True)
        if oldest_revenue <= 0:
            raise MissingFact("Nonpositive revenue CAGR base")
        end = self.event["reportDate"]
        debt, _ = self.debt(end)
        cash = self.pick("cash", end)
        # Require unambiguous entity-wide common shares in this filing.
        share_rows = [
            r
            for r in self.candidates(
                "EntityCommonStockSharesOutstanding", "shares", self.dei
            )
            if r["accn"] == self.event["accessionNumber"]
        ]
        if not share_rows:
            raise MissingFact("No entity-wide cover-page common shares")
        shares_end = max(r["end"] for r in share_rows)
        shares = self.pick(
            "shares",
            shares_end,
            tags=["EntityCommonStockSharesOutstanding"],
            unit="shares",
            taxonomy=self.dei,
        )
        if shares <= 0:
            raise MissingFact("Nonpositive common shares")
        # Resolve separately disclosed non-common claims at carrying value.
        # Custom/ambiguous claim facts remain exclusions, never debt aliases.
        claims = {}
        for tag in (
            "PreferredStockValue",
            "MinorityInterest",
            "RedeemableNoncontrollingInterestEquityCarryingAmount",
        ):
            rows = [r for r in self.candidates(tag) if r["end"] == end]
            if rows:
                claims[tag] = self.pick(tag, end, tags=[tag])
        return {
            "history": history,
            "revenue": self.ttm_revenue(periods[-1]),
            "initial_growth": (history[-1]["revenue"] / oldest_revenue)
            ** (1 / 3)
            - 1,
            "debt": debt,
            "cash": cash,
            "other_claims": sum(claims.values()),
            "claim_bridge": claims,
            "shares": shares,
            "shares_date": shares_end,
            "provenance": self.provenance,
            "working_capital_method": "change_in_balance_sheet_operating_nwc",
        }

    def nwc(self, period):
        r"""Execute nwc with explicit inputs.

        >>> from unittest.mock import Mock
        >>> book = Mock()
        >>> book.debt.return_value = (10, 1)
        >>> book.pick.side_effect = [10, 2, 5]
        >>> FactBook.nwc(book, '2020-12-31')
        4
        """
        _, current_debt = self.debt(period)
        return (
            self.pick("current_assets", period)
            - self.pick("cash", period)
            - self.pick("current_liabilities", period)
            + current_debt
        )
