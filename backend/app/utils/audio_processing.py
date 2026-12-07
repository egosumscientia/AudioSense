"""Adaptador FastAPI -> nucleo acustico.

El unico acoplamiento con el framework es leer ``file.read()``. Toda la
logica vive en ``app.core.audio``.
"""

from __future__ import annotations

from typing import Any, Dict

from app.core.audio import (  # noqa: F401  (compatibilidad)
    ALLOWED_SUFFIXES,
    BAND_EDGES_HZ,
    HEURISTIC_THRESHOLDS,
    MACHINE_BANDS,
    analyze_signal,
    analyze_window,
    apply_band_filter,
    analyze_audio_bytes,
)


async def analyze_audio(file, machine_type: str = "generic") -> Dict[str, Any]:
    """Extrae bytes de un ``UploadFile`` y delega en el nucleo."""
    payload = await file.read()
    return analyze_audio_bytes(
        payload,
        filename=getattr(file, "filename", None),
        machine_type=machine_type,
    )
