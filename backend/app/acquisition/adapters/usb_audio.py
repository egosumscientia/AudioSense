"""USB Audio Class, fuente virtual y acondicionamiento (F09.6).

Incluye un parser de descriptores UAC 1.0/2.0 (interfaz de streaming y formato
tipo I), una fuente virtual reproducible y un backend opcional ``sounddevice``.
No se declara compatibilidad electrica ni metrologica con un dispositivo USB
concreto: el parser describe el descriptor, no valida la cadena analogica.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.acquisition.adapters.base import ReadOnlyAdapterMixin
from app.acquisition.contracts import (
    AdapterInfo,
    CalibrationStatus,
    ChannelKind,
    ChannelQuality,
    ChannelSpec,
    DeviceCapabilities,
    DeviceSpec,
    DiscoveryCandidate,
    EventRecord,
    OperationalSample,
    QualityStatus,
    SampledSignal,
)
from app.lab.acquisition import AcquiredFrame, AcquisitionSource


@dataclass(frozen=True)
class UacStream:
    interface_number: int
    alternate_setting: int
    channels: int
    subframe_bytes: int
    bit_resolution: int
    sample_rates_hz: Tuple[int, ...]
    endpoint_address: Optional[int] = None
    max_packet_bytes: Optional[int] = None
    interval: Optional[int] = None

    @property
    def bytes_per_sample(self) -> int:
        return int(self.subframe_bytes)


@dataclass(frozen=True)
class UacDescriptor:
    audio_control_interfaces: Tuple[int, ...]
    streams: Tuple[UacStream, ...]
    warnings: Tuple[str, ...] = ()

    def as_dict(self) -> Dict[str, Any]:
        return {
            "audio_control_interfaces": list(self.audio_control_interfaces),
            "streams": [
                {
                    "interface_number": stream.interface_number,
                    "alternate_setting": stream.alternate_setting,
                    "channels": stream.channels,
                    "subframe_bytes": stream.subframe_bytes,
                    "bit_resolution": stream.bit_resolution,
                    "sample_rates_hz": list(stream.sample_rates_hz),
                    "endpoint_address": stream.endpoint_address,
                    "max_packet_bytes": stream.max_packet_bytes,
                    "interval": stream.interval,
                }
                for stream in self.streams
            ],
            "warnings": list(self.warnings),
        }


def _u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def _u24(data: bytes, offset: int) -> int:
    return data[offset] | (data[offset + 1] << 8) | (data[offset + 2] << 16)


def parse_uac_descriptors(data: bytes) -> UacDescriptor:
    """Parsea una secuencia de descriptores USB Audio.

    Reconoce interfaces estandar (tipo 4), descriptores clase-especificos
    (tipos 0x24/0x25) y formatos tipo I. No interpreta UAC2 Clock Source ni
    selectores de ruta; se declaran advertencias.
    """

    if not data:
        raise ValueError("descriptor vacio")
    offset = 0
    current_stream: Optional[dict] = None
    streams: List[UacStream] = []
    controls: List[int] = []
    warnings: List[str] = []
    while offset + 2 <= len(data):
        length = data[offset]
        descriptor_type = data[offset + 1]
        if length < 2 or offset + length > len(data):
            raise ValueError(f"descriptor truncado en offset {offset}")
        record = data[offset : offset + length]
        if descriptor_type == 4 and length >= 9:
            interface_number = record[2]
            alt = record[3]
            interface_class = record[5]
            subclass = record[6]
            if interface_class == 0x01 and subclass == 0x01:
                controls.append(interface_number)
            elif interface_class == 0x01 and subclass == 0x02:
                current_stream = {
                    "interface_number": interface_number,
                    "alternate_setting": alt,
                    "channels": 0,
                    "subframe_bytes": 0,
                    "bit_resolution": 0,
                    "sample_rates_hz": (),
                    "endpoint_address": None,
                    "max_packet_bytes": None,
                    "interval": None,
                }
        elif descriptor_type == 0x24 and current_stream is not None:
            subtype = record[2] if length > 2 else None
            if subtype == 0x02:
                if length < 8:
                    raise ValueError("formato tipo I truncado")
                b_format = record[3]
                if b_format != 1:
                    warnings.append(f"formato {b_format} no soportado; se ignora")
                else:
                    channels = record[4]
                    subframe = record[5]
                    bits = record[6]
                    freq_type = record[7]
                    if not 1 <= channels <= 64 or not 1 <= subframe <= 4:
                        raise ValueError("canales o subframe invalidos")
                    if not 1 <= bits <= 32:
                        raise ValueError("bit resolution invalida")
                    rates: List[int] = []
                    if freq_type == 0:
                        if length < 11:
                            raise ValueError("frecuencia unica truncada")
                        rates = [_u24(record, 8)]
                    elif freq_type > 1:
                        if length < 8 + 3 * freq_type:
                            raise ValueError("lista de frecuencias truncada")
                        rates = [_u24(record, 8 + 3 * index) for index in range(freq_type)]
                    current_stream.update(
                        {
                            "channels": channels,
                            "subframe_bytes": subframe,
                            "bit_resolution": bits,
                            "sample_rates_hz": tuple(rate for rate in rates if rate > 0),
                        }
                    )
            elif subtype == 0x01:
                warnings.append("interfaz AS general UAC; se usan sus formatos")
        elif descriptor_type == 5 and current_stream is not None and length >= 7:
            current_stream["endpoint_address"] = record[2]
            current_stream["max_packet_bytes"] = _u16(record, 4)
            current_stream["interval"] = record[6]
            if current_stream["channels"] > 0 and current_stream["sample_rates_hz"]:
                streams.append(UacStream(**current_stream))
        offset += length
    if not streams:
        raise ValueError("no se encontro ningun stream de audio con formato tipo I")
    return UacDescriptor(tuple(controls), tuple(streams), tuple(warnings))


@dataclass
class UsbAudioConfig:
    sample_rate_hz: int = 48000
    channels: int = 2
    block_samples: int = 256
    duration_s: float = 1.0
    bit_depth: int = 24
    gain: float = 1.0
    tone_hz: float = 1000.0
    amplitude: float = 0.25
    noise_rms: float = 0.0
    bandwidth_hz: float = 20000.0
    anti_alias_hz: float = 20000.0
    seed: int = 42
    device: Optional[str] = None

    def __post_init__(self):
        for name in ("sample_rate_hz", "channels", "block_samples", "bit_depth", "seed"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} debe ser entero")
        if not np.isfinite(self.duration_s) or self.duration_s <= 0:
            raise ValueError("duration_s debe ser > 0")
        if not 8000 <= int(self.sample_rate_hz) <= 384000:
            raise ValueError("sample_rate_hz fuera de rango")
        if not 1 <= int(self.channels) <= 64:
            raise ValueError("channels fuera de rango")
        if not 1 <= int(self.block_samples) <= 65536:
            raise ValueError("block_samples fuera de rango")
        if not 8 <= int(self.bit_depth) <= 32:
            raise ValueError("bit_depth fuera de rango")
        for name in ("gain", "tone_hz", "amplitude", "noise_rms", "bandwidth_hz", "anti_alias_hz"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
                raise ValueError(f"{name} invalido")
        if self.gain <= 0:
            raise ValueError("gain debe ser > 0")
        if self.tone_hz < 0 or self.tone_hz > self.sample_rate_hz / 2:
            raise ValueError("tone_hz fuera de Nyquist")
        if self.noise_rms < 0:
            raise ValueError("noise_rms debe ser >= 0")
        if self.bandwidth_hz <= 0:
            raise ValueError("bandwidth_hz debe ser > 0")
        if self.bandwidth_hz > self.sample_rate_hz / 2:
            raise ValueError("bandwidth_hz supera Nyquist")
        if self.anti_alias_hz < self.bandwidth_hz:
            raise ValueError("anti_alias_hz debe cubrir bandwidth_hz")
        if self.anti_alias_hz > self.sample_rate_hz / 2:
            raise ValueError("anti_alias_hz supera Nyquist")
        if not 0 <= self.amplitude <= 1:
            raise ValueError("amplitude fuera de [0,1]")


class VirtualUsbAudioDevice(AcquisitionSource):
    """Dispositivo UAC virtual con cuantizacion, ganancia y saturacion."""

    def __init__(self, config: UsbAudioConfig):
        self.config = config
        self._opened = False
        self._position = 0
        self._sequence = 0
        self.saturated_samples = 0
        self._data = self._render()

    def _render(self) -> np.ndarray:
        cfg = self.config
        total = int(round(cfg.duration_s * cfg.sample_rate_hz))
        t = np.arange(total, dtype=np.float64) / cfg.sample_rate_hz
        rng = np.random.default_rng(cfg.seed)
        base = cfg.amplitude * np.sin(2.0 * np.pi * cfg.tone_hz * t)
        if cfg.noise_rms > 0:
            base += cfg.noise_rms * rng.standard_normal(total)
        base *= cfg.gain
        data = np.repeat(base[:, None], cfg.channels, axis=1)
        return self._quantize(data)

    def _quantize(self, data: np.ndarray) -> np.ndarray:
        clipped = np.clip(data, -1.0, 1.0)
        self.saturated_samples += int(np.count_nonzero(np.abs(data) > 1.0))
        step = 2.0 / (2 ** int(self.config.bit_depth) - 1)
        return np.round(clipped / step) * step

    def open(self) -> Dict[str, Any]:
        self._opened = True
        return {
            "device": self.config.device or "virtual-uac2",
            "sample_rate_hz": self.config.sample_rate_hz,
            "channels": self.config.channels,
            "bit_depth": self.config.bit_depth,
            "bandwidth_hz": self.config.bandwidth_hz,
            "anti_alias_hz": self.config.anti_alias_hz,
            "gain": self.config.gain,
            "provenance": "synthetic",
            "calibration_status": CalibrationStatus.UNCALIBRATED_SIMULATION.value,
        }

    def read(self, n_samples: int) -> Optional[AcquiredFrame]:
        if not self._opened:
            raise RuntimeError("fuente USB no abierta")
        if self._position >= self._data.shape[0]:
            return None
        end = min(self._position + int(n_samples), self._data.shape[0])
        block = np.array(self._data[self._position : end], copy=True)
        saturated = int(np.count_nonzero(np.abs(block) >= 0.999))
        frame = AcquiredFrame(
            data=block,
            sample_rate_hz=float(self.config.sample_rate_hz),
            channels=int(self.config.channels),
            frame_index=self._sequence,
            start_sample=self._position,
            timestamps_s=np.arange(self._position, end) / self.config.sample_rate_hz,
            metadata={
                "device": self.config.device or "virtual-uac2",
                "bit_depth": self.config.bit_depth,
                "gain": self.config.gain,
                "bandwidth_hz": self.config.bandwidth_hz,
                "anti_alias_hz": self.config.anti_alias_hz,
                "saturated_samples": saturated,
                "provenance": "synthetic",
                "calibration_status": CalibrationStatus.UNCALIBRATED_SIMULATION.value,
            },
        )
        self._position = end
        self._sequence += 1
        return frame

    def close(self) -> None:
        self._opened = False


class SoundDeviceUsbAudioDevice(AcquisitionSource):
    """Backend real USB Audio opcional mediante PortAudio/sounddevice."""

    def __init__(self, config: UsbAudioConfig):
        self.config = config
        self._stream = None
        self._opened = False
        self._sequence = 0
        self._position = 0

    def open(self) -> Dict[str, Any]:
        try:
            import sounddevice as sd  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "sounddevice/PortAudio no instalado; use la fuente virtual"
            ) from exc
        self._stream = sd.InputStream(
            samplerate=self.config.sample_rate_hz,
            channels=self.config.channels,
            blocksize=self.config.block_samples,
            dtype="float32",
            device=self.config.device,
        )
        self._stream.start()
        self._opened = True
        info = self._stream
        return {
            "device": self.config.device,
            "sample_rate_hz": info.samplerate,
            "channels": info.channels,
            "latency_s": info.latency,
            "provenance": "real",
            "calibration_status": CalibrationStatus.UNKNOWN.value,
        }

    def read(self, n_samples: int) -> Optional[AcquiredFrame]:
        if not self._opened or self._stream is None:
            raise RuntimeError("stream USB no abierto")
        data, overflowed = self._stream.read(int(n_samples))
        block = np.asarray(data, dtype=float)
        saturated = int(np.count_nonzero(np.abs(block) >= 0.999))
        frame = AcquiredFrame(
            data=block,
            sample_rate_hz=float(self.config.sample_rate_hz),
            channels=int(self.config.channels),
            frame_index=self._sequence,
            start_sample=self._position,
            timestamps_s=np.arange(self._position, self._position + block.shape[0])
            / self.config.sample_rate_hz,
            metadata={
                "device": self.config.device,
                "saturated_samples": saturated,
                "input_overflow": bool(overflowed),
                "provenance": "real",
                "calibration_status": CalibrationStatus.UNKNOWN.value,
            },
        )
        self._position += block.shape[0]
        self._sequence += 1
        return frame

    def close(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        self._opened = False


class UsbAudioAdapter(ReadOnlyAdapterMixin):
    info = AdapterInfo(
        adapter_id="usb_audio",
        name="USB Audio con calidad, saturacion y calibracion declarada",
        version="1.0.0",
        protocols=("USB Audio",),
        interfaces=("USB",),
        read_only=True,
        discovery=False,
    )

    def __init__(
        self,
        source: AcquisitionSource,
        *,
        device_id: str,
        stream_id: str,
        channel_ids: Tuple[str, ...],
        units: Tuple[str, ...],
        provenance: str = "synthetic",
        calibration_status: str = CalibrationStatus.UNKNOWN.value,
    ):
        if len(channel_ids) != len(units):
            raise ValueError("channel_ids y units deben coincidir")
        self.source = source
        self.device_id = device_id
        self.stream_id = stream_id
        self.channel_ids = tuple(channel_ids)
        self.units = tuple(units)
        self.provenance = provenance
        self.calibration_status = calibration_status
        self._sequence = 0
        self._opened = False

    def open(self) -> Dict[str, Any]:
        info = self.source.open()
        self._opened = True
        return info

    def close(self) -> None:
        self.source.close()
        self._opened = False

    def discover(self) -> List[DiscoveryCandidate]:
        return []

    def read_signals(self, max_samples: int) -> List[SampledSignal]:
        if not self._opened:
            self.open()
        frame = self.source.read(max_samples)
        if frame is None:
            return []
        if frame.channels != len(self.channel_ids):
            raise ValueError("canales de la fuente USB no coinciden")
        saturated = int(frame.metadata.get("saturated_samples", 0))
        overflow = bool(frame.metadata.get("input_overflow", False))
        quality = []
        for channel_id in self.channel_ids:
            flags = []
            if saturated:
                flags.append("saturated")
            if overflow:
                flags.append("input_overflow")
            quality.append(
                ChannelQuality(
                    channel_id=channel_id,
                    status=QualityStatus.SUSPECT if flags else QualityStatus.GOOD,
                    flags=tuple(flags),
                    score=float(saturated) if saturated else None,
                )
            )
        signal = SampledSignal(
            device_id=self.device_id,
            stream_id=self.stream_id,
            sequence=int(frame.frame_index),
            start_sample=int(frame.start_sample),
            sample_rate_hz=float(frame.sample_rate_hz),
            channel_ids=self.channel_ids,
            acquired_monotonic_ns=int(round(frame.timestamps_s[0] * 1e9))
            if frame.timestamps_s.size
            else 0,
            device_time_ns=int(round(frame.timestamps_s[0] * 1e9))
            if frame.timestamps_s.size
            else 0,
            payload=frame.data,
            units=self.units,
            quality=tuple(quality),
            provenance=self.provenance,
            calibration_status=self.calibration_status,
        )
        self._sequence += 1
        return [signal]

    def read_variables(self) -> List[OperationalSample]:
        return []

    def read_events(self) -> List[EventRecord]:
        return []

    def status(self) -> Dict[str, Any]:
        return {
            "adapter_id": self.info.adapter_id,
            "opened": self._opened,
            "channel_ids": list(self.channel_ids),
            "saturated_samples": getattr(self.source, "saturated_samples", 0),
        }
