"""F09.3: protocolo ESP32, compilacion host e interoperabilidad C/Python."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from app.acquisition.adapters.esp32_sim import Esp32AcquisitionSource, Esp32DeviceSimulator
from app.acquisition.firmware_protocol import (
    FLAG_FIRST_BLOCK,
    FLAG_OVERFLOW,
    FirmwareFrame,
    ProtocolError,
    decode_frame,
    encode_frame,
)

ROOT = Path(__file__).resolve().parents[2]
FIRMWARE = ROOT / "firmware" / "esp32"
PROTOCOL_DIR = FIRMWARE / "components" / "f09x_protocol"
TEST_DIR = FIRMWARE / "test_host"


@pytest.fixture(scope="module")
def c_binary(tmp_path_factory):
    compiler = shutil.which("clang") or shutil.which("cc") or shutil.which("gcc")
    if compiler is None:
        pytest.skip("sin compilador C para pruebas host")
    out = tmp_path_factory.mktemp("f09x") / "test_protocol"
    command = [
        compiler,
        "-std=c11",
        "-Wall",
        "-Wextra",
        f"-I{PROTOCOL_DIR / 'include'}",
        str(TEST_DIR / "test_protocol.c"),
        str(PROTOCOL_DIR / "f09x_protocol.c"),
        "-o",
        str(out),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return out


def test_vector_crc_y_compilacion(c_binary, tmp_path):
    frame_file = tmp_path / "frame.bin"
    result = subprocess.run(
        [str(c_binary), str(frame_file)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    assert "HOST_OK crc=0xCBF43926" in result.stdout
    frame, payload, consumed = decode_frame(frame_file.read_bytes())
    assert consumed == len(frame_file.read_bytes())
    assert frame.sequence == 7
    assert frame.start_sample == 1024
    assert frame.channels == 2
    assert frame.sample_rate_hz == 16000
    assert frame.flags == FLAG_FIRST_BLOCK | FLAG_OVERFLOW
    assert frame.reserved == 3
    expected = (np.arange(32, dtype=np.float32) / np.float32(32.0) - np.float32(0.5)).reshape(16, 2)
    assert np.allclose(payload, expected, atol=1e-7)


def test_python_encode_verificado_por_c(c_binary, tmp_path):
    payload = np.linspace(-0.5, 0.5, 16, dtype=np.float32).reshape(16, 1)
    frame = FirmwareFrame(
        flags=0,
        channels=1,
        sequence=9,
        start_sample=2048,
        sample_rate_hz=16000,
        format=0,
        source=1,
        payload_bytes=payload.nbytes,
        device_time_ns=128_000_000,
    )
    frame_file = tmp_path / "python_frame.bin"
    frame_file.write_bytes(encode_frame(frame, payload))
    result = subprocess.run(
        [str(c_binary), "verify", str(frame_file)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "VERIFY_OK sequence=9 start=2048 channels=1 bytes=64" in result.stdout


def test_corrupcion_y_magic_rechazados(c_binary):
    simulator = Esp32DeviceSimulator(block_samples=32, channels=1, duration_s=0.01)
    encoded = simulator.next_frame()
    assert encoded is not None
    corrupted = bytearray(encoded)
    corrupted[-1] ^= 0xFF
    with pytest.raises(ProtocolError):
        decode_frame(bytes(corrupted))
    bad_magic = b"XXXX" + encoded[4:]
    with pytest.raises(ProtocolError):
        decode_frame(bad_magic)
    with pytest.raises(ProtocolError):
        decode_frame(encoded[:-3])


def test_simulador_emite_marcos_consistentes():
    simulator = Esp32DeviceSimulator(block_samples=64, channels=2, duration_s=0.01)
    first = simulator.next_decoded()
    assert first is not None
    frame, payload = first
    assert frame.sequence == 0
    assert frame.flags & FLAG_FIRST_BLOCK
    assert payload.shape == (64, 2)
    assert frame.device_time_ns == 0
    second = simulator.next_decoded()
    assert second is not None and second[0].sequence == 1
    assert np.isfinite(second[1]).all()


def test_fuente_esp32_compatible_con_acquisition_source():
    source = Esp32AcquisitionSource(
        Esp32DeviceSimulator(block_samples=32, channels=1, duration_s=0.01)
    )
    info = source.open()
    assert info["protocol"] == "F09x/ASF1"
    frame = source.read(32)
    assert frame is not None
    assert frame.frame_index == 0
    assert frame.channels == 1
    assert frame.metadata["device_time_ns"] == 0
    source.close()


def test_firmware_no_expone_escritura():
    main = (FIRMWARE / "main" / "f09x_main.c").read_text(encoding="utf-8")
    for forbidden in ("adc_oneshot_write", "i2s_channel_write", "modbus_write"):
        assert forbidden not in main
    assert "F09x Edge" in main
