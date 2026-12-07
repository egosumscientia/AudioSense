"""Adaptador MQTT 3.1.1 de solo lectura (F09.4).

Implementacion minima en biblioteca estandar: CONNECT, SUBSCRIBE, PUBLISH QoS
0/1, PUBACK, PINGREQ/PINGRESP. Soporta usuario/contrasena y TLS con verificacion
de certificado. El contrato de mensaje usa JSON con payload float32 base64.
La cola es acotada: si se llena, no se confirma QoS 1 y el broker reintenta.
"""

from __future__ import annotations

import base64
import hashlib
import json
import socket
import ssl
import struct
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, Iterable, List, Optional, Tuple

import numpy as np

from app.acquisition.adapters.base import ReadOnlyAdapterMixin
from app.acquisition.contracts import (
    AdapterInfo,
    CalibrationStatus,
    ChannelQuality,
    DiscoveryCandidate,
    EventRecord,
    OperationalSample,
    QualityStatus,
    SampledSignal,
)
from app.acquisition.firmware_protocol import ProtocolError

BLOCK_SCHEMA = "audiosense.mqtt.block/1"
MAX_PACKET_BYTES = 16 * 1024 * 1024


@dataclass
class MqttConfig:
    host: str = "127.0.0.1"
    port: int = 1883
    client_id: str = "audiosense-f09x"
    username: Optional[str] = None
    password: Optional[str] = None
    tls: bool = False
    cafile: Optional[str] = None
    server_hostname: Optional[str] = None
    topic_filter: str = "audiosense/+/blocks"
    qos: int = 1
    keepalive_s: int = 30
    connect_timeout_s: float = 3.0
    read_timeout_s: float = 0.3
    max_payload_bytes: int = 1_048_576
    max_queue: int = 32
    reconnect_attempts: int = 3
    reconnect_backoff_s: float = 0.05
    channel_ids: Optional[tuple[str, ...]] = None
    units: Optional[tuple[str, ...]] = None
    provenance: str = "unknown"
    calibration_status: str = CalibrationStatus.UNKNOWN.value

    def __post_init__(self):
        if not 1 <= int(self.port) <= 65535:
            raise ValueError("port fuera de rango")
        if self.qos not in (0, 1):
            raise ValueError("solo QoS 0/1")
        if self.password is not None and self.username is None:
            raise ValueError("password exige username")
        if self.tls and not self.cafile:
            raise ValueError("TLS exige cafile")
        if int(self.max_payload_bytes) < 1024 or int(self.max_queue) < 1:
            raise ValueError("limites invalidos")


def _encode_remaining(value: int) -> bytes:
    if value < 0 or value > 268_435_455:
        raise ValueError("remaining length fuera de rango")
    out = bytearray()
    while True:
        digit = value % 128
        value //= 128
        if value > 0:
            digit |= 0x80
        out.append(digit)
        if value == 0:
            return bytes(out)


def _utf8(value: str) -> bytes:
    data = value.encode("utf-8")
    if len(data) > 65535:
        raise ValueError("cadena MQTT excesiva")
    return struct.pack(">H", len(data)) + data


def _recv_exact(sock: socket.socket, size: int) -> bytes:
    chunks = []
    remaining = size
    while remaining > 0:
        chunk = sock.recv(remaining)
        if not chunk:
            raise ConnectionError("conexion MQTT cerrada")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _read_remaining(sock: socket.socket) -> int:
    value = 0
    multiplier = 1
    for _ in range(4):
        byte = _recv_exact(sock, 1)[0]
        value += (byte & 0x7F) * multiplier
        if not byte & 0x80:
            return value
        multiplier *= 128
    raise ProtocolError("remaining length invalido")


class MqttConnection:
    """Conexion MQTT 3.1.1 minima, reutilizable por adaptador y publicador."""

    def __init__(self, config: MqttConfig):
        self.config = config
        self.sock: Optional[socket.socket] = None
        self.packet_id = 0
        self.last_send = 0.0
        self.last_receive = 0.0

    def _wrap(self, raw: socket.socket) -> socket.socket:
        if not self.config.tls:
            return raw
        context = ssl.create_default_context(cafile=self.config.cafile)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        return context.wrap_socket(
            raw, server_hostname=self.config.server_hostname or self.config.host
        )

    def connect(self) -> None:
        self.close()
        raw = socket.create_connection(
            (self.config.host, int(self.config.port)),
            timeout=self.config.connect_timeout_s,
        )
        try:
            self.sock = self._wrap(raw)
        except Exception:
            raw.close()
            raise
        self.sock.settimeout(self.config.read_timeout_s)
        flags = 0x02
        payload = _utf8(self.config.client_id)
        if self.config.username is not None:
            flags |= 0x80
            payload += _utf8(self.config.username)
            if self.config.password is not None:
                flags |= 0x40
                payload += _utf8(self.config.password)
        variable = _utf8("MQTT") + bytes([4, flags]) + struct.pack(
            ">H", int(self.config.keepalive_s)
        )
        body = variable + payload
        self._send_packet(0x10, body)
        header = _recv_exact(self.sock, 1)[0]
        if header >> 4 != 2:
            raise ProtocolError("se esperaba CONNACK")
        length = _read_remaining(self.sock)
        data = _recv_exact(self.sock, length)
        if len(data) < 2 or data[1] != 0:
            code = data[1] if len(data) >= 2 else -1
            raise PermissionError(f"CONNACK rechazado: {code}")
        self.last_send = self.last_receive = time.monotonic()

    def _send_packet(self, first_byte: int, body: bytes) -> None:
        if self.sock is None:
            raise ConnectionError("MQTT no conectado")
        if len(body) > self.config.max_payload_bytes + 1024:
            raise ValueError("paquete MQTT excesivo")
        packet = bytes([first_byte]) + _encode_remaining(len(body)) + body
        self.sock.sendall(packet)
        self.last_send = time.monotonic()

    def _next_packet_id(self) -> int:
        self.packet_id = self.packet_id % 65535 + 1
        return self.packet_id

    def subscribe(self, topic_filter: str, qos: int = 1) -> int:
        packet_id = self._next_packet_id()
        body = struct.pack(">H", packet_id) + _utf8(topic_filter) + bytes([qos])
        self._send_packet(0x82, body)
        first, payload = self.read_packet(timeout=self.config.connect_timeout_s)
        if first >> 4 != 9:
            raise ProtocolError("se esperaba SUBACK")
        if len(payload) < 3:
            raise ProtocolError("SUBACK truncado")
        if struct.unpack(">H", payload[:2])[0] != packet_id:
            raise ProtocolError("packet id SUBACK distinto")
        granted = payload[2]
        if granted == 0x80:
            raise PermissionError("suscripcion MQTT rechazada")
        return granted

    def publish(self, topic: str, payload: bytes, qos: int = 1) -> None:
        if qos not in (0, 1):
            raise ValueError("solo QoS 0/1")
        if len(payload) > self.config.max_payload_bytes:
            raise ValueError("payload MQTT excesivo")
        first = 0x30 | (qos << 1)
        body = _utf8(topic)
        if qos == 1:
            packet_id = self._next_packet_id()
            body += struct.pack(">H", packet_id)
        body += payload
        self._send_packet(first, body)
        if qos == 1:
            ack_first, ack_body = self.read_packet(timeout=self.config.connect_timeout_s)
            if ack_first >> 4 != 4 or struct.unpack(">H", ack_body[:2])[0] != packet_id:
                raise ProtocolError("PUBACK invalido")

    def ping(self) -> None:
        self._send_packet(0xC0, b"")

    def read_packet(self, timeout: Optional[float] = None) -> Tuple[int, bytes]:
        if self.sock is None:
            raise ConnectionError("MQTT no conectado")
        if timeout is not None:
            self.sock.settimeout(timeout)
        try:
            header = _recv_exact(self.sock, 1)[0]
            length = _read_remaining(self.sock)
            if length > self.config.max_payload_bytes + 1024:
                raise ProtocolError("paquete MQTT excede el limite")
            body = _recv_exact(self.sock, length) if length else b""
            self.last_receive = time.monotonic()
            return header, body
        finally:
            if timeout is not None:
                self.sock.settimeout(self.config.read_timeout_s)

    def close(self) -> None:
        if self.sock is not None:
            try:
                self._send_packet(0xE0, b"")
            except Exception:
                pass
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None


def topic_matches(topic: str, pattern: str) -> bool:
    topic_parts = topic.split("/")
    pattern_parts = pattern.split("/")
    for index, part in enumerate(pattern_parts):
        if part == "#":
            return index == len(pattern_parts) - 1
        if index >= len(topic_parts):
            return False
        if part != "+" and part != topic_parts[index]:
            return False
    return len(topic_parts) == len(pattern_parts)


def encode_mqtt_block(signal: SampledSignal) -> bytes:
    payload = np.ascontiguousarray(signal.payload, dtype="<f4").tobytes()
    body = {
        "schema": BLOCK_SCHEMA,
        "device_id": signal.device_id,
        "stream_id": signal.stream_id,
        "sequence": int(signal.sequence),
        "start_sample": int(signal.start_sample),
        "sample_rate_hz": float(signal.sample_rate_hz),
        "channel_ids": list(signal.channel_ids),
        "units": list(signal.units),
        "quality": [quality.as_dict() for quality in signal.quality],
        "provenance": signal.provenance,
        "calibration_status": signal.calibration_status,
        "device_time_ns": int(signal.device_time_ns),
        "acquired_monotonic_ns": int(signal.acquired_monotonic_ns),
        "payload_b64": base64.b64encode(payload).decode("ascii"),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
    }
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def decode_mqtt_block(data: bytes, config: MqttConfig) -> SampledSignal:
    if len(data) > config.max_payload_bytes:
        raise ProtocolError("mensaje MQTT excede max_payload_bytes")
    try:
        body = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError("JSON MQTT invalido") from exc
    if body.get("schema") != BLOCK_SCHEMA:
        raise ProtocolError("schema MQTT no soportado")
    try:
        channel_ids = tuple(str(item) for item in body["channel_ids"])
        units = tuple(str(item) for item in body["units"])
        channels = len(channel_ids)
        payload = base64.b64decode(body["payload_b64"], validate=True)
        expected_sha = str(body["payload_sha256"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ProtocolError("campos MQTT incompletos") from exc
    if config.channel_ids is not None and channel_ids != config.channel_ids:
        raise ProtocolError("channel_ids no coinciden con la configuracion")
    if config.units is not None and units != config.units:
        raise ProtocolError("unidades no coinciden con la configuracion")
    if hashlib.sha256(payload).hexdigest() != expected_sha:
        raise ProtocolError("SHA-256 del payload MQTT no coincide")
    if len(payload) % (channels * 4) != 0:
        raise ProtocolError("payload MQTT no es float32 multicanal")
    array = np.frombuffer(payload, dtype="<f4").astype(float).reshape(-1, channels)
    quality_rows = body.get("quality", [])
    quality = tuple(
        ChannelQuality(
            channel_id=row["channel_id"],
            status=row.get("status", "good"),
            flags=tuple(row.get("flags", ())),
            score=row.get("score"),
        )
        for row in quality_rows
    )
    if len(quality) != channels:
        raise ProtocolError("quality MQTT no coincide con canales")
    return SampledSignal(
        device_id=str(body["device_id"]),
        stream_id=str(body["stream_id"]),
        sequence=int(body["sequence"]),
        start_sample=int(body["start_sample"]),
        sample_rate_hz=float(body["sample_rate_hz"]),
        channel_ids=channel_ids,
        acquired_monotonic_ns=int(body.get("acquired_monotonic_ns", body["device_time_ns"])),
        device_time_ns=int(body["device_time_ns"]),
        payload=array,
        units=units,
        quality=quality,
        provenance=str(body.get("provenance", config.provenance)),
        calibration_status=str(body.get("calibration_status", config.calibration_status)),
    )


class MqttAdapter(ReadOnlyAdapterMixin):
    info = AdapterInfo(
        adapter_id="mqtt_blocks",
        name="MQTT 3.1.1 QoS 1 con TLS y contrapresion",
        version="1.0.0",
        protocols=("MQTT", "TLS"),
        interfaces=("Ethernet", "Wi-Fi"),
        read_only=True,
        discovery=False,
    )

    def __init__(self, config: Dict[str, Any] | MqttConfig):
        self.config = config if isinstance(config, MqttConfig) else MqttConfig(**config)
        self.connection = MqttConnection(self.config)
        self.queue: Deque[SampledSignal] = deque()
        self._seen: set[str] = set()
        self.connected = 0
        self.reconnects = 0
        self.messages_received = 0
        self.duplicates = 0
        self.errors = 0
        self.acks_sent = 0
        self.granted_qos = 0

    def open(self) -> Dict[str, Any]:
        self.connection.connect()
        self.granted_qos = self.connection.subscribe(
            self.config.topic_filter, self.config.qos
        )
        self.connected += 1
        return self.status()

    def close(self) -> None:
        self.connection.close()

    def discover(self) -> List[DiscoveryCandidate]:
        return []

    def _ack(self, packet_id: int) -> None:
        self.connection._send_packet(0x40, struct.pack(">H", packet_id))
        self.acks_sent += 1

    def _handle_publish(self, header: int, body: bytes) -> None:
        qos = (header >> 1) & 0x03
        if qos > 1:
            raise ProtocolError("QoS 2 no soportado")
        if len(body) < 2:
            raise ProtocolError("PUBLISH truncado")
        topic_len = struct.unpack(">H", body[:2])[0]
        if len(body) < 2 + topic_len:
            raise ProtocolError("topico PUBLISH truncado")
        topic = body[2 : 2 + topic_len].decode("utf-8")
        offset = 2 + topic_len
        packet_id = 0
        if qos == 1:
            if len(body) < offset + 2:
                raise ProtocolError("packet id PUBLISH truncado")
            packet_id = struct.unpack(">H", body[offset : offset + 2])[0]
            offset += 2
        if not topic_matches(topic, self.config.topic_filter):
            return
        if len(self.queue) >= self.config.max_queue:
            # Contrapresion: no confirmar; el broker reentrega al reconectar.
            raise BufferError("cola MQTT llena; no se confirma QoS 1")
        signal = decode_mqtt_block(body[offset:], self.config)
        self.messages_received += 1
        if signal.block_id in self._seen:
            self.duplicates += 1
            if qos == 1:
                self._ack(packet_id)
            return
        self._seen.add(signal.block_id)
        if len(self._seen) > 100_000:
            self._seen = set(list(self._seen)[-50_000:])
        self.queue.append(signal)
        if qos == 1:
            self._ack(packet_id)

    def _pump(self) -> bool:
        try:
            header, body = self.connection.read_packet()
        except socket.timeout:
            if time.monotonic() - self.connection.last_send >= self.config.keepalive_s / 2:
                self.connection.ping()
            return False
        packet_type = header >> 4
        if packet_type == 3:
            self._handle_publish(header, body)
        elif packet_type == 13:
            pass
        return True

    def read_signals(self, max_samples: int) -> List[SampledSignal]:
        if max_samples < 1:
            raise ValueError("max_samples debe ser >= 1")
        if self.connection.sock is None:
            self.open()
        signals: List[SampledSignal] = []
        accumulated = 0
        attempts = 0
        while accumulated < max_samples:
            while self.queue and accumulated < max_samples:
                signal = self.queue.popleft()
                signals.append(signal)
                accumulated += signal.n_samples
            if accumulated >= max_samples or len(self.queue) >= self.config.max_queue:
                break
            try:
                if not self._pump():
                    attempts += 1
                    if attempts >= 2:
                        break
            except (ConnectionError, OSError, ProtocolError) as exc:
                self.errors += 1
                if signals:
                    break
                self.reconnects += 1
                self.connection.close()
                try:
                    self.open()
                except Exception:
                    raise ConnectionError(f"reconexion MQTT fallida: {exc}") from exc
        return signals

    def read_variables(self) -> List[OperationalSample]:
        return []

    def read_events(self) -> List[EventRecord]:
        return []

    def status(self) -> Dict[str, Any]:
        return {
            "adapter_id": self.info.adapter_id,
            "host": self.config.host,
            "port": int(self.config.port),
            "tls": self.config.tls,
            "connected": self.connected,
            "reconnects": self.reconnects,
            "messages_received": self.messages_received,
            "duplicates": self.duplicates,
            "errors": self.errors,
            "acks_sent": self.acks_sent,
            "queue_depth": len(self.queue),
            "granted_qos": self.granted_qos,
        }


class MqttPublisher:
    """Publicador de bloques para pruebas y productores simulados."""

    def __init__(self, config: MqttConfig):
        self.config = config
        self.connection = MqttConnection(config)

    def connect(self) -> None:
        self.connection.connect()

    def publish_signal(self, signal: SampledSignal, topic: str = "audiosense/esp32/blocks") -> None:
        self.connection.publish(topic, encode_mqtt_block(signal), qos=self.config.qos)

    def close(self) -> None:
        self.connection.close()
