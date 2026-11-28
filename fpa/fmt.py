"""Number formatting helpers. Amounts are stored in IDR million; most views show IDR billion."""
from __future__ import annotations

import math

MINUS = "\u2212"


def _nan(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def num(x, d: int = 0) -> str:
    return "\u2013" if _nan(x) else f"{x:,.{d}f}".replace("-", MINUS)


def snum(x, d: int = 0) -> str:
    """Signed number: +1,234 / \u22121,234. A value that rounds to zero carries no sign."""
    if _nan(x):
        return "\u2013"
    r = round(x, d)
    if r == 0:
        return f"{0:,.{d}f}"
    return f"{'+' if r > 0 else MINUS}{abs(r):,.{d}f}"


def bn(mn, d: int = 1) -> str:
    return "\u2013" if _nan(mn) else num(mn / 1000, d)


def sbn(mn, d: int = 1) -> str:
    return "\u2013" if _nan(mn) else snum(mn / 1000, d)


def pct(x, d: int = 1) -> str:
    return "\u2013" if _nan(x) else f"{x * 100:.{d}f}%".replace("-", MINUS)


def spct(x, d: int = 1) -> str:
    if _nan(x):
        return "\u2013"
    r = round(x * 100, d)
    if r == 0:
        return f"{0:.{d}f}%"
    return f"{'+' if r > 0 else MINUS}{abs(r):.{d}f}%"


def pp(x, d: int = 1) -> str:
    """Percentage-point difference from a fraction difference (0.007 -> +0.7 pp)."""
    if _nan(x):
        return "\u2013"
    r = round(x * 100, d)
    if r == 0:
        return f"{0:.{d}f} pp"
    return f"{'+' if r > 0 else MINUS}{abs(r):.{d}f} pp"


STATUS_TAG = {"fav": "Fav", "unfav": "Unfav", "inline": "In line", "na": "n/a"}
