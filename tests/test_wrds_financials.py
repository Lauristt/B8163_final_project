"""Accounting reconciliation for the production WRDS financial adapter."""

import copy

import pytest

from research.wrds_financials import WrdsFinancials


class EmptyBridge:
    def __call__(self, field, end, annual):
        raise ValueError("No SEC fallback")

    def tag(self, tag, end):
        raise ValueError("No SEC tag")

    def period(self, end):
        return end


@pytest.fixture
def records():
    annual = []
    for year in range(2017, 2021):
        annual.append(
            {
                "datadate": f"{year}-12-31",
                "fyear": year,
                "curcd": "USD",
                "fdate": f"{year + 1}-02-01",
                "pitdate1": f"{year + 1}-02-01",
                "pitdate2": "9999-12-31",
                "sale": 100,
                "at": 200,
                "act": 70,
                "lct": 40,
                "ch": 5,
                "dlc": 4,
                "dltt": 30,
                "llc": 3,
                "lllt": 20,
                "oiadp": 20,
                "ni": 15,
                "txt": 5,
                "oancf": 25,
                "capx": 10,
                "dp": 999,
                "dpc": 5,
                "xint": 1,
                "csho": 2,
                "pstk": 1,
                "mibt": 2,
            }
        )
    quarterly = [
        {
            "datadate": "2020-12-31",
            "fyearq": 2020,
            "fqtr": 4,
            "pitdate1": "2021-02-01",
            "pitdate2": "9999-12-31",
            "fdateq": "2021-02-01",
            "curcdq": "USD",
            "chq": 5,
            "dlcq": 4,
            "dlttq": 30,
            "llcq": 3,
            "llltq": 20,
            "cshoq": 2,
            "saley": 100,
            "pstkq": 1,
            "mibtq": 2,
            "mibq": 500,
        }
    ]
    return annual, quarterly


def test_lease_debt_cashflow_depreciation_units_and_claims(records):
    aa, qq = records
    snap = WrdsFinancials(aa, qq, "2021-03-31", EmptyBridge()).snapshot()
    assert snap["debt"] == 11e6  # (4 - 3) + (30 - 20).
    assert snap["history"][-1]["debt"] == 11e6
    assert snap["history"][-1]["depreciation"] == 5e6
    assert snap["history"][-1]["working_capital_cashflow"] == 0
    assert snap["shares"] == 2e6
    assert snap["revenue"] == 100e6
    assert snap["other_claims"] == 3e6  # Total NCI excludes double counting.
    assert snap["unidentified_claim_categories"] == []


def test_missing_operating_lease_cannot_be_zero_filled(records):
    aa, qq = records
    aa[-1]["llc"] = None
    qq[0]["llcq"] = None
    with pytest.raises(ValueError, match="missing_operating_lease_dlc"):
        WrdsFinancials(aa, qq, "2021-03-31", EmptyBridge()).snapshot()


def test_cash_prefers_explicit_sec_cash_and_equivalents(records):
    class CashBridge(EmptyBridge):
        def __call__(self, field, end, annual):
            if field == "ch":
                return 7, {"facts": [{"accn": "test", "val": 7e6}]}
            return super().__call__(field, end, annual)

    aa, qq = records
    snap = WrdsFinancials(aa, qq, "2021-03-31", CashBridge()).snapshot()
    assert snap["cash"] == 7e6
    assert any(e["source"] == "sec_cash_preferred" for e in snap["provenance"])


def test_future_finalization_is_not_backdated(records):
    aa, qq = records
    partial = {
        **copy.deepcopy(qq[0]),
        "datadate": "2021-03-31",
        "fqtr": 1,
        "fyearq": 2021,
        "pitdate1": "2021-04-01",
        "fdateq": "2021-05-10",
        "cshoq": 999,
    }
    snap = WrdsFinancials(
        aa, qq + [partial], "2021-05-03", EmptyBridge()
    ).snapshot()
    assert snap["financial_period"] == "2020-12-31"
    assert snap["shares"] == 2e6


def test_lease_amount_above_debt_excluded(records):
    aa, qq = records
    qq[0]["llcq"] = 10
    with pytest.raises(ValueError, match="inconsistent_operating_lease_dlc"):
        WrdsFinancials(aa, qq, "2021-03-31", EmptyBridge()).snapshot()


def test_missing_lease_component_can_use_explicit_sec_borrowing(records):
    class DebtBridge(EmptyBridge):
        def __call__(self, field, end, annual):
            if field == "dlc":
                return 2, {"facts": [{"tag": "DebtCurrent", "val": 2e6}]}
            return super().__call__(field, end, annual)

    aa, qq = records
    aa[-1]["llc"] = None
    qq[0]["llcq"] = None
    snap = WrdsFinancials(aa, qq, "2021-03-31", DebtBridge()).snapshot()
    assert snap["debt"] == 12e6
    assert any(
        e["source"] == "sec_debt_reconciled" for e in snap["provenance"]
    )


def test_reported_zero_debt_bounds_nonnegative_lease_component(records):
    aa, qq = records
    aa[-1].update(dlc=0, llc=None)
    qq[0].update(dlcq=0, llcq=None)
    snap = WrdsFinancials(aa, qq, "2021-03-31", EmptyBridge()).snapshot()
    assert snap["debt"] == 10e6
    assert any(
        e["source"] == "reported_zero_debt_identity"
        for e in snap["provenance"]
    )
