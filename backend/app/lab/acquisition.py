"""Interfaz de adquisición extensible y fuente simulada F08.

Cualquier dispositivo futuro (audio o vibración) puede implementar
``AcquisitionSource``. La implementación incluida es puramente simulada y
declara procedencia ``synthetic``; no requiere hardware.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Protocol, runtime_checkable

import numpy as np

from app.lab.scenarios import ScenarioResult


@dataclass(frozen=True)
class AcquiredFrame:
    data: np.ndarray
    sample_rate_hz: float
    channels: int
    frame_index: int
    start_sample: int
    timestamps_s: np.ndarray
    metadata: Dict[str, Any]


@runtime_checkable
class AcquisitionSource(Protocol):
    """Contrato mínimo para una fuente de adquisición."""

    def open(self) -> Dict[str, Any]:
        ...

    def read(self, n_samples: int) -> Optional[AcquiredFrame]:
        ...

    def close(self) -> None:
        ...


class SimulatedAcquisitionSource:
    """Fuente de bloques sobre un escenario sintético reproducible."""

    def __init__(self, scenario: ScenarioResult, *, block_size: int = 1024):
        if block_size < 1:
            raise ValueError("block_size debe ser >= 1")
        self.scenario = scenario
        self.block_size = int(block_size)
        self._position = 0
        self._frame_index = 0
        self._opened = False

    def open(self) -> Dict[str, Any]:
        self._opened = True
        return {
            "scenario_id": self.scenario.scenario_id,
            "sample_rate_hz": self.scenario.sample_rate_hz,
            "channels": self.scenario.channels,
            "provenance": "synthetic",
            "calibration_status": self.scenario.sensor_metadata.get(
                "calibration_status", "uncalibrated_simulation"
            ),
            "sensor": dict(self.scenario.sensor_metadata),
        }

    def read(self, n_samples: int) -> Optional[AcquiredFrame]:
        if not self._opened:
            raise RuntimeError("la fuente no esta abierta")
        if n_samples < 1:
            raise ValueError("n_samples debe ser >= 1")
        if self._position >= self.scenario.data.shape[0]:
            return None
        end = min(self._position + int(n_samples), self.scenario.data.shape[0])
        data = np.array(self.scenario.data[self._position : end], copy=True)
        frame = AcquiredFrame(
            data=data,
            sample_rate_hz=self.scenario.sample_rate_hz,
            channels=self.scenario.channels,
            frame_index=self._frame_index,
            start_sample=self._position,
            timestamps_s=np.arange(self._position, end) / self.scenario.sample_rate_hz,
            metadata={
                "scenario_id": self.scenario.scenario_id,
                "provenance": "synthetic",
                "block_size": int(n_samples),
                "final_partial": bool(end - self._position < n_samples),
            },
        )
        self._position = end
        self._frame_index += 1
        return frame

    def read_all(self, n_samples: int = 1024) -> np.ndarray:
        if not self._opened:
            self.open()
        frames = []
        while True:
            frame = self.read(n_samples)
            if frame is None:
                break
            frames.append(frame.data)
        return np.vstack(frames) if frames else np.empty((0, self.scenario.channels))

    def close(self) -> None:
        self._opened = False
