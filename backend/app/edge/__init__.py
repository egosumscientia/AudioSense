"""AudioSense Edge F09: adquisicion continua, buffering y recuperacion.

El paquete no depende de FastAPI, SQLAlchemy, Docker ni hardware. Reutiliza
los contratos de ``app.lab.acquisition`` y declara siempre procedencia.
"""

from app.edge.contracts import (
    BlockEnvelope,
    DeviceStatus,
    Discontinuity,
    GapEvent,
    make_block,
)
from app.edge.service import EdgeAcquisitionService, EdgeConfig, EdgeResult

__all__ = [
    "BlockEnvelope",
    "DeviceStatus",
    "Discontinuity",
    "GapEvent",
    "make_block",
    "EdgeAcquisitionService",
    "EdgeConfig",
    "EdgeResult",
]
