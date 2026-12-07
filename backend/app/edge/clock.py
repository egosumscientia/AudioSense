"""Sincronizacion temporal, secuenciacion y discontinuidades F09.

Las formulas de offset/retardo siguen NTPv4 (RFC 5905, seccion 8) y la
estimacion de jitter de llegada sigue RTP (RFC 3550, seccion 6.4.1 y A.8).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

from app.edge.contracts import Discontinuity, SequenceState


@dataclass(frozen=True)
class TimeSyncSample:
    """Intercambio T1..T4 en nanosegundos (reloj local / remoto)."""

    t1_local_ns: int
    t2_remote_ns: int
    t3_remote_ns: int
    t4_local_ns: int

    def __post_init__(self):
        # El reloj remoto puede estar desplazado: no se exige t2 >= t1.
        if self.t3_remote_ns < self.t2_remote_ns:
            raise ValueError("t3 no puede preceder a t2")
        if self.t4_local_ns < self.t1_local_ns:
            raise ValueError("t4 no puede preceder a t1")

    @property
    def offset_ns(self) -> int:
        # RFC 5905: theta = ((T2 - T1) + (T3 - T4)) / 2
        return ((self.t2_remote_ns - self.t1_local_ns) + (
            self.t3_remote_ns - self.t4_local_ns
        )) // 2

    @property
    def delay_ns(self) -> int:
        # RFC 5905: delta = (T4 - T1) - (T3 - T2)
        value = (self.t4_local_ns - self.t1_local_ns) - (
            self.t3_remote_ns - self.t2_remote_ns
        )
        if value < 0:
            raise ValueError("retardo de ida y vuelta negativo")
        return value


class ClockSynchronizer:
    """Estima offset y retardo con mediana y minimo de la muestra."""

    def __init__(self, *, jump_threshold_ns: int = 50_000_000, window: int = 16):
        if jump_threshold_ns < 0:
            raise ValueError("jump_threshold_ns debe ser >= 0")
        if window < 1:
            raise ValueError("window debe ser >= 1")
        self.jump_threshold_ns = int(jump_threshold_ns)
        self.window = int(window)
        self._samples: List[TimeSyncSample] = []
        self.discontinuities = 0

    def add(self, sample: TimeSyncSample) -> Optional[Discontinuity]:
        previous = self.offset_ns
        self._samples.append(sample)
        if len(self._samples) > self.window:
            self._samples.pop(0)
        current = self.offset_ns
        if previous is not None and abs(current - previous) > self.jump_threshold_ns:
            self.discontinuities += 1
            return Discontinuity(
                kind="clock_jump",
                stream_id="clock",
                expected_sequence=previous,
                observed_sequence=current,
                missing_blocks=0,
                detail="salto de offset superior al umbral",
            )
        return None

    @property
    def offset_ns(self) -> Optional[int]:
        if not self._samples:
            return None
        values = sorted(s.offset_ns for s in self._samples)
        mid = len(values) // 2
        if len(values) % 2:
            return values[mid]
        return (values[mid - 1] + values[mid]) // 2

    @property
    def delay_ns(self) -> Optional[int]:
        if not self._samples:
            return None
        return min(s.delay_ns for s in self._samples)

    def status(self) -> dict:
        return {
            "samples": len(self._samples),
            "offset_ns": self.offset_ns,
            "delay_ns": self.delay_ns,
            "discontinuities": self.discontinuities,
        }


class JitterEstimator:
    """Jitter de interarribo RFC 3550 con ganancia 1/16."""

    def __init__(self):
        self.jitter = 0.0
        self._last_arrival: Optional[float] = None
        self._last_sender: Optional[float] = None

    def update(self, arrival: float, sender: float) -> float:
        if self._last_arrival is None:
            self._last_arrival = float(arrival)
            self._last_sender = float(sender)
            return self.jitter
        d = (float(arrival) - self._last_arrival) - (
            float(sender) - self._last_sender
        )
        self.jitter += (abs(d) - self.jitter) / 16.0
        self._last_arrival = float(arrival)
        self._last_sender = float(sender)
        return self.jitter


class SequenceTracker:
    """Detecta huecos, duplicados y desorden sin perder bloques validos."""

    def __init__(self, stream_id: str):
        if not stream_id:
            raise ValueError("stream_id es obligatorio")
        self.stream_id = stream_id
        self.last_sequence: Optional[int] = None
        self.last_end_sample: Optional[int] = None
        self.missing_blocks = 0
        self.duplicates = 0
        self.discontinuities = 0

    def observe(
        self, sequence: int, start_sample: int, n_samples: int
    ) -> SequenceState:
        if int(sequence) < 0 or int(start_sample) < 0 or int(n_samples) < 1:
            raise ValueError("secuencia y muestras deben ser validas")
        if self.last_sequence is None:
            self.last_sequence = int(sequence)
            self.last_end_sample = int(start_sample) + int(n_samples)
            return SequenceState(accepted=True, duplicate=False)

        if int(sequence) <= self.last_sequence:
            self.duplicates += 1
            return SequenceState(
                accepted=False,
                duplicate=True,
                discontinuity=Discontinuity(
                    kind="duplicate",
                    stream_id=self.stream_id,
                    expected_sequence=self.last_sequence + 1,
                    observed_sequence=int(sequence),
                    missing_blocks=0,
                    detail="secuencia ya observada; se rechaza de forma idempotente",
                ),
            )

        discontinuity = None
        expected = self.last_sequence + 1
        if int(sequence) > expected:
            missing = int(sequence) - expected
            self.missing_blocks += missing
            self.discontinuities += 1
            discontinuity = Discontinuity(
                kind="sequence_gap",
                stream_id=self.stream_id,
                expected_sequence=expected,
                observed_sequence=int(sequence),
                missing_blocks=missing,
                detail="hueco de secuencia detectado",
            )
        elif self.last_end_sample is not None and int(start_sample) != self.last_end_sample:
            self.discontinuities += 1
            discontinuity = Discontinuity(
                kind="sample_gap",
                stream_id=self.stream_id,
                expected_sequence=expected,
                observed_sequence=int(sequence),
                missing_blocks=0,
                detail=(
                    f"muestra inicial {int(start_sample)} distinta de "
                    f"{self.last_end_sample}"
                ),
            )

        self.last_sequence = int(sequence)
        self.last_end_sample = int(start_sample) + int(n_samples)
        return SequenceState(
            accepted=True, duplicate=False, discontinuity=discontinuity
        )

    def status(self) -> dict:
        return {
            "stream_id": self.stream_id,
            "last_sequence": self.last_sequence,
            "missing_blocks": self.missing_blocks,
            "duplicates": self.duplicates,
            "discontinuities": self.discontinuities,
        }


def nearest_rank_percentile(values: Sequence[float], percent: float) -> float:
    """Percentil por rango cercano (NIST/SEMATECH, 1.3.5.6).

    Para n valores ordenados x(1)..x(n), el percentil p es x(k) con
    k = ceil(p/100 * n), 0 < p <= 100.
    """

    if not values:
        raise ValueError("values no puede estar vacio")
    if not 0 < float(percent) <= 100:
        raise ValueError("percent debe estar en (0, 100]")
    ordered = sorted(float(v) for v in values)
    import math

    k = max(1, math.ceil(float(percent) / 100.0 * len(ordered)))
    return ordered[k - 1]
