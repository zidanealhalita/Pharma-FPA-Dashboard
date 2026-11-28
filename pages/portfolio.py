"""Product portfolio: brand and therapy-area performance, plus launch ramp-up against plan."""
from __future__ import annotations

import dash
from dash import Input, Output, callback, dcc, html

from fpa import charts, fmt, measures as M, ui
from fpa.context import MODEL, ctx

dash.register_page(__name__, path="/portfolio", name="Product portfolio",
                   title="Product portfolio · Pharma FP&A", order=2)

_prod = MODEL.dim_product
_ramp_brands = _prod[_prod.lifecycle.isin(["Launch", "Growth"])].copy()
_ramp_brands = _ramp_brands.sort_values("launch_date", ascending=False)
RAMP_OPTIONS = [{"label": f"{r.brand} · {r.lifecycle}, launched {r.launch_date:%b %Y}", "value": r.product_id}
                for r in _ramp_brands.itertuples()]
RAMP_DEFAULT = (_prod[_prod.lifecycle == "Launch"].product_id.iloc[0]
                if (_prod.lifecycle == "Launch").any() else RAMP_OPTIONS[0]["value"])

layout = html.Div(
    [
        html.Div(id="pf-gate"),
        html.Div(
            [
                ui.panel("Net sales by therapy area", "Selected view against the baseline, IDR bn. Label = variance %.",
                         ui.graph("pf-therapy"), className="span-6"),
                ui.panel("Net sales variance by brand", "IDR bn against the baseline. Label = variance (variance %).",
                         ui.graph("pf-brand-var"), className="span-6"),
            ],
            className="grid"),
        ui.panel("Brand scorecard",
                 "Net sales and gross margin by brand. Product P&L carries revenue and COGS only; opex is not "
                 "allocated to brands. Sorted with the largest miss first.",
                 html.Div(id="pf-table")),
        ui.panel(
            "Launch ramp-up against plan",
            "Net sales by month since launch, actual against the budget plan. Shows the full life to date and does "
            "not follow the period filter.",
            [html.Div([dcc.Dropdown(id="pf-brand", options=RAMP_OPTIONS, value=RAMP_DEFAULT, clearable=False,
                                    searchable=False, className="dd dd--ramp")], className="toolbar toolbar--tight"),
             html.Div(id="pf-ramp-kpis", className="strip strip--tight"),
             ui.graph("pf-ramp")]),
    ])

_GATE = ("The Function filter excludes Product P&L, which carries revenue and COGS. "
         "Add Product P&L to the Function filter to see brand performance.")


@callback(Output("pf-gate", "children"), Output("pf-therapy", "figure"), Output("pf-brand-var", "figure"),
          Output("pf-table", "children"), Input("flt", "data"))
def render(flt):
    scope, res = ctx(flt)
    if not res.product_pl_in_scope:
        e = charts.empty_fig("Product P&L is outside the Function filter.", 300)
        return ui.notice(_GATE, "warn"), e, e, ui.empty_state("No brand data", _GATE)
    if not res.has_base:
        msg = res.notes[0]
        e = charts.empty_fig(msg, 300)
        return ui.notice(msg, "warn"), e, e, ui.empty_state("No comparison data", msg)

    brands = M.brand_table(res.prim, res.base, MODEL.dim_product)
    if brands.empty:
        e = charts.empty_fig("No product lines in the current selection.", 300)
        return None, e, e, ui.empty_state("No brand data", "No product lines in the current selection.")
    therapy = M.therapy_table(brands)

    srt = brands.sort_values("ns_var")
    rows, classes = [], []
    for r in srt.itertuples():
        st = M.status(r.ns, r.ns_b)
        rows.append([html.Strong(r.brand), r.therapy_area, r.lifecycle, fmt.bn(r.ns), fmt.bn(r.ns_b),
                     fmt.sbn(r.ns_var), fmt.spct(r.ns_var_pct), ui.capsule(st), fmt.pct(r.gm_pct),
                     fmt.pp(r.gm_pp) if r.gm_pp == r.gm_pp else "–", fmt.sbn(r.gm_var)])
        classes.append("")
    tot = brands[["ns", "ns_b", "gm", "gm_b"]].sum()
    st = M.status(tot.ns, tot.ns_b)
    gm_pct, gm_pct_b = (tot.gm / tot.ns if tot.ns else float("nan")), (tot.gm_b / tot.ns_b if tot.ns_b else float("nan"))
    rows.append([html.Strong("Portfolio"), "", "", html.Strong(fmt.bn(tot.ns)), html.Strong(fmt.bn(tot.ns_b)),
                 html.Strong(fmt.sbn(tot.ns - tot.ns_b)), html.Strong(fmt.spct(M.var_pct(tot.ns, tot.ns_b))),
                 ui.capsule(st), html.Strong(fmt.pct(gm_pct)), html.Strong(fmt.pp(gm_pct - gm_pct_b)),
                 html.Strong(fmt.sbn(tot.gm - tot.gm_b))])
    classes.append("tbl__total")
    table = ui.table(["Brand", "Therapy area", "Lifecycle", "Net sales", "Baseline", "Variance", "Var %", "Status",
                      "GM %", "GM % vs baseline", "GM variance"], rows, num_cols=[3, 4, 5, 6, 8, 9, 10],
                     row_classes=classes)
    return (None, charts.therapy_fig(therapy, res.base_label, res.prim_label),
            charts.brand_var_fig(brands), [html.Div(table), html.P("Net sales, baseline and GM variance in IDR bn.",
                                                                    className="tbl__foot")])


def _mini(label: str, value: str, sub=None) -> html.Div:
    return html.Div([html.Span(label, className="stat__label"), html.Strong(value, className="stat__value"), sub],
                    className="stat")


@callback(Output("pf-ramp-kpis", "children"), Output("pf-ramp", "figure"),
          Input("flt", "data"), Input("pf-brand", "value"))
def ramp(flt, product_id):
    scope, res = ctx(flt)
    if not res.product_pl_in_scope:
        return [], charts.empty_fig("Product P&L is outside the Function filter.", 300)
    piv, s = M.ramp(MODEL, product_id)
    brand = MODEL.dim_product.set_index("product_id").loc[product_id, "brand"]
    if not len(piv) or s["months_live"] == 0:
        return [], charts.empty_fig(f"No actuals yet for {brand}.", 300)

    def att_status(x: float) -> str:
        return "na" if x != x else ("inline" if abs(x - 1) < M.MATERIALITY else ("fav" if x > 1 else "unfav"))

    gap = s["fy_outlook"] - s["fy_plan"]
    kpis = [
        _mini("Months since launch", str(s["months_live"]),
              html.Span(f"Launched {s['launch']:%b %Y}", className="stat__sub")),
        _mini("Life to date vs plan", fmt.pct(s["ltd_attain"], 0),
              ui.capsule(att_status(s["ltd_attain"]), f"{fmt.sbn(s['ltd_actual'] - s['ltd_plan'])} bn")),
        _mini(f"Latest month ({s['last_period']:%b %Y}) vs plan", fmt.pct(s["last_attain"], 0),
              ui.capsule(att_status(s["last_attain"]))),
        _mini(f"FY{s['fy_year']} outlook vs plan", fmt.pct(s["fy_attain"], 0),
              ui.capsule(att_status(s["fy_attain"]), f"{fmt.sbn(gap)} bn")),
    ]
    return kpis, charts.ramp_fig(piv, brand)
