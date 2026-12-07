"""Inyeccion determinista de fallos sobre fuentes de adquisicion F09.

No sustituye hardware: envuelve una fuente ``AcquisitionSource`` y simula
desconexion, reconexion, huecos de secuencia y duplicados para validar los
contratos del Edge.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.lab.acquisition import AcquiredFrame, AcquisitionSource


class FaultInjectionSource:
    """Fuente con guion de fallos; no altera los datos simulados originales."""

    def __init__(
        self,
        inner: AcquisitionSource,
        *,
        disconnect_at_read: Optional[int] = None,
        disconnect_reads: int = 3,
        skip_after_reconnect: int = 0,
        duplicate_at_read: Optional[int] = None,
    ):
        if disconnect_reads < 1:
            raise ValueError("disconnect_reads debe ser >= 1")
        if skip_after_reconnect < 0:
            raise ValueError("skip_after_reconnect debe ser >= 0")
        self.inner = inner
        self.disconnect_at_read = disconnect_at_read
        self.disconnect_reads = int(disconnect_reads)
        self.skip_after_reconnect = int(skip_after_reconnect)
        self.duplicate_at_read = duplicate_at_read
        self._read_calls = 0
        self._outage_remaining = 0
        self._skip_remaining = 0
        self._pending_duplicate: Optional[AcquiredFrame] = None
        self.outages = 0
        self.skipped_frames = 0
        self.duplicated_frames = 0
        self._opened = False

    def open(self) -> Dict[str, Any]:
        info = self.inner.open()
        self._opened = True
        return dict(info)

    def read(self, n_samples: int) -> Optional[AcquiredFrame]:
        if not self._opened:
            raise RuntimeError("la fuente no esta abierta")
        if self._pending_duplicate is not None:
            frame = self._pending_duplicate
            self._pending_duplicate = None
            self.duplicated_frames += 1
            return frame

        self._read_calls += 1
        if self.disconnect_at_read is not None and self._read_calls == self.disconnect_at_read:
            self._outage_remaining = self.disconnect_reads
            self._skip_remaining = self.skip_after_reconnect
            self.outages += 1
        if self._outage_remaining > 0:
            self._outage_remaining -= 1
            raise ConnectionError("fuente desconectada (simulada)")

        while self._skip_remaining > 0:
            dropped = self.inner.read(n_samples)
            if dropped is None:
                self._skip_remaining = 0
                return None
            self._skip_remaining -= 1
            self.skipped_frames += 1

        frame = self.inner.read(n_samples)
        if frame is None:
            return None
        if self.duplicate_at_read is not None and self._read_calls == self.duplicate_at_read:
            self._pending_duplicate = frame
        return frame

    def close(self) -> None:
        self.inner.close()
        self._opened = False

    def status(self) -> dict:
        return {
            "outages": self.outages,
            "skipped_frames": self.skipped_frames,
            "duplicated_frames": self.duplicated_frames,
        }
