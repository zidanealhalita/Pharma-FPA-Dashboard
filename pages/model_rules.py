"""Model and rules: the star schema, KPI definitions, sign convention and live data-quality checks."""
from __future__ import annotations

import dash
from dash import dcc, html

from fpa import charts, ui
from fpa.context import MODEL

dash.register_page(__name__, path="/model-rules", name="Model & rules",
                   title="Model & rules · Pharma FP&A", order=4)

KPI_ROWS = [
    ("Gross sales", "Sum of GL 4000.", "Positive"),
    ("Rebates & discounts", "Sum of GL 4100.", "Negative"),
    ("Net sales", "Gross sales + rebates & discounts.", "Positive"),
    ("COGS", "Sum of GL 5000 and 5100.", "Negative"),
    ("Gross margin", "Net sales + COGS. Gross margin % = gross margin ÷ net sales.", "Positive"),
    ("Opex", "Sum of GL 6000–6900. Cards and charts show it as positive spend.", "Negative in the ledger"),
    ("Operating profit", "Gross margin + opex, which is a plain sum of every line. "
                         "Operating margin = operating profit ÷ net sales.", "Positive = profit"),
    ("Variance", "Scenario − comparator, on the signed ledger amounts.", "Positive = favourable"),
    ("Variance %", "Variance ÷ |comparator|. Blank when the comparator is zero.", "Same sign as variance"),
    ("Status", "Fav when variance > 0, Unfav when variance < 0, In line when |variance %| is below 1%.",
     "Materiality is a constant in measures.py"),
    ("YTD / single month", "YTD = January through the chosen month. Single month = that month only. "
                           "Prior year uses the same months of the previous year's actuals.", "Calendar fiscal year"),
    ("FY outlook", "Actual for closed months + Forecast for open months. A month is closed when it has Actual.",
     "Full year"),
    ("FTE variance", "Average FTE actual − average FTE of the comparator. Above plan costs more.",
     "Positive = unfavourable"),
    ("Volume step (flexed)", "(Gross sales actual − baseline) × (1 + baseline rebate rate + baseline COGS rate). "
                             "Rebate and COGS steps are the rate effects on actual gross sales.", "Sums to the variance"),
]

SIGN_ROWS = [
    ("Net sales", "+105", "+100", "+5", "Fav"),
    ("Net sales", "+95", "+100", "−5", "Unfav"),
    ("Opex (cost above plan)", "−105", "−100", "−5", "Unfav"),
    ("Opex (cost below plan)", "−95", "−100", "+5", "Fav"),
]

FILTER_ROWS = [
    ("Fiscal year", "Year being analysed. Prior year is the year before it."),
    ("Through month / Basis", "Cut-off month and YTD or single month. Only closed months can be chosen. "
                             "Ignored when the scenario is FY outlook, which always covers the full year."),
    ("Scenario", "Actual = closed months. FY outlook = Actual + Forecast for the whole year. "
                 "The Executive summary always shows both."),
    ("Compare to", "Budget or prior-year actuals. Drives variances on every page except the Executive summary KPI "
                   "cards, which show both."),
    ("Function", "Keeps only the cost centres of the chosen functions. Revenue and COGS sit on the Product P&L "
                 "function, so excluding it removes net sales from the totals and hides the brand views."),
]

LIMITS = [
    "No units or prices in the data, so volume is proxied by gross-sales change and price/mix is not separated.",
    "Opex has no product dimension, so brand views stop at gross margin.",
    "There is no FTE forecast. The headcount views use closed months only.",
    "The sample has no data before January 2025, so prior-year comparisons do not exist for FY2025.",
    "Forecast covers only the months after the last Actual; it is a single version, not a forecast history.",
]


def _cap(status: str) -> html.Span:
    return html.Span(status, className=f"badge badge--{status.lower()}")


def _dq_rows():
    return [[r.check, _cap(r.status), r.detail] for r in MODEL.checks.itertuples()]


def layout():
    n_pass = int((MODEL.checks.status == "PASS").sum())
    n_warn = int((MODEL.checks.status == "WARN").sum())
    n_fail = int((MODEL.checks.status == "FAIL").sum())
    return html.Div([
        ui.panel("Star schema",
                 "Five dimensions and two fact tables, all held in memory. Facts are stored at the finest grain "
                 "and every measure is calculated on top of them.",
                 html.Div(dcc.Graph(figure=charts.schema_fig(), config={"displayModeBar": False, "staticPlot": True},
                                    style={"minWidth": "920px"}), className="schema")),
        html.Div([
            ui.panel("KPI and measure definitions", None,
                     ui.table(["Measure", "Definition", "Sign / unit"], [[html.Strong(a), b, c] for a, b, c in KPI_ROWS]),
                     className="span-7"),
            html.Div([
                ui.panel("Sign convention",
                         "Ledger amounts keep their sign: revenue is positive, deductions and costs are negative. "
                         "Variance is scenario minus comparator, so a positive variance is favourable for every line.",
                         ui.table(["Line", "Actual", "Budget", "Variance", "Status"],
                                  [[a, b, c, d, ui.capsule(e.lower())] for a, b, c, d, e in SIGN_ROWS], num_cols=[1, 2, 3])),
                ui.panel("Filters", None,
                         ui.table(["Filter", "Rule"], [[html.Strong(a), b] for a, b in FILTER_ROWS])),
            ], className="span-5 stack"),
        ], className="grid"),
        ui.panel("Data-quality checks",
                 f"Run on every app start. {n_pass} pass, {n_warn} warning, {n_fail} fail.",
                 ui.table(["Check", "Result", "Detail"], _dq_rows())),
        ui.panel("Known limitations", None, html.Ul([html.Li(t) for t in LIMITS], className="plain")),
    ])
