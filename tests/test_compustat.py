"""PIT boundaries, explicit missingness, and dated SEC fallback evidence."""

import copy

import pytest

from diagnostics.compustat_coverage import SecFallback
from research.compustat import FinancialProbe, available_rows


@pytest.fixture
def records():
    annual = []
    for year in range(2017, 2021):
        annual.append(
            {
                "datadate": f"{year}-12-31",
                "fyear": year,
                "curcd": "USD",
                "pitdate1": f"{year + 1}-02-01",
                "pitdate2": "9999-12-31",
                "sale": 100,
                "at": 200,
                "act": 70,
                "lct": 40,
                "ch": 5,
                "dlc": 1,
                "dltt": 10,
                "oiadp": 20,
                "ni": 15,
                "txt": 5,
                "oancf": 25,
                "capx": 10,
                "dp": 5,
                "xint": 1,
                "csho": 2,
            }
        )
    quarterly = [
        {
            "datadate": "2020-12-31",
            "fyearq": 2020,
            "fqtr": 4,
            "pitdate1": "2021-02-01",
            "pitdate2": "9999-12-31",
            "curcdq": "USD",
            "chq": 5,
            "dlcq": 1,
            "dlttq": 10,
            "cshoq": 2,
            "saley": 100,
        }
    ]
    return annual, quarterly


def test_effective_end_inclusive_and_future_revision_excluded():
    old = {
        "datadate": "2020-12-31",
        "pitdate1": "2021-02-01",
        "pitdate2": "2021-03-02",
        "sale": 100,
    }
    new = {
        **old,
        "pitdate1": "2021-03-03",
        "pitdate2": "9999-12-31",
        "sale": 110,
    }
    assert available_rows([old, new], "2021-03-02") == [old]
    assert available_rows([old, new], "2021-03-03") == [new]
    assert available_rows([old, new], "2021-01-31") == []


def test_complete_and_same_period_annual_balance_fallback(records):
    aa, qq = records
    qq[0]["dlcq"] = None
    result = FinancialProbe(aa, qq, "2021-03-31").inspect()
    assert result["ready"]
    assert result["latest_millions"]["dlc"] == 1
    aa[-1]["pitdate1"] = "2021-04-01"
    result = FinancialProbe(aa, qq, "2021-03-31").inspect()
    assert not result["ready"]
    assert "latest_dlc:2020-12-31" in result["failures"]


@pytest.mark.parametrize("missing", [None, float("nan"), float("inf")])
def test_missing_is_never_zero(records, missing):
    aa, qq = records
    aa[-1]["xint"] = missing
    result = FinancialProbe(aa, qq, "2021-03-31").inspect()
    assert "annual_xint:2020-12-31" in result["failures"]
    aa[-1]["xint"] = 0.0
    assert FinancialProbe(aa, qq, "2021-03-31").inspect()["ready"]


def test_che_is_not_an_implicit_cash_alias(records):
    aa, qq = records
    aa[-1].update(ch=None, che=100)
    result = FinancialProbe(aa, qq, "2021-03-31").inspect()
    assert "annual_ch:2020-12-31" in result["failures"]


def test_old_irrelevant_duplicate_does_not_poison_current_period(records):
    aa, qq = records
    qq += [{**qq[0], "datadate": "2018-06-30"}] * 2
    assert FinancialProbe(aa, qq, "2021-03-31").inspect()["ready"]
    qq.append(copy.deepcopy(qq[0]))
    assert (
        "ambiguous_latest_quarter"
        in FinancialProbe(aa, qq, "2021-03-31").inspect()["failures"]
    )


def test_explicit_fallback_value_and_provenance(records):
    aa, qq = records
    aa[-1]["xint"] = None

    def fallback(field, end, annual):
        assert (field, end, annual) == ("xint", "2020-12-31", True)
        return 2, {"accession": "original"}

    result = FinancialProbe(aa, qq, "2021-03-31", fallback).inspect()
    assert result["ready"]
    evidence = [e for e in result["evidence"] if e["source"] == "sec_fallback"]
    assert evidence[0]["value_millions"] == 2
    assert evidence[0]["accession"] == "original"


def test_sec_fallback_normalized_period_units_and_no_future_revision():
    filings = [
        {"accessionNumber": "old", "acceptanceDateTime": "2021-02-01T20:00Z"},
        {"accessionNumber": "new", "acceptanceDateTime": "2021-04-01T20:00Z"},
    ]
    fact = {
        "end": "2020-12-26",
        "val": 7_000_000,
        "accn": "old",
        "filed": "2021-02-01",
        "form": "10-K",
    }
    payload = {
        "facts": {
            "us-gaap": {
                "CashAndCashEquivalentsAtCarryingValue": {
                    "units": {
                        "USD": [
                            fact,
                            {
                                **fact,
                                "accn": "new",
                                "filed": "2021-04-01",
                                "val": 9_000_000,
                            },
                        ]
                    }
                },
            }
        }
    }
    value, evidence = SecFallback(payload, filings, "2021-03-31")(
        "ch", "2020-12-31", True
    )
    assert value == 7
    assert evidence["sec_period"] == "2020-12-26"
    assert evidence["facts"][0]["accn"] == "old"
    with pytest.raises(ValueError, match="endpoint"):
        SecFallback(payload, filings, "2021-03-31")("ch", "2021-01-31", True)


def test_sign_currency_and_staleness_fail_closed(records):
    aa, qq = records
    aa[-1]["capx"] = -1
    aa[-2]["curcd"] = "CAD"
    result = FinancialProbe(aa, qq, "2021-08-31").inspect()
    assert "invalid_capx:2020-12-31" in result["failures"]
    assert "non_usd:2019-12-31" in result["failures"]
    assert "quarter_stale" in result["failures"]


def test_ttm_cannot_use_an_old_annual_base_or_noncomparable_prior(records):
    aa, qq = records
    qq = [
        {
            **qq[0],
            "datadate": "2021-03-31",
            "fqtr": 1,
            "fyearq": 2021,
            "saley": 30,
        },
        {
            **qq[0],
            "datadate": "2020-03-31",
            "fqtr": 1,
            "fyearq": 2020,
            "saley": 25,
        },
    ]
    assert FinancialProbe(aa, qq, "2021-05-31").inspect()["ready"]
    aa[-1]["fyear"] = 2019
    result = FinancialProbe(aa, qq, "2021-05-31").inspect()
    assert "ttm_annual_base_mismatch" in result["failures"]
    aa[-1]["fyear"] = 2020
    qq[-1]["curcdq"] = "CAD"
    result = FinancialProbe(aa, qq, "2021-05-31").inspect()
    assert "non_usd_prior_ytd" in result["failures"]
