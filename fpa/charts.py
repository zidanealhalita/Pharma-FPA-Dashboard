"""Plotly figures. Money is shown in IDR billion unless a chart says IDR million."""
from __future__ import annotations

import calendar

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from . import fmt

# ---- palette (kept in sync with assets/style.css) ---------------------------------
NAVY = "#1B2A49"     # actual
INK = "#16222E"
MUTED = "#5C6B77"
GRID = "#E4E9E7"
SLATE = "#8E9BA6"    # budget / plan
BLUE = "#4B7FBF"     # forecast
AMBER = "#C98A1B"    # prior year
FAV = "#11806F"
UNFAV = "#C8452D"
FONT = "IBM Plex Sans, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"

MONTHS = [calendar.month_abbr[m] for m in range(1, 13)]

SHORT_ACCOUNT = {
    6000: "Salaries", 6050: "Bonus & benefits", 6100: "Marketing", 6150: "Med. education",
    6200: "Travel & ent.", 6250: "Consultancy", 6300: "IT & software", 6350: "Rent & facilities",
    6400: "Depreciation", 6500: "Clinical & R&D", 6900: "Other opex",
}


def account_label(gl: int, account_name: str) -> str:
    """Short column label used on the heatmap; also used to map a click back to the account."""
    return SHORT_ACCOUNT.get(int(gl), str(account_name)[:16])


def _base(fig: go.Figure, height: int, legend: bool = True, margin: dict | None = None) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=margin or dict(l=8, r=8, t=24, b=8),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=12, color=INK),
        hoverlabel=dict(bgcolor="white", bordercolor=GRID, font=dict(family=FONT, size=12, color=INK)),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, font=dict(size=12),
                    bgcolor="rgba(0,0,0,0)"),
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, ticks="", zeroline=False)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, ticks="")
    return fig


def empty_fig(message: str, height: int = 260) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=message, showarrow=False, font=dict(size=13, color=MUTED),
                       xref="paper", yref="paper", x=0.5, y=0.5)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _base(fig, height, legend=False)


# --------------------------------------------------------------------------- executive
def trend_fig(monthly: dict[str, pd.DataFrame], kpi: str, la: int, cutoff: int,
              cumulative: bool, year: int) -> go.Figure:
    is_pct = kpi.endswith("_pct")
    sign = -1.0 if kpi == "opex" else 1.0          # opex shown as positive spend
    scale = 1.0 if is_pct else sign / 1000.0

    def s(view: str) -> pd.Series:
        return monthly[view][kpi] * scale

    a, f, b, p = s("Actual"), s("Forecast"), s("Budget"), s("PY")
    outlook = a.fillna(f)
    if cumulative and not is_pct:
        outlook, b, p = outlook.cumsum(), b.cumsum(), p.where(p.notna()).cumsum()
        p = p.where(monthly["PY"][kpi].notna())
    x = list(range(1, 13))
    if is_pct:
        outlook, b, p = outlook * 100, b * 100, p * 100

    def hov(name: str) -> str:
        return (f"%{{y:.1f}}%<extra>{name}</extra>" if is_pct else f"%{{y:,.1f}} bn<extra>{name}</extra>")

    fig = go.Figure()
    if f.notna().any():
        fig.add_vrect(x0=la + 0.5, x1=12.5, fillcolor="#EEF3FA", opacity=0.9, line_width=0, layer="below",
                      annotation_text="Forecast", annotation_position="top left",
                      annotation_font=dict(size=11, color=BLUE))
    if p.notna().any():
        fig.add_scatter(x=x, y=p, name=f"Prior year ({year - 1})", mode="lines",
                        line=dict(color=AMBER, width=1.6), hovertemplate=hov(f"PY {year - 1}"))
    fig.add_scatter(x=x, y=b, name="Budget", mode="lines", line=dict(color=SLATE, width=2.2, dash="dot"),
                    hovertemplate=hov("Budget"))
    act = outlook.where(pd.Series(x, index=outlook.index) <= la)
    fig.add_scatter(x=x, y=act, name="Actual", mode="lines+markers", line=dict(color=NAVY, width=3),
                    marker=dict(size=6), hovertemplate=hov("Actual"))
    if f.notna().any():
        fc = outlook.where(pd.Series(x, index=outlook.index) >= la)
        fig.add_scatter(x=x, y=fc, name="Forecast", mode="lines+markers",
                        line=dict(color=BLUE, width=3, dash="dash"), marker=dict(size=6, symbol="circle-open"),
                        hovertemplate=hov("Forecast"))
    if cutoff < la:
        fig.add_vline(x=cutoff, line=dict(color=INK, width=1, dash="dot"),
                      annotation_text="Cut-off", annotation_position="bottom right",
                      annotation_font=dict(size=11, color=MUTED))
    _base(fig, 330)
    fig.update_xaxes(tickmode="array", tickvals=x, ticktext=MONTHS, range=[0.5, 12.5])
    fig.update_yaxes(ticksuffix="%" if is_pct else "", tickformat=",.1f" if is_pct else ",.0f")
    if not is_pct:
        fig.update_yaxes(title=dict(text="IDR bn", font=dict(size=11, color=MUTED)))
    fig.update_layout(hovermode="x unified")
    return fig


def outlook_fig(rows: list[dict]) -> go.Figure:
    """Stacked bars of FY outlook as % of FY budget. rows: label, actual, forecast, budget, status."""
    rows = rows[::-1]
    labels = [r["label"] for r in rows]
    act = [r["actual"] / r["budget"] * 100 if r["budget"] else 0 for r in rows]
    fc = [r["forecast"] / r["budget"] * 100 if r["budget"] else 0 for r in rows]
    fig = go.Figure()
    fig.add_bar(y=labels, x=act, orientation="h", name="Actual YTD", marker_color=NAVY,
                hovertemplate="%{x:.1f}% of budget<extra>Actual YTD</extra>")
    fig.add_bar(y=labels, x=fc, orientation="h", name="Forecast", marker_color="#9DB8DC",
                hovertemplate="%{x:.1f}% of budget<extra>Forecast</extra>")
    fig.add_vline(x=100, line=dict(color=INK, width=1.5))
    for r, a, f in zip(rows, act, fc):
        tag = fmt.STATUS_TAG[r["status"]]
        fig.add_annotation(x=a + f, y=r["label"], text=f"<b>{a + f:.1f}%</b>  {tag}", showarrow=False,
                           xanchor="left", xshift=6, font=dict(size=12, color={"fav": FAV, "unfav": UNFAV}.get(
                               r["status"], MUTED)))
    _base(fig, 330, margin=dict(l=8, r=8, t=26, b=8))
    fig.update_layout(barmode="stack", bargap=0.42, legend=dict(traceorder="normal"))
    fig.update_xaxes(range=[0, 125], ticksuffix="%", showgrid=True, gridcolor=GRID)
    fig.update_yaxes(showgrid=False, autorange=True)
    return fig


# --------------------------------------------------------------------------- bridge
GROUP_LABEL = {"Volume": "Volume by brand", "Sales": "Gross sales by brand", "Rebates": "Rebates and COGS",
               "COGS": "Rebates and COGS", "Opex": "Opex by function", "Other": "Other"}


def bridge_fig(steps: pd.DataFrame, info: dict, start_label: str, end_label: str) -> go.Figure:
    labels = [start_label] + [s.replace(" · ", "<br>") for s in steps.step] + [end_label]
    vals = [info["start"] / 1000] + [v / 1000 for v in steps.value] + [info["end"] / 1000]
    measure = ["absolute"] + ["relative"] * len(steps) + ["total"]
    text = [fmt.bn(info["start"])] + [fmt.sbn(v) for v in steps.value] + [fmt.bn(info["end"])]
    fig = go.Figure(go.Waterfall(
        x=labels, y=vals, measure=measure, text=text, textposition="outside", cliponaxis=False,
        connector=dict(line=dict(color=SLATE, width=1)),
        increasing=dict(marker=dict(color=FAV)), decreasing=dict(marker=dict(color=UNFAV)),
        totals=dict(marker=dict(color=NAVY)),
        customdata=[""] + list(steps.detail) + [""],
        hovertemplate="<b>%{x}</b><br>%{customdata}<br>%{y:,.2f} bn<extra></extra>",
        textfont=dict(size=12, color=INK),
    ))
    # group bands behind the steps
    groups = [GROUP_LABEL.get(d, d) for d in steps.driver]
    i, band = 0, 0
    while i < len(groups):
        j = i
        while j + 1 < len(groups) and groups[j + 1] == groups[i]:
            j += 1
        fig.add_vrect(x0=i + 0.5, x1=j + 1.5, fillcolor="#F1F4F3" if band % 2 == 0 else "#FFFFFF",
                      opacity=1, line_width=0, layer="below",
                      annotation_text=groups[i], annotation_position="top",
                      annotation_font=dict(size=11, color=MUTED))
        i, band = j + 1, band + 1
    run = np.cumsum([info["start"] / 1000] + [v / 1000 for v in steps.value])
    lo, hi = min(run.min(), info["end"] / 1000), max(run.max(), info["start"] / 1000)
    pad = max((hi - lo) * 0.55, 1.0)
    _base(fig, 470, legend=False, margin=dict(l=8, r=8, t=34, b=8))
    fig.update_yaxes(range=[lo - pad, hi + pad * 0.6], tickformat=",.0f" if (hi - lo) * 2.2 >= 12 else ",.1f" if (hi - lo) * 2.2 >= 1.2 else ",.2f", title=dict(text="IDR bn", font=dict(size=11, color=MUTED)))
    fig.update_xaxes(tickfont=dict(size=11), automargin=True)
    return fig


# --------------------------------------------------------------------------- portfolio
def therapy_fig(t: pd.DataFrame, base_label: str, prim_label: str) -> go.Figure:
    t = t.iloc[::-1]
    fig = go.Figure()
    fig.add_bar(y=t.therapy_area, x=t.ns_b / 1000, orientation="h", name=base_label, marker_color=SLATE,
                hovertemplate="%{x:,.1f} bn<extra>" + base_label + "</extra>")
    fig.add_bar(y=t.therapy_area, x=t.ns / 1000, orientation="h", name=prim_label, marker_color=NAVY,
                text=[f"{fmt.spct(p)}" for p in t.ns_var_pct], textposition="outside", cliponaxis=False,
                textfont=dict(size=12, color=INK),
                hovertemplate="%{x:,.1f} bn<extra>" + prim_label + "</extra>")
    _base(fig, 300, margin=dict(l=8, r=40, t=30, b=8))
    fig.update_layout(barmode="group", bargap=0.35, bargroupgap=0.08,
                      legend=dict(traceorder="reversed"))
    fig.update_xaxes(showgrid=True, gridcolor=GRID, tickformat=",.0f")
    fig.update_yaxes(showgrid=False)
    return fig


def brand_var_fig(b: pd.DataFrame) -> go.Figure:
    b = b.sort_values("ns_var", ascending=False)
    colors = [FAV if v > 0 else UNFAV for v in b.ns_var]
    fig = go.Figure(go.Bar(
        y=b.brand, x=b.ns_var / 1000, orientation="h", marker_color=colors,
        text=[f"{fmt.sbn(v)}  ({fmt.spct(p)})" for v, p in zip(b.ns_var, b.ns_var_pct)],
        textposition="outside", cliponaxis=False, textfont=dict(size=12, color=INK),
        hovertemplate="%{y}: %{x:,.2f} bn vs baseline<extra></extra>"))
    span = max(abs(b.ns_var).max() / 1000, 1)
    _base(fig, 300, legend=False, margin=dict(l=8, r=8, t=10, b=8))
    fig.update_xaxes(showgrid=True, gridcolor=GRID, range=[-span * 1.6, span * 1.6], zeroline=True,
                     zerolinecolor=INK, tickformat=",.0f")
    fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig


def ramp_fig(piv: pd.DataFrame, brand: str) -> go.Figure:
    x = piv.m
    labels = [f"M{m} · {p:%b %Y}" for m, p in zip(piv.m, piv.period)]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.62, 0.38], vertical_spacing=0.08)
    fig.add_scatter(x=x, y=piv.Budget / 1000, name="Plan (budget)", mode="lines+markers",
                    line=dict(color=SLATE, width=2.2, dash="dot"), marker=dict(size=5), text=labels,
                    hovertemplate="%{text}<br>%{y:,.2f} bn<extra>Plan</extra>", row=1, col=1)
    fig.add_scatter(x=x, y=piv.Actual / 1000, name="Actual", mode="lines+markers",
                    line=dict(color=NAVY, width=3), marker=dict(size=7), text=labels,
                    hovertemplate="%{text}<br>%{y:,.2f} bn<extra>Actual</extra>", row=1, col=1)
    if piv.Forecast.notna().any():
        last = piv[piv.Actual.notna()].iloc[-1]
        fx = [last.m] + list(piv[piv.Forecast.notna()].m)
        fy = [last.Actual / 1000] + list(piv[piv.Forecast.notna()].Forecast / 1000)
        fig.add_scatter(x=fx, y=fy, name="Forecast", mode="lines+markers",
                        line=dict(color=BLUE, width=3, dash="dash"), marker=dict(size=7, symbol="circle-open"),
                        hovertemplate="M%{x}<br>%{y:,.2f} bn<extra>Forecast</extra>", row=1, col=1)
    att = (piv.Actual.fillna(piv.Forecast) / piv.Budget * 100)
    closed = piv.Actual.notna()
    fig.add_bar(x=x, y=att, marker_color=[NAVY if c else "#9DB8DC" for c in closed], showlegend=False,
                text=[f"{v:.0f}%" for v in att], textposition="outside", cliponaxis=False,
                textfont=dict(size=11, color=INK),
                hovertemplate="M%{x}: %{y:.0f}% of plan<extra></extra>", row=2, col=1)
    fig.add_hline(y=100, line=dict(color=INK, width=1), row=2, col=1)
    _base(fig, 520, margin=dict(l=8, r=8, t=24, b=8))
    fig.update_xaxes(tickmode="array", tickvals=list(x), ticktext=[f"M{m}" for m in x], row=2, col=1,
                     title=dict(text="Months since launch", font=dict(size=11, color=MUTED)))
    fig.update_yaxes(title=dict(text="Net sales, IDR bn", font=dict(size=11, color=MUTED)), tickformat=",.1f",
                     row=1, col=1)
    fig.update_yaxes(title=dict(text="% of plan", font=dict(size=11, color=MUTED)), ticksuffix="%",
                     range=[0, max(130, float(att.max()) + 25)], row=2, col=1)
    return fig


# --------------------------------------------------------------------------- cost centres
def heat_fig(h: dict[str, pd.DataFrame], dim_cc: pd.DataFrame, dim_acc: pd.DataFrame, metric: str) -> go.Figure:
    v, pc, P, B = h["var"], h["pct"], h["prim"], h["base"]
    if v.empty:
        return empty_fig("No opex lines in the current selection.")
    cc = dim_cc.set_index("cost_center_id")
    acc = dim_acc.set_index("gl_account")
    z = (pc * 100 if metric == "pct" else v)
    ylabels = [f"{i} · {cc.loc[i, 'cost_center_name']}" for i in v.index]
    xlabels = [account_label(g, acc.loc[g, "account_name"]) for g in v.columns]
    text = [[("" if pd.isna(val) else (fmt.spct(val / 100, 1) if metric == "pct" else fmt.snum(val)))
             for val in row] for row in z.values]
    custom = [[[i, int(g), cc.loc[i, "cost_center_name"], acc.loc[g, "account_name"],
                None if pd.isna(P.loc[i, g]) else float(-P.loc[i, g]),
                None if pd.isna(B.loc[i, g]) else float(-B.loc[i, g]),
                None if pd.isna(v.loc[i, g]) else float(v.loc[i, g]),
                None if pd.isna(pc.loc[i, g]) else float(pc.loc[i, g])]
               for g in v.columns] for i in v.index]
    vals = np.abs(z.values[~np.isnan(z.values)])
    cap = float(np.percentile(vals, 92)) if len(vals) else 1.0
    cap = max(cap, 1.0)
    fig = go.Figure(go.Heatmap(
        z=z.values, x=xlabels, y=ylabels, customdata=custom, text=text, texttemplate="%{text}",
        textfont=dict(size=11, color=INK),
        colorscale=[[0, "#E0765F"], [0.5, "#F5F6F5"], [1, "#3FA899"]], zmin=-cap, zmax=cap, zmid=0,
        xgap=2, ygap=2, hoverongaps=False, showscale=False,
        hovertemplate=("<b>%{customdata[2]}</b> · %{customdata[3]}<br>"
                       "Spend: %{customdata[4]:,.0f} mn<br>Baseline: %{customdata[5]:,.0f} mn<br>"
                       "Variance: %{customdata[6]:+,.0f} mn (%{customdata[7]:+.1%})<extra></extra>")))
    _base(fig, 74 + 40 * len(ylabels), legend=False, margin=dict(l=8, r=8, t=8, b=8))
    fig.update_xaxes(side="top", tickfont=dict(size=11), tickangle=0, automargin=True)
    fig.update_yaxes(autorange="reversed", showgrid=False, automargin=True)
    return fig


def cell_trend_fig(series: pd.DataFrame, title: str) -> go.Figure:
    x = list(range(1, 13))
    fig = go.Figure()
    fig.add_bar(x=x, y=series.Actual, name="Actual", marker_color=NAVY,
                hovertemplate="%{y:,.0f} mn<extra>Actual</extra>")
    if series.Forecast.notna().any():
        fig.add_bar(x=x, y=series.Forecast, name="Forecast", marker_color="#9DB8DC",
                    hovertemplate="%{y:,.0f} mn<extra>Forecast</extra>")
    fig.add_scatter(x=x, y=series.Budget, name="Budget", mode="lines+markers",
                    line=dict(color=SLATE, width=2.2, dash="dot"), marker=dict(size=5),
                    hovertemplate="%{y:,.0f} mn<extra>Budget</extra>")
    if series.PY.notna().any():
        fig.add_scatter(x=x, y=series.PY, name="Prior year", mode="lines",
                        line=dict(color=AMBER, width=1.6), hovertemplate="%{y:,.0f} mn<extra>Prior year</extra>")
    _base(fig, 300, margin=dict(l=8, r=8, t=24, b=8))
    fig.update_layout(barmode="overlay", hovermode="x unified")
    fig.update_xaxes(tickmode="array", tickvals=x, ticktext=MONTHS)
    fig.update_yaxes(tickformat=",.0f", title=dict(text="Spend, IDR mn", font=dict(size=11, color=MUTED)))
    return fig


def fte_fig(cs: pd.DataFrame, base_label: str) -> go.Figure:
    d = cs.dropna(subset=["fte"]).iloc[::-1]
    names = [f"{i} · {n}" for i, n in zip(d.cost_center_id, d.name)]
    fig = go.Figure()
    fig.add_bar(y=names, x=d.fte_b, orientation="h", name=base_label, marker_color=SLATE,
                hovertemplate="%{x:,.1f} FTE<extra>" + base_label + "</extra>")
    fig.add_bar(y=names, x=d.fte, orientation="h", name="Actual (avg FTE)", marker_color=NAVY,
                text=[f"{v:+.1f}" for v in d.fte_var], textposition="outside", cliponaxis=False,
                textfont=dict(size=11, color=INK), hovertemplate="%{x:,.1f} FTE<extra>Actual</extra>")
    _base(fig, 80 + 34 * len(names), margin=dict(l=8, r=40, t=30, b=8))
    fig.update_layout(barmode="group", bargap=0.3, bargroupgap=0.06, legend=dict(traceorder="reversed"))
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    fig.update_yaxes(showgrid=False)
    return fig


def fte_trend_fig(fm: pd.DataFrame, year: int) -> go.Figure:
    x = list(range(1, 13))
    fig = go.Figure()
    if fm.PY.notna().any():
        fig.add_scatter(x=x, y=fm.PY, name=f"Actual {year - 1}", mode="lines", line=dict(color=AMBER, width=1.6))
    fig.add_scatter(x=x, y=fm.Budget, name="Budget", mode="lines", line=dict(color=SLATE, width=2.2, dash="dot"))
    fig.add_scatter(x=x, y=fm.Actual, name="Actual", mode="lines+markers", line=dict(color=NAVY, width=3),
                    marker=dict(size=6))
    _base(fig, 330)
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(tickmode="array", tickvals=x, ticktext=MONTHS, range=[0.5, 12.5])
    fig.update_yaxes(tickformat=",.0f", title=dict(text="Total FTE", font=dict(size=11, color=MUTED)))
    return fig


# --------------------------------------------------------------------------- schema
def schema_fig() -> go.Figure:
    dims = [
        ("dim_date", ["period  PK", "fiscal_year", "month_num", "month_name", "quarter", "month_label"]),
        ("dim_scenario", ["scenario  PK", "scenario_type", "description", "sort_order"]),
        ("dim_product", ["product_id  PK", "brand", "therapy_area", "lifecycle", "launch_date",
                         "(+ CORP member for opex)"]),
        ("dim_account", ["gl_account  PK", "account_name", "account_group", "pl_section", "display_order"]),
        ("dim_cost_center", ["cost_center_id  PK", "cost_center_name", "function", "department", "owner_role"]),
    ]
    facts = [
        ("fact_financials", ["period  FK", "scenario  FK", "product_id  FK", "cost_center_id  FK",
                             "gl_account  FK", "amount_idr_mn"], "grain: month × scenario × product × cost centre × account"),
        ("fact_headcount", ["period  FK", "scenario  FK", "cost_center_id  FK", "fte"],
         "grain: month × scenario × cost centre"),
    ]
    W, H = 1000, 440
    fig = go.Figure()
    bw, gap = 178, 22
    x0 = (W - (5 * bw + 4 * gap)) / 2
    dim_pos = {}
    top_y, dim_h = 18, 150
    for i, (name, cols) in enumerate(dims):
        x = x0 + i * (bw + gap)
        dim_pos[name] = x + bw / 2
        fig.add_shape(type="rect", x0=x, x1=x + bw, y0=top_y, y1=top_y + dim_h, line=dict(color=SLATE, width=1),
                      fillcolor="#FFFFFF")
        fig.add_shape(type="rect", x0=x, x1=x + bw, y0=top_y, y1=top_y + 26, line=dict(color=SLATE, width=1),
                      fillcolor="#E9EEF0")
        fig.add_annotation(x=x + 8, y=top_y + 13, text=f"<b>{name}</b>", showarrow=False, xanchor="left",
                           font=dict(size=12, color=INK))
        for k, c in enumerate(cols):
            fig.add_annotation(x=x + 8, y=top_y + 40 + k * 18, text=c, showarrow=False, xanchor="left",
                               font=dict(size=11, color=MUTED if "(+" in c else INK))
    fy = 270
    fact_boxes = {"fact_financials": (60, 520), "fact_headcount": (610, 930)}
    links = {"fact_financials": ["dim_date", "dim_scenario", "dim_product", "dim_account", "dim_cost_center"],
             "fact_headcount": ["dim_date", "dim_scenario", "dim_cost_center"]}
    for name, cols, grain in facts:
        xa, xb = fact_boxes[name]
        hgt = 26 + 18 * len(cols) + 34
        fig.add_shape(type="rect", x0=xa, x1=xb, y0=fy, y1=fy + hgt, line=dict(color=NAVY, width=1.5),
                      fillcolor="#FFFFFF")
        fig.add_shape(type="rect", x0=xa, x1=xb, y0=fy, y1=fy + 26, line=dict(color=NAVY, width=1.5), fillcolor=NAVY)
        fig.add_annotation(x=xa + 8, y=fy + 13, text=f"<b>{name}</b>", showarrow=False, xanchor="left",
                           font=dict(size=12, color="#FFFFFF"))
        for k, c in enumerate(cols):
            fig.add_annotation(x=xa + 8, y=fy + 40 + k * 18, text=c, showarrow=False, xanchor="left",
                               font=dict(size=11, color=INK))
        fig.add_annotation(x=xa + 8, y=fy + hgt - 14, text=f"<i>{grain}</i>", showarrow=False, xanchor="left",
                           font=dict(size=10, color=MUTED))
        n = len(links[name])
        for j, d in enumerate(links[name]):
            tx = xa + (xb - xa) * (j + 1) / (n + 1)
            fig.add_shape(type="line", x0=dim_pos[d], y0=top_y + dim_h, x1=tx, y1=fy,
                          line=dict(color=SLATE, width=1.2))
    fig.update_xaxes(range=[0, W], visible=False, fixedrange=True)
    fig.update_yaxes(range=[H, 0], visible=False, fixedrange=True)
    return _base(fig, H, legend=False, margin=dict(l=0, r=0, t=0, b=0))
