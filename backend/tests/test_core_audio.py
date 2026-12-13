"""El nucleo acustico opera sobre senales/bytes sin adaptadores web."""

import numpy as np
import pytest

from app.core import audio


def test_analyze_signal_sin_archivos_ni_framework():
    sr = 48000
    t = np.arange(sr) / sr
    y = 0.5 * np.sin(2.0 * np.pi * 1000.0 * t)

    result = audio.analyze_signal(y, sr, filename="memoria.wav")

    assert result["sample_rate_hz"] == sr
    assert result["dominant_freq_hz"] == pytest.approx(1000, abs=2)
    assert result["rms_db"] == pytest.approx(-9.0309, abs=0.1)
    assert result["is_anomaly"] is False
    assert result["analysis_method"] == "heuristic_v1"
    assert result["result_type"] == "heuristic_estimate"
    assert result["data_source"] == "provided_signal"


def test_analyze_audio_bytes_usa_el_mismo_contrato(tmp_path):
    import soundfile as sf

    sr = 48000
    t = np.arange(sr) / sr
    y = 0.25 * np.sin(2.0 * np.pi * 500.0 * t)
    path = tmp_path / "tone.wav"
    sf.write(path, y.astype(np.float32), sr, subtype="FLOAT")

    result = audio.analyze_audio_bytes(path.read_bytes(), "tone.wav")

    assert result["filename"] == "tone.wav"
    assert result["data_source"] == "upload_bytes"
    assert result["channel_policy"] == "mono_downmix_by_decoder"
    assert result["decoded_container"] == "wav"
    assert result["decoded_lossy_possible"] is False
    assert result["dominant_freq_hz"] == pytest.approx(500, abs=2)
    assert result["rms_db"] == pytest.approx(20.0 * np.log10(0.25 / np.sqrt(2)), abs=0.1)


def test_validaciones_del_nucleo():
    with pytest.raises(ValueError):
        audio.analyze_signal([], 48000)
    with pytest.raises(ValueError):
        audio.analyze_signal([0.1, 0.2], 0)
    with pytest.raises(ValueError, match="vacio"):
        audio.analyze_audio_bytes(b"", "x.wav")
    with pytest.raises(ValueError, match="extension"):
        audio.analyze_audio_bytes(b"x", "x.txt")
