"""Adaptador TCP/IP para marcos ASF1 del firmware ESP32 (F09.4).

Seguridad: TLS opcional con verificacion de certificado, token de sesion
opcional, limites de marco y tiempo de espera. Reconexion con retroceso
exponencial. La idempotencia se aplica por ``(device_id, stream_id, sequence)``.
"""

from __future__ import annotations

import socket
import ssl
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.acquisition.adapters.base import ReadOnlyAdapterMixin
from app.acquisition.contracts import (
    AdapterInfo,
    CalibrationStatus,
    ChannelQuality,
    DiscoveryCandidate,
    EventRecord,
    OperationalSample,
    SampledSignal,
)
from app.acquisition.firmware_protocol import (
    FRAME_OVERHEAD,
    MAX_PAYLOAD_BYTES,
    FirmwareFrame,
    ProtocolError,
    decode_frame,
    try_decode_prefix,
)


@dataclass
class TcpFrameConfig:
    host: str = "127.0.0.1"
    port: int = 9000
    device_id: str = "esp32-tcp"
    stream_id: str = "signals"
    channel_ids: tuple[str, ...] = ("ch0",)
    units: tuple[str, ...] = ("amplitud digital (FS=1.0)",)
    tls: bool = False
    cafile: Optional[str] = None
    server_hostname: Optional[str] = None
    auth_token: Optional[str] = None
    connect_timeout_s: float = 3.0
    read_timeout_s: float = 0.5
    max_frame_bytes: int = MAX_PAYLOAD_BYTES + FRAME_OVERHEAD
    max_frames_per_read: int = 8
    reconnect_attempts: int = 3
    reconnect_backoff_s: float = 0.05
    recv_chunk_bytes: int = 65536
    provenance: str = "unknown"
    calibration_status: str = CalibrationStatus.UNKNOWN.value

    def __post_init__(self):
        if not 1 <= int(self.port) <= 65535:
            raise ValueError("port fuera de rango")
        if int(self.max_frame_bytes) < FRAME_OVERHEAD:
            raise ValueError("max_frame_bytes insuficiente")
        if int(self.max_frames_per_read) < 1:
            raise ValueError("max_frames_per_read debe ser >= 1")
        if self.tls and not self.cafile:
            raise ValueError("TLS exige cafile para verificar el servidor")


class TcpFrameAdapter(ReadOnlyAdapterMixin):
    info = AdapterInfo(
        adapter_id="tcp_asf1",
        name="TCP/IP ASF1 con TLS y reconexion",
        version="1.0.0",
        protocols=("TCP/IP", "TLS"),
        interfaces=("Ethernet",),
        read_only=True,
        discovery=False,
    )

    def __init__(self, config: Dict[str, Any] | TcpFrameConfig):
        self.config = config if isinstance(config, TcpFrameConfig) else TcpFrameConfig(**config)
        self._sock: Optional[socket.socket] = None
        self._buffer = bytearray()
        self._seen: set[str] = set()
        self.connected = 0
        self.reconnects = 0
        self.frames_read = 0
        self.bytes_read = 0
        self.errors = 0
        self.duplicates = 0
        self.dropped_incomplete = 0

    def _wrap(self, sock: socket.socket) -> socket.socket:
        if not self.config.tls:
            return sock
        context = ssl.create_default_context(cafile=self.config.cafile)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        return context.wrap_socket(
            sock,
            server_hostname=self.config.server_hostname or self.config.host,
        )

    def _connect_once(self) -> socket.socket:
        raw = socket.create_connection(
            (self.config.host, int(self.config.port)),
            timeout=self.config.connect_timeout_s,
        )
        try:
            sock = self._wrap(raw)
        except Exception:
            raw.close()
            raise
        sock.settimeout(self.config.read_timeout_s)
        if self.config.auth_token:
            token = f"F09X-AUTH {self.config.auth_token}\n".encode("utf-8")
            if len(token) > 1024:
                sock.close()
                raise ValueError("token de autenticacion excesivo")
            sock.sendall(token)
        return sock

    def open(self) -> Dict[str, Any]:
        self._close_socket()
        last_error: Optional[Exception] = None
        for attempt in range(max(1, self.config.reconnect_attempts)):
            try:
                self._sock = self._connect_once()
                self.connected += 1
                self._buffer.clear()
                return self.status()
            except Exception as exc:
                last_error = exc
                self.errors += 1
                if attempt + 1 < self.config.reconnect_attempts:
                    time.sleep(self.config.reconnect_backoff_s * (2**attempt))
        raise ConnectionError(f"TCP no disponible: {last_error}")

    def _close_socket(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def close(self) -> None:
        self._close_socket()

    def discover(self) -> List[DiscoveryCandidate]:
        return []

    def _receive(self) -> bool:
        if self._sock is None:
            self.open()
            return True
        try:
            chunk = self._sock.recv(self.config.recv_chunk_bytes)
        except socket.timeout:
            return False
        except OSError as exc:
            self.errors += 1
            self._close_socket()
            raise ConnectionError(f"lectura TCP fallida: {exc}") from exc
        if chunk == b"":
            self._close_socket()
            raise ConnectionError("conexion TCP cerrada por el productor")
        self.bytes_read += len(chunk)
        self._buffer.extend(chunk)
        if len(self._buffer) > self.config.max_frame_bytes * 2:
            raise ProtocolError("buffer TCP excede el limite")
        return True

    def read_signals(self, max_samples: int) -> List[SampledSignal]:
        if max_samples < 1:
            raise ValueError("max_samples debe ser >= 1")
        if self._sock is None:
            self.open()
        signals: List[SampledSignal] = []
        accumulated = 0
        attempts = 0
        while accumulated < max_samples and len(signals) < self.config.max_frames_per_read:
            parsed = try_decode_prefix(bytes(self._buffer))
            if parsed is None:
                if attempts >= 2:
                    break
                attempts += 1
                try:
                    if not self._receive():
                        break
                except ProtocolError:
                    raise
                except ConnectionError:
                    if len(signals) > 0:
                        break
                    self.reconnects += 1
                    self.open()
                continue
            frame, payload, consumed = parsed
            if consumed > self.config.max_frame_bytes:
                raise ProtocolError("marco excede max_frame_bytes")
            del self._buffer[:consumed]
            signal = self._signal_from_frame(frame, payload)
            if signal.block_id in self._seen:
                self.duplicates += 1
                continue
            self._seen.add(signal.block_id)
            if len(self._seen) > 100_000:
                self._seen = set(list(self._seen)[-50_000:])
            self.frames_read += 1
            signals.append(signal)
            accumulated += signal.n_samples
        return signals

    def _signal_from_frame(self, frame: FirmwareFrame, payload) -> SampledSignal:
        if frame.channels != len(self.config.channel_ids):
            raise ProtocolError("canales del marco no coinciden con la configuracion")
        if len(self.config.units) != frame.channels:
            raise ProtocolError("unidades no coinciden con los canales")
        return SampledSignal(
            device_id=self.config.device_id,
            stream_id=self.config.stream_id,
            sequence=int(frame.sequence),
            start_sample=int(frame.start_sample),
            sample_rate_hz=float(frame.sample_rate_hz),
            channel_ids=self.config.channel_ids,
            acquired_monotonic_ns=int(frame.device_time_ns),
            device_time_ns=int(frame.device_time_ns),
            payload=payload,
            units=self.config.units,
            quality=tuple(
                ChannelQuality(
                    channel_id=channel_id,
                    flags=("overflow_hint",) if frame.overflow else (),
                    score=float(frame.reserved) if frame.overflow else None,
                )
                for channel_id in self.config.channel_ids
            ),
            provenance=self.config.provenance,
            calibration_status=self.config.calibration_status,
        )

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
            "frames_read": self.frames_read,
            "bytes_read": self.bytes_read,
            "duplicates": self.duplicates,
            "errors": self.errors,
            "buffer_bytes": len(self._buffer),
        }
