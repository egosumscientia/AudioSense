"""Ingesta multisensor F09.2 sobre la infraestructura F09.0.

Reutiliza ``BlockEnvelope``, ``SegmentStore``, buffer acotado y
``SequenceTracker``. Anade validacion de registro/canales, sidecar de calidad y
registros idempotentes de variables y eventos. Toda perdida se contabiliza.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from app.acquisition.contracts import (
    CalibrationStatus,
    ChannelQuality,
    EventRecord,
    OperationalSample,
    QualityStatus,
    SampledSignal,
)
from app.acquisition.registry import DeviceRegistry
from app.acquisition.stores import AcquisitionStores
from app.edge.buffer import BoundedBlockBuffer, OverflowPolicy
from app.edge.clock import SequenceTracker
from app.edge.contracts import BlockEnvelope, GapKind, make_block
from app.lab.acquisition import AcquisitionSource


@dataclass(frozen=True)
class IngestionOutcome:
    kind: str
    record_id: str
    written: bool
    duplicate: bool = False
    gap_blocks: int = 0
    out_of_order: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "record_id": self.record_id,
            "written": self.written,
            "duplicate": self.duplicate,
            "gap_blocks": int(self.gap_blocks),
            "out_of_order": self.out_of_order,
        }


@dataclass
class _StreamState:
    stream_id: str
    first_sequence: Optional[int] = None
    last_sequence: Optional[int] = None
    received: int = 0
    persisted: int = 0
    duplicates: int = 0
    gap_blocks: int = 0
    out_of_order: int = 0


@dataclass
class _SessionState:
    """Sesion logica de un flujo; cambia tras un reinicio del dispositivo."""

    session_id: int
    first_sha256: str
    last_sequence: int
    last_end_sample: int
    last_sha256: str
    first_hashes: set[str] = field(default_factory=set)


class IngestionService:
    """Ingesta concurrente de senales, variables y eventos."""

    def __init__(
        self,
        registry: DeviceRegistry,
        root,
        *,
        fsync_each: bool = False,
        clock=time.monotonic_ns,
    ):
        self.registry = registry
        self.stores = AcquisitionStores(root, fsync_each=fsync_each)
        self.clock = clock
        self._lock = threading.RLock()
        self._trackers: Dict[str, SequenceTracker] = {}
        self._streams: Dict[str, _StreamState] = {}
        self._stream_devices: Dict[str, str] = {}
        self._sessions: Dict[str, _SessionState] = {}
        self._session_ranges: Dict[str, Dict[int, Tuple[int, int]]] = {}
        self._opened = False
        self._recovery: Dict[str, Any] = {}

    def open(self) -> Dict[str, Any]:
        with self._lock:
            if self._opened:
                return self._recovery
            self._recovery = self.stores.open()
            report = self.stores.sampled.recovery
            first_hashes: Dict[str, set[str]] = {}
            for row in report.sessions:
                first_hashes.setdefault(row.stream_id, set()).add(row.first_sha256)
            for row in report.sessions:
                self._claim_stream(row.device_id, row.stream_id)
                state = self._state(row.stream_id)
                state.persisted += int(row.blocks)
                state.gap_blocks += int(row.gap_blocks)
                self._note_sequence(state, int(row.first_sequence))
                self._note_sequence(state, int(row.last_sequence))
                self._note_session_range(
                    row.stream_id, row.session_id, int(row.first_sequence)
                )
                self._note_session_range(
                    row.stream_id, row.session_id, int(row.last_sequence)
                )
                session_id = 0 if row.session_id is None else int(row.session_id)
                current = self._sessions.get(row.stream_id)
                if current is None or session_id >= current.session_id:
                    self._sessions[row.stream_id] = _SessionState(
                        session_id=session_id,
                        first_sha256=row.first_sha256,
                        last_sequence=int(row.last_sequence),
                        last_end_sample=int(row.last_end_sample),
                        last_sha256=row.last_sha256,
                        first_hashes=set(first_hashes[row.stream_id]),
                    )
                    tracker = SequenceTracker(row.stream_id)
                    tracker.last_sequence = int(row.last_sequence)
                    tracker.last_end_sample = int(row.last_end_sample)
                    self._trackers[row.stream_id] = tracker
            self._opened = True
            return self._recovery

    def close(self) -> None:
        with self._lock:
            self.stores.close()
            self._opened = False

    def _ensure_open(self) -> None:
        if not self._opened:
            self.open()

    def _tracker(self, stream_id: str) -> SequenceTracker:
        if stream_id not in self._trackers:
            self._trackers[stream_id] = SequenceTracker(stream_id)
        return self._trackers[stream_id]

    def _state(self, stream_id: str) -> _StreamState:
        if stream_id not in self._streams:
            self._streams[stream_id] = _StreamState(stream_id)
        return self._streams[stream_id]

    @staticmethod
    def _note_sequence(state: _StreamState, sequence: int) -> None:
        sequence = int(sequence)
        if state.first_sequence is None or sequence < state.first_sequence:
            state.first_sequence = sequence
        if state.last_sequence is None or sequence > state.last_sequence:
            state.last_sequence = sequence

    def _note_session_range(
        self, stream_id: str, session_id: Optional[int], sequence: int
    ) -> None:
        key = 0 if session_id is None else int(session_id)
        ranges = self._session_ranges.setdefault(stream_id, {})
        first, last = ranges.get(key, (int(sequence), int(sequence)))
        ranges[key] = (min(first, int(sequence)), max(last, int(sequence)))

    def _session_for_block(self, block: BlockEnvelope) -> int:
        """Asigna sesion; detecta reinicio por secuencia 0 con datos nuevos."""

        current = self._sessions.get(block.stream_id)
        if block.session_id is not None:
            session_id = int(block.session_id)
            if current is None or current.session_id != session_id:
                self._sessions[block.stream_id] = _SessionState(
                    session_id=session_id,
                    first_sha256=block.data_sha256,
                    last_sequence=block.sequence,
                    last_end_sample=block.start_sample + block.n_samples,
                    last_sha256=block.data_sha256,
                    first_hashes={block.data_sha256},
                )
                self._trackers[block.stream_id] = SequenceTracker(block.stream_id)
            return session_id
        if current is None:
            self._sessions[block.stream_id] = _SessionState(
                session_id=0,
                first_sha256=block.data_sha256,
                last_sequence=block.sequence,
                last_end_sample=block.start_sample + block.n_samples,
                last_sha256=block.data_sha256,
                first_hashes={block.data_sha256},
            )
            return 0
        if block.sequence > current.last_sequence:
            return current.session_id
        if (
            block.sequence == current.last_sequence
            and block.start_sample + block.n_samples == current.last_end_sample
            and block.data_sha256 == current.last_sha256
        ):
            return current.session_id
        if block.sequence == 0 and block.data_sha256 in current.first_hashes:
            return current.session_id
        if block.sequence == 0 and block.data_sha256 != current.first_sha256:
            session_id = current.session_id + 1
            self._sessions[block.stream_id] = _SessionState(
                session_id=session_id,
                first_sha256=block.data_sha256,
                last_sequence=block.sequence,
                last_end_sample=block.start_sample + block.n_samples,
                last_sha256=block.data_sha256,
                first_hashes=current.first_hashes | {block.data_sha256},
            )
            self._trackers[block.stream_id] = SequenceTracker(block.stream_id)
            return session_id
        return current.session_id

    @staticmethod
    def _rebuild_block(block: BlockEnvelope, session_id: int) -> BlockEnvelope:
        return make_block(
            device_id=block.device_id,
            stream_id=block.stream_id,
            sequence=block.sequence,
            start_sample=block.start_sample,
            sample_rate_hz=block.sample_rate_hz,
            acquired_monotonic_ns=block.acquired_monotonic_ns,
            device_time_ns=block.device_time_ns,
            payload=block.payload,
            provenance=block.provenance,
            calibration_status=block.calibration_status,
            units=block.units,
            session_id=session_id,
        )

    @staticmethod
    def _sidecar_with_session(
        sidecar: Dict[str, Any], block_id: str, session_id: int
    ) -> Dict[str, Any]:
        updated = dict(sidecar)
        updated["block_id"] = block_id
        updated["session_id"] = session_id
        return updated

    def _advance_session(self, block: BlockEnvelope, session_id: int) -> None:
        current = self._sessions.get(block.stream_id)
        if current is None or current.session_id != session_id:
            self._sessions[block.stream_id] = _SessionState(
                session_id=session_id,
                first_sha256=block.data_sha256,
                last_sequence=block.sequence,
                last_end_sample=block.start_sample + block.n_samples,
                last_sha256=block.data_sha256,
                first_hashes={block.data_sha256},
            )
            return
        current.last_sequence = block.sequence
        current.last_end_sample = block.start_sample + block.n_samples
        current.last_sha256 = block.data_sha256

    def _claim_stream(self, device_id: str, stream_id: str) -> None:
        owner = self._stream_devices.get(stream_id)
        if owner is None:
            self._stream_devices[stream_id] = device_id
        elif owner != device_id:
            raise ValueError(
                f"stream_id {stream_id!r} ya pertenece a {owner!r}; "
                "use un stream_id unico por dispositivo"
            )

    def _validate_signal(self, signal: SampledSignal) -> None:
        self._claim_stream(signal.device_id, signal.stream_id)
        device = self.registry.get(signal.device_id)
        available = {channel.channel_id: channel for channel in device.channels}
        for index, channel_id in enumerate(signal.channel_ids):
            if channel_id not in available:
                raise ValueError(f"canal no registrado: {channel_id}")
            channel = available[channel_id]
            if not channel.enabled:
                raise ValueError(f"canal deshabilitado: {channel_id}")
            if channel.sample_rate_hz is not None and (
                abs(channel.sample_rate_hz - signal.sample_rate_hz) > 1e-9
            ):
                raise ValueError(
                    f"frecuencia de {channel_id} no coincide con el bloque"
                )
            if signal.units[index] != channel.unit:
                raise ValueError(
                    f"unidad de {channel_id} no coincide: {signal.units[index]} != {channel.unit}"
                )

    def _append_event(self, event: EventRecord) -> IngestionOutcome:
        outcome = self.stores.events.append(event.record_id, event.as_dict())
        return IngestionOutcome("event", event.record_id, outcome.written, outcome.duplicate)

    def _gap_event(
        self,
        *,
        device_id: str,
        stream_id: str,
        start: int,
        end: int,
        missing: int,
        now_ns: int,
        kind: str,
        detail: str,
    ) -> None:
        event = EventRecord(
            device_id=device_id,
            event_id=f"gap-{stream_id}-{start}-{end}",
            timestamp_ns=now_ns,
            event_type=kind,
            severity="warning",
            code="GAP",
            message=detail,
            quality=QualityStatus.SUSPECT,
            metadata={
                "stream_id": stream_id,
                "sequence_start": int(start),
                "sequence_end": int(end),
                "missing_blocks": int(missing),
            },
        )
        self._append_event(event)

    def ingest_signal(self, signal: SampledSignal) -> IngestionOutcome:
        if not isinstance(signal, SampledSignal):
            raise TypeError("se esperaba SampledSignal")
        self._ensure_open()
        self._validate_signal(signal)
        block = signal.to_block()
        sidecar = signal.sidecar()
        return self._append_block(block, sidecar)

    def ingest_block(self, block: BlockEnvelope, sidecar: Dict[str, Any]) -> IngestionOutcome:
        """Ingesta un bloque ya construido (usado por el buffer acotado)."""

        if not isinstance(block, BlockEnvelope):
            raise TypeError("se esperaba BlockEnvelope")
        quality = tuple(
            ChannelQuality(
                channel_id=row["channel_id"],
                status=row.get("status", "good"),
                flags=tuple(row.get("flags", ())),
                score=row.get("score"),
            )
            for row in sidecar.get("quality", [])
        )
        signal = SampledSignal(
            device_id=block.device_id,
            stream_id=block.stream_id,
            sequence=block.sequence,
            start_sample=block.start_sample,
            sample_rate_hz=block.sample_rate_hz,
            channel_ids=tuple(sidecar["channel_ids"]),
            acquired_monotonic_ns=block.acquired_monotonic_ns,
            device_time_ns=block.device_time_ns,
            payload=block.payload,
            units=tuple(sidecar["units"]),
            quality=quality,
            provenance=block.provenance,
            calibration_status=block.calibration_status,
            session_id=block.session_id,
        )
        return self.ingest_signal(signal)

    def _append_block(
        self, block: BlockEnvelope, sidecar: Dict[str, Any]
    ) -> IngestionOutcome:
        now_ns = int(self.clock())
        with self._lock:
            session_id = self._session_for_block(block)
            if block.session_id != session_id:
                block = self._rebuild_block(block, session_id)
                sidecar = self._sidecar_with_session(
                    sidecar, block.block_id, session_id
                )
            stream = self._state(block.stream_id)
            tracker = self._tracker(block.stream_id)
            state = tracker.observe(block.sequence, block.start_sample, block.n_samples)
            if state.duplicate:
                stream.duplicates += 1
                return IngestionOutcome("sampled_signal", block.block_id, False, duplicate=True)
            missing = 0
            if state.discontinuity is not None:
                missing = int(state.discontinuity.missing_blocks)
                if missing:
                    stream.gap_blocks += missing
                    self._gap_event(
                        device_id=block.device_id,
                        stream_id=block.stream_id,
                        start=state.discontinuity.expected_sequence,
                        end=state.discontinuity.observed_sequence - 1,
                        missing=missing,
                        now_ns=now_ns,
                        kind=state.discontinuity.kind,
                        detail=state.discontinuity.detail,
                    )
                elif state.discontinuity.kind == "sample_gap":
                    self._gap_event(
                        device_id=block.device_id,
                        stream_id=block.stream_id,
                        start=state.discontinuity.expected_sequence,
                        end=state.discontinuity.observed_sequence,
                        missing=0,
                        now_ns=now_ns,
                        kind="sample_gap",
                        detail=state.discontinuity.detail,
                    )
            appended = self.stores.sampled.append(block)
            if appended.duplicate:
                stream.duplicates += 1
                return IngestionOutcome("sampled_signal", block.block_id, False, duplicate=True)
            if appended.out_of_order:
                stream.out_of_order += 1
                return IngestionOutcome(
                    "sampled_signal", block.block_id, False, out_of_order=True
                )
            self.stores.quality.append(block.block_id, sidecar)
            self._note_sequence(stream, block.sequence)
            self._note_session_range(block.stream_id, session_id, block.sequence)
            self._advance_session(block, session_id)
            stream.received += 1
            stream.persisted += 1
            return IngestionOutcome(
                "sampled_signal", block.block_id, True, gap_blocks=missing
            )

    def record_dropped(
        self, blocks: Sequence[BlockEnvelope], *, kind: str = "buffer_overflow"
    ) -> int:
        """Contabiliza bloques descartados por un buffer acotado."""

        if not blocks:
            return 0
        now_ns = int(self.clock())
        total = 0
        with self._lock:
            for block in sorted(blocks, key=lambda item: item.sequence):
                session_id = self._session_for_block(block)
                if block.session_id != session_id:
                    block = self._rebuild_block(block, session_id)
                stream = self._state(block.stream_id)
                tracker = self._tracker(block.stream_id)
                state = tracker.observe(block.sequence, block.start_sample, block.n_samples)
                if state.duplicate:
                    continue
                if state.discontinuity is not None and state.discontinuity.missing_blocks:
                    stream.gap_blocks += state.discontinuity.missing_blocks
                    self._gap_event(
                        device_id=block.device_id,
                        stream_id=block.stream_id,
                        start=state.discontinuity.expected_sequence,
                        end=state.discontinuity.observed_sequence - 1,
                        missing=state.discontinuity.missing_blocks,
                        now_ns=now_ns,
                        kind=state.discontinuity.kind,
                        detail=state.discontinuity.detail,
                    )
                stream.gap_blocks += 1
                self._note_sequence(stream, block.sequence)
                self._note_session_range(block.stream_id, session_id, block.sequence)
                self._advance_session(block, session_id)
                total += 1 + (
                    state.discontinuity.missing_blocks if state.discontinuity else 0
                )
                self._gap_event(
                    device_id=block.device_id,
                    stream_id=block.stream_id,
                    start=block.sequence,
                    end=block.sequence,
                    missing=1,
                    now_ns=now_ns,
                    kind=kind,
                    detail="bloque descartado por buffer acotado",
                )
            return total

    def ingest_variable(self, sample: OperationalSample) -> IngestionOutcome:
        if not isinstance(sample, OperationalSample):
            raise TypeError("se esperaba OperationalSample")
        self._ensure_open()
        self.registry.get(sample.device_id)
        with self._lock:
            outcome = self.stores.variables.append(sample.record_id, sample.as_dict())
        return IngestionOutcome(
            "operational_variable", sample.record_id, outcome.written, outcome.duplicate
        )

    def ingest_event(self, event: EventRecord) -> IngestionOutcome:
        if not isinstance(event, EventRecord):
            raise TypeError("se esperaba EventRecord")
        self._ensure_open()
        self.registry.get(event.device_id)
        with self._lock:
            return self._append_event(event)

    def recover(self) -> Dict[str, Any]:
        self._ensure_open()
        sampled_keys = self.stores.sampled.block_ids()
        quality_keys = self.stores.quality.keys()
        return {
            "sampled": self.stores.sampled.recovery.summary(),
            "quality": self.stores.quality.recovery.summary(),
            "variables": self.stores.variables.recovery.summary(),
            "events": self.stores.events.recovery.summary(),
            "sampled_without_quality_sidecar": len(sampled_keys - quality_keys),
            "quality_sidecar_without_block": len(quality_keys - sampled_keys),
        }

    def status(self) -> Dict[str, Any]:
        with self._lock:
            streams = []
            totals = {
                "received": 0,
                "persisted": 0,
                "duplicates": 0,
                "gap_blocks": 0,
                "out_of_order": 0,
                "expected": 0,
                "unaccounted": 0,
            }
            for stream_id in sorted(self._streams):
                stream = self._streams[stream_id]
                expected = sum(
                    last - first + 1
                    for first, last in self._session_ranges.get(
                        stream_id, {}
                    ).values()
                )
                unaccounted = expected - stream.persisted - stream.gap_blocks
                row = {
                    "stream_id": stream_id,
                    "first_sequence": stream.first_sequence,
                    "last_sequence": stream.last_sequence,
                    "expected_blocks": expected,
                    "received_blocks": stream.received,
                    "persisted_blocks": stream.persisted,
                    "duplicate_blocks": stream.duplicates,
                    "gap_blocks": stream.gap_blocks,
                    "out_of_order_blocks": stream.out_of_order,
                    "unaccounted_loss_blocks": unaccounted,
                }
                streams.append(row)
                totals["received"] += row["received_blocks"]
                totals["persisted"] += row["persisted_blocks"]
                totals["duplicates"] += row["duplicate_blocks"]
                totals["gap_blocks"] += row["gap_blocks"]
                totals["out_of_order"] += row["out_of_order_blocks"]
                totals["expected"] += expected
                totals["unaccounted"] += unaccounted
            return {
                "streams": streams,
                "totals": totals,
                "stores": self.stores.status(),
                "loss_invariant_holds": totals["unaccounted"] == 0,
                "variables": len(self.stores.variables._seen),
                "events": len(self.stores.events._seen),
            }


class BufferedIngestor:
    """Buffer acotado por flujo delante de la ingesta; descarte explicito."""

    def __init__(
        self,
        service: IngestionService,
        *,
        capacity: int = 8,
        policy: OverflowPolicy = OverflowPolicy.DROP_OLDEST,
    ):
        self.service = service
        self._buffers: Dict[str, BoundedBlockBuffer] = {}
        self.capacity = int(capacity)
        self.policy = OverflowPolicy(policy)
        self._sidecars: Dict[str, Dict[str, Any]] = {}
        self.dropped_blocks = 0

    def _buffer(self, stream_id: str) -> BoundedBlockBuffer:
        if stream_id not in self._buffers:
            self._buffers[stream_id] = BoundedBlockBuffer(self.capacity, self.policy)
        return self._buffers[stream_id]

    def offer(self, signal: SampledSignal) -> IngestionOutcome:
        block = signal.to_block()
        sidecar = signal.sidecar()
        self._sidecars[block.block_id] = sidecar
        pushed = self._buffer(block.stream_id).push(block)
        for dropped in pushed.dropped:
            self._sidecars.pop(dropped.block_id, None)
        if pushed.dropped:
            self.dropped_blocks += len(pushed.dropped)
            self.service.record_dropped(pushed.dropped)
        return IngestionOutcome(
            "sampled_signal",
            block.block_id,
            pushed.accepted,
            duplicate=False,
            gap_blocks=len(pushed.dropped),
        )

    def drain(self, limit: Optional[int] = None) -> List[IngestionOutcome]:
        outcomes: List[IngestionOutcome] = []
        for stream_id in list(self._buffers):
            buffer = self._buffers[stream_id]
            while limit is None or len(outcomes) < limit:
                block = buffer.pop_nowait()
                if block is None:
                    break
                sidecar = self._sidecars.pop(block.block_id)
                outcomes.append(self.service.ingest_block(block, sidecar))
                if limit is not None and len(outcomes) >= limit:
                    break
        return outcomes

    def status(self) -> Dict[str, Any]:
        return {
            "capacity": self.capacity,
            "policy": self.policy.value,
            "dropped_blocks": self.dropped_blocks,
            "streams": {
                stream_id: buffer.status()
                for stream_id, buffer in self._buffers.items()
            },
        }


@dataclass
class SourceIngestionResult:
    summary: Dict[str, Any] = field(default_factory=dict)
    dropped_blocks: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return {"summary": self.summary, "dropped_blocks": self.dropped_blocks}


class SourceIngestor:
    """Consume ``AcquisitionSource`` de F08/F09.0 y lo integra en F09.2."""

    def __init__(
        self,
        source: AcquisitionSource,
        service: IngestionService,
        *,
        device_id: str,
        stream_id: str,
        channel_ids: Sequence[str],
        block_size: int = 1024,
        units: Optional[Sequence[str]] = None,
        buffer_capacity: int = 2,
        policy: OverflowPolicy = OverflowPolicy.DROP_OLDEST,
        consume_every_n_blocks: int = 1,
        consumer_batch: int = 1,
        clock=time.monotonic_ns,
    ):
        if block_size < 1:
            raise ValueError("block_size debe ser >= 1")
        if consume_every_n_blocks < 1 or consumer_batch < 1:
            raise ValueError("parametros de consumo deben ser >= 1")
        self.source = source
        self.service = service
        self.device_id = device_id
        self.stream_id = stream_id
        self.channel_ids = tuple(channel_ids)
        self.block_size = int(block_size)
        self.units = tuple(units) if units is not None else None
        self.buffer = BufferedIngestor(service, capacity=buffer_capacity, policy=policy)
        self.consume_every_n_blocks = int(consume_every_n_blocks)
        self.consumer_batch = int(consumer_batch)
        self.clock = clock
        self.read_blocks = 0
        self.consume_calls = 0

    def run(self, max_blocks: int = 4096) -> SourceIngestionResult:
        if max_blocks < 1:
            raise ValueError("max_blocks debe ser >= 1")
        info = self.source.open()
        provenance = str(info.get("provenance", "synthetic"))
        calibration = str(
            info.get("calibration_status", CalibrationStatus.UNCALIBRATED_SIMULATION.value)
        )
        try:
            while self.read_blocks < max_blocks:
                frame = self.source.read(self.block_size)
                if frame is None:
                    break
                if frame.data.shape[1] != len(self.channel_ids):
                    raise ValueError("canales de la fuente no coinciden con channel_ids")
                units = self.units or tuple(
                    self.service.registry.channel(self.device_id, channel_id).unit
                    for channel_id in self.channel_ids
                )
                signal = SampledSignal(
                    device_id=self.device_id,
                    stream_id=self.stream_id,
                    sequence=frame.frame_index,
                    start_sample=frame.start_sample,
                    sample_rate_hz=frame.sample_rate_hz,
                    channel_ids=self.channel_ids,
                    acquired_monotonic_ns=int(self.clock()),
                    device_time_ns=int(
                        round(frame.start_sample / float(frame.sample_rate_hz) * 1e9)
                    ),
                    payload=frame.data,
                    units=units,
                    quality=tuple(
                        ChannelQuality(channel_id=channel_id)
                        for channel_id in self.channel_ids
                    ),
                    provenance=provenance,
                    calibration_status=calibration,
                )
                self.buffer.offer(signal)
                self.read_blocks += 1
                if self.read_blocks % self.consume_every_n_blocks == 0:
                    self.consume_calls += 1
                    self.buffer.drain(limit=self.consumer_batch)
            self.buffer.drain()
        finally:
            self.source.close()
        return SourceIngestionResult(
            summary=self.service.status(), dropped_blocks=self.buffer.dropped_blocks
        )
