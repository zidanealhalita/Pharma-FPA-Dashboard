"""Star-schema data layer.

Loads the five source CSVs, builds the dimensional model

    dim_date  dim_scenario  dim_product  dim_account  dim_cost_center
                 \\             |              |            /
                  fact_financials          fact_headcount

and runs data-quality checks at load time. Everything is held in memory
(a few thousand rows), so no database is required.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Opex lines are booked on a cost centre but not on a product. The source data
# uses the key "CORP" for them, which has no row in dim_product, so the model
# adds a synthetic member to keep referential integrity.
CORP_ID = "CORP"
PRODUCT_PL_CC = "CC0000"          # cost centre that carries revenue and COGS
PRODUCT_PL_FUNCTION = "Product P&L"


@dataclass
class Model:
    dim_date: pd.DataFrame
    dim_scenario: pd.DataFrame
    dim_product: pd.DataFrame
    dim_account: pd.DataFrame
    dim_cost_center: pd.DataFrame
    fact_financials: pd.DataFrame
    fact_headcount: pd.DataFrame
    fin: pd.DataFrame                      # fact_financials joined to all dims
    hc: pd.DataFrame                       # fact_headcount joined to cost centre
    last_actual: dict[int, int] = field(default_factory=dict)   # year -> last closed month
    checks: pd.DataFrame = field(default_factory=pd.DataFrame)

    @property
    def years(self) -> list[int]:
        return sorted(self.last_actual)

    @property
    def functions(self) -> list[str]:
        order = [PRODUCT_PL_FUNCTION, "Commercial", "Medical", "R&D", "Operations", "G&A"]
        present = set(self.dim_cost_center["function"])
        return [f for f in order if f in present] + sorted(present - set(order))


def _read(name: str, **kw) -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / name, **kw)


def _build_dim_date(periods: pd.Series) -> pd.DataFrame:
    d = pd.DataFrame({"period": sorted(pd.to_datetime(periods).unique())})
    d["fiscal_year"] = d["period"].dt.year
    d["month_num"] = d["period"].dt.month
    d["month_name"] = d["month_num"].map(lambda m: calendar.month_abbr[m])
    d["quarter"] = "Q" + ((d["month_num"] - 1) // 3 + 1).astype(str)
    d["month_label"] = d["month_name"] + " " + d["fiscal_year"].astype(str)
    return d


def _build_dim_scenario() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "scenario": ["Actual", "Budget", "Forecast"],
            "scenario_type": ["Result", "Plan", "Projection"],
            "description": [
                "Closed months, booked in the GL",
                "Annual plan approved before the year starts",
                "Latest estimate for months not yet closed",
            ],
            "sort_order": [1, 2, 3],
        }
    )


def run_checks(fact: pd.DataFrame, hc: pd.DataFrame, dims: dict[str, pd.DataFrame],
               last_actual: dict[int, int]) -> pd.DataFrame:
    """Data-quality checks. Returns one row per check: check, status, detail."""
    rows: list[dict] = []

    def add(check: str, ok: bool, detail: str, severity: str = "FAIL") -> None:
        rows.append({"check": check, "status": "PASS" if ok else severity, "detail": detail})

    grain = ["period", "scenario", "product_id", "cost_center_id", "gl_account"]
    dups = int(fact.duplicated(grain).sum())
    add("Fact grain is unique", dups == 0,
        f"{dups} duplicate rows on (period, scenario, product, cost centre, account)")

    hc_dups = int(hc.duplicated(["period", "cost_center_id", "scenario"]).sum())
    add("Headcount grain is unique", hc_dups == 0, f"{hc_dups} duplicate rows")

    key_nulls = int(fact[grain + ["amount_idr_mn"]].isna().sum().sum())
    add("No nulls in keys or amounts", key_nulls == 0, f"{key_nulls} null cells")

    known_products = set(dims["dim_product"]["product_id"]) - {CORP_ID}
    orphan_p = set(fact["product_id"]) - known_products - {CORP_ID}
    add("Every product key exists in dim_product", not orphan_p,
        f"orphans: {sorted(orphan_p) or 'none'}")
    add("Synthetic key CORP added for opex lines", False,
        "Opex rows use product_id = CORP, which is not in the source dim_product; "
        "the model adds it as 'Corporate (opex)'", severity="WARN")

    orphan_cc = set(fact["cost_center_id"]) | set(hc["cost_center_id"])
    orphan_cc -= set(dims["dim_cost_center"]["cost_center_id"])
    add("Every cost centre key exists in dim_cost_center", not orphan_cc,
        f"orphans: {sorted(orphan_cc) or 'none'}")

    orphan_gl = set(fact["gl_account"]) - set(dims["dim_account"]["gl_account"])
    add("Every GL account exists in dim_account", not orphan_gl,
        f"orphans: {sorted(orphan_gl) or 'none'}")

    cal_bad = int(((fact["period"].dt.month != fact["month_num"]) |
                   (fact["period"].dt.year != fact["fiscal_year"])).sum())
    add("Fiscal calendar columns match period", cal_bad == 0,
        f"{cal_bad} rows where month_num / fiscal_year disagree with period")

    sec = fact["pl_section"]
    amt = fact["amount_idr_mn"]
    sign_bad = int(((sec == "Gross Sales") & (amt <= 0)).sum()
                   + ((sec != "Gross Sales") & (amt > 0)).sum())
    add("Sign convention holds (revenue +, deductions and costs -)", sign_bad == 0,
        f"{sign_bad} rows break the convention")

    for year, la in sorted(last_actual.items()):
        act_months = sorted(fact[(fact.scenario == "Actual") & (fact.fiscal_year == year)]["month_num"].unique())
        add(f"Actual months are contiguous from January ({year})",
            act_months == list(range(1, la + 1)),
            f"closed months: 1..{la}")
        bud_months = fact[(fact.scenario == "Budget") & (fact.fiscal_year == year)]["month_num"].nunique()
        add(f"Budget covers all 12 months ({year})", bud_months == 12, f"{bud_months} months found")

    fc = fact[fact.scenario == "Forecast"]
    if len(fc):
        fc_years = sorted(fc["fiscal_year"].unique())
        problems = []
        for y in fc_years:
            fm = set(fc[fc.fiscal_year == y]["month_num"])
            expected = set(range(last_actual.get(y, 0) + 1, 13))
            if fm != expected:
                problems.append(f"{y}: forecast months {sorted(fm)} vs expected {sorted(expected)}")
        add("Forecast covers exactly the open months", not problems, "; ".join(problems) or "ok")

        gaps = 0
        for y in fc_years:
            for m in sorted(set(fc[fc.fiscal_year == y]["month_num"])):
                kb = set(map(tuple, fact[(fact.scenario == "Budget") & (fact.fiscal_year == y) & (fact.month_num == m)]
                             [["product_id", "cost_center_id", "gl_account"]].values))
                kf = set(map(tuple, fc[(fc.fiscal_year == y) & (fc.month_num == m)]
                             [["product_id", "cost_center_id", "gl_account"]].values))
                gaps += len(kb ^ kf)
        add("Forecast lines match Budget lines (no missing or extra rows)", gaps == 0,
            f"{gaps} line mismatches; the Actual + Forecast outlook is complete" if gaps == 0
            else f"{gaps} line mismatches; the outlook may be incomplete")

    cc_with_hc = set(hc["cost_center_id"])
    opex_cc = set(fact[fact.pl_section == "Opex"]["cost_center_id"])
    missing_hc = sorted(opex_cc - cc_with_hc)
    add("Every opex cost centre has headcount", not missing_hc,
        f"missing: {missing_hc or 'none'}")
    add("FTE values are non-negative", bool((hc["fte"] >= 0).all()),
        f"min FTE = {hc['fte'].min():g}")

    return pd.DataFrame(rows)


@lru_cache(maxsize=1)
def get_model() -> Model:
    fact = _read("fact_financials.csv", parse_dates=["period"])
    hc = _read("fact_headcount.csv", parse_dates=["period"])
    dim_product = _read("dim_product.csv", parse_dates=["launch_date"])
    dim_account = _read("dim_account.csv")
    dim_cc = _read("dim_cost_center.csv")

    corp = pd.DataFrame([{"product_id": CORP_ID, "brand": "Corporate (opex)",
                          "therapy_area": "Corporate", "lifecycle": "n/a",
                          "launch_date": pd.NaT}])
    dim_product = pd.concat([dim_product, corp], ignore_index=True)

    dim_date = _build_dim_date(pd.concat([fact["period"], hc["period"]]))
    dim_scenario = _build_dim_scenario()

    fin = (fact.merge(dim_product, on="product_id", how="left")
               .merge(dim_account, on="gl_account", how="left")
               .merge(dim_cc, on="cost_center_id", how="left")
               .rename(columns={"amount_idr_mn": "amount_mn"}))
    hc_w = hc.merge(dim_cc, on="cost_center_id", how="left")
    hc_w["fiscal_year"] = hc_w["period"].dt.year
    hc_w["month_num"] = hc_w["period"].dt.month

    actual = fact[fact.scenario == "Actual"]
    last_actual = {int(y): int(g["month_num"].max()) for y, g in actual.groupby("fiscal_year")}

    check_input = fact.merge(dim_account[["gl_account", "pl_section"]], on="gl_account", how="left")
    checks = run_checks(check_input, hc,
                        {"dim_product": dim_product, "dim_cost_center": dim_cc, "dim_account": dim_account},
                        last_actual)

    return Model(dim_date, dim_scenario, dim_product, dim_account, dim_cc,
                 fact, hc, fin, hc_w, last_actual, checks)
