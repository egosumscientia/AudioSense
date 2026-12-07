"""F09.2: contratos, registro, descubrimiento e ingesta multisensor."""

from __future__ import annotations

import threading

import numpy as np
import pytest

from app.acquisition import (
    AdapterInfo,
    AdapterRegistry,
    Calibration,
    CalibrationStatus,
    ChannelKind,
    ChannelQuality,
    ChannelSpec,
    DeviceCapabilities,
    DeviceRegistry,
    DeviceSpec,
    DiscoveryService,
    EventRecord,
    IngestionService,
    OperationalSample,
    QualityStatus,
    SampledSignal,
    SourceIngestor,
)
from app.acquisition.fixtures import (
    demo_adapter_config,
    demo_adapter_registry,
    demo_devices,
    demo_registry,
)
from app.acquisition.registry import AdapterRegistry as RegistryAlias
from app.lab.acquisition import SimulatedAcquisitionSource
from app.lab import scenarios, sensors, sources

UNIT = "amplitud digital (FS=1.0)"


def signal(device_id="mic-esp32-01", sequence=0, start=0, channels=("ch0", "ch1"), n=64):
    data = np.column_stack(
        [np.full(n, 0.1 * (index + 1)) for index in range(len(channels))]
    )
    return SampledSignal(
        device_id=device_id,
        stream_id="signals",
        sequence=sequence,
        start_sample=start,
        sample_rate_hz=16000.0,
        channel_ids=channels,
        acquired_monotonic_ns=start * 1_000_000,
        device_time_ns=int(start / 16000.0 * 1e9),
        payload=data,
        units=tuple(UNIT for _ in channels),
        quality=tuple(ChannelQuality(channel_id=channel) for channel in channels),
        provenance="synthetic",
        calibration_status=CalibrationStatus.UNCALIBRATED_SIMULATION.value,
    )


def test_contratos_rechazan_mezcla_de_unidades_y_nyquist():
    with pytest.raises(ValueError):
        ChannelSpec(
            channel_id="x",
            device_id="d",
            name="x",
            kind=ChannelKind.AUDIO,
            unit="V",
            sample_rate_hz=1000.0,
            bandwidth_hz=600.0,
        )
    mixed = SampledSignal(
        device_id="mic-esp32-01",
        stream_id="s",
        sequence=0,
        start_sample=0,
        sample_rate_hz=16000.0,
        channel_ids=("ch0", "ch1"),
        acquired_monotonic_ns=0,
        device_time_ns=0,
        payload=np.zeros((8, 2)),
        units=("V", "A"),
        quality=(ChannelQuality("ch0"), ChannelQuality("ch1")),
    )
    with pytest.raises(ValueError):
        mixed.to_block()


def test_calibracion_declara_validez_temporal():
    calibration = Calibration(
        calibration_id="cal-1",
        method="referencia",
        reference="certificado",
        sensitivity=1.0,
        unit="mV/Pa",
        uncertainty=0.1,
        coverage_factor=2.0,
        valid_from_ns=0,
        valid_to_ns=100,
        status=CalibrationStatus.CALIBRATED,
    )
    assert calibration.is_valid(50)
    assert not calibration.is_valid(101)


def test_registro_versionado_y_descubrimiento(tmp_path):
    registry = demo_registry()
    device = registry.get("mic-esp32-01")
    assert device.version == 1
    updated = registry.configure("mic-esp32-01", firmware="1.2.3")
    assert updated.version == 2
    assert device.firmware == "f09x-sim-1.0"
    channel = ChannelSpec(
        channel_id="ch2",
        device_id="mic-esp32-01",
        name="extra",
        kind=ChannelKind.AUDIO,
        unit=UNIT,
        sample_rate_hz=16000.0,
    )
    assert registry.add_channel("mic-esp32-01", channel).version == 3
    with pytest.raises(ValueError):
        registry.add_channel("mic-esp32-01", channel)
    snapshot = registry.snapshot()
    assert snapshot["count"] == 3 and len(snapshot["sha256"]) == 64

    adapters = demo_adapter_registry()
    configs = {
        "simulated_multisensor": demo_adapter_config(registry.get("mic-esp32-01"))
    }
    discovery = DiscoveryService(adapters).discover(
        ["simulated_multisensor"], configs=configs
    )
    assert len(discovery["candidates"]) == 1
    assert discovery["candidates"][0]["device_id"] == "mic-esp32-01"
    assert discovery["auto_registered"] == 0
    assert discovery["requires_explicit_registration"] is True


def test_registro_de_adaptadores_exige_solo_lectura():
    adapters = AdapterRegistry()
    with pytest.raises(ValueError):
        adapters.register(
            AdapterInfo(
                adapter_id="escritura",
                name="no permitido",
                version="1",
                protocols=(),
                interfaces=(),
                read_only=False,
            ),
            lambda config: None,
        )


def test_ingesta_huecos_duplicados_variables_eventos_y_recuperacion(tmp_path):
    service = IngestionService(demo_registry(), tmp_path)
    service.open()
    assert service.ingest_signal(signal(sequence=0, start=0)).written
    assert service.ingest_signal(signal(sequence=1, start=64)).written
    gap = service.ingest_signal(signal(sequence=3, start=192))
    assert gap.written and gap.gap_blocks == 1
    duplicate = service.ingest_signal(signal(sequence=3, start=192))
    assert duplicate.duplicate and not duplicate.written

    variable = OperationalSample(
        device_id="plc-s7-01",
        variable_id="speed",
        timestamp_ns=10,
        value=1500.0,
        unit="rpm",
        provenance="synthetic",
        sequence=0,
    )
    assert service.ingest_variable(variable).written
    assert not service.ingest_variable(variable).written
    event = EventRecord(
        device_id="plc-s7-01",
        event_id="evt-1",
        timestamp_ns=11,
        event_type="state",
        severity="info",
        code="OK",
    )
    assert service.ingest_event(event).written
    status = service.status()
    totals = status["totals"]
    assert totals["expected"] == 4
    assert totals["persisted"] == 3
    assert totals["gap_blocks"] == 1
    assert totals["duplicates"] == 1
    assert totals["unaccounted"] == 0 and status["loss_invariant_holds"]
    assert len(service.stores.variables.read_all()) == 1
    assert len(service.stores.events.read_all()) == 2
    assert len(service.stores.quality.read_all()) == 3
    recovery = service.recover()
    assert recovery["sampled_without_quality_sidecar"] == 0
    service.close()

    reopened = IngestionService(demo_registry(), tmp_path)
    reopened.open()
    assert reopened.status()["totals"]["persisted"] == 3
    assert reopened.ingest_signal(signal(sequence=4, start=256)).written
    assert reopened.status()["totals"]["unaccounted"] == 0
    reopened.close()


def test_ingesta_rechaza_canal_o_unidad_desconocida(tmp_path):
    service = IngestionService(demo_registry(), tmp_path)
    service.open()
    wrong_channel = signal(channels=("ch0", "nope"))
    with pytest.raises(ValueError):
        service.ingest_signal(wrong_channel)
    wrong_unit = SampledSignal(
        device_id="mic-esp32-01",
        stream_id="signals",
        sequence=0,
        start_sample=0,
        sample_rate_hz=16000.0,
        channel_ids=("ch0",),
        acquired_monotonic_ns=0,
        device_time_ns=0,
        payload=np.zeros((8, 1)),
        units=("V",),
        quality=(ChannelQuality("ch0"),),
    )
    with pytest.raises(ValueError):
        service.ingest_signal(wrong_unit)
    service.close()


def test_buffer_acotado_contabiliza_perdida(tmp_path):
    registry = demo_registry()
    service = IngestionService(registry, tmp_path)
    service.open()
    from app.acquisition.ingestion import BufferedIngestor
    from app.edge.buffer import OverflowPolicy

    buffered = BufferedIngestor(service, capacity=1, policy=OverflowPolicy.DROP_OLDEST)
    for index in range(4):
        buffered.offer(signal(sequence=index, start=index * 64, channels=("ch0",)))
    assert buffered.dropped_blocks == 3
    buffered.drain()
    status = service.status()
    assert status["totals"]["expected"] == 4
    assert status["totals"]["persisted"] == 1
    assert status["totals"]["gap_blocks"] == 3
    assert status["totals"]["unaccounted"] == 0
    service.close()


def test_integracion_con_acquisition_source_y_buffer(tmp_path):
    spec = scenarios.ScenarioSpec(
        scenario_id="f092",
        description="fuente F08 para F09.2",
        seed=7,
        sample_rate_hz=16000,
        duration_s=0.2,
        channels=1,
        source=sources.SourceSpec(
            source_id="fan", family="fan", condition="nominal", fundamental_hz=500.0
        ),
        sensor=sensors.SensorSpec(
            sensor_id="mic",
            kind="microphone",
            sample_rate_hz=16000,
            channels=1,
            gain=1.0,
            bandwidth_hz=7000.0,
            noise_rms=0.0,
            bit_depth=24,
            full_scale=1.0,
        ),
    )
    scenario = scenarios.generate_scenario(spec)
    source = SimulatedAcquisitionSource(scenario, block_size=256)
    registry = demo_registry()
    service = IngestionService(registry, tmp_path)
    service.open()
    ingestor = SourceIngestor(
        source,
        service,
        device_id="mic-esp32-01",
        stream_id="signals",
        channel_ids=("ch0",),
        block_size=256,
        buffer_capacity=1,
        consume_every_n_blocks=3,
        consumer_batch=1,
    )
    result = ingestor.run(max_blocks=100)
    assert result.dropped_blocks > 0
    totals = result.summary["totals"]
    assert totals["expected"] == totals["persisted"] + totals["gap_blocks"]
    assert totals["unaccounted"] == 0
    assert service.recover()["sampled_without_quality_sidecar"] == 0
    service.close()


def test_ingesta_concurrente_por_flujos(tmp_path):
    service = IngestionService(demo_registry(), tmp_path)
    service.open()
    errors = []

    def producer(device_id, prefix, count):
        try:
            for index in range(count):
                service.ingest_signal(
                    SampledSignal(
                        device_id=device_id,
                        stream_id=prefix,
                        sequence=index,
                        start_sample=index * 32,
                        sample_rate_hz=16000.0,
                        channel_ids=("ch0",),
                        acquired_monotonic_ns=index,
                        device_time_ns=index,
                        payload=np.full((32, 1), 0.01 * index),
                        units=(UNIT,),
                        quality=(ChannelQuality("ch0"),),
                    )
                )
        except Exception as exc:  # pragma: no cover - reporte de hilo
            errors.append(exc)

    threads = [
        threading.Thread(target=producer, args=("mic-esp32-01", f"s{index}", 25))
        for index in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    status = service.status()
    assert status["totals"]["persisted"] == 100
    assert status["totals"]["unaccounted"] == 0
    service.close()


def test_adaptador_simulado_extremo_a_extremo(tmp_path):
    from app.acquisition.adapters.simulated import SimulatedMultisensorAdapter

    device = demo_registry().get("mic-esp32-01")
    config = demo_adapter_config(device, duration_s=0.1, event_every=1)
    adapter = SimulatedMultisensorAdapter(config)
    service = IngestionService(demo_registry(), tmp_path)
    service.open()
    adapter.open()
    signals = adapter.read_signals(256)
    assert len(signals) == 1
    assert service.ingest_signal(signals[0]).written
    for variable in adapter.read_variables():
        assert service.ingest_variable(variable).written
    for event in adapter.read_events():
        assert service.ingest_event(event).written
    adapter.close()
    status = service.status()
    assert status["totals"]["persisted"] == 1
    assert status["variables"] == 0  # el dispositivo de micrófono no declara variables
    assert status["events"] >= 1
    service.close()


def test_nucleo_de_adquisicion_aislado():
    import subprocess
    import sys
    from pathlib import Path

    backend = Path(__file__).resolve().parents[1]
    code = (
        "import sys, app.acquisition; "
        "print(int('fastapi' in sys.modules), int('sqlalchemy' in sys.modules), "
        "int('app.lab.safety' in sys.modules))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=backend, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "0 0 0"


def test_stream_id_no_se_reutiliza_entre_dispositivos(tmp_path):
    service = IngestionService(demo_registry(), tmp_path)
    service.open()
    assert service.ingest_signal(signal(sequence=0, start=0)).written
    from app.acquisition import ChannelQuality, SampledSignal
    other = SampledSignal(
        device_id="daq-usb-01",
        stream_id="signals",
        sequence=0,
        start_sample=0,
        sample_rate_hz=48000.0,
        channel_ids=("left", "right"),
        acquired_monotonic_ns=0,
        device_time_ns=0,
        payload=np.zeros((32, 2)),
        units=(UNIT, UNIT),
        quality=(ChannelQuality("left"), ChannelQuality("right")),
    )
    with pytest.raises(ValueError):
        service.ingest_signal(other)
    service.close()
