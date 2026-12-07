"""Dominio de la plataforma industrial F10.

Declara activos, sensores, indicadores y sus unidades. Ningun indicador es
SPL calibrado: los niveles se expresan en dBFS sobre escala completa digital.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

PLATFORM_VERSION = "1.0.0"
SCHEMA_VERSION = "f10.1"
DATA_VERSION = "f10-fixtures-1"

PROVENANCES = ("real", "synthetic", "unknown")
DATA_CLASSES = ("synthetic", "reference_recording", "field_measurement", "unknown")
HEALTH_STATES = ("unknown", "online", "degraded", "offline", "reconnecting")

INDICATOR_SPECS: Dict[str, Dict[str, str]] = {
    "rms_amplitude": {
        "label": "Amplitud RMS",
        "unit": "amplitud digital (FS=1.0)",
        "description": "Raiz de la potencia media de la ventana.",
    },
    "rms_dbfs": {
        "label": "Nivel RMS",
        "unit": "dBFS",
        "description": "20*log10(RMS/FS). No es SPL ni nivel calibrado.",
    },
    "peak_amplitude": {
        "label": "Amplitud de pico",
        "unit": "amplitud digital (FS=1.0)",
        "description": "Maximo valor absoluto de la ventana.",
    },
    "crest_factor": {
        "label": "Factor de cresta",
        "unit": "adimensional",
        "description": "Pico/RMS de la ventana.",
    },
    "dominant_hz": {
        "label": "Frecuencia dominante",
        "unit": "Hz",
        "description": "Bin de mayor magnitud espectral.",
    },
    "centroid_hz": {
        "label": "Centroide espectral",
        "unit": "Hz",
        "description": "Centro de masa del espectro de magnitud.",
    },
    "flatness": {
        "label": "Planitud espectral",
        "unit": "adimensional",
        "description": "Media geometrica / media aritmetica del espectro.",
    },
    "kurtosis_excess": {
        "label": "Curtosis en exceso",
        "unit": "adimensional",
        "description": "Curtosis de la senal menos 3.",
    },
    "zero_crossing_rate": {
        "label": "Tasa de cruces por cero",
        "unit": "cruces/muestra",
        "description": "Fraccion de cambios de signo entre muestras.",
    },
    "envelope_cv": {
        "label": "Variacion de envolvente",
        "unit": "adimensional",
        "description": "Desviacion estandar / media de la envolvente.",
    },
    "band_rel_0_500": {
        "label": "Banda 0-500 Hz",
        "unit": "potencia relativa",
        "description": "Fraccion de potencia en la banda.",
    },
    "band_rel_500_1000": {
        "label": "Banda 500-1000 Hz",
        "unit": "potencia relativa",
        "description": "Fraccion de potencia en la banda.",
    },
    "band_rel_1000_2000": {
        "label": "Banda 1000-2000 Hz",
        "unit": "potencia relativa",
        "description": "Fraccion de potencia en la banda.",
    },
    "band_rel_2000_4000": {
        "label": "Banda 2000-4000 Hz",
        "unit": "potencia relativa",
        "description": "Fraccion de potencia en la banda.",
    },
    "band_rel_4000_8000": {
        "label": "Banda 4000-8000 Hz",
        "unit": "potencia relativa",
        "description": "Fraccion de potencia en la banda.",
    },
}

DASHBOARD_METRICS = (
    "rms_dbfs",
    "crest_factor",
    "dominant_hz",
    "centroid_hz",
    "flatness",
    "envelope_cv",
)

CONDITION_LABELS = {
    "nominal": "Carga nominal",
    "carga_alta": "Carga alta",
    "carga_baja": "Carga baja",
}


@dataclass(frozen=True)
class Asset:
    asset_id: str
    name: str
    family: str
    zone: str
    x: float
    y: float
    width: float = 96.0
    height: float = 64.0
    description: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "asset_id": self.asset_id,
            "name": self.name,
            "family": self.family,
            "zone": self.zone,
            "x": float(self.x),
            "y": float(self.y),
            "width": float(self.width),
            "height": float(self.height),
            "description": self.description,
        }


@dataclass(frozen=True)
class Sensor:
    sensor_id: str
    asset_id: str
    kind: str
    sample_rate_hz: float
    channels: int
    bandwidth_hz: float
    calibration_status: str = "uncalibrated_simulation"
    provenance: str = "synthetic"

    def as_dict(self) -> Dict[str, Any]:
        return {
            "sensor_id": self.sensor_id,
            "asset_id": self.asset_id,
            "kind": self.kind,
            "sample_rate_hz": float(self.sample_rate_hz),
            "channels": int(self.channels),
            "bandwidth_hz": float(self.bandwidth_hz),
            "calibration_status": self.calibration_status,
            "provenance": self.provenance,
            "unit": "amplitud digital (FS=1.0)",
            "not_spl": True,
        }


@dataclass(frozen=True)
class Reading:
    reading_id: str
    asset_id: str
    sensor_id: str
    recorded_at: str
    condition: str
    provenance: str
    signal_seed: int
    signal_sha256: str
    indicators: Dict[str, float]
    acquisition_health: Dict[str, Any]
    metadata: Dict[str, Any]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "reading_id": self.reading_id,
            "asset_id": self.asset_id,
            "sensor_id": self.sensor_id,
            "recorded_at": self.recorded_at,
            "condition": self.condition,
            "condition_label": CONDITION_LABELS.get(self.condition, self.condition),
            "provenance": self.provenance,
            "signal_seed": int(self.signal_seed),
            "signal_sha256": self.signal_sha256,
            "indicators": dict(self.indicators),
            "indicator_meta": {
                key: dict(INDICATOR_SPECS[key])
                for key in self.indicators
                if key in INDICATOR_SPECS
            },
            "acquisition_health": dict(self.acquisition_health),
            "metadata": dict(self.metadata),
            "units_policy": "dBFS no es SPL; calibracion fisica pendiente",
            "not_a_diagnosis": True,
        }


def indicator_meta(key: str) -> Dict[str, str]:
    if key not in INDICATOR_SPECS:
        raise KeyError(f"indicador no declarado: {key!r}")
    return dict(INDICATOR_SPECS[key])


def validate_provenance(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text not in PROVENANCES:
        raise ValueError(
            f"procedencia no valida: {value!r}; use {', '.join(PROVENANCES)}"
        )
    return text
