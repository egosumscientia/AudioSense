"""Salud de dispositivos y flujos de adquisicion (F09)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from app.edge.contracts import BlockEnvelope, DeviceStatus


@dataclass(frozen=True)
class HealthEvent:
    stream_id: str
    previous: DeviceStatus
    current: DeviceStatus
    at_monotonic_ns: int
    reason: str

    def as_dict(self) -> dict:
        return {
            "stream_id": self.stream_id,
            "previous": self.previous.value,
            "current": self.current.value,
            "at_monotonic_ns": int(self.at_monotonic_ns),
            "reason": self.reason,
        }


@dataclass
class _StreamHealth:
    status: DeviceStatus = DeviceStatus.UNKNOWN
    last_sequence: Optional[int] = None
    last_block_ns: Optional[int] = None
    blocks: int = 0
    transitions: int = 0


class DeviceHealthMonitor:
    """Maquina de estados UNKNOWN/ONLINE/DEGRADED/OFFLINE/RECONNECTING.

    Los umbrales son de software, configurables y declarados; no son
    diagnostico de fallo del activo.
    """

    def __init__(self, *, degraded_after_ns: int = 2_000_000_000, offline_after_ns: int = 5_000_000_000):
        if degraded_after_ns < 0 or offline_after_ns <= degraded_after_ns:
            raise ValueError("se exige 0 <= degraded_after_ns < offline_after_ns")
        self.degraded_after_ns = int(degraded_after_ns)
        self.offline_after_ns = int(offline_after_ns)
        self._streams: Dict[str, _StreamHealth] = {}
        self.events: List[HealthEvent] = []

    def _state(self, stream_id: str) -> _StreamHealth:
        if stream_id not in self._streams:
            self._streams[stream_id] = _StreamHealth()
        return self._streams[stream_id]

    def _transition(
        self, stream_id: str, current: DeviceStatus, at_ns: int, reason: str
    ) -> Optional[HealthEvent]:
        state = self._state(stream_id)
        if state.status is current:
            return None
        event = HealthEvent(
            stream_id=stream_id,
            previous=state.status,
            current=current,
            at_monotonic_ns=int(at_ns),
            reason=reason,
        )
        state.status = current
        state.transitions += 1
        self.events.append(event)
        return event

    def observe_block(self, block: BlockEnvelope, now_ns: int) -> Optional[HealthEvent]:
        state = self._state(block.stream_id)
        state.blocks += 1
        state.last_sequence = block.sequence
        state.last_block_ns = int(now_ns)
        if state.status in (DeviceStatus.OFFLINE, DeviceStatus.RECONNECTING):
            return self._transition(
                block.stream_id, DeviceStatus.ONLINE, now_ns, "bloque recibido tras reconexion"
            )
        if state.status is DeviceStatus.UNKNOWN:
            return self._transition(
                block.stream_id, DeviceStatus.ONLINE, now_ns, "primer bloque recibido"
            )
        return None

    def mark_degraded(self, stream_id: str, now_ns: int, reason: str) -> Optional[HealthEvent]:
        state = self._state(stream_id)
        if state.status in (DeviceStatus.OFFLINE, DeviceStatus.RECONNECTING):
            return None
        return self._transition(stream_id, DeviceStatus.DEGRADED, now_ns, reason)

    def mark_reconnecting(self, stream_id: str, now_ns: int, reason: str) -> Optional[HealthEvent]:
        return self._transition(stream_id, DeviceStatus.RECONNECTING, now_ns, reason)

    def mark_offline(self, stream_id: str, now_ns: int, reason: str) -> Optional[HealthEvent]:
        return self._transition(stream_id, DeviceStatus.OFFLINE, now_ns, reason)

    def check(self, now_ns: int) -> List[HealthEvent]:
        events = []
        for stream_id, state in self._streams.items():
            if state.last_block_ns is None:
                continue
            elapsed = int(now_ns) - state.last_block_ns
            if elapsed >= self.offline_after_ns and state.status is not DeviceStatus.OFFLINE:
                event = self.mark_offline(stream_id, now_ns, "sin bloques: umbral offline")
            elif elapsed >= self.degraded_after_ns and state.status is DeviceStatus.ONLINE:
                event = self._transition(
                    stream_id, DeviceStatus.DEGRADED, now_ns, "sin bloques: umbral degradado"
                )
            else:
                event = None
            if event is not None:
                events.append(event)
        return events

    def snapshot(self, stream_id: str) -> dict:
        state = self._state(stream_id)
        return {
            "stream_id": stream_id,
            "status": state.status.value,
            "last_sequence": state.last_sequence,
            "last_block_monotonic_ns": state.last_block_ns,
            "blocks": state.blocks,
            "transitions": state.transitions,
        }

    def all_snapshots(self) -> Dict[str, dict]:
        return {sid: self.snapshot(sid) for sid in self._streams}
