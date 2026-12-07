"""Servicio de adquisicion continua AudioSense Edge (F09).

Orquesta fuente, buffer acotado, salud, secuenciacion y persistencia. Cada
perdida se registra como ``GapEvent``; la invariante de cierre es
``esperados = persistidos + perdidos`` y se expone como verificado/no.
"""

from __future__ import annotations

import time
import tracemalloc
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence

from app.edge.buffer import BoundedBlockBuffer, OverflowPolicy
from app.edge.clock import (
    ClockSynchronizer,
    JitterEstimator,
    SequenceTracker,
    nearest_rank_percentile,
)
from app.edge.contracts import BlockEnvelope, GapEvent, GapKind, make_block
from app.edge.monitor import DeviceHealthMonitor
from app.edge.storage import SegmentStore
from app.lab.acquisition import AcquisitionSource


@dataclass(frozen=True)
class EdgeConfig:
    device_id: str
    stream_id: str
    block_size: int = 1024
    buffer_capacity: int = 8
    overflow_policy: OverflowPolicy = OverflowPolicy.DROP_OLDEST
    consumer_batch: int = 1
    consume_every_n_blocks: int = 1
    acquire_interval_ns: int = 1_000_000
    consume_cost_ns: int = 1_000_000
    retry_delay_ns: int = 1_000_000_000
    max_consecutive_errors: int = 8
    max_blocks: int = 4096
    degraded_after_ns: int = 2_000_000_000
    offline_after_ns: int = 5_000_000_000
    units: str = "amplitud digital (FS=1.0)"

    def __post_init__(self):
        if not self.device_id or not self.stream_id:
            raise ValueError("device_id y stream_id son obligatorios")
        for name in (
            "block_size",
            "buffer_capacity",
            "consumer_batch",
            "consume_every_n_blocks",
            "max_consecutive_errors",
            "max_blocks",
            "offline_after_ns",
        ):
            if int(getattr(self, name)) < 1:
                raise ValueError(f"{name} debe ser >= 1")
        for name in (
            "acquire_interval_ns",
            "consume_cost_ns",
            "retry_delay_ns",
            "degraded_after_ns",
        ):
            if int(getattr(self, name)) < 0:
                raise ValueError(f"{name} debe ser >= 0")
        if self.offline_after_ns <= self.degraded_after_ns:
            raise ValueError("offline_after_ns debe superar degraded_after_ns")


@dataclass
class EdgeResult:
    metrics: Dict[str, Any]
    gaps: List[GapEvent]
    health: Dict[str, Any]
    events: List[Dict[str, Any]]
    sequence: Dict[str, Any]
    store: Dict[str, Any]
    faults: Dict[str, Any]
    latencies_ns: List[int] = field(default_factory=list, repr=False)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "metrics": self.metrics,
            "gaps": [g.as_dict() for g in self.gaps],
            "health": self.health,
            "events": self.events,
            "sequence": self.sequence,
            "store": self.store,
            "faults": self.faults,
        }


def _group_dropped(
    dropped: Sequence[BlockEnvelope], now_ns: int
) -> List[GapEvent]:
    if not dropped:
        return []
    items = sorted(dropped, key=lambda b: b.sequence)
    gaps = []
    start = items[0].sequence
    end = start
    count = 1
    for block in items[1:]:
        if block.sequence == end + 1:
            end = block.sequence
            count += 1
        else:
            gaps.append(
                GapEvent(
                    kind=GapKind.BUFFER_OVERFLOW,
                    stream_id=items[0].stream_id,
                    sequence_start=start,
                    sequence_end=end,
                    missing_blocks=count,
                    detected_monotonic_ns=now_ns,
                    detail="bloque expulsado por buffer acotado",
                )
            )
            start = end = block.sequence
            count = 1
    gaps.append(
        GapEvent(
            kind=GapKind.BUFFER_OVERFLOW,
            stream_id=items[0].stream_id,
            sequence_start=start,
            sequence_end=end,
            missing_blocks=count,
            detected_monotonic_ns=now_ns,
            detail="bloque expulsado por buffer acotado",
        )
    )
    return gaps


class EdgeAcquisitionService:
    """Adquisicion cooperativa con reloj inyectable y contabilidad completa."""

    def __init__(
        self,
        source: AcquisitionSource,
        store: SegmentStore,
        config: EdgeConfig,
        *,
        clock: Callable[[], int] = time.monotonic_ns,
        advance: Optional[Callable[[int], None]] = None,
        clock_sync: Optional[ClockSynchronizer] = None,
        measure_memory: bool = False,
    ):
        self.source = source
        self.store = store
        self.config = config
        self.clock = clock
        self._advance = advance
        self.clock_sync = clock_sync
        self.measure_memory = measure_memory

    def _advance_time(self, ns: int) -> None:
        if ns <= 0:
            return
        if self._advance is not None:
            self._advance(ns)
        else:
            time.sleep(ns / 1e9)

    def run(self) -> EdgeResult:
        cfg = self.config
        wall_start = time.perf_counter()
        wall_clock_start = self.clock()
        if self.measure_memory:
            tracemalloc.start()
        source_info = self.source.open()
        if not self.store.opened:
            self.store.open()
        buffer = BoundedBlockBuffer(cfg.buffer_capacity, cfg.overflow_policy)
        monitor = DeviceHealthMonitor(
            degraded_after_ns=cfg.degraded_after_ns,
            offline_after_ns=cfg.offline_after_ns,
        )
        tracker = SequenceTracker(cfg.stream_id)
        jitter = JitterEstimator()
        gaps: List[GapEvent] = []
        latencies: List[int] = []
        received = 0
        duplicates = 0
        consecutive_errors = 0
        errors_total = 0
        stopped_by_limit = False
        last_block: Optional[BlockEnvelope] = None

        provenance = str(source_info.get("provenance", "synthetic"))
        calibration = str(
            source_info.get("calibration_status", "uncalibrated_simulation")
        )

        try:
            while received < cfg.max_blocks:
                try:
                    frame = self.source.read(cfg.block_size)
                except ConnectionError:
                    now = self.clock()
                    errors_total += 1
                    consecutive_errors += 1
                    if consecutive_errors == 1:
                        monitor.mark_reconnecting(
                            cfg.stream_id, now, "fallo de lectura; reintentando"
                        )
                    if consecutive_errors >= cfg.max_consecutive_errors:
                        monitor.mark_offline(
                            cfg.stream_id, now, "reintentos agotados"
                        )
                        break
                    self._advance_time(cfg.retry_delay_ns)
                    continue

                if frame is None:
                    break
                consecutive_errors = 0
                now = self.clock()
                block = make_block(
                    device_id=cfg.device_id,
                    stream_id=cfg.stream_id,
                    sequence=frame.frame_index,
                    start_sample=frame.start_sample,
                    sample_rate_hz=frame.sample_rate_hz,
                    acquired_monotonic_ns=now,
                    payload=frame.data,
                    provenance=provenance,
                    calibration_status=calibration,
                    units=cfg.units,
                )
                state = tracker.observe(
                    block.sequence, block.start_sample, block.n_samples
                )
                if state.duplicate:
                    duplicates += 1
                    self._advance_time(cfg.acquire_interval_ns)
                    continue
                if state.discontinuity is not None and state.discontinuity.kind == "sequence_gap":
                    gaps.append(
                        GapEvent(
                            kind=GapKind.SOURCE_GAP,
                            stream_id=cfg.stream_id,
                            sequence_start=state.discontinuity.expected_sequence,
                            sequence_end=state.discontinuity.observed_sequence - 1,
                            missing_blocks=state.discontinuity.missing_blocks,
                            detected_monotonic_ns=now,
                            detail=state.discontinuity.detail,
                        )
                    )
                    monitor.mark_degraded(
                        cfg.stream_id, now, "hueco de secuencia en la fuente"
                    )

                received += 1
                last_block = block
                monitor.observe_block(block, now)
                jitter.update(now, block.device_time_ns)
                pushed = buffer.push(block)
                if pushed.dropped:
                    gaps.extend(_group_dropped(pushed.dropped, now))
                    monitor.mark_degraded(
                        cfg.stream_id, now, "desbordamiento de buffer"
                    )
                self._advance_time(cfg.acquire_interval_ns)

                if received % cfg.consume_every_n_blocks != 0:
                    continue

                for _ in range(cfg.consumer_batch):
                    item = buffer.pop_nowait()
                    if item is None:
                        break
                    appended = self.store.append(item)
                    if appended.written:
                        latencies.append(self.clock() - item.acquired_monotonic_ns)
                    self._advance_time(cfg.consume_cost_ns)

            if received >= cfg.max_blocks:
                stopped_by_limit = True
            for item in buffer.drain():
                appended = self.store.append(item)
                if appended.written:
                    latencies.append(self.clock() - item.acquired_monotonic_ns)
        finally:
            self.store.close()
            self.source.close()

        source_missing = tracker.missing_blocks
        dropped = sum(g.missing_blocks for g in gaps if g.kind is GapKind.BUFFER_OVERFLOW)
        persisted = self.store.records_written
        expected_total = received + source_missing
        accounted_loss = source_missing + dropped
        invariant = expected_total == persisted + accounted_loss
        completion = persisted / expected_total if expected_total else 0.0
        wall_s = time.perf_counter() - wall_start
        virtual_elapsed_ns = self.clock() - wall_clock_start
        peak_bytes = None
        if self.measure_memory:
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()

        metrics = {
            "expected_blocks": expected_total,
            "received_blocks": received,
            "persisted_blocks": persisted,
            "source_missing_blocks": source_missing,
            "buffer_dropped_blocks": dropped,
            "duplicate_blocks_rejected": duplicates,
            "accounted_loss_blocks": accounted_loss,
            "unaccounted_loss_blocks": expected_total - persisted - accounted_loss,
            "loss_invariant_holds": invariant,
            "completeness": completion,
            "latency_ns": {
                "count": len(latencies),
                "p50": nearest_rank_percentile(latencies, 50) if latencies else None,
                "p95": nearest_rank_percentile(latencies, 95) if latencies else None,
                "p99": nearest_rank_percentile(latencies, 99) if latencies else None,
                "max": max(latencies) if latencies else None,
            },
            "jitter_ns": jitter.jitter,
            "read_errors": errors_total,
            "stopped_by_limit": stopped_by_limit,
            "source_exhausted": last_block is not None and not stopped_by_limit,
            "clock_sync": self.clock_sync.status() if self.clock_sync else None,
            "resource": {
                "wall_s": wall_s,
                "virtual_elapsed_ns": int(virtual_elapsed_ns),
                "peak_tracemalloc_bytes": peak_bytes,
                "bytes_written": self.store.bytes_written,
            },
            "provenance": provenance,
            "calibration_status": calibration,
            "units": cfg.units,
        }
        return EdgeResult(
            metrics=metrics,
            gaps=gaps,
            health={
                "streams": monitor.all_snapshots(),
                "final_status": monitor.snapshot(cfg.stream_id)["status"],
            },
            events=[e.as_dict() for e in monitor.events],
            sequence=tracker.status(),
            store=self.store.status(),
            faults=self.source.status() if hasattr(self.source, "status") else {},
            latencies_ns=list(latencies),
        )
