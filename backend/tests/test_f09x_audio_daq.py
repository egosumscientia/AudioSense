"""F09.6: USB Audio, descriptores UAC y arquitectura DAQ."""

from __future__ import annotations

import struct

import numpy as np
import pytest

from app.acquisition import (
    Calibration,
    CalibrationStatus,
    ChannelKind,
    ChannelSpec,
    DeviceCapabilities,
    DeviceRegistry,
    DeviceSpec,
    IngestionService,
)
from app.acquisition.adapters.daq import DaqChannelConfig, DaqProfile, VirtualDaqAdapter
from app.acquisition.adapters.usb_audio import (
    UacDescriptor,
    UsbAudioAdapter,
    UsbAudioConfig,
    VirtualUsbAudioDevice,
    parse_uac_descriptors,
)

UNIT_FS = "amplitud digital (FS=1.0)"


def uac_bytes() -> bytes:
    def u24(value):
        return bytes([value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF])

    ac = bytes([0x09, 0x04, 0x00, 0x00, 0x00, 0x01, 0x01, 0x00, 0x00])
    as_if = bytes([0x09, 0x04, 0x01, 0x01, 0x01, 0x01, 0x02, 0x00, 0x00])
    as_general = bytes([0x07, 0x24, 0x01, 0x01, 0x00, 0x01, 0x00])
    fmt = bytes([0x0E, 0x24, 0x02, 0x01, 0x02, 0x02, 0x10, 0x02]) + u24(48000) + u24(44100)
    endpoint = bytes([0x09, 0x05, 0x81, 0x01, 0x00, 0x02, 0x01, 0x00, 0x00])
    return ac + as_if + as_general + fmt + endpoint


def test_parser_uac_descriptor():
    descriptor = parse_uac_descriptors(uac_bytes())
    assert isinstance(descriptor, UacDescriptor)
    assert descriptor.audio_control_interfaces == (0,)
    assert len(descriptor.streams) == 1
    stream = descriptor.streams[0]
    assert stream.interface_number == 1
    assert stream.channels == 2
    assert stream.subframe_bytes == 2
    assert stream.bit_resolution == 16
    assert stream.sample_rates_hz == (48000, 44100)
    assert stream.endpoint_address == 0x81
    assert stream.max_packet_bytes == 0x0200


def test_parser_rechaza_descriptor_truncado():
    with pytest.raises(ValueError):
        parse_uac_descriptors(b"\x09\x04")
    with pytest.raises(ValueError):
        parse_uac_descriptors(b"")


def test_fuente_usb_virtual_cuantiza_y_es_reproducible():
    config = UsbAudioConfig(
        sample_rate_hz=48000,
        channels=2,
        block_samples=256,
        duration_s=0.1,
        bit_depth=24,
        tone_hz=1000.0,
        amplitude=0.25,
    )
    first = VirtualUsbAudioDevice(config)
    second = VirtualUsbAudioDevice(config)
    frame_a = first.read(256) if first.open() else None
    frame_b = second.read(256) if second.open() else None
    assert frame_a is not None and frame_b is not None
    assert frame_a.data.shape == (256, 2)
    assert np.array_equal(frame_a.data, frame_b.data)
    assert np.max(np.abs(frame_a.data)) <= 1.0
    step = 2.0 / (2**24 - 1)
    assert np.allclose(
        np.round(frame_a.data / step) * step, frame_a.data, atol=1e-12
    )
    spectrum = np.abs(np.fft.rfft(frame_a.data[:, 0] * np.hanning(256)))
    frequencies = np.fft.rfftfreq(256, 1 / 48000)
    assert abs(frequencies[int(np.argmax(spectrum))] - 1000.0) <= 187.5


def test_fuente_usb_detecta_saturacion_y_adaptador_marca_calidad():
    source = VirtualUsbAudioDevice(
        UsbAudioConfig(
            sample_rate_hz=48000,
            channels=2,
            block_samples=256,
            duration_s=0.05,
            bit_depth=16,
            tone_hz=1000.0,
            amplitude=0.8,
            gain=4.0,
        )
    )
    adapter = UsbAudioAdapter(
        source,
        device_id="usb-sim",
        stream_id="signals",
        channel_ids=("left", "right"),
        units=(UNIT_FS, UNIT_FS),
        provenance="synthetic",
        calibration_status="uncalibrated_simulation",
    )
    adapter.open()
    signals = adapter.read_signals(256)
    assert len(signals) == 1
    assert source.saturated_samples > 0
    assert all("saturated" in signal.quality[0].flags for signal in signals)
    assert signals[0].quality[0].status.value == "suspect"
    adapter.close()


def test_usb_audio_ingesta_sobre_f09_2(tmp_path):
    calibration = Calibration(
        calibration_id="sim",
        method="simulacion",
        reference="sin referencia",
        sensitivity=None,
        unit=UNIT_FS,
        status=CalibrationStatus.UNCALIBRATED_SIMULATION,
    )
    device = DeviceSpec(
        device_id="usb-sim",
        manufacturer="Virtual UAC2",
        model="USB Audio virtual",
        adapter_id="usb_audio",
        interface="USB",
        protocol="USB Audio",
        capabilities=DeviceCapabilities(
            max_channels=2, max_sample_rate_hz=48000, block_size=256, timestamping=True
        ),
        channels=(
            ChannelSpec("left", "usb-sim", "Izquierdo", ChannelKind.AUDIO, UNIT_FS,
                        sample_rate_hz=48000, bandwidth_hz=20000, calibration=calibration),
            ChannelSpec("right", "usb-sim", "Derecho", ChannelKind.AUDIO, UNIT_FS,
                        sample_rate_hz=48000, bandwidth_hz=20000, calibration=calibration),
        ),
        provenance="synthetic",
    )
    registry = DeviceRegistry()
    registry.register(device)
    service = IngestionService(registry, tmp_path)
    service.open()
    adapter = UsbAudioAdapter(
        VirtualUsbAudioDevice(
            UsbAudioConfig(sample_rate_hz=48000, channels=2, duration_s=0.05, block_samples=256)
        ),
        device_id="usb-sim",
        stream_id="signals",
        channel_ids=("left", "right"),
        units=(UNIT_FS, UNIT_FS),
        provenance="synthetic",
        calibration_status="uncalibrated_simulation",
    )
    adapter.open()
    for signal in adapter.read_signals(256):
        assert service.ingest_signal(signal).written
    assert service.status()["totals"]["persisted"] == 1
    adapter.close()
    service.close()


def daq_profile(**overrides) -> DaqProfile:
    channel = DaqChannelConfig(
        channel_id="ch0",
        kind=ChannelKind.VIBRATION,
        unit="V",
        range_min=-10.0,
        range_max=10.0,
        bandwidth_hz=10000.0,
        anti_alias_hz=12000.0,
        resolution_bits=24,
        gain=1.0,
        coupling="AC",
        calibration_status=CalibrationStatus.UNCALIBRATED_SIMULATION.value,
    )
    params = dict(
        device_id="daq-sim",
        manufacturer="Virtual DAQ",
        model="4 canales",
        interface="USB",
        protocol="USB DAQ",
        sample_rate_hz=48000.0,
        block_samples=256,
        channels=(channel,),
        provenance="synthetic",
    )
    params.update(overrides)
    return DaqProfile(**params)


def test_daq_valida_nyquist_antialias_y_unidades():
    with pytest.raises(ValueError):
        daq_profile(channels=(
            DaqChannelConfig(
                channel_id="bad", kind=ChannelKind.VIBRATION, unit="V",
                range_min=-1, range_max=1, bandwidth_hz=30000, anti_alias_hz=30000,
            ),
        ))
    with pytest.raises(ValueError):
        DaqChannelConfig(
            channel_id="bad", kind=ChannelKind.VIBRATION, unit="V",
            range_min=-1, range_max=1, bandwidth_hz=10000, anti_alias_hz=5000,
        )
    with pytest.raises(ValueError):
        daq_profile(channels=(
            DaqChannelConfig("a", ChannelKind.VIBRATION, "V", -1, 1, 1000, 2000),
            DaqChannelConfig("b", ChannelKind.AUDIO, "Pa", -1, 1, 1000, 2000),
        ))


def test_daq_virtual_cuantiza_y_marca_saturacion():
    adapter = VirtualDaqAdapter(
        daq_profile(), duration_s=0.05, amplitude_fraction=0.75
    )
    adapter.open()
    signals = adapter.read_signals(256)
    assert len(signals) == 1
    signal = signals[0]
    assert signal.units == ("V",)
    assert np.max(np.abs(signal.payload)) <= 10.0
    assert "saturated" in signal.quality[0].flags
    assert signal.calibration_status == "uncalibrated_simulation"
    adapter.close()


def test_daq_virtual_sin_saturacion_y_reproducible():
    first = VirtualDaqAdapter(daq_profile(), duration_s=0.05, seed=7)
    second = VirtualDaqAdapter(daq_profile(), duration_s=0.05, seed=7)
    first.open(); second.open()
    a = first.read_signals(128)[0]
    b = second.read_signals(128)[0]
    assert np.array_equal(a.payload, b.payload)
    assert a.quality[0].status.value == "good"
    first.close(); second.close()
