"""Redacción de datos personales antes de que lleguen al modelo."""

from __future__ import annotations

import re
from typing import Any

REDACTADO = "[REDACTADO]"
CLAVES_PII = frozenset({"ip", "license", "license2", "discord", "steam", "fivem"})
_PATRON = re.compile(
    r"\b(?:\d{1,3}\.){3}\d{1,3}\b"
    r"|\b(?:license2?|discord|steam|fivem):[A-Za-z0-9]+",
    re.IGNORECASE,
)


def redact(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: redact(v) for k, v in obj.items() if str(k).lower() not in CLAVES_PII}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        return _PATRON.sub(REDACTADO, obj)
    return obj
