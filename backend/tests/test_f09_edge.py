"""F09: adquisicion continua, buffer, salud, integridad y recuperacion."""

import hashlib
import zlib
from pathlib import Path

import numpy as np
import pytest

from app.edge import buffer, clock, contracts, monitor, service, storage, simulated
from app.lab import acquisition, scenarios, sensors, sources

SR = 16000


class VirtualClock:
    def __init__(self, start_ns: int = 0):
        self.ns = int(start_ns)

    def __call__(self) -> int:
        return self.ns

    def advance(self, ns: int) -> None:
        self.ns += int(ns)


def base_sensor(**kwargs):
    params = dict(
        sensor_id="mic-edge", kind="microphone", sample_rate_hz=SR, channels=1,
        gain=1.0, bandwidth_hz=7000.0, noise_rms=0.0, bit_depth=24, full_scale=1.0,
    )
    params.update(kwargs)
    return sensors.SensorSpec(**params)


def base_source(**kwargs):
    params = dict(
        source_id="fan-edge", family="fan", condition="nominal",
        fundamental_hz=1000.0, amplitude=0.2, harmonics=(), noise_rms=0.0,
    )
    params.update(kwargs)
    return sources.SourceSpec(**params)


def make_scenario(seconds=0.5, channels=1, seed=5):
    spec = scenarios.ScenarioSpec(
        scenario_id="edge-test",
        description="escenario de prueba edge",
        seed=seed,
        sample_rate_hz=SR,
        duration_s=seconds,
        channels=channels,
        source=base_source(),
        sensor=base_sensor(channels=channels),
    )
    return scenarios.generate_scenario(spec)


def make_config(**kwargs):
    params = dict(
        device_id="dev-1",
        stream_id="stream-1",
        block_size=256,
        buffer_capacity=4,
        consumer_batch=1,
        acquire_interval_ns=500_000,
        consume_cost_ns=500_000,
        retry_delay_ns=100_000_000,
        max_consecutive_errors=8,
        max_blocks=4096,
        degraded_after_ns=1_000_000_000,
        offline_after_ns=3_000_000_000,
    )
    params.update(kwargs)
    return service.EdgeConfig(**params)


def run_service(tmp_path, *, faults=None, config=None, scenario=None):
    scenario = scenario or make_scenario()
    inner = acquisition.SimulatedAcquisitionSource(scenario, block_size=256)
    source = inner if faults is None else simulated.FaultInjectionSource(inner, **faults)
    virtual = VirtualClock(1_000)
    store = storage.SegmentStore(tmp_path, max_records_per_segment=8)
    result = service.EdgeAcquisitionService(
        source,
        store,
        config or make_config(),
        clock=virtual,
        advance=virtual.advance,
    ).run()
    return result, store


def test_ntp_offset_y_retardo_analiticos():
    sample = clock.TimeSyncSample(
        t1_local_ns=1_000, t2_remote_ns=5_000, t3_remote_ns=5_100, t4_local_ns=1_200
    )
    assert sample.offset_ns == 3_950
    assert sample.delay_ns == 100
    sync = clock.ClockSynchronizer(jump_threshold_ns=10)
    assert sync.add(sample) is None
    assert sync.offset_ns == 3_950
    assert sync.delay_ns == 100


def test_jitter_rfc3550_valor_calculado():
    estimator = clock.JitterEstimator()
    values = [estimator.update(a, s) for a, s in ((0, 0), (10, 10), (30, 20), (40, 30))]
    assert values == [0.0, 0.0, 0.625, 0.5859375]


def test_percentil_rango_cercano_nist():
    values = list(range(1, 11))
    assert clock.nearest_rank_percentile(values, 50) == 5
    assert clock.nearest_rank_percentile(values, 95) == 10
    assert clock.nearest_rank_percentile([4, 1, 3, 2], 50) == 2
    with pytest.raises(ValueError):
        clock.nearest_rank_percentile([], 50)


def test_buffer_drop_oldest_explicito():
    buf = buffer.BoundedBlockBuffer(2, buffer.OverflowPolicy.DROP_OLDEST)
    blocks = [
        contracts.make_block(
            device_id="d", stream_id="s", sequence=i, start_sample=i * 4,
            sample_rate_hz=SR, acquired_monotonic_ns=i, payload=np.zeros((4, 1)),
        )
        for i in range(3)
    ]
    assert buf.push(blocks[0]).dropped == ()
    assert buf.push(blocks[1]).dropped == ()
    pushed = buf.push(blocks[2])
    assert pushed.accepted is True
    assert [b.sequence for b in pushed.dropped] == [0]
    assert buf.status()["dropped"] == 1
    assert [b.sequence for b in buf.drain()] == [1, 2]


def test_buffer_reject_new_explicito():
    buf = buffer.BoundedBlockBuffer(1, buffer.OverflowPolicy.REJECT_NEW)
    block = contracts.make_block(
        device_id="d", stream_id="s", sequence=0, start_sample=0,
        sample_rate_hz=SR, acquired_monotonic_ns=0, payload=np.zeros((4, 1)),
    )
    assert buf.push(block).accepted is True
    rejected = buf.push(block)
    assert rejected.accepted is False
    assert rejected.dropped == (block,)
    assert buf.status()["dropped"] == 1


def test_secuenciador_hueco_y_duplicado():
    tracker = clock.SequenceTracker("s")
    assert tracker.observe(10, 0, 4).accepted
    assert tracker.observe(11, 4, 4).accepted
    gap = tracker.observe(14, 12, 4)
    assert gap.accepted and gap.discontinuity.kind == "sequence_gap"
    assert gap.discontinuity.missing_blocks == 2
    duplicate = tracker.observe(14, 12, 4)
    assert duplicate.duplicate and not duplicate.accepted
    tracker.observe(15, 16, 4)
    sample_gap = tracker.observe(16, 99, 4)
    assert sample_gap.discontinuity.kind == "sample_gap"
    assert tracker.status()["missing_blocks"] == 2
    assert tracker.status()["duplicates"] == 1


def test_monitor_estados_y_umbrales():
    mon = monitor.DeviceHealthMonitor(
        degraded_after_ns=1_000, offline_after_ns=3_000
    )
    block = contracts.make_block(
        device_id="d", stream_id="s", sequence=0, start_sample=0,
        sample_rate_hz=SR, acquired_monotonic_ns=0, payload=np.zeros((4, 1)),
    )
    mon.observe_block(block, now_ns=0)
    assert mon.snapshot("s")["status"] == "online"
    assert [e.current.value for e in mon.check(1_500)] == ["degraded"]
    assert [e.current.value for e in mon.check(3_500)] == ["offline"]
    mon.mark_reconnecting("s", 4_000, "reintento")
    mon.observe_block(block, now_ns=4_100)
    assert mon.snapshot("s")["status"] == "online"


def test_store_integridad_y_recuperacion(tmp_path):
    scenario = make_scenario()
    source = acquisition.SimulatedAcquisitionSource(scenario, block_size=256)
    source.open()
    store = storage.SegmentStore(tmp_path, max_records_per_segment=3)
    store.open()
    blocks = []
    while True:
        frame = source.read(256)
        if frame is None:
            break
        block = contracts.make_block(
            device_id="d", stream_id="s", sequence=frame.frame_index,
            start_sample=frame.start_sample, sample_rate_hz=frame.sample_rate_hz,
            acquired_monotonic_ns=frame.frame_index, payload=frame.data,
        )
        assert store.append(block).written
        blocks.append(block)
    store.close()
    report = storage.recover(tmp_path)
    assert report.recovered_count == len(blocks)
    assert report.truncated_bytes == 0
    assert report.ordering_anomalies == 0
    assert [b.sequence for b in report.recovered_blocks] == [b.sequence for b in blocks]
    assert all(
        np.array_equal(a.payload, b.payload)
        for a, b in zip(report.recovered_blocks, blocks)
    )
    assert len(report.segments) >= 3


def test_recuperacion_trunca_cola_y_deduplica(tmp_path):
    result, store = run_service(tmp_path, config=make_config(max_blocks=12))
    persisted = result.metrics["persisted_blocks"]
    assert persisted > 0
    path = sorted(Path(tmp_path).glob("segment-*.asb"))[-1]
    original = path.read_bytes()
    path.write_bytes(original[:-20])
    report = storage.recover(tmp_path, repair=True)
    assert report.corrupt_records == 1
    assert report.truncated_bytes > 0
    assert report.recovered_count == persisted - 1
    assert all(
        report.recovered_blocks[i].sequence
        < report.recovered_blocks[i + 1].sequence
        for i in range(len(report.recovered_blocks) - 1)
    )
    reopened = storage.SegmentStore(tmp_path)
    reopened.open()
    for block in report.recovered_blocks:
        assert reopened.append(block).duplicate
    last = report.recovered_blocks[-1]
    new_block = contracts.make_block(
        device_id=last.device_id, stream_id=last.stream_id,
        sequence=last.sequence + 1, start_sample=last.start_sample + last.n_samples,
        sample_rate_hz=last.sample_rate_hz, acquired_monotonic_ns=last.acquired_monotonic_ns,
        payload=np.zeros((last.n_samples, last.channels)),
    )
    assert reopened.append(new_block).written
    reopened.close()


def test_checksums_vectores_conocidos_y_corrupcion(tmp_path):
    assert zlib.crc32(b"123456789") & 0xFFFFFFFF == 0xCBF43926
    assert (
        hashlib.sha256(b"abc").hexdigest()
        == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )
    run_service(tmp_path, config=make_config(max_blocks=6))
    path = sorted(Path(tmp_path).glob("segment-*.asb"))[-1]
    raw = bytearray(path.read_bytes())
    raw[len(raw) // 2] ^= 0xFF
    path.write_bytes(bytes(raw))
    report = storage.recover(tmp_path, repair=True)
    assert report.corrupt_records == 1
    assert report.truncated_bytes > 0
    assert report.recovered_count < 6


def test_servicio_operacion_normal(tmp_path):
    result, _ = run_service(tmp_path)
    m = result.metrics
    assert m["expected_blocks"] == m["persisted_blocks"]
    assert m["completeness"] == 1.0
    assert m["loss_invariant_holds"] is True
    assert m["latency_ns"]["p50"] is not None
    assert m["latency_ns"]["p95"] >= m["latency_ns"]["p50"]
    assert result.health["final_status"] == "online"
    assert result.faults == {}


def test_servicio_saturacion_sin_perdida_silenciosa(tmp_path):
    config = make_config(
        buffer_capacity=2,
        acquire_interval_ns=1_000_000,
        consume_cost_ns=8_000_000,
        consume_every_n_blocks=8,
    )
    result, _ = run_service(tmp_path, config=config)
    m = result.metrics
    assert m["buffer_dropped_blocks"] > 0
    assert m["loss_invariant_holds"] is True
    assert m["unaccounted_loss_blocks"] == 0
    assert m["expected_blocks"] == (
        m["persisted_blocks"] + m["source_missing_blocks"] + m["buffer_dropped_blocks"]
    )
    assert all(g.kind.value == "buffer_overflow" for g in result.gaps)


def test_servicio_desconexion_reconexion_y_duplicado(tmp_path):
    faults = dict(
        disconnect_at_read=12,
        disconnect_reads=3,
        skip_after_reconnect=2,
        duplicate_at_read=20,
    )
    result, _ = run_service(tmp_path, faults=faults)
    m = result.metrics
    assert m["read_errors"] == 3
    assert m["source_missing_blocks"] == 2
    assert m["duplicate_blocks_rejected"] == 1
    assert m["loss_invariant_holds"] is True
    assert m["unaccounted_loss_blocks"] == 0
    assert any(g.kind.value == "source_gap" and g.missing_blocks == 2 for g in result.gaps)
    statuses = [e["current"] for e in result.events]
    assert "reconnecting" in statuses and statuses[-1] == "online"


def test_servicio_desconexion_prolongada_offline(tmp_path):
    faults = dict(disconnect_at_read=5, disconnect_reads=50)
    result, _ = run_service(
        tmp_path, faults=faults, config=make_config(max_consecutive_errors=3)
    )
    assert result.health["final_status"] == "offline"
    assert result.metrics["read_errors"] == 3
    assert result.metrics["loss_invariant_holds"] is True


def test_aislamiento_del_paquete_edge():
    root = Path(__file__).resolve().parents[1] / "app" / "edge"
    forbidden = ("fastapi", "sqlalchemy", "docker", "app.lab.safety")
    for path in root.glob("*.py"):
        text = path.read_text()
        assert all(name not in text for name in forbidden), path.name
