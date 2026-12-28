"""Escenarios sintéticos reproducibles del laboratorio F08."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Dict

import numpy as np

from app.lab import sensors, sources


@dataclass(frozen=True)
class ScenarioSpec:
    scenario_id: str
    description: str
    seed: int
    sample_rate_hz: float
    duration_s: float
    channels: int
    source: sources.SourceSpec
    sensor: sensors.SensorSpec

    def __post_init__(self):
        if not self.scenario_id or not self.description:
            raise ValueError("scenario_id y description son obligatorios")
        if isinstance(self.seed, bool) or not isinstance(self.seed, (int, np.integer)) or int(self.seed) < 0:
            raise ValueError("seed debe ser >= 0")
        if isinstance(self.sample_rate_hz, bool) or not isinstance(self.sample_rate_hz, (int, float)) or not np.isfinite(self.sample_rate_hz) or self.sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz debe ser > 0")
        if isinstance(self.duration_s, bool) or not isinstance(self.duration_s, (int, float)) or not np.isfinite(self.duration_s) or self.duration_s <= 0:
            raise ValueError("duration_s debe ser > 0")
        if isinstance(self.channels, bool) or not isinstance(self.channels, (int, np.integer)) or int(self.channels) < 1:
            raise ValueError("channels debe ser >= 1")
        if float(self.sensor.sample_rate_hz) != float(self.sample_rate_hz):
            raise ValueError("sensor y escenario deben compartir sample_rate_hz")
        if int(self.sensor.channels) != int(self.channels):
            raise ValueError("sensor y escenario deben compartir channels")


@dataclass(frozen=True)
class ScenarioResult:
    scenario_id: str
    data: np.ndarray
    sample_rate_hz: float
    channels: int
    seed: int
    source_truth: Dict[str, Any]
    sensor_metadata: Dict[str, Any]
    sha256: str
    metadata: Dict[str, Any]

    def manifest(self) -> Dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "sha256": self.sha256,
            "sample_rate_hz": self.sample_rate_hz,
            "channels": self.channels,
            "samples": int(self.data.shape[0]),
            "duration_s": float(self.data.shape[0] / self.sample_rate_hz),
            "seed": self.seed,
            "provenance": "synthetic",
            "source_truth": self.source_truth,
            "sensor": self.sensor_metadata,
            "metadata": self.metadata,
        }


def generate_scenario(spec: ScenarioSpec) -> ScenarioResult:
    source_data, source_truth = sources.render_source(
        spec.source,
        spec.sample_rate_hz,
        spec.duration_s,
        seed=spec.seed,
        channels=spec.channels,
    )
    data, sensor_metadata = sensors.apply_sensor(
        source_data, spec.sensor, seed=spec.seed + 1
    )
    digest = hashlib.sha256(np.asarray(data, dtype="<f8").tobytes()).hexdigest()
    metadata = {
        "scenario_id": spec.scenario_id,
        "description": spec.description,
        "seed": int(spec.seed),
        "sample_rate_hz": float(spec.sample_rate_hz),
        "duration_s": float(spec.duration_s),
        "channels": int(spec.channels),
        "provenance": "synthetic",
        "source_id": spec.source.source_id,
        "sensor_id": spec.sensor.sensor_id,
        "units": {
            "source_input": spec.sensor.input_unit,
            "sensor_output": spec.sensor.output_unit,
        },
        "calibration_status": spec.sensor.calibration_status,
        "not_a_fault_diagnosis": True,
    }
    return ScenarioResult(
        scenario_id=spec.scenario_id,
        data=np.asarray(data, dtype=float),
        sample_rate_hz=float(spec.sample_rate_hz),
        channels=int(spec.channels),
        seed=int(spec.seed),
        source_truth=source_truth,
        sensor_metadata=sensor_metadata,
        sha256=digest,
        metadata=metadata,
    )
