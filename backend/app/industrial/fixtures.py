"""Catalogo y serie historica sintetica reproducible de F10.

Los datos se generan con el laboratorio F08 y se procesan con el nucleo DSP
F05. Cada lectura declara procedencia ``synthetic``, semilla y SHA-256 de la
senal. No se presenta ninguna inferencia como medicion fisica.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Dict, List, Tuple

import numpy as np

from app.core import dsp, signatures
from app.industrial.domain import Asset, DATA_VERSION, Reading, Sensor
from app.lab import scenarios, sensors, sources

SAMPLE_RATE_HZ = 16000.0
WINDOW_SECONDS = 0.25
BASE_TIME = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
STEP = timedelta(hours=2)
READINGS_PER_CONDITION = 6

ASSETS: Tuple[Asset, ...] = (
    Asset("fan-01", "Ventilador de tiro", "fan", "Zona A", 48, 56, 120, 72,
          "Extraccion principal de linea."),
    Asset("pump-01", "Bomba centrifuga", "pump", "Zona A", 320, 56, 120, 72,
          "Circuito de refrigeracion."),
    Asset("compressor-01", "Compresor de tornillo", "compressor", "Zona B", 48, 268,
          120, 72, "Aire comprimido de planta."),
    Asset("motor-01", "Motor de linea", "motor", "Zona B", 320, 268, 120, 72,
          "Accionamiento de transportador."),
)

# Perfil sintetico por familia: tono, armonicos y modulacion. No representa
# una maquina concreta ni un fallo.
PROFILES: Dict[str, Dict[str, float]] = {
    "fan": {"f0": 120.0, "mod_hz": 12.0, "impulse_rate": 0.0},
    "pump": {"f0": 90.0, "mod_hz": 7.0, "impulse_rate": 0.0},
    "compressor": {"f0": 200.0, "mod_hz": 9.0, "impulse_rate": 6.0},
    "motor": {"f0": 50.0, "mod_hz": 6.0, "impulse_rate": 0.0},
}

CONDITION_PARAMS: Dict[str, Dict[str, float]] = {
    "nominal": {"amplitude": 0.20, "mod_depth": 0.04, "noise": 0.003},
    "carga_alta": {"amplitude": 0.34, "mod_depth": 0.10, "noise": 0.005},
    "carga_baja": {"amplitude": 0.11, "mod_depth": 0.02, "noise": 0.002},
}

CONDITION_ORDER = ("nominal", "carga_alta", "carga_baja")


def _seed(text: str) -> int:
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % (2**31 - 1)


def sensors_for_asset(asset: Asset) -> Tuple[Sensor, ...]:
    return (
        Sensor(
            sensor_id=f"{asset.asset_id}-mic",
            asset_id=asset.asset_id,
            kind="microphone",
            sample_rate_hz=SAMPLE_RATE_HZ,
            channels=1,
            bandwidth_hz=7000.0,
        ),
        Sensor(
            sensor_id=f"{asset.asset_id}-acc",
            asset_id=asset.asset_id,
            kind="accelerometer",
            sample_rate_hz=SAMPLE_RATE_HZ,
            channels=1,
            bandwidth_hz=5000.0,
        ),
    )


def _source_spec(asset: Asset, condition: str, seed: int) -> sources.SourceSpec:
    profile = PROFILES[asset.family]
    cond = CONDITION_PARAMS[condition]
    harmonics = (
        (2, 0.45 * cond["amplitude"]),
        (3, 0.22 * cond["amplitude"]),
        (4, 0.10 * cond["amplitude"]),
    )
    return sources.SourceSpec(
        source_id=f"{asset.asset_id}-{condition}",
        family=asset.family,
        condition=condition,
        fundamental_hz=profile["f0"],
        amplitude=cond["amplitude"],
        harmonics=harmonics,
        modulation_hz=profile["mod_hz"],
        modulation_depth=cond["mod_depth"],
        noise_rms=cond["noise"],
        impulse_rate_hz=profile["impulse_rate"],
        impulse_amplitude=0.03 if profile["impulse_rate"] else 0.0,
        phase_rad=(seed % 628) / 100.0,
    )


@lru_cache(maxsize=512)
def build_scenario(asset_id: str, sensor_id: str, condition: str, seed: int):
    asset = next(a for a in ASSETS if a.asset_id == asset_id)
    sensor = next(s for s in sensors_for_asset(asset) if s.sensor_id == sensor_id)
    spec = scenarios.ScenarioSpec(
        scenario_id=f"{asset_id}-{sensor_id}-{condition}-{seed}",
        description="ventana sintetica F10",
        seed=int(seed),
        sample_rate_hz=SAMPLE_RATE_HZ,
        duration_s=WINDOW_SECONDS,
        channels=1,
        source=_source_spec(asset, condition, seed),
        sensor=sensors.SensorSpec(
            sensor_id=sensor.sensor_id,
            kind=sensor.kind,
            sample_rate_hz=sensor.sample_rate_hz,
            channels=sensor.channels,
            gain=1.0,
            bandwidth_hz=sensor.bandwidth_hz,
            noise_rms=0.0015,
            bit_depth=24,
            full_scale=1.0,
            input_unit=(
                "presion acustica relativa sintetica"
                if sensor.kind == "microphone"
                else "aceleracion relativa sintetica"
            ),
            output_unit="amplitud digital (FS=1.0)",
            calibration_status="uncalibrated_simulation",
        ),
    )
    return scenarios.generate_scenario(spec)


def indicators_for_signal(data: np.ndarray, sample_rate_hz: float) -> Dict[str, float]:
    signal = np.asarray(data, dtype=float)[:, 0]
    signature = signatures.extract_signature(signal, sample_rate_hz)
    features = signature["features"]
    nyquist = sample_rate_hz / 2.0
    rms = dsp.rms_amplitude(signal)
    rms_dbfs = dsp.amplitude_to_dbfs(rms)
    if rms_dbfs is None:
        rms_dbfs = -120.0
    values = {
        "rms_amplitude": float(rms),
        "rms_dbfs": float(rms_dbfs),
        "peak_amplitude": float(dsp.peak_amplitude(signal)),
        "crest_factor": float(features["crest_factor"]),
        "dominant_hz": float(features["dominant_norm"] * nyquist),
        "centroid_hz": float(features["centroid_norm"] * nyquist),
        "flatness": float(features["flatness"]),
        "kurtosis_excess": float(features["kurtosis_excess"]),
        "zero_crossing_rate": float(features["zero_crossing_rate"]),
        "envelope_cv": float(features["envelope_cv"]),
    }
    for band in ("0_500", "500_1000", "1000_2000", "2000_4000", "4000_8000"):
        values[f"band_rel_{band}"] = float(features[f"band_rel_{band}"])
    return values


def _health(asset_id: str, sensor_id: str, index: int) -> Dict[str, object]:
    if asset_id == "pump-01" and sensor_id.endswith("-mic") and index >= 15:
        status = "offline"
        lost, dropped, gaps = 6, 2, 2
    elif asset_id == "compressor-01" and sensor_id.endswith("-acc") and index >= 9:
        status = "degraded"
        lost, dropped, gaps = 3, 1, 1
    else:
        status = "online"
        lost, dropped, gaps = 0, 0, 0
    return {
        "status": status,
        "lost_blocks": lost,
        "buffer_dropped_blocks": dropped,
        "source_gaps": gaps,
        "clock_offset_ns": 3950 + index * 7,
        "delay_ns": 100 + (index % 3) * 4,
        "jitter_ns": round(0.625 * (1 + index % 4), 6),
        "last_sync": "virtual_ntp",
        "loss_invariant_holds": True,
    }


def generate_readings() -> List[Reading]:
    readings: List[Reading] = []
    for asset in ASSETS:
        for sensor in sensors_for_asset(asset):
            for index in range(READINGS_PER_CONDITION * len(CONDITION_ORDER)):
                condition_index = index // READINGS_PER_CONDITION
                condition = CONDITION_ORDER[condition_index]
                seed = _seed(
                    f"{DATA_VERSION}:{asset.asset_id}:{sensor.sensor_id}:{condition}:{index}"
                )
                scenario = build_scenario(
                    asset.asset_id, sensor.sensor_id, condition, seed
                )
                indicators = indicators_for_signal(scenario.data, SAMPLE_RATE_HZ)
                reading_id = (
                    f"RD-{asset.asset_id}-{sensor.kind}-{index:02d}"
                )
                readings.append(
                    Reading(
                        reading_id=reading_id,
                        asset_id=asset.asset_id,
                        sensor_id=sensor.sensor_id,
                        recorded_at=(BASE_TIME + STEP * index).isoformat(),
                        condition=condition,
                        provenance="synthetic",
                        signal_seed=seed,
                        signal_sha256=scenario.sha256,
                        indicators=indicators,
                        acquisition_health=_health(
                            asset.asset_id, sensor.sensor_id, index
                        ),
                        metadata={
                            "scenario_id": scenario.scenario_id,
                            "sample_rate_hz": SAMPLE_RATE_HZ,
                            "samples": int(scenario.data.shape[0]),
                            "duration_s": WINDOW_SECONDS,
                            "channels": 1,
                            "sensor_kind": sensor.kind,
                            "calibration_status": "uncalibrated_simulation",
                            "data_version": DATA_VERSION,
                            "source_truth": scenario.source_truth,
                            "units": "amplitud digital (FS=1.0); dBFS no es SPL",
                            "not_a_fault_diagnosis": True,
                        },
                    )
                )
    readings.sort(key=lambda r: (r.recorded_at, r.asset_id, r.sensor_id))
    return readings


def catalog() -> Dict[str, object]:
    return {
        "assets": [asset.as_dict() for asset in ASSETS],
        "sensors": [
            sensor.as_dict()
            for asset in ASSETS
            for sensor in sensors_for_asset(asset)
        ],
        "conditions": [
            {"condition": key, "label": label}
            for key, label in (
                ("nominal", "Carga nominal"),
                ("carga_alta", "Carga alta"),
                ("carga_baja", "Carga baja"),
            )
        ],
        "data_version": DATA_VERSION,
    }
