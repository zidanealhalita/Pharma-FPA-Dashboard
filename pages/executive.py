"""Executive summary: KPI cards, the "why" in words, and the full-year outlook."""
from __future__ import annotations

import math

import dash
from dash import Input, Output, callback, dcc, html

from fpa import charts, fmt, measures as M, ui
from fpa.context import MODEL, ctx

dash.register_page(__name__, path="/", name="Executive summary",
                   title="Executive summary · Pharma FP&A", order=0)

TREND_KPIS = [("op", "Operating profit"), ("net_sales", "Net sales"), ("gross_margin", "Gross margin"),
              ("opex", "Opex (spend)"), ("gm_pct", "Gross margin %"), ("op_pct", "Operating margin %")]

layout = html.Div(
    [
        html.Div(id="exec-headline", className="headline"),
        html.Div(id="exec-kpis", className="kpi-grid"),
        html.Div(
            [
                ui.panel("Full-year outlook",
                         "Actual year to date plus forecast for the open months, as a share of the full-year budget.",
                         ui.graph("exec-outlook-fig"), className="span-6"),
                ui.panel(
                    "Monthly trend", "Actual and forecast against budget and prior year.",
                    [html.Div([
                        dcc.Dropdown(id="exec-kpi", options=[{"label": l, "value": v} for v, l in TREND_KPIS],
                                     value="op", clearable=False, searchable=False, className="dd dd--inline"),
                        ui.segmented("exec-cum", [("month", "Monthly"), ("cum", "Cumulative")], "month")],
                        className="toolbar toolbar--tight"),
                     ui.graph("exec-trend")],
                    className="span-6"),
            ],
            className="grid"),
        ui.panel("Full-year outlook detail", "IDR billion. Opex shown as positive spend; variance: positive = favourable.",
                 html.Div(id="exec-outlook-table")),
    ])


# ---------------------------------------------------------------------------- helpers
def _phrase(step: str) -> str:
    """'Volume · Lumeo' -> 'Lumeo volume'; 'Opex · R&D' -> 'R&D opex'."""
    if " · " in step:
        kind, name = step.split(" · ", 1)
        return f"{name} {kind.lower()}"
    return step[0].lower() + step[1:]


def _join(items: list[str]) -> str:
    return ", ".join(items)


def _period_text(scope: M.Scope) -> str:
    if scope.basis == "MTD":
        return f"{M.mname(scope.cutoff)} {scope.year}"
    return f"{M.mname(1)}–{M.mname(scope.cutoff)} {scope.year}" if scope.cutoff > 1 else f"{M.mname(1)} {scope.year}"


def _ytd_months(scope: M.Scope) -> list[int]:
    return list(range(1, scope.cutoff + 1)) if scope.basis == "YTD" else [scope.cutoff]


def _delta(a: float, b: float) -> tuple[str, str]:
    st = M.status(a, b)
    return st, f"{fmt.sbn(M.var(a, b))} bn · {fmt.spct(M.var_pct(a, b))}"


def _cap_cell(a: float, b: float, with_abs: bool = True):
    st = M.status(a, b)
    if st == "na" or not b:
        return html.Span("–", className="muted")
    return html.Span([ui.capsule(st, fmt.spct(M.var_pct(a, b))),
                      html.Span(fmt.sbn(M.var(a, b)), className="tbl__delta") if with_abs else None],
                     className="cellcap")


# ---------------------------------------------------------------------------- main callback
@callback(Output("exec-headline", "children"), Output("exec-kpis", "children"),
          Output("exec-outlook-fig", "figure"), Output("exec-outlook-table", "children"),
          Input("flt", "data"))
def render(flt):
    scope, _ = ctx(flt)
    fn, year = scope.functions, scope.year
    la = MODEL.last_actual[year]
    months = _ytd_months(scope)
    act_df = M.get_view(MODEL, "Actual", year, months, fn)
    bud_df = M.get_view(MODEL, "Budget", year, months, fn)
    py_df = M.get_view(MODEL, "PY", year, months, fn)
    A, B, P = M.kpis(act_df), M.kpis(bud_df), M.kpis(py_df)
    has_py = len(py_df) > 0
    ptxt = _period_text(scope)

    # ---- KPI cards
    def card(title, key, sign, margin):
        lines = []
        st, txt = _delta(A[key], B[key])
        lines.append(("vs budget", st, txt))
        if has_py:
            st, txt = _delta(A[key], P[key])
            lines.append(("vs prior year", st, txt))
        else:
            lines.append(("vs prior year", "na", "no data"))
        return ui.kpi_card(title, fmt.bn(sign * A[key]), "IDR bn", lines, margin)

    def pp_txt(a, b):
        return "" if math.isnan(a) or math.isnan(b) else f" · {fmt.pp(a - b)} vs bud."

    cards = [
        card("Net sales", "net_sales", 1,
             ("Rebates % of gross sales", fmt.pct(-A["rebates"] / A["gross_sales"] if A["gross_sales"] else math.nan))),
        card("Gross margin", "gross_margin", 1,
             ("Gross margin %", fmt.pct(A["gm_pct"]) + pp_txt(A["gm_pct"], B["gm_pct"]))),
        card("Opex", "opex", -1,
             ("Opex % of net sales", fmt.pct(A["opex_pct"]) + pp_txt(A["opex_pct"], B["opex_pct"]))),
        card("Operating profit", "op", 1,
             ("Operating margin", fmt.pct(A["op_pct"]) + pp_txt(A["op_pct"], B["op_pct"]))),
    ]

    # ---- full-year outlook
    fy = list(range(1, 13))
    act_fy = M.kpis(M.get_view(MODEL, "Actual", year, list(range(1, la + 1)), fn))
    fc_fy = M.kpis(M.get_view(MODEL, "Forecast", year, list(range(la + 1, 13)), fn))
    out_fy = M.kpis(M.get_view(MODEL, "Outlook", year, fy, fn))
    bud_fy = M.kpis(M.get_view(MODEL, "Budget", year, fy, fn))
    py_fy_df = M.get_view(MODEL, "PY", year, fy, fn)
    py_fy = M.kpis(py_fy_df)

    defs = [("Net sales", "net_sales", 1), ("Gross margin", "gross_margin", 1),
            ("Opex", "opex", -1), ("Operating profit", "op", 1)]
    bars, rows = [], []
    for label, key, sg in defs:
        bars.append({"label": label, "actual": sg * act_fy[key], "forecast": sg * fc_fy[key],
                     "budget": sg * bud_fy[key], "status": M.status(out_fy[key], bud_fy[key])})
        rows.append([
            html.Strong(label), fmt.bn(sg * act_fy[key]), fmt.bn(sg * fc_fy[key]), html.Strong(fmt.bn(sg * out_fy[key])),
            fmt.bn(sg * bud_fy[key]), _cap_cell(out_fy[key], bud_fy[key]),
            fmt.bn(sg * py_fy[key]) if len(py_fy_df) else "–",
            _cap_cell(out_fy[key], py_fy[key], with_abs=False) if len(py_fy_df) else html.Span("–", className="muted"),
        ])
    fc_head = f"Forecast {M.mname(la + 1)}–{M.mname(12)}" if la < 12 else "Forecast"
    table = ui.table(["IDR bn", f"Actual {M.mname(1)}–{M.mname(la)}", fc_head, "FY outlook", "FY budget",
                      "vs budget", "FY prior year", "vs prior year"], rows, num_cols=range(1, 8))
    outlook_fig = charts.outlook_fig(bars) if bud_fy["net_sales"] or bud_fy["opex"] else \
        charts.empty_fig("No budget lines in the current selection.")

    # ---- headline
    op_a, op_b, op_py = A["op"], B["op"], P["op"]
    if not len(act_df):
        headline = [html.P("No actual lines in the current selection.", className="headline__lead")]
        return headline, cards, outlook_fig, table
    if op_b and abs(M.var_pct(op_a, op_b)) >= M.MATERIALITY:
        d = M.var(op_a, op_b)
        lead = (f"Operating profit for {ptxt} is IDR {fmt.bn(op_a)} bn, IDR {fmt.bn(abs(d))} bn "
                f"({fmt.pct(abs(M.var_pct(op_a, op_b)))}) {'above' if d > 0 else 'below'} budget")
    elif op_b:
        lead = f"Operating profit for {ptxt} is IDR {fmt.bn(op_a)} bn, in line with budget"
    else:
        lead = f"Operating profit for {ptxt} is IDR {fmt.bn(op_a)} bn"
    if has_py and op_py:
        lead += f" and {fmt.pct(abs(M.var_pct(op_a, op_py)))} {'above' if op_a > op_py else 'below'} last year"
    lead += "."

    steps, _ = M.bridge(act_df, bud_df, MODEL.dim_product, flexed=True)
    unfav, fav = M.top_drivers(steps, 3)
    why = []
    if len(unfav):
        why.append(html.Span([html.Strong("Biggest drags "), _join(
            [f"{_phrase(s)} {fmt.sbn(v)} bn" for s, v in zip(unfav.step, unfav.value)]) + ". "]))
    if len(fav):
        why.append(html.Span([html.Strong("Offsets "), _join(
            [f"{_phrase(s)} {fmt.sbn(v)} bn" for s, v in zip(fav.step, fav.value)]) + ". "]))
    outlook_line = None
    if bud_fy["op"]:
        d = M.var(out_fy["op"], bud_fy["op"])
        outlook_line = html.Span([
            html.Strong(f"FY{year} outlook "),
            f"IDR {fmt.bn(out_fy['op'])} bn operating profit, IDR {fmt.bn(abs(d))} bn "
            f"({fmt.pct(abs(M.var_pct(out_fy['op'], bud_fy['op'])))}) "
            f"{'above' if d > 0 else 'below'} the full-year budget of IDR {fmt.bn(bud_fy['op'])} bn."])
    headline = [html.H2(lead, className="headline__lead"),
                html.P(why + ([outlook_line] if outlook_line else []), className="headline__why"),
                html.P("This page follows Year, Through month, Basis and Function. It always compares actuals with both "
                       "budget and prior year; the Scenario and Compare to switches apply to the other pages.",
                       className="headline__note")]
    return headline, cards, outlook_fig, table


@callback(Output("exec-trend", "figure"), Input("flt", "data"), Input("exec-kpi", "value"),
          Input("exec-cum", "value"))
def trend(flt, kpi, mode):
    scope, _ = ctx(flt)
    fn, year = scope.functions, scope.year
    full = list(range(1, 13))
    monthly = {v: M.monthly_kpis(M.get_view(MODEL, v, year, full, fn)) for v in ("Actual", "Forecast", "Budget", "PY")}
    if all(m[kpi].isna().all() for m in monthly.values()):
        return charts.empty_fig("No lines in the current selection.")
    return charts.trend_fig(monthly, kpi, MODEL.last_actual[year], scope.cutoff if scope.basis == "YTD" else
                            MODEL.last_actual[year], mode == "cum", year)
