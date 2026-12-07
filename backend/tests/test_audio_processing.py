"""Pruebas del adaptador de ingesta con archivos WAV sinteticos."""

import asyncio
import math

import numpy as np
import pytest
import soundfile as sf

from app.utils import audio_processing, units


class FakeUpload:
    def __init__(self, data: bytes, filename: str):
        self._data = data
        self.filename = filename

    async def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            return self._data
        return self._data[:size]


def make_wav(path, freq=1000.0, amp=0.5, sr=48000, seconds=1.0):
    t = np.arange(int(sr * seconds)) / sr
    y = amp * np.sin(2.0 * np.pi * freq * t)
    sf.write(path, y.astype(np.float32), sr, subtype="FLOAT")
    return y


def run_analysis(payload: bytes, filename: str, machine_type="generic"):
    return asyncio.run(
        audio_processing.analyze_audio(
            FakeUpload(payload, filename), machine_type=machine_type
        )
    )


def test_analisis_de_tono_conocido(tmp_path):
    wav_path = tmp_path / "tone.wav"
    make_wav(wav_path)
    result = run_analysis(wav_path.read_bytes(), "tone.wav")

    assert result["sample_rate_hz"] == pytest.approx(48000)
    assert result["dominant_freq_hz"] == pytest.approx(1000, abs=2)
    assert result["rms_db"] == pytest.approx(-9.0309, abs=0.1)
    assert result["rms_amplitude"] == pytest.approx(0.5 / math.sqrt(2), rel=1e-3)
    assert result["flatness"] < 0.01
    assert result["crest_factor"] == pytest.approx(math.sqrt(2.0), rel=0.01)
    assert result["snr_db"] is None  # tono puro: sin piso de ruido medible

    # Ya no se emite una confianza porcentual arbitraria.
    assert "confidence_percent" not in result
    assert result["analysis_method"] == "heuristic_v1"
    assert result["analysis_units"]["normalized"] is False
    assert result["status"] == "Normal"
    assert result["is_anomaly"] is False


def test_perfil_de_maquina_mide_banda_en_dbfs(tmp_path):
    wav_path = tmp_path / "tone.wav"
    make_wav(wav_path)
    result = run_analysis(wav_path.read_bytes(), "tone.wav", machine_type="motor")

    profile = result["machine_profile"]
    assert profile["profile"] == "motor"
    assert profile["band_hz"] == [50.0, 2000.0]
    assert profile["band_rms_dbfs"] == pytest.approx(-9.0309, abs=0.5)
    assert profile["band_rms_db"] == profile["band_rms_dbfs"]


def test_perfil_fuera_de_nyquist_no_inventa_nivel(tmp_path):
    wav_path = tmp_path / "low_sr.wav"
    make_wav(wav_path, freq=500.0, sr=4000)
    result = run_analysis(
        wav_path.read_bytes(), "low_sr.wav", machine_type="compressor"
    )
    profile = result["machine_profile"]
    # Compresor 2000-8000 Hz no cabe con Nyquist=2000 Hz.
    assert profile["band_rms_dbfs"] is None
    assert "note" in profile


def test_silencio_digital_no_inventa_nivel_ni_frecuencia(tmp_path):
    wav_path = tmp_path / "silence.wav"
    sf.write(wav_path, np.zeros(48000, dtype=np.float32), 48000, subtype="FLOAT")
    result = run_analysis(wav_path.read_bytes(), "silence.wav")

    assert result["rms_db"] is None
    assert result["rms_amplitude"] == 0.0
    assert result["dominant_freq_hz"] == 0
    assert result["flatness"] == 0.0
    assert result["snr_db"] is None
    assert result["band_levels"] == [None, None, None, None, None]


def test_archivo_vacio_e_invalido(tmp_path):
    with pytest.raises(ValueError, match="vacio"):
        run_analysis(b"", "empty.wav")

    invalid = tmp_path / "bad.wav"
    invalid.write_bytes(b"not a real audio file")
    with pytest.raises(ValueError, match="invalido|soportado"):
        run_analysis(invalid.read_bytes(), "bad.wav")


def test_extension_no_soportada():
    with pytest.raises(ValueError, match="extension"):
        run_analysis(b"data", "audio.txt")


def test_filtro_banda_valida_limites_de_nyquist():
    y = np.sin(2.0 * np.pi * 1000.0 * np.arange(8000) / 8000)
    filtered = audio_processing.apply_band_filter(y, 8000, 500, 2000)
    assert np.all(np.isfinite(filtered))

    with pytest.raises(ValueError, match="Nyquist"):
        audio_processing.apply_band_filter(y, 8000, 500, 4000)
    with pytest.raises(ValueError, match="lowcut"):
        audio_processing.apply_band_filter(y, 8000, 0, 2000)
    with pytest.raises(ValueError, match="highcut"):
        audio_processing.apply_band_filter(y, 8000, 2000, 1000)
    with pytest.raises(ValueError, match="muestreo"):
        audio_processing.apply_band_filter(y, 0, 50, 100)


def test_ventana_reporta_unidades_explicitas():
    y = 0.5 * np.sin(2.0 * np.pi * 1000.0 * np.arange(4800) / 48000)
    window = audio_processing.analyze_window(y, 48000)
    assert window["rms_db"] == pytest.approx(-9.0309, abs=0.1)
    assert window["rms_amplitude"] == pytest.approx(0.5 / math.sqrt(2), rel=1e-3)
    assert window["unit"] == "dBFS"
    assert window["dominant_hz"] == pytest.approx(1000, abs=2)

    with pytest.raises(ValueError):
        audio_processing.analyze_window([], 48000)
    with pytest.raises(ValueError):
        audio_processing.analyze_window([0.0, 0.1], 0)


def test_band_levels_en_resultado_usan_none_para_bandas_vacias(tmp_path):
    wav_path = tmp_path / "tone.wav"
    make_wav(wav_path)
    result = run_analysis(wav_path.read_bytes(), "tone.wav")
    levels = result["band_levels"]
    assert levels[2] == pytest.approx(-9.0, abs=0.2)
    assert levels[0] is None and levels[1] is None
    assert result["band_edges_hz"] == [0.0, 500.0, 1000.0, 4000.0, 8000.0, 12000.0]
    # Coherencia con la funcion de unidades.
    assert units.power_to_dbfs(0.0) is None
