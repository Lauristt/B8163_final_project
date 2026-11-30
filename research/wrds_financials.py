"""Production PIT bridge with cash-flow D&A and operating-lease removal.

Operating leases remain operating expenses. Their capitalized liabilities
are therefore removed from standardized Compustat debt. Financial leases
remain in debt. Missing lease disclosures are not assumed to be zero.
"""

import pandas as pd

from .compustat import FinancialProbe, finite, period_row


class WrdsFinancials(FinancialProbe):
    def __init__(self, annual, quarterly, cutoff, bridge):
        # Final vendor statements only. Earnings-release partial records
        # do not displace the most recent finalized available statement.
        r"""Execute init with explicit inputs.

        >>> probe = WrdsFinancials([], [], '2021-01-01', None)
        >>> probe.annual, probe.quarterly
        ([], [])
        """
        annual = [
            r for r in annual if pd.notna(r["fdate"]) and r["fdate"] <= cutoff
        ]
        quarterly = [
            r
            for r in quarterly
            if pd.notna(r["fdateq"]) and r["fdateq"] <= cutoff
        ]
        super().__init__(annual, quarterly, cutoff, bridge)
        self.bridge = bridge

    def read(self, row, field, annual=True):
        r"""Execute read with explicit inputs.

        >>> probe = WrdsFinancials([], [], '2021-01-01', None)
        >>> row = {'datadate': '2020-12-31', 'curcd': 'USD',
        ...        'pitdate1': '2021-01-01', 'pitdate2': None,
        ...        'dp': 1, 'dpc': 7}
        >>> probe.read(row, 'dp')
        7.0
        """
        if field == "dp":
            # DPC is the cash-flow-statement addback. DP can contain only
            # the income-statement portion (Apple is a verified example).
            return super().read(row, "dpc", annual)
        if field == "ch":
            try:
                value, evidence = self.bridge("ch", row["datadate"], annual)
                self.evidence.append(
                    {
                        "field": "ch",
                        "period": row["datadate"],
                        "source": "sec_cash_preferred",
                        "value_millions": value,
                        **evidence,
                    }
                )
                return value
            except ValueError:
                return super().read(row, field, annual)
        value = super().read(row, field, annual)
        if value is None or field not in ("dlc", "dltt"):
            return value
        debt_evidence = self.evidence[-1]
        if debt_evidence["source"] == "sec_fallback":
            # SEC borrowing concepts exclude operating lease liabilities.
            return value
        lease = "llc" if field == "dlc" else "lllt"
        column = lease if annual else lease + "q"
        amount = row.get(column)
        lease_source = row
        if not finite(amount) and not annual:
            candidates = [
                r for r in self.annual if r["datadate"] == row["datadate"]
            ]
            if len(candidates) == 1:
                amount = candidates[0].get(lease)
                lease_source = candidates[0]
                column = lease
        evidence = {
            "source": "compustat_pit",
            "column": column,
            "pitdate1": lease_source["pitdate1"],
            "pitdate2": lease_source["pitdate2"],
        }
        if not finite(amount):
            try:
                amount, evidence = self.bridge.tag(
                    (
                        "OperatingLeaseLiabilityCurrent"
                        if field == "dlc"
                        else "OperatingLeaseLiabilityNoncurrent"
                    ),
                    row["datadate"],
                )
                evidence["source"] = "sec_lease"
            except ValueError:
                # If the vendor does not identify its lease component, an
                # explicit SEC borrowing amount is preferable to guessing
                # whether the vendor total includes an undisclosed lease.
                try:
                    debt, debt_proof = self.bridge(
                        field, row["datadate"], annual
                    )
                    self.evidence.append(
                        {
                            "field": field,
                            "period": row["datadate"],
                            "source": "sec_debt_reconciled",
                            "value_millions": debt,
                            "vendor_debt_millions": value,
                            **debt_proof,
                        }
                    )
                    return debt
                except ValueError:
                    pass
                if value == 0:
                    # A nonnegative operating-lease component of reported
                    # zero debt is zero by the accounting identity.
                    amount = 0.0
                    evidence = {"source": "reported_zero_debt_identity"}
                elif row["datadate"] < "2019-01-01":
                    # Pre-ASC842 operating leases are off the balance sheet
                    # unless a reported lease liability above says otherwise.
                    amount = 0.0
                    evidence = {"source": "pre_asc842_off_balance_sheet"}
                else:
                    self.failures.append("missing_operating_lease_" + field)
                    return None
        if amount < 0 or amount > value + 0.01:
            self.failures.append("inconsistent_operating_lease_" + field)
            return None
        self.evidence.append(
            {
                "field": "operating_lease_adjustment_" + field,
                "period": row["datadate"],
                "value_millions": float(amount),
                "reported_debt_millions": value,
                "adjusted_debt_millions": max(0.0, value - amount),
                **evidence,
            }
        )
        return max(0.0, value - amount)

    def claims(self, end):
        r"""Execute claims with explicit inputs.

        >>> probe = WrdsFinancials([], [], '2021-01-01', None)
        >>> probe.claims('2020-12-31')
        Traceback (most recent call last):
        ...
        ValueError: Ambiguous/missing period: 2020-12-31
        """
        row = period_row(self.quarterly, end)
        result, missing = {}, []
        for name, column, tags in (
            ("preferred", "pstk", ["PreferredStockValue"]),
            (
                "noncontrolling",
                "mibt",
                [
                    "MinorityInterest",
                    "RedeemableNoncontrollingInterestEquityCarryingAmount",
                ],
            ),
        ):
            value = row.get(column + "q")
            source = row
            if not finite(value):
                aa = [r for r in self.annual if r["datadate"] == end]
                if len(aa) == 1:
                    value, source = aa[0].get(column), aa[0]
            if finite(value):
                result[name] = float(value) * 1e6
                self.evidence.append(
                    {
                        "field": name,
                        "period": end,
                        "source": "compustat_pit",
                        "column": column,
                        "value_millions": float(value),
                        "pitdate1": source["pitdate1"],
                        "pitdate2": source["pitdate2"],
                    }
                )
                continue
            found = []
            for tag in tags:
                try:
                    amount, evidence = self.bridge.tag(tag, end)
                    found.append(amount * 1e6)
                    self.evidence.append(
                        {
                            "field": name,
                            "period": end,
                            "source": "sec_claim",
                            "value_millions": amount,
                            **evidence,
                        }
                    )
                except ValueError:
                    pass
            if found:
                result[name] = sum(found)
            else:
                # Retain the approved disclosed-claims policy and flag that
                # absence does not establish zero economic claims.
                missing.append(name)
        return result, missing

    def snapshot(self):
        r"""Execute snapshot with explicit inputs.

        >>> probe = WrdsFinancials([], [], '2021-01-01', None)
        >>> try:
        ...     probe.snapshot()
        ... except ValueError as exc:
        ...     print('annual_history_lt4' in str(exc))
        True
        """
        result = self.inspect()
        if not result["ready"]:
            raise ValueError("; ".join(result["failures"]))
        rows = result["history_millions"]
        latest = result["latest_millions"]

        history = []
        fields = {
            "revenue": "sale",
            "ebit": "oiadp",
            "net_income": "ni",
            "tax": "txt",
            "cfo": "oancf",
            "capex": "capx",
            "depreciation": "dp",
            "interest": "xint",
            "assets": "at",
        }
        for previous, current in zip(rows, rows[1:]):
            item = {
                name: current[column] * 1e6 for name, column in fields.items()
            }
            item.update(
                period=current["period"],
                debt=debt(current),
                previous_debt=debt(previous),
                working_capital_cashflow=nwc(previous) - nwc(current),
                accrual_ratio=(current["ni"] - current["oancf"])
                / ((current["at"] + previous["at"]) / 2),
            )
            history.append(item)
        revenue = rows[-1]["sale"]
        if "current_ytd_revenue" in latest:
            revenue += (
                latest["current_ytd_revenue"] - latest["prior_ytd_revenue"]
            )
        claims, absent_claims = self.claims(latest["period"])
        try:
            shares_date = self.bridge.period(latest["period"])
        except ValueError:
            shares_date = latest["period"]
        return {
            "history": history,
            "revenue": revenue * 1e6,
            "initial_growth": (rows[-1]["sale"] / rows[0]["sale"]) ** (1 / 3)
            - 1,
            "debt": debt(latest),
            "cash": latest["ch"] * 1e6,
            "shares": latest["csho"] * 1e6,
            "shares_date": shares_date,
            "other_claims": sum(claims.values()),
            "claim_bridge": claims,
            "unidentified_claim_categories": absent_claims,
            "financial_source": "compustat_pit_final_sec_bridge",
            "financial_cutoff": self.cutoff,
            "financial_period": latest["period"],
            "provenance": self.evidence,
            "working_capital_method": "change_in_balance_sheet_operating_nwc",
            "lease_policy": "exclude_operating_lease_liabilities_from_debt",
            "depreciation_policy": "cash_flow_statement_dpc_or_sec",
        }


def debt(row):
    r"""Execute debt with explicit inputs.

    >>> debt({'dlc': 2, 'dltt': 3})
    5000000.0
    """
    return (row["dlc"] + row["dltt"]) * 1e6


def nwc(row):
    r"""Execute nwc with explicit inputs.

    >>> nwc({'act': 10, 'ch': 2, 'lct': 5, 'dlc': 1})
    4000000.0
    """
    return (row["act"] - row["ch"] - row["lct"] + row["dlc"]) * 1e6
