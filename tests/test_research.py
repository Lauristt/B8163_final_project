"""Research invariants: timing, accounting, missingness and determinism."""

import copy

import pandas as pd
import pytest

from research.backtest import (
    eligible_on,
    rebalance_amounts,
    select_holdings,
    simulate,
    statistics,
)
from research.config import settings
from research.facts import FactBook, MissingFact
from research.market import sample_pilot, universe_at
from research.pipeline import monthly_returns
from research.text import (
    comparable,
    extract_mda,
    new_sentences,
    normalize,
    sentences,
    tone,
)
from research.valuation import calculate, run_tasks


@pytest.fixture
def spec():
    return settings()["research"]


def task(spec, key="a", tone_change=0):
    row = {
        "revenue": 100.0,
        "ebit": 20.0,
        "tax": 4.2,
        "depreciation": 3.0,
        "working_capital_cashflow": -2.0,
        "capex": 5.0,
        "interest": 0.0,
        "debt": 0.0,
        "previous_debt": 0.0,
        "net_income": 15.8,
        "cfo": 16.8,
        "accrual_ratio": -0.01,
    }
    snapshot = {
        "history": [dict(row) for _ in range(3)],
        "revenue": 100.0,
        "initial_growth": 0.025,
        "tone_change": tone_change,
        "debt": 0.0,
        "cash": 0.0,
        "shares": 10.0,
    }
    risk = {
        "risk_free": 0.05,
        "beta": 1.0,
        "market_cap": 100.0,
        "adjusted_shares": 10.0,
        "price": 10.0,
    }
    return key, snapshot, risk, spec


def test_cash_identity_and_growing_perpetuity(spec):
    result = calculate(task(spec))
    assert result["status"] == "ok"
    assert result["wacc"] == pytest.approx(0.1)
    expected = 11.8 * 1.025 / (0.1 - 0.025) / 10
    for value in result["variants"].values():
        assert value["share_price"] == pytest.approx(expected)
        assert value["fcff_margin"] == pytest.approx(0.118)


def test_cash_forecast_median_is_not_double_adjusted(spec):
    item = task(spec)
    item[1]["history"][0]["cfo"] = 1000
    result = calculate(item)
    assert result["variants"]["cash"]["fcff_margin"] == pytest.approx(0.118)
    assert result["variants"]["baseline"]["fcff_margin"] == pytest.approx(
        0.118
    )


@pytest.mark.parametrize(
    "change,expected", [(0, 0), (0.002, 0.01), (0.1, 0.025), (-0.1, -0.025)]
)
def test_tone_mapping(spec, change, expected):
    result = calculate(task(spec, tone_change=change))
    assert result["growth_adjustment"] == pytest.approx(expected)
    assert result["variants"]["combined"]["forecast"][-1]["growth"] == 0.025


def test_growth_clipped_and_invalid_terminal(spec):
    item = task(spec, tone_change=0.1)
    item[1]["initial_growth"] = 1.02
    result = calculate(item)
    assert result["variants"]["combined"]["growth"] == 0.2
    broken = copy.deepcopy(item)
    broken[2]["risk_free"] = -0.04
    assert calculate(broken)["status"] == "excluded"


def test_parallel_exact_and_error_isolation(spec):
    good = task(spec)
    bad = task(spec, key="bad")
    bad[2]["adjusted_shares"] = 0
    assert (
        run_tasks([good, bad], workers=2, verify=True)[1]["status"]
        == "excluded"
    )
    with pytest.raises(ValueError, match="Duplicate"):
        run_tasks([good, good])


def test_publication_lag_weekend_after_close():
    dates = ["2024-05-02", "2024-05-03", "2024-05-06", "2024-05-07"]
    assert eligible_on("2024-05-03T21:01:00Z", dates, 2) == "2024-05-07"
    assert eligible_on("2024-05-02T12:00:00Z", dates, 2) == "2024-05-06"


def test_close_execution_does_not_capture_same_day_return(spec):
    dates = ["2021-01-04", "2021-01-05", "2021-01-06"]
    returns = {(d, 1): 0.1 for d in dates}
    frame, _ = simulate(
        dates,
        returns,
        {(d, 1): True for d in dates},
        {dates[0]: {1: 1.0}},
        dict.fromkeys(dates, 0.0),
        spec,
        cost_bps=0,
    )
    assert frame.nav.tolist() == pytest.approx([1, 1.1, 1.21])


def test_self_financing_rebalance():
    positions, cash, costs, trades = rebalance_amounts(
        {}, 1.0, {1: 1.0}, 0.001
    )
    assert positions[1] == pytest.approx(1 / 1.001)
    assert cash == pytest.approx(0)
    assert sum(positions.values()) + cash + costs == pytest.approx(1)
    assert trades[0]["notional"] == positions[1]


def test_long_only_accounting_rejects_short_weights():
    with pytest.raises(ValueError, match="does not support short"):
        rebalance_amounts({}, 1.0, {1: 0.5, 2: -0.5}, 0.001)


def test_delisting_return_once_then_cash(spec):
    dates = ["2021-01-04", "2021-01-05", "2021-01-06"]
    returns = {(dates[0], 1): 0.0, (dates[1], 1): -0.5}
    frame, _ = simulate(
        dates,
        returns,
        {(dates[0], 1): True},
        {dates[0]: {1: 1.0}},
        dict.fromkeys(dates, 0.0),
        spec,
        cost_bps=0,
        terminal_events={(dates[1], 1)},
    )
    assert frame.nav.tolist() == pytest.approx([1, 0.5, 0.5])
    assert frame.cash_weight.tolist() == [0, 1, 1]


def test_missing_held_return_is_error(spec):
    days = ["2021-01-04", "2021-01-05"]
    with pytest.raises(ValueError, match="held return"):
        simulate(
            days,
            {},
            {(days[0], 1): True},
            {days[0]: {1: 1.0}},
            dict.fromkeys(days, 0.0),
            spec,
        )


def test_sector_cap_ties_and_cash_slots(spec):
    candidates = [
        {
            "permno": i,
            "gsector": "45",
            "variants": {"baseline": {"upside": 0.2}},
        }
        for i in reversed(range(8))
    ]
    assert select_holdings(candidates, "baseline", spec) == {
        0: 0.1,
        1: 0.1,
        2: 0.1,
    }


def test_sentence_novelty_counts_duplicate_boilerplate_once():
    old = sentences("Sales increased by 5 percent. We expect strong demand.")
    current = sentences(
        "Sales increased by 6 percent. We expect strong demand. "
        "We expect strong demand."
    )
    added, matched = new_sentences(current, old)
    assert len(added) == 1 and "6" in added[0]["text"]
    assert len(matched) == 1
    assert normalize("STRONG\u00a0Demand") == "strong demand"


def test_tone_denominator_and_missing_distinction():
    lexicon = {"Positive": {"STRONG"}, "Negative": {"LOSS"}}
    result = tone([{"text": "Strong demand despite the loss."}], lexicon, 1, 1)
    assert result["words"] == 5 and result["tone"] == 0
    assert tone([], lexicon)["tone"] is None


def test_mda_skips_toc_and_ends_at_heading():
    prose = "Sales increased and demand remained strong. " * 100
    html = (
        "<html><body><p>Item 7. Management’s Discussion and Analysis 22</p>"
        "<p>Item 8. Financial Statements 25</p>"
        "<p>See Item 7. Management’s Discussion and Analysis for details.</p>"
        "<p>UNRELATED BUSINESS TEXT</p>"
        "<p>Item 7. Management’s Discussion and Analysis</p><p>"
        + prose
        + "</p><p>Item 7A. Quantitative and Qualitative Disclosures</p>"
        "OTHER TEXT</body></html>"
    )
    result = extract_mda(html.encode(), "10-K")
    assert result["words"] == 600 and "OTHER TEXT" not in result["text"]
    assert "UNRELATED BUSINESS TEXT" not in result["text"]


def test_comparable_same_quarter_not_previous_quarter():
    filing = {
        "form": "10-Q",
        "reportDate": "2021-06-30",
        "filingDate": "2021-08-01",
    }
    prior = [
        {
            "form": "10-Q",
            "reportDate": "2021-03-31",
            "filingDate": "2021-05-01",
        },
        {
            "form": "10-Q",
            "reportDate": "2020-06-30",
            "filingDate": "2020-08-01",
        },
    ]
    assert comparable(filing, prior) == prior[1]


def test_future_restated_fact_never_enters_snapshot():
    filings = [
        {
            "accessionNumber": "old",
            "acceptanceDateTime": "2021-02-01T12:00:00Z",
        },
        {
            "accessionNumber": "future",
            "acceptanceDateTime": "2022-02-01T12:00:00Z",
        },
    ]
    payload = {
        "facts": {
            "us-gaap": {
                "Assets": {
                    "units": {
                        "USD": [
                            {
                                "accn": "old",
                                "form": "10-K",
                                "filed": "2021-02-01",
                                "end": "2020-12-31",
                                "val": 100,
                            },
                            {
                                "accn": "future",
                                "form": "10-K",
                                "filed": "2022-02-01",
                                "end": "2020-12-31",
                                "val": 999,
                            },
                        ]
                    }
                }
            }
        }
    }
    event = {**filings[0], "filingDate": "2021-02-01"}
    book = FactBook(payload, filings, event)
    assert book.pick("assets", "2020-12-31") == 100
    with pytest.raises(MissingFact):
        book.pick("cash", "2020-12-31")


def test_complete_months_only():
    days = ["2021-01-04", "2021-01-05", "2021-02-01"]
    s = pd.Series([0.1, 0.2], index=["2021-01-04", "2021-02-01"])
    assert monthly_returns(s, days) == {"2021-02": pytest.approx(0.2)}


def test_seeded_sample_independent_of_input_order():
    frame = pd.DataFrame(
        {"permno": range(30), "gsector": ["10"] * 10 + ["20"] * 20}
    )
    assert sample_pilot(frame, 10, 42).equals(
        sample_pilot(frame.iloc[::-1], 10, 42)
    )


def test_drawdown_includes_initial_capital():
    frame = pd.DataFrame(
        {
            "return": [-0.1, 0],
            "rf": [0, 0],
            "turnover": [0, 0],
            "cash_weight": [0, 0],
            "holdings": [1, 1],
        }
    )
    assert statistics(frame)["max_drawdown"] == pytest.approx(-0.1)


def test_disclosed_noncommon_claims_reduce_common_equity(spec):
    original = calculate(task(spec))
    changed = task(spec)
    changed[1]["other_claims"] = 20.0
    value = calculate(changed)
    for variant in spec["variants"]:
        assert value["variants"][variant]["share_price"] == pytest.approx(
            original["variants"][variant]["share_price"] - 2.0
        )
    assert original["wacc"] == value["wacc"]


def test_split_adjusted_shares_preserve_upside(spec):
    original = calculate(task(spec))
    split = task(spec)
    split[2]["adjusted_shares"] *= 2
    split[2]["price"] /= 2
    changed = calculate(split)
    for variant in spec["variants"]:
        assert changed["variants"][variant]["share_price"] == pytest.approx(
            original["variants"][variant]["share_price"] / 2
        )
        assert changed["variants"][variant]["upside"] == pytest.approx(
            original["variants"][variant]["upside"]
        )


def test_both_sides_of_round_trip_pay_costs(spec):
    days = ["2021-01-04", "2021-01-05"]
    prices = {(d, 1): True for d in days}
    returns = {(d, 1): 0.0 for d in days}
    frame, _ = simulate(
        days,
        returns,
        prices,
        {days[0]: {1: 1.0}, days[1]: {}},
        dict.fromkeys(days, 0.0),
        spec,
        cost_bps=10,
    )
    assert frame.nav.iloc[-1] == pytest.approx((1 - 0.001) / (1 + 0.001))
    assert (frame["cost"] > 0).all()
    assert frame.cash_weight.iloc[-1] == 1.0


def test_ytd_revenue_uses_year_plus_current_minus_prior():
    def filing(accn, date):
        return {
            "accessionNumber": accn,
            "acceptanceDateTime": date + "T20:00:00Z",
            "filingDate": date,
        }

    filings = [
        filing("prior", "2023-11-01"),
        filing("annual", "2024-02-01"),
        filing("current", "2024-11-01"),
    ]
    facts = []
    for accn, start, end, value, form, filed in [
        ("prior", "2023-01-01", "2023-09-30", 80, "10-Q", "2023-11-01"),
        ("annual", "2023-01-01", "2023-12-31", 300, "10-K", "2024-02-01"),
        ("current", "2024-01-01", "2024-09-30", 100, "10-Q", "2024-11-01"),
        ("current", "2024-07-01", "2024-09-30", 50, "10-Q", "2024-11-01"),
    ]:
        facts.append(
            dict(
                accn=accn,
                start=start,
                end=end,
                val=value,
                form=form,
                filed=filed,
            )
        )
    payload = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": facts}}}}}
    event = {**filings[-1], "reportDate": "2024-09-30", "form": "10-Q"}
    assert FactBook(payload, filings, event).ttm_revenue("2023-12-31") == 320


def test_universe_uses_historical_membership_and_sector():
    frames = {
        "membership": pd.DataFrame(
            {
                "permno": [1, 2],
                "start": ["2020-01-01", "2023-01-01"],
                "ending": ["2022-12-31", "2025-12-31"],
            }
        ),
        "links": pd.DataFrame(
            {
                "permno": [1, 2],
                "gvkey": ["a", "b"],
                "linkdt": ["2010-01-01"] * 2,
                "linkenddt": [None] * 2,
            }
        ),
        "companies": pd.DataFrame(
            {"gvkey": ["a", "b"], "cik": ["123", "456"], "fic": ["CAN", "USA"]}
        ),
        "cik_links": pd.DataFrame(
            {
                "gvkey": ["a", "b"],
                "cik": ["123", "456"],
                "source": ["CRSP/Compustat Merged"] * 2,
                "link_desc": ["Valid CIK-GVKEY Link"] * 2,
                "sec_start_date": ["2000-01-01"] * 2,
                "link_start_date": ["2010-01-01"] * 2,
                "link_end_date": [None] * 2,
            }
        ),
        "names": pd.DataFrame(
            {
                "permno": [1, 2],
                "namedt": ["2010-01-01"] * 2,
                "nameendt": ["2025-12-31"] * 2,
                "ticker": ["A", "B"],
                "shrcd": [10, 10],
            }
        ),
        "sectors": pd.DataFrame(
            {
                "gvkey": ["a", "b"],
                "gsector": ["45", "20"],
                "indfrom": ["2010-01-01"] * 2,
                "indthru": [None] * 2,
            }
        ),
    }
    # Current company country cannot override the dated CIZ eligibility flag.
    assert universe_at(frames, "2021-12-31", ["40", "60"]).permno.tolist() == [
        1
    ]
    assert universe_at(frames, "2024-12-31", ["40", "60"]).permno.tolist() == [
        2
    ]
