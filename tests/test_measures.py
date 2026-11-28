"""Tests for the measures: sign convention, reconciliation and reference numbers from the raw CSVs."""
import itertools
import math
from pathlib import Path

import pandas as pd
import pytest

from fpa import measures as M
from fpa.data import get_model

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module")
def model():
    return get_model()


def raw_op(scenario: str, year: int, months: range) -> float:
    """Operating profit straight from the CSV: a plain sum of every signed line."""
    f = pd.read_csv(DATA / "fact_financials.csv")
    d = f[(f.scenario == scenario) & (f.fiscal_year == year) & f.month_num.isin(list(months))]
    return float(d.amount_idr_mn.sum())


def test_data_quality_has_no_failures(model):
    assert not (model.checks.status == "FAIL").any(), model.checks[model.checks.status == "FAIL"]


def test_ytd_operating_profit_matches_raw_csv(model):
    res = M.resolve(model, M.Scope(2026, 10))
    assert M.kpis(res.prim)["op"] == pytest.approx(raw_op("Actual", 2026, range(1, 11)))
    assert M.kpis(res.base)["op"] == pytest.approx(raw_op("Budget", 2026, range(1, 11)))


def test_prior_year_is_same_months_of_last_year(model):
    res = M.resolve(model, M.Scope(2026, 10, baseline="PY"))
    assert M.kpis(res.base)["op"] == pytest.approx(raw_op("Actual", 2025, range(1, 11)))


def test_outlook_is_actual_plus_forecast(model):
    res = M.resolve(model, M.Scope(2026, 10, scenario="Outlook"))
    expected = raw_op("Actual", 2026, range(1, 11)) + raw_op("Forecast", 2026, range(11, 13))
    assert M.kpis(res.prim)["op"] == pytest.approx(expected)
    assert res.months == list(range(1, 13))


def test_kpi_identities(model):
    k = M.kpis(M.resolve(model, M.Scope(2026, 10)).prim)
    assert k["net_sales"] == pytest.approx(k["gross_sales"] + k["rebates"])
    assert k["gross_margin"] == pytest.approx(k["net_sales"] + k["cogs"])
    assert k["op"] == pytest.approx(k["gross_margin"] + k["opex"])
    assert k["opex"] < 0 and k["cogs"] < 0 and k["rebates"] < 0 and k["gross_sales"] > 0


@pytest.mark.parametrize("actual,budget,expected", [
    (105, 100, "fav"),        # revenue above plan
    (95, 100, "unfav"),       # revenue below plan
    (-105, -100, "unfav"),    # cost above plan: more negative
    (-95, -100, "fav"),       # cost below plan
    (100.4, 100, "inline"),   # inside the 1% materiality band
    (-100.4, -100, "inline"),
])
def test_favourable_convention(actual, budget, expected):
    assert M.status(actual, budget) == expected
    assert M.var(actual, budget) == pytest.approx(actual - budget)


def test_variance_pct_uses_absolute_base():
    assert M.var_pct(-105, -100) == pytest.approx(-0.05)
    assert math.isnan(M.var_pct(10, 0))


SCOPES = [M.Scope(y, c, basis, scn, base, fn)
          for (y, c), basis, scn, base, fn in itertools.product(
              [(2026, 10), (2026, 3)], ["YTD", "MTD"], ["Actual", "Outlook"], ["Budget", "PY"],
              [(), ("Commercial",), ("R&D", "G&A")])]


@pytest.mark.parametrize("flexed", [True, False])
@pytest.mark.parametrize("scope", SCOPES)
def test_bridge_always_reconciles(model, scope, flexed):
    res = M.resolve(model, scope)
    steps, info = M.bridge(res.prim, res.base, model.dim_product, flexed=flexed)
    start = M.kpis(res.base)["op"]
    end = M.kpis(res.prim)["op"]
    assert info["start"] == pytest.approx(start)
    assert info["end"] == pytest.approx(end)
    assert start + steps.value.sum() == pytest.approx(end, abs=1e-6)


def test_flexed_bridge_handles_launch_with_no_prior_year(model):
    """Lumeo has no prior-year sales: its whole contribution must land in the volume step."""
    res = M.resolve(model, M.Scope(2026, 10, baseline="PY"))
    steps, _ = M.bridge(res.prim, res.base, model.dim_product, flexed=True)
    lumeo = steps[steps.step == "Volume · Lumeo"].value.iloc[0]
    py = M.get_view(model, "PY", 2026, list(range(1, 11)))
    assert py[py.brand == "Lumeo"].empty
    lumeo_rows = res.prim[res.prim.brand == "Lumeo"]
    contribution = lumeo_rows[lumeo_rows.pl_section != "Opex"].amount_mn.sum()
    assert lumeo == pytest.approx(contribution)


def test_scope_is_validated(model):
    s = M.Scope.from_store({"year": 1999, "cutoff": 99, "basis": "x", "scenario": "y",
                            "baseline": "z", "functions": ["Nope"]}, model)
    assert s.year == 2026 and s.cutoff == 10 and s.basis == "YTD"
    assert s.scenario == "Actual" and s.baseline == "Budget" and s.functions == ()


def test_function_filter_scopes_rows(model):
    res = M.resolve(model, M.Scope(2026, 10, functions=("R&D",)))
    assert set(res.prim["function"]) == {"R&D"}
    assert not res.product_pl_in_scope


def test_launch_ramp_attainment(model):
    piv, s = M.ramp(model, "P04")      # Lumeo
    assert s["months_live"] == 8
    assert s["ltd_attain"] == pytest.approx(s["ltd_actual"] / s["ltd_plan"])
    assert 0 < s["ltd_attain"] < 1


def test_headcount_variance_sign(model):
    res = M.resolve(model, M.Scope(2026, 10))
    cs = M.cc_summary(res, model.dim_cost_center)
    assert (cs.fte_var == cs.fte - cs.fte_b).all()
    assert (cs["var"] == cs.spend_b - cs.spend).all()      # positive = favourable


def test_exports_are_complete(model):
    res = M.resolve(model, M.Scope(2026, 10))
    detail = M.detail_export(model, res)
    assert len(detail) == len(res.prim) + len(res.base)
    pnl = M.pnl_export(res)
    assert pnl.iloc[-1]["line"] == "Operating profit"
