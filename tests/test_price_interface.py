"""Price injection must preserve join integrity and current model economics."""

import json
from pathlib import Path

import pytest

from dcf.interface import FIELDS, export_prices, load_prices, validate_prices
from research.valuation import calculate


def price_row():
    return dict(
        zip(
            FIELDS,
            [
                "2021-01-29",
                1,
                "2021-01-29",
                "2021-01-29",
                "USD",
                "ok",
                12.0,
                "test",
                "",
            ],
        )
    )


@pytest.mark.parametrize(
    "change",
    [
        {"available_on": "2021-02-01"},
        {"currency": "EUR"},
        {"price_basis_date": "2021-01-28"},
        {"dcf_price": float("nan")},
        {"permno": 1.5},
        {"permno": True},
        {"status": "excluded", "reason": ""},
    ],
)
def test_invalid_prices(change):
    with pytest.raises(ValueError):
        validate_prices([{**price_row(), **change}], {"2021-01-29/1"})


def test_complete_join_and_explicit_exclusion():
    with pytest.raises(ValueError, match="exactly match"):
        validate_prices([], {"2021-01-29/1"})
    row = {**price_row(), "status": "excluded", "reason": "no estimate"}
    assert (
        validate_prices([row], {"2021-01-29/1"})["2021-01-29/1"]["dcf_price"]
        is None
    )


def test_external_provider_and_csv(tmp_path, monkeypatch):
    # A replacement provider sees financial/risk inputs, never portfolio state.
    (tmp_path / "custom_model.py").write_text(
        "def price(snapshot, risk, spec):\n"
        '    return snapshot["revenue"] / risk["shares"]\n'
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    (tmp_path / "inputs.json").write_text(
        json.dumps(
            {"tasks": [["2021-01-29/1", {"revenue": 120}, {"shares": 10}, {}]]}
        )
    )
    target = tmp_path / "prices.json"
    assert export_prices(tmp_path, target, "custom_model:price") == 1
    assert (
        load_prices(target, {"2021-01-29/1"})["2021-01-29/1"]["dcf_price"]
        == 12
    )
    csv = tmp_path / "prices.csv"
    csv.write_text(
        ",".join(FIELDS)
        + "\n"
        + ",".join(str(price_row()[k]) for k in FIELDS)
        + "\n"
    )
    assert (
        load_prices(csv, {"2021-01-29/1"})["2021-01-29/1"]["dcf_price"] == 12
    )


def test_frozen_valuation_equivalence():
    source = Path(__file__).resolve().parents[1] / "outputs/research/full-wrds"
    if not (source / "inputs.json").exists():
        pytest.skip("Optional private frozen reference is not distributed")
    tasks = json.loads((source / "inputs.json").read_text())["tasks"]
    expected = json.loads((source / "valuations.json").read_text())
    assert list(map(calculate, tasks)) == expected
