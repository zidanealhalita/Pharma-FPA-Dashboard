"""KPI and variance measures. Pure functions over pandas, no Dash imports.

Sign convention (see docs/business_rules.md)
--------------------------------------------
* Amounts keep the sign they have in the ledger: revenue is positive, rebates,
  COGS and opex are negative. Operating profit is therefore a plain sum.
* Variance = scenario - comparator, always on the signed amounts. A positive
  variance is favourable and a negative one is unfavourable, for revenue and
  for cost lines alike (spending 105 against a budget of 100 is -105 - -100 = -5).
* Headcount is the one exception: more FTE than planned costs more, so
  FTE variance = actual - comparator and a positive value is unfavourable.
"""
from __future__ import annotations

import calendar
import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .data import CORP_ID, PRODUCT_PL_FUNCTION, Model

MATERIALITY = 0.01          # |variance %| below this is shown as "in line"
SECTIONS = ["Gross Sales", "Rebates & Discounts", "COGS", "Opex"]
KPI_LABELS = {
    "net_sales": "Net sales",
    "gross_margin": "Gross margin",
    "opex": "Opex",
    "op": "Operating profit",
    "gm_pct": "Gross margin %",
    "op_pct": "Operating margin %",
}


# --------------------------------------------------------------------------- scope
@dataclass(frozen=True)
class Scope:
    """The global filter selection."""
    year: int
    cutoff: int = 12
    basis: str = "YTD"            # "YTD" or "MTD"
    scenario: str = "Actual"      # "Actual" or "Outlook"
    baseline: str = "Budget"      # "Budget" or "PY"
    functions: tuple[str, ...] = ()   # empty = all

    @classmethod
    def from_store(cls, data: dict | None, model: Model) -> "Scope":
        d = data or {}
        years = model.years
        year = d.get("year") if d.get("year") in years else years[-1]
        la = model.last_actual.get(year, 12)
        cutoff = int(d.get("cutoff") or la)
        cutoff = max(1, min(cutoff, la))
        basis = d.get("basis") if d.get("basis") in ("YTD", "MTD") else "YTD"
        scenario = d.get("scenario") if d.get("scenario") in ("Actual", "Outlook") else "Actual"
        baseline = d.get("baseline") if d.get("baseline") in ("Budget", "PY") else "Budget"
        fn = tuple(f for f in (d.get("functions") or []) if f in model.functions)
        if len(fn) == len(model.functions):
            fn = ()
        return cls(year, cutoff, basis, scenario, baseline, fn)

    @property
    def function_text(self) -> str:
        return "all functions" if not self.functions else ", ".join(self.functions)


@dataclass
class Resolved:
    """A scope turned into concrete data frames and labels."""
    scope: Scope
    months: list[int]
    last_actual: int
    prim: pd.DataFrame
    base: pd.DataFrame
    has_base: bool
    prim_label: str
    base_label: str
    hc_prim: pd.DataFrame
    hc_base: pd.DataFrame
    fte_months: list[int]
    notes: list[str] = field(default_factory=list)

    @property
    def product_pl_in_scope(self) -> bool:
        fn = self.scope.functions
        return (not fn) or (PRODUCT_PL_FUNCTION in fn)


def mname(m: int) -> str:
    return calendar.month_abbr[m]


def _scoped(df: pd.DataFrame, functions: tuple[str, ...]) -> pd.DataFrame:
    return df[df["function"].isin(functions)] if functions else df


def get_view(model: Model, view: str, year: int, months: list[int],
             functions: tuple[str, ...] = ()) -> pd.DataFrame:
    """Rows of one analytical view.

    Actual / Budget / Forecast : that scenario, that year, those months.
    Outlook : Actual for closed months, Forecast for open months.
    PY      : Actual of the previous year, same months.
    """
    fin = _scoped(model.fin, functions)
    la = model.last_actual.get(year, 0)
    in_months = fin["month_num"].isin(months)
    if view in ("Actual", "Budget", "Forecast"):
        return fin[(fin.scenario == view) & (fin.fiscal_year == year) & in_months]
    if view == "Outlook":
        act = fin[(fin.scenario == "Actual") & (fin.fiscal_year == year) & in_months & (fin.month_num <= la)]
        fc = fin[(fin.scenario == "Forecast") & (fin.fiscal_year == year) & in_months & (fin.month_num > la)]
        return pd.concat([act, fc])
    if view == "PY":
        return fin[(fin.scenario == "Actual") & (fin.fiscal_year == year - 1) & in_months]
    raise ValueError(f"Unknown view: {view}")


def get_headcount(model: Model, view: str, year: int, months: list[int],
                  functions: tuple[str, ...] = ()) -> pd.DataFrame:
    hc = _scoped(model.hc, functions)
    in_months = hc["month_num"].isin(months)
    if view == "PY":
        return hc[(hc.scenario == "Actual") & (hc.period.dt.year == year - 1) & in_months]
    return hc[(hc.scenario == view) & (hc.period.dt.year == year) & in_months]


def resolve(model: Model, scope: Scope) -> Resolved:
    la = model.last_actual[scope.year]
    if scope.scenario == "Outlook":
        months = list(range(1, 13))
        prim_view = "Outlook"
    else:
        months = list(range(1, scope.cutoff + 1)) if scope.basis == "YTD" else [scope.cutoff]
        prim_view = "Actual"
    fte_months = [m for m in months if m <= la]
    fn = scope.functions

    prim = get_view(model, prim_view, scope.year, months, fn)
    base_view = "Budget" if scope.baseline == "Budget" else "PY"
    base = get_view(model, base_view, scope.year, months, fn)
    has_base = len(base) > 0

    span = f"{mname(months[0])}–{mname(months[-1])}" if len(months) > 1 else mname(months[0])
    if scope.scenario == "Outlook":
        prim_label = f"FY{scope.year} outlook"
        base_label = f"FY{scope.year} budget" if scope.baseline == "Budget" else f"FY{scope.year - 1} actual"
        if la >= 12:
            prim_label = f"FY{scope.year} actual"
    else:
        tag = "YTD" if scope.basis == "YTD" else "month"
        prim_label = f"Actual {tag} {mname(scope.cutoff)} {scope.year}"
        base_label = (f"Budget {span}" if scope.baseline == "Budget"
                      else f"Prior year {span} {scope.year - 1}")

    hc_prim = get_headcount(model, "Actual", scope.year, fte_months, fn)
    hc_base = get_headcount(model, "Budget" if scope.baseline == "Budget" else "PY",
                            scope.year, fte_months, fn)

    notes: list[str] = []
    if not has_base:
        notes.append(f"No {'prior-year' if scope.baseline == 'PY' else 'budget'} data for FY{scope.year}. "
                     "Switch the comparison to Budget." if scope.baseline == "PY"
                     else f"No budget data for FY{scope.year}.")
    if scope.scenario == "Outlook" and la < 12:
        notes.append(f"Outlook = Actual {mname(1)}–{mname(la)} + Forecast {mname(la + 1)}–{mname(12)}.")
    return Resolved(scope, months, la, prim, base, has_base, prim_label, base_label,
                    hc_prim, hc_base, fte_months, notes)


# --------------------------------------------------------------------------- KPIs
def kpis(df: pd.DataFrame) -> dict[str, float]:
    s = df.groupby("pl_section")["amount_mn"].sum() if len(df) else pd.Series(dtype=float)

    def g(k: str) -> float:
        return float(s.get(k, 0.0))

    gs, rb, cg, ox = g("Gross Sales"), g("Rebates & Discounts"), g("COGS"), g("Opex")
    ns = gs + rb
    gm = ns + cg
    op = gm + ox
    return {
        "gross_sales": gs, "rebates": rb, "net_sales": ns, "cogs": cg,
        "gross_margin": gm, "opex": ox, "op": op,
        "gm_pct": gm / ns if ns else math.nan,
        "op_pct": op / ns if ns else math.nan,
        "opex_pct": -ox / ns if ns else math.nan,
    }


def var(a: float, b: float) -> float:
    """Signed variance: positive = favourable (see module docstring)."""
    return a - b


def var_pct(a: float, b: float) -> float:
    return (a - b) / abs(b) if b else math.nan


def status(a: float, b: float, materiality: float = MATERIALITY) -> str:
    """'fav', 'unfav' or 'inline' for a signed-amount comparison."""
    if b is None or a is None or (isinstance(b, float) and math.isnan(b)):
        return "na"
    d = a - b
    if d == 0:
        return "inline"
    p = var_pct(a, b)
    if not math.isnan(p) and abs(p) < materiality:
        return "inline"
    return "fav" if d > 0 else "unfav"


def monthly_kpis(df: pd.DataFrame) -> pd.DataFrame:
    """KPI per month (rows 1..12). Months with no rows are NaN."""
    base = pd.DataFrame(index=range(1, 13), columns=SECTIONS, dtype=float)
    if len(df):
        piv = df.pivot_table(index="month_num", columns="pl_section", values="amount_mn", aggfunc="sum")
        base = base.copy()
        for c in piv.columns:
            if c in base.columns:
                base.loc[piv.index, c] = piv[c]
    has = base.notna().any(axis=1)
    f = base.fillna(0.0)
    out = pd.DataFrame(index=base.index)
    out["net_sales"] = f["Gross Sales"] + f["Rebates & Discounts"]
    out["gross_margin"] = out["net_sales"] + f["COGS"]
    out["opex"] = f["Opex"]
    out["op"] = out["gross_margin"] + out["opex"]
    out["gm_pct"] = out["gross_margin"] / out["net_sales"].replace(0, np.nan)
    out["op_pct"] = out["op"] / out["net_sales"].replace(0, np.nan)
    out.loc[~has] = np.nan
    return out


# --------------------------------------------------------------------------- P&L table
def pnl_table(prim: pd.DataFrame, base: pd.DataFrame) -> pd.DataFrame:
    """Full P&L: line, kind, primary, baseline, variance, variance %."""
    def by_account(df: pd.DataFrame) -> pd.Series:
        return df.groupby("gl_account")["amount_mn"].sum() if len(df) else pd.Series(dtype=float)

    pa, ba = by_account(prim), by_account(base)
    names = (pd.concat([prim, base])[["gl_account", "account_name", "pl_section", "display_order"]]
             .drop_duplicates("gl_account").sort_values("display_order"))
    rows: list[dict] = []

    def add(line: str, kind: str, a: float, b: float) -> None:
        rows.append({"line": line, "kind": kind, "primary": a, "baseline": b,
                     "variance": var(a, b), "variance_pct": var_pct(a, b)})

    def section(sec: str) -> tuple[float, float]:
        a = b = 0.0
        for _, r in names[names.pl_section == sec].iterrows():
            va, vb = float(pa.get(r.gl_account, 0.0)), float(ba.get(r.gl_account, 0.0))
            add(r.account_name, "line", va, vb)
            a, b = a + va, b + vb
        return a, b

    gs = section("Gross Sales")
    rb = section("Rebates & Discounts")
    add("Net sales", "subtotal", gs[0] + rb[0], gs[1] + rb[1])
    cg = section("COGS")
    add("Gross margin", "subtotal", gs[0] + rb[0] + cg[0], gs[1] + rb[1] + cg[1])
    ox = section("Opex")
    add("Total opex", "subtotal", ox[0], ox[1])
    add("Operating profit", "total", gs[0] + rb[0] + cg[0] + ox[0], gs[1] + rb[1] + cg[1] + ox[1])
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- bridge
def bridge(prim: pd.DataFrame, base: pd.DataFrame, dim_product: pd.DataFrame,
           flexed: bool = True) -> tuple[pd.DataFrame, dict]:
    """Operating-profit bridge from baseline to primary.

    Steps: volume (or gross sales) per product, rebates, COGS, opex per function.

    flexed=True  : "volume" is the gross-sales change valued at the baseline
                   contribution margin (1 + rebate rate + COGS rate). Rebate and
                   COGS steps then show pure rate effects.
    flexed=False : as reported. Volume is the raw gross-sales change; rebates and
                   COGS steps are the raw line variances.

    Both views sum exactly to the operating-profit variance.
    """
    brand = dim_product.set_index("product_id")["brand"].to_dict()
    ta = dim_product.set_index("product_id")["therapy_area"].to_dict()

    def by_product(df: pd.DataFrame) -> pd.DataFrame:
        d = df[df.product_id != CORP_ID]
        if not len(d):
            return pd.DataFrame(columns=["Gross Sales", "Rebates & Discounts", "COGS"], dtype=float)
        p = d.pivot_table(index="product_id", columns="pl_section", values="amount_mn", aggfunc="sum")
        for c in ("Gross Sales", "Rebates & Discounts", "COGS"):
            if c not in p:
                p[c] = 0.0
        return p[["Gross Sales", "Rebates & Discounts", "COGS"]].fillna(0.0)

    P, B = by_product(prim), by_product(base)
    ids = sorted(set(P.index) | set(B.index))
    P, B = P.reindex(ids, fill_value=0.0), B.reindex(ids, fill_value=0.0)

    steps: list[dict] = []
    rebate_effect = cogs_effect = 0.0
    for pid in ids:
        gs_a, rb_a, cg_a = P.loc[pid]
        gs_b, rb_b, cg_b = B.loc[pid]
        if flexed:
            r_a = rb_a / gs_a if gs_a else 0.0
            c_a = cg_a / gs_a if gs_a else 0.0
            # No baseline sales (e.g. a launch): use the actual rates, so the whole
            # contribution is volume and the rate effects are zero.
            r_b = rb_b / gs_b if gs_b else r_a
            c_b = cg_b / gs_b if gs_b else c_a
            vol = (gs_a - gs_b) * (1 + r_b + c_b)
            rebate_effect += gs_a * (r_a - r_b)
            cogs_effect += gs_a * (c_a - c_b)
            label = f"Volume · {brand[pid]}"
        else:
            vol = gs_a - gs_b
            rebate_effect += rb_a - rb_b
            cogs_effect += cg_a - cg_b
            label = f"Sales · {brand[pid]}"
        steps.append({"step": label, "driver": "Volume" if flexed else "Sales",
                      "value": vol, "detail": f"{brand[pid]} ({ta[pid]})"})

    steps.append({"step": "Rebate rate" if flexed else "Rebates & discounts", "driver": "Rebates",
                  "value": rebate_effect, "detail": "Rebates & discounts"})
    steps.append({"step": "COGS rate" if flexed else "COGS", "driver": "COGS",
                  "value": cogs_effect, "detail": "Materials, manufacturing & freight"})

    ox_p = prim[prim.pl_section == "Opex"].groupby("function")["amount_mn"].sum()
    ox_b = base[base.pl_section == "Opex"].groupby("function")["amount_mn"].sum()
    for fn in sorted(set(ox_p.index) | set(ox_b.index)):
        steps.append({"step": f"Opex · {fn}", "driver": "Opex",
                      "value": float(ox_p.get(fn, 0.0) - ox_b.get(fn, 0.0)), "detail": f"{fn} cost centres"})

    start, end = kpis(base)["op"], kpis(prim)["op"]
    residual = (end - start) - sum(s["value"] for s in steps)
    if abs(residual) > 0.5:
        steps.append({"step": "Other", "driver": "Other", "value": residual, "detail": "Unallocated difference"})
        residual = 0.0
    steps = [s for s in steps if abs(s["value"]) > 1e-9]
    df = pd.DataFrame(steps)
    return df, {"start": start, "end": end, "residual": residual}


def top_drivers(steps: pd.DataFrame, n: int = 3) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Largest unfavourable and favourable steps."""
    if not len(steps):
        return steps, steps
    unfav = steps[steps.value < 0].nsmallest(n, "value")
    fav = steps[steps.value > 0].nlargest(n, "value")
    return unfav, fav


# --------------------------------------------------------------------------- portfolio
def _product_pl(df: pd.DataFrame) -> pd.DataFrame:
    d = df[df.product_id != CORP_ID]
    if not len(d):
        return pd.DataFrame(columns=["Gross Sales", "Rebates & Discounts", "COGS", "net_sales", "gm"])
    p = d.pivot_table(index="product_id", columns="pl_section", values="amount_mn", aggfunc="sum").fillna(0.0)
    for c in ("Gross Sales", "Rebates & Discounts", "COGS"):
        if c not in p:
            p[c] = 0.0
    p["net_sales"] = p["Gross Sales"] + p["Rebates & Discounts"]
    p["gm"] = p["net_sales"] + p["COGS"]
    return p


def brand_table(prim: pd.DataFrame, base: pd.DataFrame, dim_product: pd.DataFrame) -> pd.DataFrame:
    P, B = _product_pl(prim), _product_pl(base)
    prod = dim_product[dim_product.product_id != CORP_ID].set_index("product_id")
    out = prod[["brand", "therapy_area", "lifecycle", "launch_date"]].copy()
    out["ns"] = P["net_sales"].reindex(out.index).fillna(0.0)
    out["ns_b"] = B["net_sales"].reindex(out.index).fillna(0.0)
    out["gm"] = P["gm"].reindex(out.index).fillna(0.0)
    out["gm_b"] = B["gm"].reindex(out.index).fillna(0.0)
    out["ns_var"] = out.ns - out.ns_b
    out["ns_var_pct"] = [var_pct(a, b) for a, b in zip(out.ns, out.ns_b)]
    out["gm_var"] = out.gm - out.gm_b
    out["gm_pct"] = out.gm / out.ns.replace(0, np.nan)
    out["gm_pct_b"] = out.gm_b / out.ns_b.replace(0, np.nan)
    out["gm_pp"] = out.gm_pct - out.gm_pct_b
    out = out[(out.ns != 0) | (out.ns_b != 0)]
    return out.reset_index()


def therapy_table(brands: pd.DataFrame) -> pd.DataFrame:
    t = brands.groupby("therapy_area")[["ns", "ns_b", "gm", "gm_b"]].sum()
    t["ns_var"] = t.ns - t.ns_b
    t["ns_var_pct"] = [var_pct(a, b) for a, b in zip(t.ns, t.ns_b)]
    t["gm_var"] = t.gm - t.gm_b
    return t.sort_values("ns", ascending=False).reset_index()


def ramp(model: Model, product_id: str) -> tuple[pd.DataFrame, dict]:
    """Net sales of one brand by month since launch: Actual vs Budget (plan) vs Forecast."""
    fin = model.fin
    d = fin[(fin.product_id == product_id) & fin.pl_section.isin(["Gross Sales", "Rebates & Discounts"])]
    piv = d.pivot_table(index="period", columns="scenario", values="amount_mn", aggfunc="sum")
    for c in ("Actual", "Budget", "Forecast"):
        if c not in piv:
            piv[c] = np.nan
    launch = model.dim_product.set_index("product_id").loc[product_id, "launch_date"]
    piv = piv.reset_index().sort_values("period")
    piv["m"] = (piv.period.dt.year - launch.year) * 12 + (piv.period.dt.month - launch.month) + 1
    piv = piv[piv.m >= 1].reset_index(drop=True)

    closed = piv[piv.Actual.notna()]
    ltd_a, ltd_b = float(closed.Actual.sum()), float(closed.Budget.sum())
    last = closed.iloc[-1] if len(closed) else None
    cur_year = int(last.period.year) if last is not None else None
    fy = piv[piv.period.dt.year == cur_year] if cur_year else piv.iloc[0:0]
    outlook = float(fy.Actual.fillna(fy.Forecast).sum()) if len(fy) else 0.0
    fy_plan = float(fy.Budget.sum()) if len(fy) else 0.0
    summary = {
        "launch": launch, "months_live": int(last.m) if last is not None else 0,
        "ltd_actual": ltd_a, "ltd_plan": ltd_b,
        "ltd_attain": ltd_a / ltd_b if ltd_b else math.nan,
        "last_attain": float(last.Actual / last.Budget) if last is not None and last.Budget else math.nan,
        "fy_year": cur_year, "fy_outlook": outlook, "fy_plan": fy_plan,
        "fy_attain": outlook / fy_plan if fy_plan else math.nan,
        "last_period": last.period if last is not None else None,
    }
    return piv, summary


# --------------------------------------------------------------------------- cost centres
def cc_heat(prim: pd.DataFrame, base: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Variance matrix: cost centre x GL account, opex only. Signed, positive = favourable."""
    op, ob = prim[prim.pl_section == "Opex"], base[base.pl_section == "Opex"]

    def pv(df: pd.DataFrame) -> pd.DataFrame:
        if not len(df):
            return pd.DataFrame(dtype=float)
        return df.pivot_table(index="cost_center_id", columns="gl_account", values="amount_mn", aggfunc="sum")

    P, B = pv(op), pv(ob)
    idx = sorted(set(P.index) | set(B.index))
    cols = sorted(set(P.columns) | set(B.columns))
    P, B = P.reindex(index=idx, columns=cols), B.reindex(index=idx, columns=cols)
    present = P.notna() | B.notna()
    v = (P.fillna(0.0) - B.fillna(0.0)).where(present)
    pct = (v / B.abs().replace(0, np.nan)).where(present)
    return {"var": v, "pct": pct, "prim": P, "base": B}


def fte_avg(hc: pd.DataFrame) -> pd.Series:
    return hc.groupby("cost_center_id")["fte"].mean() if len(hc) else pd.Series(dtype=float)


def fte_last(hc: pd.DataFrame) -> pd.Series:
    if not len(hc):
        return pd.Series(dtype=float)
    last = hc[hc.period == hc.period.max()]
    return last.groupby("cost_center_id")["fte"].sum()


def cc_summary(res: Resolved, dim_cc: pd.DataFrame) -> pd.DataFrame:
    """One row per opex cost centre: spend vs baseline and FTE vs baseline."""
    op = res.prim[res.prim.pl_section == "Opex"].groupby("cost_center_id")["amount_mn"].sum()
    ob = res.base[res.base.pl_section == "Opex"].groupby("cost_center_id")["amount_mn"].sum()
    ids = sorted(set(op.index) | set(ob.index))
    cc = dim_cc.set_index("cost_center_id")
    out = pd.DataFrame(index=ids)
    out["name"] = cc.loc[ids, "cost_center_name"]
    out["function"] = cc.loc[ids, "function"]
    out["owner"] = cc.loc[ids, "owner_role"]
    out["spend"] = -op.reindex(ids).fillna(0.0)          # shown as positive spend
    out["spend_b"] = -ob.reindex(ids).fillna(0.0)
    out["var"] = out.spend_b - out.spend                  # positive = favourable
    out["var_pct"] = [var_pct(-a, -b) for a, b in zip(out.spend, out.spend_b)]
    out["fte"] = fte_avg(res.hc_prim).reindex(ids)
    out["fte_b"] = fte_avg(res.hc_base).reindex(ids)
    out["fte_var"] = out.fte - out.fte_b                  # positive = more FTE than baseline
    out["fte_last"] = fte_last(res.hc_prim).reindex(ids)
    out["fte_last_b"] = fte_last(res.hc_base).reindex(ids)
    out["spend_per_fte"] = out.spend / out.fte.replace(0, np.nan)
    return out.reset_index(names="cost_center_id")


def cell_series(model: Model, scope: Scope, cc: str, gl: int) -> pd.DataFrame:
    """Monthly spend for one cost centre x account, all months of the year (positive = spend)."""
    fin = model.fin
    d = fin[(fin.cost_center_id == cc) & (fin.gl_account == gl)]
    la = model.last_actual[scope.year]
    out = pd.DataFrame(index=range(1, 13))
    y = d[d.fiscal_year == scope.year]
    out["Actual"] = y[(y.scenario == "Actual")].groupby("month_num")["amount_mn"].sum().mul(-1)
    out["Budget"] = y[(y.scenario == "Budget")].groupby("month_num")["amount_mn"].sum().mul(-1)
    out["Forecast"] = y[(y.scenario == "Forecast")].groupby("month_num")["amount_mn"].sum().mul(-1)
    py = d[(d.fiscal_year == scope.year - 1) & (d.scenario == "Actual")]
    out["PY"] = py.groupby("month_num")["amount_mn"].sum().mul(-1)
    out.attrs["last_actual"] = la
    return out


def fte_monthly(model: Model, scope: Scope) -> pd.DataFrame:
    """Total FTE by month for the selected year: Actual, Budget, PY."""
    hc = _scoped(model.hc, scope.functions)
    out = pd.DataFrame(index=range(1, 13))
    for name, scen, yr in (("Actual", "Actual", scope.year), ("Budget", "Budget", scope.year),
                           ("PY", "Actual", scope.year - 1)):
        d = hc[(hc.scenario == scen) & (hc.period.dt.year == yr)]
        out[name] = d.groupby("month_num")["fte"].sum()
    return out


# --------------------------------------------------------------------------- exports
def detail_export(model: Model, res: Resolved) -> pd.DataFrame:
    """Row-level extract behind the current view, one row per fact line."""
    prim = res.prim.assign(view=res.prim_label)
    base = res.base.assign(view=res.base_label)
    cols = ["view", "scenario", "period", "fiscal_year", "month_num", "product_id", "brand", "therapy_area",
            "cost_center_id", "cost_center_name", "function", "gl_account", "account_name", "pl_section",
            "amount_mn"]
    out = pd.concat([prim, base])[cols].rename(columns={"amount_mn": "amount_idr_mn"})
    out["period"] = out["period"].dt.strftime("%Y-%m-%d")
    return out.sort_values(["view", "period", "gl_account", "product_id", "cost_center_id"]).reset_index(drop=True)


def pnl_export(res: Resolved) -> pd.DataFrame:
    t = pnl_table(res.prim, res.base)
    t = t.rename(columns={"primary": res.prim_label, "baseline": res.base_label,
                          "variance": "variance_idr_mn (+ = favourable)", "variance_pct": "variance_pct"})
    money = [c for c in t.columns if c not in ("line", "kind", "variance_pct")]
    t[money] = t[money].round(2)
    t["variance_pct"] = t["variance_pct"].round(4)
    return t
