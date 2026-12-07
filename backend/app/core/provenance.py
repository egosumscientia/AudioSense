"""Procedencia de datos y resultados, independiente de framework/DB."""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable

KNOWN_SOURCES = ("real", "synthetic", "unknown")


def normalize_source(value: Any) -> str:
    """Normaliza el origen declarado; valores ausentes/desconocidos -> unknown."""
    source = str(value or "").strip().lower()
    return source if source in KNOWN_SOURCES else "unknown"


def summarize_sources(records: Iterable[Dict]) -> Dict[str, Any]:
    """Resume el origen de una coleccion de registros.

    ``provenance``:
    - ``real``: solo datos reales (puede incluir 'unknown' residual).
    - ``synthetic``: solo sinteticos (puede incluir 'unknown' residual).
    - ``mixed``: hay reales y sinteticos.
    - ``unknown``: no hay origen conocido.
    """
    counts = Counter(normalize_source(r.get("source")) for r in records)
    known = {s for s in counts if s in ("real", "synthetic")}
    if known == {"real", "synthetic"}:
        provenance = "mixed"
    elif known == {"real"}:
        provenance = "real"
    elif known == {"synthetic"}:
        provenance = "synthetic"
    else:
        provenance = "unknown"
    return {
        "source_counts": dict(sorted(counts.items())),
        "provenance": provenance,
    }
