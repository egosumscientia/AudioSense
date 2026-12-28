"""Dashboard industrial F10.1: activos, KPIs, salud, alarmas y senales."""

from __future__ import annotations

import hashlib
import math
import os
from datetime import datetime, timezone
from pathlib import Path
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
    if sensor_id:
        sensor = repo.get_sensor(sensor_id)
        if sensor is None:
            raise LookupError(f"sensor no encontrado: {sensor_id}")
        if asset_id and sensor["asset_id"] != asset_id:
            raise ValueError(f"el sensor {sensor_id} no pertenece al activo {asset_id}")
    assets = repo.assets()
    if asset_id:
        assets = [a for a in assets if a["asset_id"] == asset_id]
    panels = [asset_panel(repo, asset) for asset in assets]
    alarms = [alarm for panel in panels for alarm in panel["active_alarms"]]
    by_source = repo.provenance_counts()
    source = repo.capture_scope["provenance"] if repo.capture_scope else "synthetic"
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
        "catalog": repo.catalog(),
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
            "current": source,
            "statement": ("Captura real sin calibracion metrologica." if source == "real"
                          else "Datos sinteticos de laboratorio; no son mediciones de campo."),
        },
        "limitations": [
            "Captura no calibrada." if source == "real" else "Sensores simulados no calibrados.",
            "Sin validacion instrumental ni de campo.",
            "Las alarmas indican cambio medible, no diagnostico.",
        ],
        "selected_sensor_id": sensor_id,
    }


def _downsample(values: np.ndarray, max_points: int) -> np.ndarray:
    step = max(1, int(math.ceil(values.size / max_points)))
    return values[::step]


def _resolve_signal_path(value: str) -> Path:
    """Restringe rutas reales a AUDIOSENSE_SIGNAL_ROOT cuando esta definido."""
    path = Path(value)
    root = os.getenv("AUDIOSENSE_SIGNAL_ROOT")
    if root:
        root_path = Path(root).resolve()
        candidate = path if path.is_absolute() else root_path / path
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root_path):
            raise ValueError("signal_path fuera de AUDIOSENSE_SIGNAL_ROOT")
        return resolved
    return path.resolve()


def _data_class(reading: Dict[str, Any]) -> str:
    value = (reading.get("metadata") or {}).get("data_class")
    if value in {"synthetic", "reference_recording", "field_measurement", "unknown"}:
        return value
    provenance = reading.get("provenance")
    if provenance == "synthetic":
        return "synthetic"
    if provenance == "real":
        return "reference_recording"
    return "unknown"


def build_signal(
    repo: PlatformRepository,
    *,
    asset_id: str,
    sensor_id: Optional[str] = None,
    reading_id: Optional[str] = None,
    max_waveform_points: int = 512,
    max_spectrum_bins: Optional[int] = None,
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

    metadata = reading.get("metadata")
    if not isinstance(metadata, dict):
        raise ValueError("metadatos de lectura invalidos")
    data_class = _data_class(reading)
    signal_path = metadata.get("signal_path")
    if metadata.get("capture"):
        samples = metadata.get("samples")
        if isinstance(samples, bool) or not isinstance(samples, int) or samples <= 0:
            raise ValueError("metadatos de captura invalidados: muestras")
        raw_rate = metadata.get("sample_rate_hz")
        if isinstance(raw_rate, bool) or not isinstance(raw_rate, (int, float)):
            raise ValueError("metadatos de captura invalidos: sample_rate_hz")
        try:
            rate = float(raw_rate)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("metadatos de captura invalidos: sample_rate_hz") from exc
        if not math.isfinite(rate) or rate <= 0.0:
            raise ValueError("metadatos de captura invalidos: sample_rate_hz")
        pcm = repo.capture_pcm(reading["reading_id"])
        signal_sha256 = hashlib.sha256(pcm).hexdigest()
        if signal_sha256 != reading["signal_sha256"] or len(pcm) != samples * 8:
            raise RuntimeError("captura inconsistente")
        try:
            signal = np.frombuffer(pcm, dtype="<f8")
        except (TypeError, ValueError) as exc:
            raise RuntimeError("captura inconsistente") from exc
        if not np.all(np.isfinite(signal)):
            raise RuntimeError("captura contiene valores no finitos")
        sample_rate = rate
        reconstructed = False
    elif signal_path:
        path = _resolve_signal_path(str(signal_path))
        if not path.is_file():
            raise LookupError(f"senal real no encontrada: {path}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != reading["signal_sha256"]:
            raise RuntimeError("el SHA-256 del archivo real no coincide con el registrado")
        import soundfile as sf

        data, sample_rate = sf.read(str(path), dtype="float64", always_2d=True)
        if data.ndim != 2 or data.shape[0] < 1 or data.shape[1] < 1:
            raise ValueError("senal real invalida")
        signal = np.asarray(data[:, 0], dtype=float)
        sample_rate = float(sample_rate)
        expected_rate = metadata.get("sample_rate_hz")
        if expected_rate is not None:
            if isinstance(expected_rate, bool) or not isinstance(expected_rate, (int, float)):
                raise ValueError("frecuencia de muestreo registrada invalida")
            try:
                expected_value = float(expected_rate)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("frecuencia de muestreo registrada invalida") from exc
            if not math.isfinite(expected_value) or expected_value <= 0.0:
                raise ValueError("frecuencia de muestreo registrada invalida")
            if abs(expected_value - sample_rate) > 1e-9:
                raise RuntimeError("frecuencia de muestreo real no coincide con el registro")
        signal_sha256 = digest
        reconstructed = False
    else:
        scenario_id = metadata.get("scenario_id")
        if reading.get("provenance") != "synthetic" or not isinstance(scenario_id, str) or not scenario_id.strip():
            raise LookupError(
                "senal no disponible o excluida para esta lectura"
            )
        seed = reading.get("signal_seed")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ValueError("semilla de senal invalida")
        try:
            scenario = fixtures.build_scenario(
                reading["asset_id"],
                reading["sensor_id"],
                reading["condition"],
                int(seed),
            )
        except (StopIteration, KeyError, ValueError, TypeError) as exc:
            raise LookupError("senal sintetica no reconstruible para esta lectura") from exc
        if scenario.sha256 != reading["signal_sha256"]:
            raise RuntimeError("la senal reconstruida no coincide con el SHA-256 registrado")
        signal = np.asarray(scenario.data, dtype=float)[:, 0]
        sample_rate = float(scenario.sample_rate_hz)
        signal_sha256 = scenario.sha256
        reconstructed = True
    waveform = _downsample(signal, max_waveform_points)
    waveform_indices = np.arange(0, signal.size, max(1, int(math.ceil(signal.size / max_waveform_points))))
    spectrum = spectral.fft_spectrum(signal, sample_rate, window="hann")
    capture = metadata.get("capture", False)
    if max_spectrum_bins is None:
        max_spectrum_bins = 513 if capture else 256
    limit = sample_rate / 2.0 if capture else min(4000.0, sample_rate / 2.0)
    mask = spectrum.freqs_hz <= limit
    freqs = spectrum.freqs_hz[mask]
    amplitude = spectrum.amplitude[mask]
    if freqs.size > max_spectrum_bins:
        stride = int(math.ceil(freqs.size / max_spectrum_bins))
        indices = np.arange(0, freqs.size, stride)
        if capture:
            # Mantener el pico aunque el cliente solicite una vista reducida.
            peak = int(np.argmax(amplitude[1:])) + 1
            indices[max(1, peak // stride)] = peak
        freqs = freqs[indices]
        amplitude = amplitude[indices]
    peak_index = int(np.argmax(amplitude[1:]) + 1) if amplitude.size > 1 else 0
    if data_class == "synthetic":
        units_policy = "dBFS no es SPL; calibracion fisica pendiente"
    elif data_class == "reference_recording":
        units_policy = "Grabacion real de referencia; dBFS no es SPL; calibracion metrologica no disponible"
    elif data_class == "field_measurement":
        units_policy = "Medicion fisica de campo; unidades y calibracion segun registro"
    else:
        units_policy = "Procedencia desconocida; dBFS no es SPL"
    calibration_default = (
        "uncalibrated_simulation"
        if data_class == "synthetic"
        else "uncalibrated_reference"
    )
    not_spl = bool(metadata.get("not_spl", True))
    return {
        "reading": reading,
        "signal_sha256": signal_sha256,
        "reconstructed": reconstructed,
        "data_class": data_class,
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
        "calibration_status": metadata.get(
            "calibration_status", calibration_default
        ),
        "units_policy": units_policy,
        "not_spl": not_spl,
        "not_a_diagnosis": True,
    }
