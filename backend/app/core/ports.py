"""Puertos (interfaces minimas) del nucleo.

Permiten que entrenamiento e inferencia no dependan de una base de datos
concreta: cualquier objeto que cumpla el protocolo sirve como fuente.
"""

from __future__ import annotations

from typing import Dict, List, Protocol, runtime_checkable


@runtime_checkable
class MeasurementSource(Protocol):
    """Fuente de mediciones (value, frequency, status[, timestamp])."""

    def fetch_all(self) -> List[Dict]:
        """Todas las mediciones en orden cronologico ascendente."""
        ...

    def fetch_recent(self, limit: int) -> List[Dict]:
        """Ultimas ``limit`` mediciones, en orden cronologico ascendente."""
        ...


@runtime_checkable
class SignalSource(Protocol):
    """Fuente de senales acusticas descritas por metadatos y huella digital.

    La implementacion vive en los adaptadores (por ejemplo, el banco de
    datasets). El nucleo solo consume la lista de entradas y no conoce el
    almacenamiento concreto.
    """

    def fetch_signals(self) -> List[Dict]:
        """Entradas del banco, cada una con procedencia, licencia y sha256."""
        ...
