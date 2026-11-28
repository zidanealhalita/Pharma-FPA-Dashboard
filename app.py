"""Pharma FP&A dashboard: Budget vs Actual vs Forecast.

Run locally:   python app.py
Production:    gunicorn app:server
Author: Muhammad Zidane Alhalita
"""
from __future__ import annotations

import os
import re

import dash
from dash import Input, Output, State, dcc, html

from fpa import __author__, measures as M, ui
from fpa.context import MODEL, ctx

app = dash.Dash(
    __name__,
    use_pages=True,
    suppress_callback_exceptions=True,
    title="Pharma FP&A · Budget vs Actual vs Forecast",
    update_title=None,
    meta_tags=[
        {"name": "viewport", "content": "width=device-width, initial-scale=1"},
        {"name": "description", "content": "Budget vs Actual vs Forecast dashboard for a pharma portfolio, "
                                           "from company level down to cost centre."},
    ],
)
server = app.server          # gunicorn entry point

YEARS = MODEL.years
DEFAULT_YEAR = YEARS[-1]
DEFAULT_STORE = {"year": DEFAULT_YEAR, "cutoff": MODEL.last_actual[DEFAULT_YEAR], "basis": "YTD",
                 "scenario": "Actual", "baseline": "Budget", "functions": []}


def month_options(year: int) -> list[dict]:
    return [{"label": M.mname(m), "value": m} for m in range(1, MODEL.last_actual[year] + 1)]


def field(label: str, control, class_name: str = "") -> html.Div:
    return html.Div([html.Span(label, className="field__label"), control], className=f"field {class_name}".strip())


def filter_bar() -> html.Section:
    return html.Section(
        [
            html.Div(
                [
                    field("Fiscal year", dcc.Dropdown(
                        id="f-year", options=[{"label": str(y), "value": y} for y in YEARS], value=DEFAULT_YEAR,
                        clearable=False, searchable=False, className="dd")),
                    html.Div(
                        [
                            field("Through month", dcc.Dropdown(
                                id="f-month", options=month_options(DEFAULT_YEAR),
                                value=MODEL.last_actual[DEFAULT_YEAR], clearable=False, searchable=False,
                                className="dd")),
                            ui.segmented("f-basis", [("YTD", "Year to date"), ("MTD", "Single month")], "YTD", "Basis"),
                        ],
                        id="period-fields", className="fields-row"),
                    ui.segmented("f-scenario", [("Actual", "Actual"), ("Outlook", "FY outlook")], "Actual",
                                 "Scenario"),
                    ui.segmented("f-baseline", [("Budget", "Budget"), ("PY", "Prior year")], "Budget", "Compare to"),
                    field("Function", dcc.Dropdown(
                        id="f-function", multi=True, placeholder="All functions",
                        options=[{"label": f, "value": f} for f in MODEL.functions], value=[], className="dd dd--wide"),
                          "field--grow"),
                    html.Div(
                        [html.Button("Detail CSV", id="dl-detail", className="btn", title="Row-level data behind the view"),
                         html.Button("P&L CSV", id="dl-pnl", className="btn", title="P&L lines with variances"),
                         dcc.Download(id="dl-file")],
                        className="field field--export"),
                ],
                className="filters__row"),
            html.Div(id="context-line", className="context"),
        ],
        className="filters", **{"aria-label": "Filters"})


def header() -> html.Header:
    pages = sorted(dash.page_registry.values(), key=lambda p: p["order"])
    return html.Header(
        html.Div(
            [
                html.Div([html.Span(className="logo", **{"aria-hidden": "true"}),
                          html.Div([html.Span("Pharma FP&A", className="brand__name"),
                                    html.Span("Budget, actual and forecast", className="brand__tag")])],
                         className="brand"),
                html.Nav(id="nav", className="nav", children=[
                    dcc.Link(p["name"], href=p["relative_path"], className="nav__link") for p in pages]),
                html.Div(__author__, className="author"),
            ],
            className="top__inner"),
        className="top")


app.layout = html.Div(
    [
        dcc.Location(id="url"),
        dcc.Store(id="flt", data=DEFAULT_STORE),
        header(),
        filter_bar(),
        dcc.Loading(html.Main(dash.page_container, className="page"), type="default", delay_show=400,
                    className="loader", color="#1B2A49"),
        html.Footer(f"Built by {__author__}. Sample data in IDR million. Sign convention and KPI definitions "
                    "are on the Model & rules page.", className="foot"),
    ],
    className="app")


# ----------------------------------------------------------------------------- callbacks
@app.callback(Output("nav", "children"), Input("url", "pathname"))
def highlight_nav(path: str | None):
    path = (path or "/").rstrip("/") or "/"
    pages = sorted(dash.page_registry.values(), key=lambda p: p["order"])
    return [dcc.Link(p["name"], href=p["relative_path"],
                     className="nav__link nav__link--on" if p["relative_path"].rstrip("/") == path.rstrip("/")
                     or (p["relative_path"] == "/" and path == "/") else "nav__link")
            for p in pages]


@app.callback(Output("f-month", "options"), Output("f-month", "value"), Input("f-year", "value"),
              State("f-month", "value"))
def sync_months(year: int, current: int | None):
    opts = month_options(year)
    last = MODEL.last_actual[year]
    keep = current if current in [o["value"] for o in opts] and dash.ctx.triggered_id != "f-year" else last
    return opts, keep


@app.callback(Output("period-fields", "className"), Input("f-scenario", "value"))
def toggle_period(scenario: str):
    return "fields-row is-off" if scenario == "Outlook" else "fields-row"


@app.callback(
    Output("flt", "data"),
    Input("f-year", "value"), Input("f-month", "value"), Input("f-basis", "value"),
    Input("f-scenario", "value"), Input("f-baseline", "value"), Input("f-function", "value"),
)
def build_store(year, month, basis, scenario, baseline, functions):
    la = MODEL.last_actual.get(year, 12)
    return {"year": year, "cutoff": min(int(month or la), la), "basis": basis, "scenario": scenario,
            "baseline": baseline, "functions": functions or []}


@app.callback(Output("context-line", "children"), Input("flt", "data"))
def context_line(flt):
    scope, res = ctx(flt)
    parts = [html.Span("Showing "), html.Strong(res.prim_label), html.Span(" against "),
             html.Strong(res.base_label), html.Span(f", {scope.function_text}.")]
    for n in res.notes:
        parts.append(html.Span(n, className="context__note"))
    return parts


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


@app.callback(Output("dl-file", "data"), Input("dl-detail", "n_clicks"), Input("dl-pnl", "n_clicks"),
              State("flt", "data"), prevent_initial_call=True)
def download(_n1, _n2, flt):
    scope, res = ctx(flt)
    if dash.ctx.triggered_id == "dl-pnl":
        df, name = M.pnl_export(res), "pnl"
    else:
        df, name = M.detail_export(MODEL, res), "detail"
    return dcc.send_data_frame(df.to_csv, f"fpa_{name}_{_slug(res.prim_label)}.csv", index=False)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8050)),
            debug=os.environ.get("DASH_DEBUG", "0") == "1")
