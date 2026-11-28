"""Variance bridge: operating profit from the baseline to the selected view, by driver."""
from __future__ import annotations

import dash
from dash import Input, Output, callback, html

from fpa import charts, fmt, measures as M, ui
from fpa.context import MODEL, ctx

dash.register_page(__name__, path="/variance-bridge", name="Variance bridge",
                   title="Variance bridge · Pharma FP&A", order=1)

layout = html.Div(
    [
        html.Div([ui.segmented("bridge-mode", [("flexed", "Volume-flexed"), ("reported", "As reported")], "flexed",
                               "Bridge view")], className="toolbar"),
        html.Div(id="bridge-summary", className="strip"),
        ui.panel("Operating profit bridge",
                 "Green bars add to profit, red bars take away. The axis does not start at zero.",
                 [ui.graph("bridge-fig")]),
        html.Div(id="bridge-tables", className="grid"),
        ui.panel(
            "How to read this bridge", None,
            html.Div([
                html.P([html.Strong("Volume-flexed. "),
                        "Each brand's volume step is its gross-sales change valued at the baseline contribution margin "
                        "(1 + rebate rate + COGS rate). The rebate and COGS steps then show only rate effects, "
                        "so a sales shortfall is not double counted as a cost saving."]),
                html.P([html.Strong("As reported. "),
                        "Volume is the raw gross-sales change by brand; rebates and COGS are the raw line variances, "
                        "which include the part that simply moves with volume."]),
                html.P([html.Strong("Limit. "),
                        "The data has no unit or price fields, so price and mix cannot be separated from volume. "
                        "Gross-sales change per brand is the volume proxy. Opex is split by function because the "
                        "opex lines carry no product."]),
            ], className="prose")),
    ])


DRIVER_LABEL = {"Volume": "Volume by brand", "Sales": "Gross sales by brand", "Rebates": "Rebates",
                "COGS": "COGS", "Opex": "Opex by function"}


def _stat(label: str, value: str, sub=None, cls: str = "") -> html.Div:
    return html.Div([html.Span(label, className="stat__label"), html.Strong(value, className="stat__value"), sub],
                    className=f"stat {cls}".strip())


@callback(Output("bridge-summary", "children"), Output("bridge-fig", "figure"), Output("bridge-tables", "children"),
          Input("flt", "data"), Input("bridge-mode", "value"))
def render(flt, mode):
    scope, res = ctx(flt)
    if not res.has_base or not len(res.prim):
        msg = res.notes[0] if res.notes else "No lines in the current selection."
        return [ui.notice(msg, "warn")], charts.empty_fig(msg, 470), []

    steps, info = M.bridge(res.prim, res.base, MODEL.dim_product, flexed=(mode == "flexed"))
    total = info["end"] - info["start"]
    st = M.status(info["end"], info["start"])
    unfav, fav = M.top_drivers(steps, 1)

    strip = [
        _stat(res.base_label, f"IDR {fmt.bn(info['start'])} bn", html.Span("Baseline operating profit", className="stat__sub")),
        _stat(res.prim_label, f"IDR {fmt.bn(info['end'])} bn", html.Span("Operating profit", className="stat__sub")),
        _stat("Variance", f"{fmt.sbn(total)} bn",
              ui.capsule(st, fmt.spct(M.var_pct(info["end"], info["start"])))),
        _stat("Largest drag", f"{fmt.sbn(unfav.value.iloc[0])} bn" if len(unfav) else "–",
              html.Span(unfav.step.iloc[0] if len(unfav) else "", className="stat__sub")),
        _stat("Largest offset", f"{fmt.sbn(fav.value.iloc[0])} bn" if len(fav) else "–",
              html.Span(fav.step.iloc[0] if len(fav) else "", className="stat__sub")),
    ]
    if not res.product_pl_in_scope:
        strip.insert(0, ui.notice("The Function filter excludes Product P&L, so revenue and COGS are out of scope "
                                  "and the bridge covers opex only.", "info"))

    fig = charts.bridge_fig(steps, info, f"Baseline<br>{_short(res.base_label)}",
                            f"Selected<br>{_short(res.prim_label)}")

    # tables
    by_driver = steps.groupby("driver", sort=False)["value"].sum().reset_index()
    drv_rows = [[DRIVER_LABEL.get(r.driver, r.driver), fmt.snum(r.value),
                 ui.capsule(_driver_status(r.value, info["start"]))] for r in by_driver.itertuples()]
    drv_rows.append([html.Strong("Total variance"), html.Strong(fmt.snum(total)), ui.capsule(st)])
    step_rows = [[r.step, fmt.snum(r.value), ui.capsule(_driver_status(r.value, info["start"])), r.detail]
                 for r in steps.itertuples()]
    tables = [
        ui.panel("By driver", "IDR million. Positive = favourable.",
                 ui.table(["Driver", "Impact", "Status"], drv_rows, num_cols=[1]), className="span-5"),
        ui.panel("By step", "IDR million. Same order as the chart.",
                 ui.table(["Step", "Impact", "Status", "Detail"], step_rows, num_cols=[1]), className="span-7"),
    ]
    return strip, fig, tables


def _short(label: str) -> str:
    return label.replace("Actual ", "").replace("Budget ", "").replace("Prior year ", "PY ")


def _driver_status(value: float, start: float) -> str:
    """Status of a single step, judged against the size of the baseline operating profit."""
    if value == 0:
        return "inline"
    base = abs(start) or 1.0
    if abs(value) / base < 0.0025:
        return "inline"
    return "fav" if value > 0 else "unfav"
