"""Codec Python del protocolo F09x de firmware ESP32 (F09.3).

El marco coincide byte a byte con ``firmware/esp32/components/f09x_protocol``:
cabecera de 40 bytes, payload float32 little-endian y CRC32 IEEE de 4 bytes.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

MAGIC = b"ASF1"
VERSION = 1
HEADER_BYTES = 40
CRC_BYTES = 4
FRAME_OVERHEAD = HEADER_BYTES + CRC_BYTES
MAX_CHANNELS = 64
MAX_PAYLOAD_BYTES = 16 * 1024 * 1024
FORMAT_FLOAT32 = 0
SOURCE_I2S = 0
SOURCE_ADC = 1
FLAG_FIRST_BLOCK = 0x01
FLAG_OVERFLOW = 0x02
HEADER_FORMAT = "<4sBBHIQIBBIQH"


class ProtocolError(ValueError):
    """Marco invalido, incompleto o corrupto."""


@dataclass(frozen=True)
class FirmwareFrame:
    flags: int
    channels: int
    sequence: int
    start_sample: int
    sample_rate_hz: int
    format: int
    source: int
    payload_bytes: int
    device_time_ns: int
    reserved: int = 0
    version: int = VERSION

    def __post_init__(self):
        if not 1 <= int(self.channels) <= MAX_CHANNELS:
            raise ProtocolError("channels fuera de rango")
        if not 1 <= int(self.sample_rate_hz) <= 1_000_000:
            raise ProtocolError("sample_rate_hz fuera de rango")
        if int(self.format) != FORMAT_FLOAT32:
            raise ProtocolError("formato no soportado")
        if not 1 <= int(self.payload_bytes) <= MAX_PAYLOAD_BYTES:
            raise ProtocolError("payload_bytes fuera de rango")
        if int(self.payload_bytes) % (int(self.channels) * 4) != 0:
            raise ProtocolError("payload no es float32 multicanal")
        for name in ("sequence", "start_sample", "device_time_ns"):
            if int(getattr(self, name)) < 0:
                raise ProtocolError(f"{name} debe ser >= 0")

    @property
    def samples(self) -> int:
        return int(self.payload_bytes) // (int(self.channels) * 4)

    @property
    def overflow(self) -> bool:
        return bool(int(self.flags) & FLAG_OVERFLOW)

    def as_dict(self) -> dict:
        return {
            "version": int(self.version),
            "flags": int(self.flags),
            "channels": int(self.channels),
            "sequence": int(self.sequence),
            "start_sample": int(self.start_sample),
            "sample_rate_hz": int(self.sample_rate_hz),
            "format": int(self.format),
            "source": int(self.source),
            "payload_bytes": int(self.payload_bytes),
            "samples": self.samples,
            "device_time_ns": int(self.device_time_ns),
            "reserved": int(self.reserved),
            "overflow": self.overflow,
        }


def encode_frame(frame: FirmwareFrame, payload: np.ndarray) -> bytes:
    data = np.ascontiguousarray(np.asarray(payload, dtype="<f4")).tobytes()
    if len(data) != int(frame.payload_bytes):
        raise ProtocolError("payload distinto de payload_bytes")
    header = struct.pack(
        HEADER_FORMAT,
        MAGIC,
        int(frame.version),
        int(frame.flags),
        int(frame.channels),
        int(frame.sequence),
        int(frame.start_sample),
        int(frame.sample_rate_hz),
        int(frame.format),
        int(frame.source),
        int(frame.payload_bytes),
        int(frame.device_time_ns),
        int(frame.reserved),
    )
    if len(header) != HEADER_BYTES:
        raise AssertionError("cabecera F09x mal definida")
    body = header + data
    return body + struct.pack("<I", zlib.crc32(body) & 0xFFFFFFFF)


def decode_frame(data: bytes, *, allow_trailing: bool = False) -> Tuple[FirmwareFrame, np.ndarray, int]:
    if len(data) < FRAME_OVERHEAD:
        raise ProtocolError("marco incompleto")
    if data[:4] != MAGIC:
        raise ProtocolError("magic invalido")
    fields = struct.unpack(HEADER_FORMAT, data[:HEADER_BYTES])
    _, version, flags, channels, sequence, start_sample, rate, fmt, source, payload_bytes, device_time, reserved = fields
    if version != VERSION:
        raise ProtocolError(f"version no soportada: {version}")
    frame = FirmwareFrame(
        flags=flags,
        channels=channels,
        sequence=sequence,
        start_sample=start_sample,
        sample_rate_hz=rate,
        format=fmt,
        source=source,
        payload_bytes=payload_bytes,
        device_time_ns=device_time,
        reserved=reserved,
        version=version,
    )
    total = FRAME_OVERHEAD + int(payload_bytes)
    if len(data) < total:
        raise ProtocolError("payload incompleto")
    if not allow_trailing and len(data) != total:
        raise ProtocolError("bytes sobrantes tras el marco")
    body = data[: HEADER_BYTES + int(payload_bytes)]
    expected = struct.unpack("<I", data[HEADER_BYTES + int(payload_bytes) : total])[0]
    actual = zlib.crc32(body) & 0xFFFFFFFF
    if expected != actual:
        raise ProtocolError("CRC32 no coincide")
    payload = np.frombuffer(
        body[HEADER_BYTES:], dtype="<f4"
    ).astype(float).reshape(int(frame.samples), int(channels))
    return frame, payload, total


def frame_size(frame: FirmwareFrame) -> int:
    return FRAME_OVERHEAD + int(frame.payload_bytes)


def try_decode_prefix(buffer: bytes) -> Optional[Tuple[FirmwareFrame, np.ndarray, int]]:
    """Devuelve None si el marco esta incompleto; eleva si es invalido."""

    if len(buffer) < HEADER_BYTES:
        return None
    if buffer[:4] != MAGIC:
        raise ProtocolError("magic invalido")
    fields = struct.unpack(HEADER_FORMAT, buffer[:HEADER_BYTES])
    payload_bytes = int(fields[9])
    total = FRAME_OVERHEAD + payload_bytes
    if payload_bytes < 1 or payload_bytes > MAX_PAYLOAD_BYTES:
        raise ProtocolError("payload_bytes fuera de rango")
    if len(buffer) < total:
        return None
    return decode_frame(buffer[:total])
