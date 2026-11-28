"""Cost centre drill-down: variance heatmap (cost centre x account) and headcount."""
from __future__ import annotations

import dash
import numpy as np
from dash import Input, Output, callback, html

from fpa import charts, fmt, measures as M, ui
from fpa.context import MODEL, ctx

dash.register_page(__name__, path="/cost-centers", name="Cost center drill-down",
                   title="Cost center drill-down · Pharma FP&A", order=3)

layout = html.Div(
    [
        html.Div(id="cc-gate"),
        ui.panel(
            "Opex variance: cost centre × account",
            "Green = favourable (spend below baseline), red = unfavourable. Click a cell to see its monthly trend. "
            "Blank cells have no booking.",
            [html.Div([ui.segmented("cc-metric", [("mn", "IDR million"), ("pct", "% of baseline")], "mn", "Show")],
                      className="toolbar toolbar--tight"),
             ui.graph("cc-heat")]),
        ui.panel("Monthly trend of the selected cell", None,
                 [html.Div(id="cc-cell-head", className="strip strip--tight"), ui.graph("cc-cell")]),
        html.Div(
            [
                ui.panel("Headcount by cost centre",
                         "Average FTE over the period against the baseline. Label = actual minus baseline. "
                         "Above baseline is unfavourable; below can mean vacancies.",
                         ui.graph("cc-fte"), className="span-6"),
                ui.panel("Total FTE by month", "Budget and prior-year lines run the full year.",
                         ui.graph("cc-fte-trend"), className="span-6"),
            ],
            className="grid"),
        ui.panel("Cost centre scorecard", "Spend in IDR million. Variance: positive = favourable.",
                 html.Div(id="cc-table")),
    ])


def _no_opex(res) -> bool:
    return not len(res.prim[res.prim.pl_section == "Opex"]) and not len(res.base[res.base.pl_section == "Opex"])


@callback(Output("cc-gate", "children"), Output("cc-heat", "figure"), Input("flt", "data"), Input("cc-metric", "value"))
def heat(flt, metric):
    scope, res = ctx(flt)
    if not res.has_base:
        return ui.notice(res.notes[0], "warn"), charts.empty_fig(res.notes[0], 300)
    if _no_opex(res):
        msg = "No opex lines in the current selection."
        return ui.notice(msg, "warn"), charts.empty_fig(msg, 300)
    h = M.cc_heat(res.prim, res.base)
    return None, charts.heat_fig(h, MODEL.dim_cost_center, MODEL.dim_account, metric)


def _selected_cell(flt, click):
    """Return (cost centre id, GL account) from a click, or the worst cell if nothing valid is clicked.

    Dash does not pass customdata for heatmap clicks, so the cell is recovered from the axis labels:
    y = "CC1001 · name", x = short account name.
    """
    scope, res = ctx(flt)
    v = M.cc_heat(res.prim, res.base)["var"]
    if v.empty:
        return None
    if click and click.get("points"):
        pt = click["points"][0]
        cc = str(pt.get("y", "")).split(" · ")[0]
        acc = MODEL.dim_account.set_index("gl_account")["account_name"]
        by_label = {charts.account_label(g, acc.loc[g]): int(g) for g in v.columns}
        gl = by_label.get(pt.get("x"))
        if cc in v.index and gl in v.columns and not np.isnan(v.loc[cc, gl]):
            return cc, gl
    stacked = v.stack()
    idx = stacked.idxmin()
    return idx[0], int(idx[1])


@callback(Output("cc-cell-head", "children"), Output("cc-cell", "figure"),
          Input("flt", "data"), Input("cc-heat", "clickData"))
def cell(flt, click):
    scope, res = ctx(flt)
    if not res.has_base or _no_opex(res):
        return [], charts.empty_fig("No opex lines in the current selection.", 300)
    sel = _selected_cell(flt, click)
    if sel is None:
        return [], charts.empty_fig("No opex lines in the current selection.", 300)
    cc, gl = sel
    cc_name = MODEL.dim_cost_center.set_index("cost_center_id").loc[cc, "cost_center_name"]
    acct = MODEL.dim_account.set_index("gl_account").loc[gl, "account_name"]
    h = M.cc_heat(res.prim, res.base)
    v, pc = float(h["var"].loc[cc, gl]), float(h["pct"].loc[cc, gl])
    p, b = -float(h["prim"].loc[cc, gl]), -float(h["base"].loc[cc, gl])
    head = [
        html.Div([html.Span("Cost centre", className="stat__label"), html.Strong(f"{cc} · {cc_name}", className="stat__value stat__value--s")], className="stat"),
        html.Div([html.Span("Account", className="stat__label"), html.Strong(f"{gl} · {acct}", className="stat__value stat__value--s")], className="stat"),
        html.Div([html.Span(res.prim_label, className="stat__label"), html.Strong(f"{fmt.num(p)} mn", className="stat__value stat__value--s"),
                  html.Span(f"{res.base_label}: {fmt.num(b)} mn", className="stat__sub")], className="stat"),
        html.Div([html.Span("Variance", className="stat__label"), html.Strong(f"{fmt.snum(v)} mn", className="stat__value stat__value--s"),
                  ui.capsule(M.status(-p, -b), fmt.spct(pc))], className="stat"),
    ]
    series = M.cell_series(MODEL, scope, cc, gl)
    return head, charts.cell_trend_fig(series, f"{cc} · {acct}")


@callback(Output("cc-fte", "figure"), Output("cc-fte-trend", "figure"), Output("cc-table", "children"),
          Input("flt", "data"))
def headcount_and_table(flt):
    scope, res = ctx(flt)
    if not res.has_base or _no_opex(res):
        msg = res.notes[0] if res.notes else "No opex lines in the current selection."
        return charts.empty_fig(msg, 300), charts.empty_fig(msg, 300), ui.empty_state("No data", msg)
    cs = M.cc_summary(res, MODEL.dim_cost_center)
    fte_fig = (charts.fte_fig(cs, "Budget" if scope.baseline == "Budget" else "Prior year")
               if cs.fte.notna().any() else charts.empty_fig("No headcount for this selection.", 300))
    fm = M.fte_monthly(MODEL, scope)
    trend = charts.fte_trend_fig(fm, scope.year) if fm.Actual.notna().any() else \
        charts.empty_fig("No headcount for this selection.", 300)

    rows = []
    for r in cs.itertuples():
        st = M.status(-r.spend, -r.spend_b)
        fte_cell = "–" if r.fte != r.fte else f"{r.fte:,.1f}"
        fte_b_cell = "–" if r.fte_b != r.fte_b else f"{r.fte_b:,.1f}"
        if r.fte_var != r.fte_var:
            fte_var = "–"
        else:
            fte_var = html.Span(f"{r.fte_var:+.1f}".replace("-", fmt.MINUS),
                                className="fte--over" if r.fte_var > 0.05 else ("fte--under" if r.fte_var < -0.05 else ""))
        rows.append([html.Strong(r.name), r.function, r.owner, fmt.num(r.spend), fmt.num(r.spend_b), fmt.snum(r.var),
                     fmt.spct(r.var_pct), ui.capsule(st), fte_cell, fte_b_cell, fte_var,
                     fmt.num(r.spend_per_fte) if r.spend_per_fte == r.spend_per_fte else "–"])
    tot_s, tot_b = cs.spend.sum(), cs.spend_b.sum()
    rows.append([html.Strong("Total"), "", "", html.Strong(fmt.num(tot_s)), html.Strong(fmt.num(tot_b)),
                 html.Strong(fmt.snum(tot_b - tot_s)), html.Strong(fmt.spct(M.var_pct(-tot_s, -tot_b))),
                 ui.capsule(M.status(-tot_s, -tot_b)), html.Strong(f"{cs.fte.sum():,.1f}"),
                 html.Strong(f"{cs.fte_b.sum():,.1f}"), html.Strong(f"{cs.fte.sum() - cs.fte_b.sum():+.1f}".replace("-", fmt.MINUS)),
                 ""])
    table = ui.table(["Cost centre", "Function", "Owner", "Spend", "Baseline", "Variance", "Var %", "Status",
                      "Avg FTE", "Baseline FTE", "FTE var", "Spend per FTE"], rows,
                     num_cols=[3, 4, 5, 6, 8, 9, 10, 11], row_classes=[""] * (len(rows) - 1) + ["tbl__total"])
    foot = html.P("FTE covers closed months only; there is no headcount forecast. Spend per FTE = period spend ÷ average FTE.",
                  className="tbl__foot")
    return fte_fig, trend, [table, foot]
