"""Contrato de adaptadores de adquisicion F09 ampliada.

Un adaptador traduce un protocolo o interfaz a los tres contratos de F09.2.
Es independiente de fabricante y estrictamente de lectura: no expone escritura,
actuacion ni modificacion de maquinaria.
"""

from __future__ import annotations

from typing import Any, Dict, List, Protocol, runtime_checkable

from app.acquisition.contracts import (
    AdapterInfo,
    DiscoveryCandidate,
    EventRecord,
    OperationalSample,
    SampledSignal,
)


@runtime_checkable
class AcquisitionAdapter(Protocol):
    info: AdapterInfo

    def open(self) -> Dict[str, Any]:
        ...

    def close(self) -> None:
        ...

    def discover(self) -> List[DiscoveryCandidate]:
        ...

    def read_signals(self, max_samples: int) -> List[SampledSignal]:
        ...

    def read_variables(self) -> List[OperationalSample]:
        ...

    def read_events(self) -> List[EventRecord]:
        ...

    def status(self) -> Dict[str, Any]:
        ...


class ReadOnlyAdapterMixin:
    """Guarda estructural: cualquier intento de escritura falla en software."""

    def write(self, *args, **kwargs):
        raise PermissionError("F09 ampliada es estrictamente de solo lectura")

    def command(self, *args, **kwargs):
        raise PermissionError("no se implementan comandos de actuacion")

    def set_value(self, *args, **kwargs):
        raise PermissionError("no se modifican valores de maquinaria")
