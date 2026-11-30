"""Financial identities, notebook equivalence and process-isolation checks."""

from contextlib import redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from dcf.batch import calculate_task, run_batch
from dcf.capital import compute_wacc, estimate_capm
from dcf.fixtures import demo_companies, yahoo_fixture
from dcf.models import Assumptions, ValuationTask
from dcf.plots import sensitivity_values
from dcf.storage import load_inputs, save_inputs
from dcf.valuation import discount_cashflows, sensitivity_axes
from dcf.yahoo import snapshot_from_frames


def test_lecture_notebook_equivalence():
    """Execute the supplied notebook with deterministic replacement inputs."""
    raw = yahoo_fixture()
    stock = SimpleNamespace(
        financials=raw["financials"],
        cashflow=raw["cashflow"],
        balance_sheet=raw["balance_sheet"],
        info=raw["info"],
    )
    yahoo = SimpleNamespace(
        Ticker=lambda ticker: stock,
        download=lambda ticker, **kwargs: pd.DataFrame(
            {"Close": raw["closes"][ticker]}
        ),
    )
    namespace = {"pd": pd, "np": np, "yf": yahoo}
    path = (
        Path(__file__).resolve().parents[1]
        / "official_guidance/dcf_example/DCF-lecture-10.ipynb"
    )
    notebook = json.loads(path.read_text())
    with redirect_stdout(io.StringIO()):
        for index, cell in enumerate(notebook["cells"]):
            if cell["cell_type"] == "code" and index not in (1, 43):
                exec("".join(cell["source"]), namespace)
    company = snapshot_from_frames(**raw)
    task = ValuationTask(
        "reference", company, Assumptions(capex_policy="lecture_nvda")
    )
    result = calculate_task(task)
    assert result["status"] == "ok"
    assert result["valuation"]["share_price"] == pytest.approx(
        namespace["share_price"], rel=1e-12
    )
    assert result["capital"]["wacc"] == pytest.approx(
        namespace["wacc"], rel=1e-12
    )
    np.testing.assert_allclose(
        [row["fcf"] for row in result["forecast"]],
        namespace["fcf"],
        rtol=1e-12,
    )
    np.testing.assert_allclose(
        sensitivity_values(result["sensitivity"]),
        namespace["share_price_grid"],
        rtol=1e-12,
    )


def test_growing_perpetuity_independent_of_explicit_horizon():
    """An analytically known cash-flow stream checks discount timing."""
    for years in (1, 5, 10):
        flows = [12 * 1.02**i for i in range(years)]
        result = discount_cashflows(flows, 0.10, 0.02, 30, 10, 2)
        assert result["enterprise_value"] == pytest.approx(12 / (0.1 - 0.02))
        assert result["share_price"] == pytest.approx(65)


@pytest.mark.parametrize("wacc", [0.04, 0.03, float("nan")])
def test_invalid_terminal_denominator_rejected(wacc):
    with pytest.raises(ValueError):
        discount_cashflows([10] * 5, wacc, 0.04, 0, 0, 1)


def test_negative_equity_is_preserved_as_diagnostic():
    result = discount_cashflows([10] * 5, 0.1, 0, 200, 0, 1)
    assert result["share_price"] == pytest.approx(-100)


def test_debt_free_firm_does_not_divide_by_zero():
    assert compute_wacc(0, 100, None, 0.12, 0.21)["wacc"] == 0.12


def test_capm_missing_quote_excludes_both_affected_intervals():
    company = demo_companies()[0]
    stock = list(company.prices.stock)
    stock[10] = None
    prices = replace(company.prices, stock=tuple(stock))
    result = estimate_capm(prices, Assumptions())
    assert result["observations"] == 298
    assert result["beta"] == pytest.approx(1.5, rel=1e-10)


def test_capm_sorts_paired_dates_before_returns():
    original = demo_companies()[0].prices
    reverse = replace(
        original,
        dates=original.dates[::-1],
        stock=original.stock[::-1],
        market=original.market[::-1],
    )
    assert estimate_capm(original, Assumptions()) == estimate_capm(
        reverse, Assumptions()
    )


def test_capm_constant_market_fails():
    prices = replace(demo_companies()[0].prices, market=(100,) * 301)
    with pytest.raises(ValueError, match="variance"):
        estimate_capm(prices, Assumptions())


def test_missing_tax_not_zero_filled():
    raw = yahoo_fixture()
    raw["financials"] = raw["financials"].drop(index="Tax Provision")
    with pytest.raises(ValueError, match="Latest annual"):
        snapshot_from_frames(**raw)


def test_missing_latest_cashflow_cannot_reuse_old_year():
    raw = yahoo_fixture()
    raw["cashflow"] = raw["cashflow"].iloc[:, :-1]
    with pytest.raises(ValueError, match="dates differ"):
        snapshot_from_frames(**raw)


def test_missing_interior_fiscal_year_fails():
    company = demo_companies()[0]
    bad = replace(company, history=(company.history[0], *company.history[2:]))
    result = calculate_task(ValuationTask("gap", bad))
    assert result["status"] == "error"
    assert "consecutive" in result["reason"]


def test_nvda_capex_policy_cannot_spill_into_other_issuers():
    result = calculate_task(
        ValuationTask(
            "other",
            demo_companies()[1],
            Assumptions(capex_policy="lecture_nvda"),
        )
    )
    assert result["status"] == "error"
    assert "only for NVDA" in result["reason"]


def test_invalid_grid_cells_are_not_infinite_or_zero():
    result = calculate_task(
        ValuationTask(
            "grid", demo_companies()[0], Assumptions(wacc_override=0.06)
        )
    )
    grid = result["sensitivity"]
    assert grid["cells"][0][0]["status"] == "invalid"
    assert grid["cells"][0][0]["share_price"] is None
    assert grid["cells"][-1][0]["status"] == "ok"
    json.dumps(result, allow_nan=False)


def test_slide60_grid_uses_percentage_points():
    wacc, growth = sensitivity_axes(0.2, 0.1, "lecture_solution")
    assert (wacc[0], wacc[-1]) == (0.05, 0.15)
    assert growth[0] == pytest.approx(-0.15)
    assert growth[-1] == pytest.approx(0.35)


def test_sequential_and_spawned_results_match_with_isolated_failure():
    first, second = demo_companies()
    tasks = [
        ValuationTask("second", second),
        ValuationTask("invalid", replace(first, shares=0)),
        ValuationTask("first", first),
    ]
    serial = run_batch(tasks, workers=1)
    parallel = run_batch(tasks, workers=2)
    assert parallel == serial
    assert [r["key"] for r in parallel] == ["second", "invalid", "first"]
    assert [r["status"] for r in parallel] == ["ok", "error", "ok"]
    assert first == demo_companies()[0]


def test_duplicate_batch_keys_rejected():
    task = ValuationTask("same", demo_companies()[0])
    with pytest.raises(ValueError, match="unique"):
        run_batch([task, task], workers=2)


def test_saved_input_roundtrip_preserves_entire_result(tmp_path):
    path = tmp_path / "snapshot.json"
    companies = demo_companies()
    save_inputs(path, companies)
    restored = load_inputs(path)
    assert restored == companies
    before = run_batch([ValuationTask(c.ticker, c) for c in companies])
    after = run_batch([ValuationTask(c.ticker, c) for c in restored])
    assert after == before
