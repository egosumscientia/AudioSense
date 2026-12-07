"""Dashboard industrial F10.1: activos, KPIs, salud, alarmas y senales."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np

from app.core import spectral
from app.industrial import fixtures
from app.industrial.alarms import active_alarms, evaluate_reading, rules_as_dicts
from app.industrial.domain import (
    DASHBOARD_METRICS,
    DATA_VERSION,
    INDICATOR_SPECS,
    PLATFORM_VERSION,
    SCHEMA_VERSION,
)
from app.industrial.repository import PlatformRepository

STATUS_PRIORITY = {
    "unknown": 0,
    "online": 1,
    "reconnecting": 2,
    "degraded": 3,
    "offline": 4,
}


def _worst_status(statuses: List[str]) -> str:
    if not statuses:
        return "unknown"
    return max(statuses, key=lambda s: STATUS_PRIORITY.get(s, 0))


def _indicator_view(indicators: Dict[str, float]) -> Dict[str, Any]:
    return {
        key: {
            "value": float(indicators[key]),
            **INDICATOR_SPECS[key],
        }
        for key in DASHBOARD_METRICS
        if key in indicators
    }


def asset_panel(repo: PlatformRepository, asset: Dict[str, Any]) -> Dict[str, Any]:
    latest = repo.latest_readings(asset["asset_id"])
    sensor_panels = []
    statuses = []
    alarms = []
    last_seen = None
    for reading in latest:
        alarms.extend(evaluate_reading(reading))
        health = reading["acquisition_health"]
        statuses.append(str(health.get("status", "unknown")))
        last_seen = max(last_seen, reading["recorded_at"]) if last_seen else reading["recorded_at"]
        sensor_panels.append(
            {
                "sensor_id": reading["sensor_id"],
                "sensor": repo.get_sensor(reading["sensor_id"]),
                "latest_reading_id": reading["reading_id"],
                "recorded_at": reading["recorded_at"],
                "condition": reading["condition"],
                "condition_label": reading["condition_label"],
                "provenance": reading["provenance"],
                "signal_sha256": reading["signal_sha256"],
                "indicators": _indicator_view(reading["indicators"]),
                "health": health,
                "alarms": [a for a in evaluate_reading(reading) if a["triggered"]],
                "not_a_diagnosis": True,
            }
        )
    status = _worst_status(statuses)
    return {
        **asset,
        "status": status,
        "last_seen": last_seen,
        "sensors": sensor_panels,
        "active_alarms": [a for a in alarms if a["triggered"]],
        "acquired_blocks": len(latest),
    }


def build_dashboard(
    repo: PlatformRepository,
    *,
    asset_id: Optional[str] = None,
    sensor_id: Optional[str] = None,
) -> Dict[str, Any]:
    if asset_id and repo.get_asset(asset_id) is None:
        raise LookupError(f"activo no encontrado: {asset_id}")
    assets = repo.assets()
    if asset_id:
        assets = [a for a in assets if a["asset_id"] == asset_id]
    panels = [asset_panel(repo, asset) for asset in assets]
    alarms = [alarm for panel in panels for alarm in panel["active_alarms"]]
    by_source = repo.provenance_counts()
    statuses = [panel["status"] for panel in panels]
    kpis = {
        "assets_total": len(panels),
        "assets_online": statuses.count("online"),
        "assets_degraded": statuses.count("degraded"),
        "assets_offline": statuses.count("offline"),
        "readings_total": repo.count("readings"),
        "active_alarms": len(alarms),
        "last_update": max(
            (p["last_seen"] for p in panels if p["last_seen"]), default=None
        ),
        "measurements_by_source": by_source,
        "units": "niveles en dBFS; no son SPL calibrado",
        "not_spl": True,
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "platform_version": PLATFORM_VERSION,
        "data_version": DATA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "kpis": kpis,
        "catalog": fixtures.catalog(),
        "assets": panels,
        "active_alarms": alarms,
        "alarm_rules": rules_as_dicts(),
        "unit_policy": {
            "levels": "dBFS relativo a escala completa digital",
            "not_spl": True,
            "statement": "dBFS no es SPL ni una medicion metrologica calibrada.",
        },
        "provenance_policy": {
            "allowed": ["real", "synthetic", "unknown"],
            "current": "synthetic",
            "statement": "Datos sinteticos de laboratorio; no son mediciones de campo.",
        },
        "limitations": [
            "Sensores simulados no calibrados.",
            "Sin validacion instrumental ni de campo.",
            "Las alarmas indican cambio medible, no diagnostico.",
        ],
        "selected_sensor_id": sensor_id,
    }


def _downsample(values: np.ndarray, max_points: int) -> np.ndarray:
    step = max(1, int(math.ceil(values.size / max_points)))
    return values[::step]


def build_signal(
    repo: PlatformRepository,
    *,
    asset_id: str,
    sensor_id: Optional[str] = None,
    reading_id: Optional[str] = None,
    max_waveform_points: int = 512,
    max_spectrum_bins: int = 256,
) -> Dict[str, Any]:
    if reading_id:
        reading = repo.get_reading(reading_id)
        if reading is None:
            raise LookupError(f"lectura no encontrada: {reading_id}")
        if reading["asset_id"] != asset_id:
            raise ValueError("la lectura no pertenece al activo indicado")
        if sensor_id and reading["sensor_id"] != sensor_id:
            raise ValueError("la lectura no pertenece al sensor indicado")
    else:
        sensor_id = sensor_id or f"{asset_id}-mic"
        rows = repo.query_readings(
            asset_id=asset_id, sensor_id=sensor_id, page=1, per_page=1, order="desc"
        )["items"]
        if not rows:
            raise LookupError("no hay lecturas para el activo y sensor")
        reading = rows[0]

    scenario = fixtures.build_scenario(
        reading["asset_id"],
        reading["sensor_id"],
        reading["condition"],
        int(reading["signal_seed"]),
    )
    if scenario.sha256 != reading["signal_sha256"]:
        raise RuntimeError("la senal reconstruida no coincide con el SHA-256 registrado")
    signal = np.asarray(scenario.data, dtype=float)[:, 0]
    sample_rate = float(scenario.sample_rate_hz)
    waveform = _downsample(signal, max_waveform_points)
    waveform_indices = np.arange(0, signal.size, max(1, int(math.ceil(signal.size / max_waveform_points))))
    spectrum = spectral.fft_spectrum(signal, sample_rate, window="hann")
    mask = spectrum.freqs_hz <= min(4000.0, sample_rate / 2.0)
    freqs = spectrum.freqs_hz[mask]
    amplitude = spectrum.amplitude[mask]
    if freqs.size > max_spectrum_bins:
        stride = int(math.ceil(freqs.size / max_spectrum_bins))
        freqs = freqs[::stride]
        amplitude = amplitude[::stride]
    peak_index = int(np.argmax(amplitude[1:]) + 1) if amplitude.size > 1 else 0
    return {
        "reading": reading,
        "signal_sha256": scenario.sha256,
        "reconstructed": True,
        "sample_rate_hz": sample_rate,
        "samples": int(signal.size),
        "duration_s": float(signal.size / sample_rate),
        "channels": 1,
        "waveform": {
            "times_s": [float(i / sample_rate) for i in waveform_indices],
            "amplitude": [float(v) for v in waveform],
            "unit": "amplitud digital (FS=1.0)",
            "points": int(waveform.size),
        },
        "spectrum": {
            "freqs_hz": [float(v) for v in freqs],
            "amplitude": [float(v) for v in amplitude],
            "resolution_hz": float(spectrum.resolution_hz),
            "window": "hann",
            "unit": "amplitud lineal de la entrada",
            "peak_hz": float(freqs[peak_index]) if freqs.size else None,
            "bins": int(freqs.size),
        },
        "provenance": reading["provenance"],
        "calibration_status": reading["metadata"].get(
            "calibration_status", "uncalibrated_simulation"
        ),
        "units_policy": "dBFS no es SPL; calibracion fisica pendiente",
        "not_spl": True,
        "not_a_diagnosis": True,
    }
