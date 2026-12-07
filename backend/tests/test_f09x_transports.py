"""F09.4: adaptadores TCP/ASF1 y MQTT con servicios locales nativos."""

from __future__ import annotations

import json
import shutil
import socket
import ssl
import subprocess
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from app.acquisition.adapters.esp32_sim import Esp32DeviceSimulator
from app.acquisition.adapters.mqtt import MqttAdapter, MqttConfig, MqttPublisher
from app.acquisition.adapters.tcp import TcpFrameAdapter, TcpFrameConfig
from app.acquisition.contracts import ChannelQuality, SampledSignal
from app.acquisition.firmware_protocol import ProtocolError

MOSQUITTO = shutil.which("mosquitto")
OPENSSL = shutil.which("openssl")
MOSQUITTO_PASSWD = shutil.which("mosquitto_passwd")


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
    def __init__(
        self,
        frames: list[bytes],
        *,
        segments: list[int] | None = None,
        token: str | None = None,
        tls_context: ssl.SSLContext | None = None,
    ):
        self.frames = frames
        self.segments = segments or [len(frames)]
        self.token = token
        self.tls_context = tls_context
        self.port = free_port()
        self._listener = socket.socket()
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind(("127.0.0.1", self.port))
        self._listener.listen(4)
        self._listener.settimeout(5.0)
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self):
        self._thread.start()
        return self

    def _serve(self):
        offset = 0
        try:
            for count in self.segments:
                try:
                    conn, _ = self._listener.accept()
                except socket.timeout:
                    return
                try:
                    if self.tls_context is not None:
                        conn = self.tls_context.wrap_socket(conn, server_side=True)
                    conn.settimeout(2.0)
                    if self.token is not None:
                        data = b""
                        while not data.endswith(b"\n") and len(data) < 512:
                            chunk = conn.recv(1)
                            if not chunk:
                                return
                            data += chunk
                        if data.decode("utf-8", "replace").strip() != f"F09X-AUTH {self.token}":
                            return
                    for frame in self.frames[offset : offset + count]:
                        conn.sendall(frame)
                    offset += count
                finally:
                    conn.close()
        finally:
            self._listener.close()

    def join(self):
        self._thread.join(timeout=6.0)


def make_tls_context(tmp_path: Path) -> tuple[ssl.SSLContext, Path]:
    assert OPENSSL is not None
    cert = tmp_path / "server.crt"
    key = tmp_path / "server.key"
    subprocess.run(
        [
            OPENSSL, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-keyout", str(key), "-out", str(cert), "-days", "1",
            "-subj", "/CN=localhost",
            "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
            "-addext", "basicConstraints=critical,CA:TRUE",
        ],
        check=True,
        capture_output=True,
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    return context, cert


def tcp_signals() -> list[bytes]:
    simulator = Esp32DeviceSimulator(
        block_samples=32, channels=2, duration_s=0.01, sample_rate_hz=16000
    )
    frames = []
    while True:
        frame = simulator.next_frame()
        if frame is None:
            break
        frames.append(frame)
    return frames


def test_tcp_recibe_marcos_y_descarta_duplicados():
    frames = tcp_signals()
    duplicated = frames[:2] + [frames[1]] + frames[2:]
    server = TcpFrameServer(duplicated).start()
    adapter = TcpFrameAdapter(
        TcpFrameConfig(
            host="127.0.0.1",
            port=server.port,
            device_id="esp32-sim",
            stream_id="signals",
            channel_ids=("ch0", "ch1"),
            units=("amplitud digital (FS=1.0)", "amplitud digital (FS=1.0)"),
            provenance="synthetic",
            calibration_status="uncalibrated_simulation",
            read_timeout_s=0.2,
        )
    )
    adapter.open()
    signals = adapter.read_signals(32 * 10)
    server.join()
    adapter.close()
    assert len(signals) == len(frames)
    assert signals[0].sequence == 0
    assert adapter.duplicates == 1
    assert adapter.frames_read == len(frames)


def test_tcp_reconecta_y_conserva_secuencia():
    frames = tcp_signals()
    split = max(1, len(frames) // 2)
    server = TcpFrameServer(frames, segments=[split, len(frames) - split]).start()
    adapter = TcpFrameAdapter(
        TcpFrameConfig(
            host="127.0.0.1",
            port=server.port,
            device_id="esp32-sim",
            stream_id="signals",
            channel_ids=("ch0", "ch1"),
            units=("amplitud digital (FS=1.0)", "amplitud digital (FS=1.0)"),
            provenance="synthetic",
            read_timeout_s=0.2,
            reconnect_backoff_s=0.02,
        )
    )
    adapter.open()
    first = adapter.read_signals(32 * split)
    assert len(first) == split
    time.sleep(0.1)
    second = adapter.read_signals(32 * (len(frames) - split))
    server.join()
    adapter.close()
    assert len(first) + len(second) == len(frames)
    assert [signal.sequence for signal in first + second] == list(range(len(frames)))
    assert adapter.reconnects >= 1


def test_tcp_token_y_tls(tmp_path):
    frames = tcp_signals()[:1]
    context, cert = make_tls_context(tmp_path)
    server = TcpFrameServer(frames, token="secreto", tls_context=context).start()
    with pytest.raises(ValueError):
        TcpFrameConfig(tls=True)
    adapter = TcpFrameAdapter(
        TcpFrameConfig(
            host="127.0.0.1",
            port=server.port,
            device_id="esp32-sim",
            stream_id="signals",
            channel_ids=("ch0", "ch1"),
            units=("amplitud digital (FS=1.0)", "amplitud digital (FS=1.0)"),
            tls=True,
            cafile=str(cert),
            server_hostname="localhost",
            auth_token="secreto",
            provenance="synthetic",
            read_timeout_s=0.3,
        )
    )
    adapter.open()
    signals = adapter.read_signals(32)
    server.join()
    adapter.close()
    assert len(signals) == 1
    assert adapter.status()["tls"] is True


def test_tcp_limite_de_marco():
    frames = tcp_signals()[:1]
    server = TcpFrameServer(frames).start()
    adapter = TcpFrameAdapter(
        TcpFrameConfig(
            host="127.0.0.1",
            port=server.port,
            device_id="esp32-sim",
            stream_id="signals",
            channel_ids=("ch0", "ch1"),
            units=("amplitud digital (FS=1.0)", "amplitud digital (FS=1.0)"),
            max_frame_bytes=50,
            provenance="synthetic",
            read_timeout_s=0.2,
        )
    )
    adapter.open()
    with pytest.raises(ProtocolError):
        adapter.read_signals(32)
    server.join()
    adapter.close()


def _signal(sequence: int, start: int) -> SampledSignal:
    payload = np.column_stack(
        [
            np.full(32, 0.1 + sequence * 0.01),
            np.full(32, -0.1 - sequence * 0.01),
        ]
    )
    return SampledSignal(
        device_id="mqtt-device",
        stream_id="signals",
        sequence=sequence,
        start_sample=start,
        sample_rate_hz=16000.0,
        channel_ids=("ch0", "ch1"),
        acquired_monotonic_ns=start,
        device_time_ns=start,
        payload=payload,
        units=("amplitud digital (FS=1.0)", "amplitud digital (FS=1.0)"),
        quality=(ChannelQuality("ch0"), ChannelQuality("ch1")),
        provenance="synthetic",
        calibration_status="uncalibrated_simulation",
    )


def start_mosquitto(tmp_path: Path, config: str) -> subprocess.Popen:
    path = tmp_path / "mosquitto.conf"
    path.write_text(config, encoding="utf-8")
    process = subprocess.Popen(
        [MOSQUITTO, "-c", str(path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return process


@pytest.fixture
def mosquitto_broker(tmp_path):
    if MOSQUITTO is None:
        pytest.skip("mosquitto no disponible")
    port = free_port()
    process = start_mosquitto(
        tmp_path,
        f"listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\nlog_dest none\n",
    )
    try:
        wait_port(port)
        yield port
    finally:
        process.terminate()
        process.wait(timeout=5)


@pytest.mark.skipif(MOSQUITTO is None, reason="mosquitto no disponible")
def test_mqtt_qos1_duplicados_y_flujo(mosquitto_broker):
    port = mosquitto_broker
    adapter = MqttAdapter(
        MqttConfig(
            host="127.0.0.1",
            port=port,
            client_id="sub",
            qos=1,
            topic_filter="audiosense/+/blocks",
            channel_ids=("ch0", "ch1"),
            units=("amplitud digital (FS=1.0)", "amplitud digital (FS=1.0)"),
            provenance="synthetic",
            calibration_status="uncalibrated_simulation",
            read_timeout_s=0.2,
            max_queue=2,
        )
    )
    adapter.open()
    publisher = MqttPublisher(
        MqttConfig(host="127.0.0.1", port=port, client_id="pub", qos=1, max_queue=4)
    )
    publisher.connect()
    for index in range(3):
        publisher.publish_signal(_signal(index, index * 32))
    publisher.publish_signal(_signal(1, 32))
    signals = adapter.read_signals(32 * 3)
    assert [signal.sequence for signal in signals] == [0, 1, 2]
    adapter.read_signals(32)
    assert adapter.duplicates >= 1
    assert adapter.acks_sent >= 4
    adapter.close()
    publisher.close()


@pytest.mark.skipif(
    MOSQUITTO is None or MOSQUITTO_PASSWD is None,
    reason="mosquitto/passwd no disponible",
)
def test_mqtt_autenticacion(tmp_path):
    port = free_port()
    password = tmp_path / "passwd"
    subprocess.run(
        [MOSQUITTO_PASSWD, "-b", "-c", str(password), "f09x", "secreto"],
        check=True,
        capture_output=True,
    )
    process = start_mosquitto(
        tmp_path,
        f"listener {port} 127.0.0.1\nallow_anonymous false\npassword_file {password}\n"
        "persistence false\nlog_dest none\n",
    )
    try:
        wait_port(port)
        wrong = MqttAdapter(
            MqttConfig(
                host="127.0.0.1", port=port, client_id="bad",
                username="f09x", password="incorrecta",
            )
        )
        with pytest.raises(PermissionError):
            wrong.open()
        right = MqttAdapter(
            MqttConfig(
                host="127.0.0.1", port=port, client_id="good",
                username="f09x", password="secreto",
            )
        )
        right.open()
        right.close()
    finally:
        process.terminate()
        process.wait(timeout=5)


@pytest.mark.skipif(MOSQUITTO is None or OPENSSL is None, reason="mosquitto/openssl no disponible")
def test_mqtt_tls(tmp_path):
    port = free_port()
    context, cert = make_tls_context(tmp_path)
    key = tmp_path / "server.key"
    process = start_mosquitto(
        tmp_path,
        f"listener {port} 127.0.0.1\nallow_anonymous true\n"
        f"certfile {cert}\nkeyfile {key}\n"
        "persistence false\nlog_dest none\n",
    )
    try:
        wait_port(port)
        config = MqttConfig(
            host="127.0.0.1",
            port=port,
            client_id="tls",
            tls=True,
            cafile=str(cert),
            server_hostname="localhost",
            qos=1,
            channel_ids=("ch0", "ch1"),
            units=("amplitud digital (FS=1.0)", "amplitud digital (FS=1.0)"),
            provenance="synthetic",
            calibration_status="uncalibrated_simulation",
            read_timeout_s=0.3,
        )
        adapter = MqttAdapter(config)
        adapter.open()
        publisher = MqttPublisher(
            MqttConfig(
                host="127.0.0.1",
                port=port,
                client_id="tls-pub",
                tls=True,
                cafile=str(cert),
                server_hostname="localhost",
            )
        )
        publisher.connect()
        publisher.publish_signal(_signal(0, 0))
        signals = adapter.read_signals(32)
        adapter.close()
        publisher.close()
        assert len(signals) == 1
        assert signals[0].units[0] == "amplitud digital (FS=1.0)"
    finally:
        process.terminate()
        process.wait(timeout=5)
