"""Small UI building blocks shared by all pages."""
from __future__ import annotations

from typing import Iterable, Sequence

from dash import dcc, html

from . import fmt

GRAPH_CONFIG = {"displaylogo": False, "displayModeBar": "hover",
                "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
                "toImageButtonOptions": {"format": "png", "scale": 2}}


def capsule(kind: str, value: str = "") -> html.Span:
    """Two-part pill: coloured status tag + value. kind is fav / unfav / inline / na."""
    return html.Span(
        [html.Span(fmt.STATUS_TAG.get(kind, kind), className="cap__tag"),
         html.Span(value, className="cap__val") if value else None],
        className=f"cap cap--{kind}",
    )


def panel(title: str, subtitle: str | None = None, children=None, className: str = "",
          actions=None, panel_id: str | None = None) -> html.Section:
    head = html.Div(
        [html.Div([html.H3(title, className="panel__title"),
                   html.P(subtitle, className="panel__sub") if subtitle else None]),
         html.Div(actions, className="panel__actions") if actions is not None else None],
        className="panel__head",
    )
    extra = {"id": panel_id} if panel_id else {}
    return html.Section([head, html.Div(children, className="panel__body")],
                        className=f"panel {className}".strip(), **extra)


def graph(graph_id: str, height: int | None = None, **kw) -> dcc.Graph:
    style = {"height": f"{height}px"} if height else None
    return dcc.Graph(id=graph_id, config=GRAPH_CONFIG, style=style, **kw)


def empty_state(title: str, text: str) -> html.Div:
    return html.Div([html.Strong(title), html.Span(text)], className="empty")


def notice(text: str, kind: str = "info") -> html.Div:
    return html.Div(text, className=f"notice notice--{kind}")


def segmented(component_id: str, options: Sequence[tuple[str, str]], value: str, label: str | None = None):
    """Segmented control built from RadioItems."""
    ctl = dcc.RadioItems(
        id=component_id,
        options=[{"label": text, "value": val} for val, text in options],
        value=value, inline=True,
        className="seg", labelClassName="seg__opt", inputClassName="seg__input",
    )
    return html.Div([html.Span(label, className="field__label") if label else None, ctl], className="field")


def kpi_card(title: str, value: str, unit: str, lines: Iterable[tuple[str, str, str]],
             margin: tuple[str, str] | None = None) -> html.Div:
    """KPI card. lines = (comparator label, status, delta text)."""
    rows = [html.Div([html.Span(lab, className="kpi__vs"), capsule(kind, delta)], className="kpi__row")
            for lab, kind, delta in lines]
    return html.Div(
        [html.Div(title, className="kpi__title"),
         html.Div([html.Span(value, className="kpi__value"), html.Span(unit, className="kpi__unit")],
                  className="kpi__big"),
         html.Div([html.Span(margin[0]), html.Strong(margin[1])], className="kpi__margin") if margin else
         html.Div(className="kpi__margin"),
         html.Div(rows, className="kpi__rows")],
        className="kpi",
    )


def table(headers: Sequence[str], rows: Sequence[Sequence], num_cols: Sequence[int] = (),
          row_classes: Sequence[str] | None = None, table_class: str = "") -> html.Div:
    """Plain styled HTML table. Cells can be strings or Dash components."""
    num_cols = set(num_cols)
    head = html.Thead(html.Tr([html.Th(h, className="num" if i in num_cols else "") for i, h in enumerate(headers)]))
    body = []
    for r_i, row in enumerate(rows):
        cls = row_classes[r_i] if row_classes else ""
        body.append(html.Tr([html.Td(c, className="num" if i in num_cols else "") for i, c in enumerate(row)],
                            className=cls))
    return html.Div(html.Table([head, html.Tbody(body)], className=f"tbl {table_class}".strip()),
                    className="tbl__wrap")
