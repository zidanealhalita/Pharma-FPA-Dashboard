"""Shared access to the model and to a resolved filter scope (cached)."""
from __future__ import annotations

from functools import lru_cache

from .data import get_model
from .measures import Resolved, Scope, resolve

MODEL = get_model()


@lru_cache(maxsize=128)
def _resolve(scope: Scope) -> Resolved:
    return resolve(MODEL, scope)


def ctx(flt: dict | None) -> tuple[Scope, Resolved]:
    """Turn the filter Store contents into a validated Scope and its resolved data."""
    scope = Scope.from_store(flt, MODEL)
    return scope, _resolve(scope)
