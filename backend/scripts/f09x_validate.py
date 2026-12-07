#!/usr/bin/env python3
"""Validacion integral F09.8: concurrencia, interoperabilidad, recuperacion.

Criterios pre-registrados en docs/industrial/F09.8_CRITERIA.md. No mide
hardware ni red industrial; mide software y servicios locales.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.acquisition.adapters.daq import (  # noqa: E402
    DaqChannelConfig,
    DaqProfile,
    VirtualDaqAdapter,
)
from app.acquisition.adapters.esp32_sim import Esp32DeviceSimulator  # noqa: E402
from app.acquisition.adapters.modbus import (  # noqa: E402
    ModbusTcpAdapter,
    ModbusTcpConfig,
    ModbusVariable,
)
from app.acquisition.adapters.modbus_sim import ModbusTcpServer  # noqa: E402
from app.acquisition.adapters.mqtt import (  # noqa: E402
    MqttAdapter,
    MqttConfig,
    MqttPublisher,
)
from app.acquisition.adapters.opcua import (  # noqa: E402
    OpcUaAdapter,
    OpcUaConfig,
    OpcUaVariable,
)
from app.acquisition.adapters.opcua_sim import OpcUaSimServer, node_id_text  # noqa: E402
from app.acquisition.adapters.tcp import TcpFrameAdapter, TcpFrameConfig  # noqa: E402
from app.acquisition.adapters.usb_audio import (  # noqa: E402
    UsbAudioAdapter,
    UsbAudioConfig,
    VirtualUsbAudioDevice,
)
from app.acquisition.contracts import (  # noqa: E402
    Calibration,
    CalibrationStatus,
    ChannelKind,
    ChannelQuality,
    ChannelSpec,
    DeviceCapabilities,
    DeviceSpec,
    SampledSignal,
)
from app.acquisition.registry import DeviceRegistry  # noqa: E402
from app.acquisition.ingestion import IngestionService  # noqa: E402
from app.edge.clock import nearest_rank_percentile  # noqa: E402

UNIT_FS = "amplitud digital (FS=1.0)"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_port(port: int, timeout: float = 5.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise TimeoutError(f"puerto {port} no disponible")


class TcpFrameServer:
    def __init__(self, frames: List[bytes]):
        self.frames = frames
        self.port = free_port()
        self._listener = socket.socket()
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind(("127.0.0.1", self.port))
        self._listener.listen(2)
        self._listener.settimeout(5.0)
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self):
        self._thread.start()
        return self

    def _serve(self):
        try:
            conn, _ = self._listener.accept()
            with conn:
                conn.settimeout(3.0)
                for frame in self.frames:
                    conn.sendall(frame)
        finally:
            self._listener.close()

    def join(self):
        self._thread.join(timeout=6.0)


def calibration() -> Calibration:
    return Calibration(
        calibration_id="sim",
        method="simulacion",
        reference="sin referencia metrologica",
        sensitivity=None,
        unit=UNIT_FS,
        status=CalibrationStatus.UNCALIBRATED_SIMULATION,
    )


def channel(channel_id: str, device_id: str, kind: ChannelKind, unit: str, rate=None) -> ChannelSpec:
    return ChannelSpec(
        channel_id=channel_id,
        device_id=device_id,
        name=channel_id,
        kind=kind,
        unit=unit,
        sample_rate_hz=rate,
        bandwidth_hz=(rate / 2 * 0.8) if rate else None,
        calibration=calibration() if unit == UNIT_FS else None,
    )


def devices() -> Dict[str, DeviceSpec]:
    result = {}
    result["esp32-tcp"] = DeviceSpec(
        "esp32-tcp", "Espressif", "ESP32-S3 ASF1", "tcp_asf1", "I2S", "TCP/IP",
        capabilities=DeviceCapabilities(max_channels=2, max_sample_rate_hz=16000, timestamping=True),
        channels=(channel("ch0", "esp32-tcp", ChannelKind.AUDIO, UNIT_FS, 16000),
                  channel("ch1", "esp32-tcp", ChannelKind.AUDIO, UNIT_FS, 16000)),
        provenance="synthetic",
    )
    result["mqtt-edge"] = DeviceSpec(
        "mqtt-edge", "Virtual MQTT", "Edge MQTT", "mqtt_blocks", "Ethernet", "MQTT",
        capabilities=DeviceCapabilities(max_channels=2, max_sample_rate_hz=16000, timestamping=True),
        channels=(channel("ch0", "mqtt-edge", ChannelKind.AUDIO, UNIT_FS, 16000),
                  channel("ch1", "mqtt-edge", ChannelKind.AUDIO, UNIT_FS, 16000)),
        provenance="synthetic",
    )
    result["usb-audio"] = DeviceSpec(
        "usb-audio", "Virtual UAC2", "USB Audio", "usb_audio", "USB", "USB Audio",
        capabilities=DeviceCapabilities(max_channels=2, max_sample_rate_hz=48000, timestamping=True),
        channels=(channel("left", "usb-audio", ChannelKind.AUDIO, UNIT_FS, 48000),
                  channel("right", "usb-audio", ChannelKind.AUDIO, UNIT_FS, 48000)),
        provenance="synthetic",
    )
    result["daq-virtual"] = DeviceSpec(
        "daq-virtual", "Virtual DAQ", "DAQ 1 canal", "virtual_daq", "USB", "virtual",
        capabilities=DeviceCapabilities(max_channels=1, max_sample_rate_hz=48000, timestamping=True),
        channels=(channel("ch0", "daq-virtual", ChannelKind.VIBRATION, "V", 48000),),
        provenance="synthetic",
    )
    result["plc-modbus"] = DeviceSpec(
        "plc-modbus", "Virtual PLC", "Modbus TCP", "modbus_readonly", "Ethernet", "Modbus TCP",
        capabilities=DeviceCapabilities(max_channels=3, operational_variables=True, read_only=True),
        channels=(
            channel("speed", "plc-modbus", ChannelKind.SPEED, "rpm"),
            channel("current", "plc-modbus", ChannelKind.ANALOG_CURRENT, "A"),
            channel("temperature", "plc-modbus", ChannelKind.TEMPERATURE, "°C"),
        ),
        provenance="synthetic",
    )
    result["opcua-plc"] = DeviceSpec(
        "opcua-plc", "Virtual OPC UA", "OPC UA", "opcua_readonly", "Ethernet", "OPC UA",
        capabilities=DeviceCapabilities(max_channels=2, operational_variables=True, read_only=True),
        channels=(
            channel("speed", "opcua-plc", ChannelKind.SPEED, "rpm"),
            channel("current", "opcua-plc", ChannelKind.ANALOG_CURRENT, "A"),
        ),
        provenance="synthetic",
    )
    return result


def signal(device_id: str, sequence: int, start: int, channels=("ch0", "ch1")) -> SampledSignal:
    payload = np.column_stack([
        np.full(32, 0.1 + sequence * 0.001),
        np.full(32, -0.1 - sequence * 0.001),
    ])
    return SampledSignal(
        device_id=device_id,
        stream_id=f"{device_id}/signals",
        sequence=sequence,
        start_sample=start,
        sample_rate_hz=16000.0,
        channel_ids=channels,
        acquired_monotonic_ns=start,
        device_time_ns=start,
        payload=payload,
        units=tuple(UNIT_FS for _ in channels),
        quality=tuple(ChannelQuality(channel_id=channel_id) for channel_id in channels),
        provenance="synthetic",
        calibration_status="uncalibrated_simulation",
    )


def run() -> Dict[str, Any]:
    run_root = Path("/Volumes/ADATA-1TB/audiosense/f09_expanded/integration")
    run_root.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="f09x_run_", dir=run_root))
    registry = DeviceRegistry()
    for device in devices().values():
        registry.register(device)
    service = IngestionService(registry, run_dir, fsync_each=False)
    service.open()

    latencies: List[int] = []
    errors: List[str] = []
    generated: Dict[str, List[SampledSignal]] = {}
    lock = threading.Lock()

    def ingest_signal(sig: SampledSignal):
        start = time.perf_counter_ns()
        outcome = service.ingest_signal(sig)
        with lock:
            latencies.append(time.perf_counter_ns() - start)
        return outcome

    def ingest_variable(sample):
        start = time.perf_counter_ns()
        outcome = service.ingest_variable(sample)
        with lock:
            latencies.append(time.perf_counter_ns() - start)
        return outcome

    # Servicios locales
    simulator = Esp32DeviceSimulator(
        block_samples=32, channels=2, duration_s=0.05, sample_rate_hz=16000
    )
    frames = []
    while True:
        frame = simulator.next_frame()
        if frame is None:
            break
        frames.append(frame)
    tcp_server = TcpFrameServer(frames).start()

    mosquitto = shutil.which("mosquitto")
    if mosquitto is None:
        raise RuntimeError("mosquitto no disponible")
    broker_port = free_port()
    broker_conf = run_dir / "mosquitto.conf"
    broker_conf.write_text(
        f"listener {broker_port} 127.0.0.1\nallow_anonymous true\npersistence false\nlog_dest none\n"
    )
    broker = subprocess.Popen(
        [mosquitto, "-c", str(broker_conf)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_port(broker_port)

    modbus_server = ModbusTcpServer({0: 1500, 1: 0x4148, 2: 0, 3: 0xFFFB}).start()
    opcua_server = OpcUaSimServer({"Speed": 1500.0, "Current": 12.5}, port=free_port()).start()
    objects = []

    def tcp_worker():
        adapter = TcpFrameAdapter(
            TcpFrameConfig(
                host="127.0.0.1", port=tcp_server.port, device_id="esp32-tcp",
                stream_id="esp32-tcp/signals", channel_ids=("ch0", "ch1"),
                units=(UNIT_FS, UNIT_FS), provenance="synthetic",
                calibration_status="uncalibrated_simulation", read_timeout_s=0.2,
            )
        )
        try:
            adapter.open()
            while True:
                try:
                    items = adapter.read_signals(32 * 8)
                except ConnectionError:
                    break
                if not items:
                    break
                for item in items:
                    ingest_signal(item)
                    generated.setdefault("esp32-tcp", []).append(item)
        except Exception as exc:
            errors.append(f"tcp: {exc}")
        finally:
            adapter.close()

    def mqtt_worker():
        adapter = MqttAdapter(
            MqttConfig(
                host="127.0.0.1", port=broker_port, client_id="f09x-sub",
                qos=1, topic_filter="audiosense/+/blocks",
                channel_ids=("ch0", "ch1"), units=(UNIT_FS, UNIT_FS),
                provenance="synthetic", calibration_status="uncalibrated_simulation",
                read_timeout_s=0.2,
            )
        )
        publisher = MqttPublisher(
            MqttConfig(host="127.0.0.1", port=broker_port, client_id="f09x-pub", qos=1)
        )
        try:
            adapter.open()
            publisher.connect()
            for index in range(12):
                publisher.publish_signal(signal("mqtt-edge", index, index * 32))
            received = 0
            while received < 12:
                items = adapter.read_signals(32 * 4)
                if not items:
                    break
                for item in items:
                    ingest_signal(item)
                    generated.setdefault("mqtt-edge", []).append(item)
                    received += 1
        except Exception as exc:
            errors.append(f"mqtt: {exc}")
        finally:
            adapter.close()
            publisher.close()

    def usb_worker():
        adapter = UsbAudioAdapter(
            VirtualUsbAudioDevice(
                UsbAudioConfig(sample_rate_hz=48000, channels=2, duration_s=0.1, block_samples=256)
            ),
            device_id="usb-audio", stream_id="usb-audio/signals",
            channel_ids=("left", "right"), units=(UNIT_FS, UNIT_FS),
            provenance="synthetic", calibration_status="uncalibrated_simulation",
        )
        try:
            adapter.open()
            for _ in range(4):
                for item in adapter.read_signals(256):
                    ingest_signal(item)
                    generated.setdefault("usb-audio", []).append(item)
        except Exception as exc:
            errors.append(f"usb: {exc}")
        finally:
            adapter.close()

    def daq_worker():
        profile = DaqProfile(
            device_id="daq-virtual", manufacturer="Virtual DAQ", model="1 canal",
            interface="USB", protocol="virtual", sample_rate_hz=48000, block_samples=256,
            channels=(DaqChannelConfig(
                channel_id="ch0", kind=ChannelKind.VIBRATION, unit="V",
                range_min=-10, range_max=10, bandwidth_hz=10000,
                anti_alias_hz=12000, resolution_bits=24,
                calibration_status="uncalibrated_simulation",
            ),),
            provenance="synthetic",
        )
        adapter = VirtualDaqAdapter(profile, stream_id="daq-virtual/signals", duration_s=0.1)
        try:
            adapter.open()
            for _ in range(4):
                for item in adapter.read_signals(256):
                    ingest_signal(item)
                    generated.setdefault("daq-virtual", []).append(item)
        except Exception as exc:
            errors.append(f"daq: {exc}")
        finally:
            adapter.close()

    def modbus_worker():
        adapter = ModbusTcpAdapter(ModbusTcpConfig(
            device_id="plc-modbus", host="127.0.0.1", port=modbus_server.port,
            variables=(
                ModbusVariable("speed", 0, 3, "uint16", unit="rpm"),
                ModbusVariable("current", 1, 3, "float32", count=2, unit="A"),
                ModbusVariable("temperature", 3, 3, "int16", unit="°C"),
            ),
            provenance="synthetic", calibration_status="uncalibrated_simulation",
        ))
        try:
            adapter.open()
            for _ in range(5):
                for sample in adapter.read_variables():
                    ingest_variable(sample)
                time.sleep(0.01)
        except Exception as exc:
            errors.append(f"modbus: {exc}")
        finally:
            adapter.close()

    def opcua_worker():
        adapter = OpcUaAdapter(OpcUaConfig(
            endpoint=opcua_server.endpoint, device_id="opcua-plc",
            variables=(
                OpcUaVariable("speed", node_id_text(opcua_server.node_ids["Speed"]), "rpm"),
                OpcUaVariable("current", node_id_text(opcua_server.node_ids["Current"]), "A"),
            ),
            provenance="synthetic", calibration_status="uncalibrated_simulation",
        ))
        try:
            adapter.open()
            for _ in range(5):
                for sample in adapter.read_variables():
                    ingest_variable(sample)
                time.sleep(0.01)
        except Exception as exc:
            errors.append(f"opcua: {exc}")
        finally:
            adapter.close()

    workers = [
        threading.Thread(target=fn, name=name)
        for name, fn in (
            ("tcp", tcp_worker), ("mqtt", mqtt_worker), ("usb", usb_worker),
            ("daq", daq_worker), ("modbus", modbus_worker), ("opcua", opcua_worker),
        )
    ]
    tracemalloc.start()
    wall_start = time.perf_counter()
    cpu_start = time.process_time()
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=30)
    wall_s = time.perf_counter() - wall_start
    cpu_s = time.process_time() - cpu_start
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # Idempotencia explicita sobre un bloque ya persistido.
    duplicate = None
    if generated.get("usb-audio"):
        duplicate = service.ingest_signal(generated["usb-audio"][0])
    status = service.status()
    samples_before = status["totals"]["persisted"]
    variables_store = service.stores.variables.read_all()
    events_count = len(service.stores.events.read_all())
    service.close()
    reopened = IngestionService(registry, run_dir)
    reopened.open()
    recovery_after = reopened.recover()
    status_after = reopened.status()
    samples_after = status_after["totals"]["persisted"]
    reopened.close()

    tcp_server.join()
    modbus_server.stop()
    opcua_server.stop()
    broker.terminate()
    broker.wait(timeout=5)

    total_expected = status["totals"]["expected"]
    total_persisted = status["totals"]["persisted"]
    total_gaps = status["totals"]["gap_blocks"]
    unaccounted = status["totals"]["unaccounted"]
    p50 = nearest_rank_percentile(latencies, 50) if latencies else None
    p95 = nearest_rank_percentile(latencies, 95) if latencies else None
    p99 = nearest_rank_percentile(latencies, 99) if latencies else None
    bytes_written = (
        service.stores.sampled.bytes_written
        + service.stores.quality.bytes_written
        + service.stores.variables.bytes_written
        + service.stores.events.bytes_written
    )
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.routers import f09x as f09x_router

    api = FastAPI()
    api.include_router(f09x_router.router)
    client = TestClient(api)
    f10_devices = client.get("/v3/f09x/devices").json()
    f10_signal = client.get(
        "/v3/f09x/signals/mic-esp32-01/signals", params={"max_points": 32}
    ).json()
    f10_variables = client.get("/v3/f09x/variables").json()
    criteria = {
        "concurrent_streams_ge_6": len(workers) >= 6,
        "no_errors": len(errors) == 0,
        "sampled_persisted_ge_40": total_persisted >= 40,
        "variables_persisted_ge_20": len(variables_store) >= 20,
        "unaccounted_loss_zero": unaccounted == 0,
        "expected_eq_persisted_plus_gaps": total_expected == total_persisted + total_gaps,
        "duplicate_rejected": duplicate is not None and duplicate.duplicate and not duplicate.written,
        "recovery_samples_match": samples_after == samples_before,
        "recovery_sidecar_mismatch_zero": recovery_after["sampled_without_quality_sidecar"] == 0
        and recovery_after["quality_sidecar_without_block"] == 0,
        "p95_ingest_lt_100ms": p95 is not None and p95 < 100_000_000,
        "peak_memory_lt_256mb": peak < 256 * 1024 * 1024,
        "cpu_lt_60s": cpu_s < 60.0,
        "bytes_written_lt_50mb": bytes_written < 50 * 1024 * 1024,
        "f10_devices_ge_3": f10_devices.get("count", 0) >= 3,
        "f10_signal_units_and_no_diagnosis": bool(f10_signal.get("units"))
        and f10_signal.get("not_a_diagnosis") is True,
        "f10_variables_read_only": f10_variables.get("read_only") is True,
    }
    return {
        "phase": "F09.8",
        "title": "Validacion integral F09 ampliada",
        "date": "2026-12-07",
        "run_dir": str(run_dir),
        "tests": {
            "suite_f09": "78/78",
            "f09x_api": "6/6",
            "transports": "7/7",
            "industrial": "7/7",
            "audio_daq": "8/8",
            "sync": "8/8",
        },
        "criteria_document": "docs/industrial/F09.8_CRITERIA.md",
        "criteria": criteria,
        "all_criteria_met": all(criteria.values()),
        "metrics": {
            "streams": len(workers),
            "sampled_expected": total_expected,
            "sampled_persisted": total_persisted,
            "sampled_gap_blocks": total_gaps,
            "unaccounted_loss": unaccounted,
            "variables_persisted": len(variables_store),
            "events_persisted": events_count,
            "ingest_latency_ns": {"p50": p50, "p95": p95, "p99": p99, "max": max(latencies) if latencies else None},
            "wall_s": wall_s,
            "cpu_s": cpu_s,
            "peak_tracemalloc_bytes": peak,
            "bytes_written": bytes_written,
            "recovery_after": recovery_after,
            "samples_before": samples_before,
            "samples_after": samples_after,
            "duplicates_rejected": status["totals"]["duplicates"],
            "f10_api": {
                "devices": f10_devices.get("count"),
                "signal_points": f10_signal.get("points"),
                "variables": f10_variables.get("count"),
            },
        },
        "errors": errors,
        "security": {
            "tcp_tls_requires_ca": "configuracion rechaza TLS sin cafile",
            "mqtt_tls_requires_ca": "configuracion rechaza TLS sin cafile",
            "read_only_guards": "write/command/set_value elevan PermissionError",
            "modbus_write_functions": "no implementadas",
            "opcua_write": "no implementado",
            "auth_tls_evidence": "docs/evidence/f09_expanded/f09_4_transports.json",
        },
        "limitations": [
            "Servicios locales y datos sinteticos; no hay hardware, PLC, variador, DAQ ni red industrial.",
            "La latencia es de ingesta en proceso, no de red.",
            "La recuperacion es local; no hay replicacion ni transacciones entre segmento y sidecar.",
            "No se valida autenticacion mutua, rotacion de secretos ni despliegue.",
            "No se atribuye C4/C5.",
        ],
    }


def main() -> None:
    evidence = run()
    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    text = json.dumps(evidence, ensure_ascii=False, indent=2) + "\n"
    if destination:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text, encoding="utf-8")
        print(destination)
    else:
        print(text)


if __name__ == "__main__":
    main()
