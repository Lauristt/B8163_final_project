"""Regressions for taxonomy/layout failures found in original SEC filings."""

import pandas as pd
import pytest

from research.facts import AmbiguousFact, FactBook, MissingFact
from research.market import historical_ciks
from research.text import extract_mda


def book(values, cik="0000000001", end="2022-12-31", annual=False):
    filing = {
        "accessionNumber": "original",
        "acceptanceDateTime": "2023-02-01T12:00:00Z",
        "filingDate": "2023-02-01",
        "reportDate": end,
    }
    facts = {}
    for tag, value in values.items():
        row = {
            "accn": "original",
            "filed": "2023-02-01",
            "form": "10-K",
            "end": end,
            "val": value,
        }
        if annual:
            row["start"] = "2022-01-01"
        facts[tag] = {"units": {"USD": [row]}}
    payload = {"cik": cik, "facts": {"us-gaap": facts}}
    return FactBook(payload, [filing], filing)


def test_case_sensitive_interest_tag_from_visa_filing():
    b = book({"InterestExpenseNonoperating": 538_000_000}, annual=True)
    assert b.flow("interest", "2022-12-31") == 538_000_000


def test_debt_interest_component_is_not_silently_total_interest():
    b = book({"InterestExpenseDebt": 100}, annual=True)
    with pytest.raises(MissingFact):
        b.flow("interest", "2022-12-31")


def test_pure_depreciation_components_exclude_custom_other_adjustments():
    b = book(
        {
            "Depreciation": 120,
            "AmortizationOfIntangibleAssets": 20,
            "msft:DepreciationAmortizationAndOther": 999,
        },
        annual=True,
    )
    assert b.flow("depreciation", "2022-12-31") == 140
    assert b.provenance[-1]["derived"] is True


def test_missing_amortization_does_not_become_zero():
    b = book({"Depreciation": 120}, annual=True)
    with pytest.raises(MissingFact):
        b.flow("depreciation", "2022-12-31")
    assert b.provenance == []


def test_cfo_components_reconstruct_total_including_discontinued():
    b = book(
        {
            (
                "NetCashProvidedByUsedInOperatingActivities"
                "ContinuingOperations"
            ): 100,
            (
                "CashProvidedByUsedInOperatingActivities"
                "DiscontinuedOperations"
            ): -8,
        },
        annual=True,
    )
    assert b.flow("cfo", "2022-12-31") == 92


def test_components_from_different_filings_are_not_combined():
    b = book(
        {"Depreciation": 120, "AmortizationOfIntangibleAssets": 20},
        annual=True,
    )
    b.allowed.add("other")
    b.data["AmortizationOfIntangibleAssets"]["units"]["USD"][0][
        "accn"
    ] = "other"
    with pytest.raises(MissingFact, match="Incompatible"):
        b.flow("depreciation", "2022-12-31")


def test_costco_reviewed_bank_borrowings_are_nonzero_and_scoped():
    values = {
        "LongTermDebtNoncurrent": 500,
        "LongTermDebtCurrent": 100,
        "OtherShortTermBorrowings": 88,
    }
    b = book(values, cik="0000909832", end="2022-08-28")
    assert b.debt("2022-08-28") == (688, 188)
    assert "mapping_evidence" in b.provenance[-1]
    with pytest.raises(MissingFact):
        book(values).debt("2022-12-31")


def test_adobe_noncurrent_mapping_does_not_apply_to_other_issuers():
    values = {"LongTermDebt": 3629, "DebtCurrent": 500}
    assert book(values, "0000796343", "2022-12-02").debt("2022-12-02") == (
        4129,
        500,
    )
    with pytest.raises(MissingFact):
        book(values).debt("2022-12-31")


def test_total_and_current_debt_do_not_require_redundant_noncurrent_tag():
    b = book(
        {"DebtLongtermAndShorttermCombinedAmount": 100, "DebtCurrent": 20}
    )
    assert b.debt("2022-12-31") == (100, 20)


def test_conflicting_primary_fact_is_not_hidden_by_fallback():
    b = book(
        {
            "DepreciationAndAmortization": 120,
            "Depreciation": 100,
            "AmortizationOfIntangibleAssets": 20,
        },
        annual=True,
    )
    rows = b.data["DepreciationAndAmortization"]["units"]["USD"]
    rows.append({**rows[0], "val": 121})
    with pytest.raises(AmbiguousFact):
        b.flow("depreciation", "2022-12-31")


def test_numeric_item_cell_and_split_inline_word_preserve_mda():
    # Structures observed in VRSK and NTAP filings; prose is synthetic.
    prose = "Revenue increased while operating costs remained stable. " * 70
    content = (
        "<table><tr><td>It<span>em</span> 7.</td><td>Management’s Discussion "
        "and Analysis</td></tr></table><p>" + prose + "</p>"
        "<table><tr><td>Item 7A.</td><td>Quantitative and Qualitative "
        "Disclosures About Market Risk</td></tr></table><p>OUTSIDE MDA</p>"
    ).encode()
    result = extract_mda(content, "10-K")
    assert result["words"] == 490
    assert "OUTSIDE" not in result["text"]


def test_standalone_heading_fallback_avoids_incorporation_reference():
    prose = "Revenue increased while operating costs remained stable. " * 70
    content = (
        "<p>Item 7. Management’s Discussion and Analysis</p>"
        "<p>The discussion is incorporated by reference below.</p>"
        "<p>Item 8. Financial Statements</p><p>UNRELATED</p>"
        "<p>Management’s Discussion and Analysis of Financial Condition "
        "and Results of Operations</p><p>" + prose + "</p>"
        "<p>Report of Independent Registered Public Accounting Firm</p>"
    ).encode()
    result = extract_mda(content, "10-K")
    assert result["boundary_mode"] == "standalone_headings"
    assert "UNRELATED" not in result["text"]


def test_page_break_item_reference_does_not_truncate_mda():
    # CMS FY2024 refers to Item 8—Notes across a page break inside MD&A.
    prose = "Revenue increased while operating costs remained stable. " * 70
    content = (
        "<p>Item 7. Management’s Discussion and Analysis</p><p>"
        + prose
        + "</p><p>For additional details, see</p><p>72</p>"
        "<p>Table of Contents</p><p>Item 8. Financial Statements and "
        "Supplementary Data—Notes to Consolidated Financial Statements.</p>"
        "<p>Outlook</p><p>FURTHER OPERATING DISCUSSION</p><p>"
        + prose
        + "</p><p>Item 7A. Quantitative and Qualitative Disclosures "
        "About Market Risk</p><p>OUTSIDE MDA</p>"
    ).encode()
    result = extract_mda(content, "10-K")
    assert "FURTHER OPERATING DISCUSSION" in result["text"]
    assert "OUTSIDE MDA" not in result["text"]


@pytest.mark.parametrize(
    "suffix",
    [
        " (UNAUDITED)",
        " (“MD&A”)",
        " (in millions)",
        " OF EXAMPLE COMPANY, INC. AND SUBSIDIARIES",
    ],
)
def test_formal_heading_units_and_registrant_names(suffix):
    prose = "Revenue increased while operating costs remained stable. " * 70
    content = (
        "<p>Item 2. Management’s Discussion and Analysis of Financial "
        "Condition and Results of Operations"
        + suffix
        + "</p><p>"
        + prose
        + "</p><p>Item 3. Quantitative and Qualitative Disclosure About "
        "Market Risks (dollars in millions).</p><p>OUTSIDE MDA</p>"
    ).encode()
    result = extract_mda(content, "10-Q")
    assert prose.strip() in result["text"]
    assert "OUTSIDE MDA" not in result["text"]


def test_multiple_disjoint_standalone_sections_require_review():
    prose = "Revenue increased while operating costs remained stable. " * 70
    section = (
        "<p>Management’s Discussion and Analysis</p><p>"
        + prose
        + "</p><p>Financial Statements</p>"
    )
    with pytest.raises(ValueError, match="Multiple standalone"):
        extract_mda((section + section).encode(), "10-K")


def test_standalone_mda_ends_before_reordered_risk_factors():
    prose = "Revenue increased while operating costs remained stable. " * 70
    content = (
        "<p>Management’s Discussion and Analysis</p><p>"
        + prose
        + "</p><p>RISK FACTORS</p><p>UNRELATED RISK NARRATIVE</p>"
        "<p>Financial Statements and Supplementary Data</p>"
    ).encode()
    result = extract_mda(content, "10-K")
    assert result["words"] == 490
    assert "UNRELATED" not in result["text"]


def test_historical_cik_excludes_future_entity_and_rejects_tied_links():
    base = {
        "gvkey": "4503",
        "source": "CRSP/Compustat Merged",
        "link_desc": "Valid CIK-GVKEY Link",
        "sec_start_date": "1994-01-01",
        "link_start_date": "2007-01-01",
        "link_end_date": "2026-07-10",
    }
    rows = pd.DataFrame(
        [
            {**base, "cik": "0000034088"},
            {
                **base,
                "cik": "0002115436",
                "source": "Compustat Company",
                "sec_start_date": "2026-07-01",
                "link_start_date": "1950-01-01",
            },
        ]
    )
    assert historical_ciks(rows, "2024-12-31").cik.tolist() == ["0000034088"]
    conflicting = pd.concat([rows, pd.DataFrame([{**base, "cik": "other"}])])
    assert historical_ciks(conflicting, "2024-12-31").empty
