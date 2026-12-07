"""Representacion tiempo-frecuencia por bandas."""

import numpy as np
import pytest

from app.core import synthetic, timefreq

SR = 16000


def test_forma_ejes_y_finitud():
    y = synthetic.tone(1000.0, 0.5, 1.0, SR)
    result = timefreq.log_band_spectrogram(y, SR, n_fft=512, hop_length=256, n_bands=32)
    assert result["frames"].shape[1] == 32
    assert result["frames"].shape[0] == result["times_s"].size
    assert result["band_edges_hz"].size == 33
    assert np.all(np.isfinite(result["frames"]))
    assert np.all(np.diff(result["band_edges_hz"]) > 0)


def test_banda_dominante_cerca_del_tono():
    y = synthetic.tone(1000.0, 0.5, 1.0, SR)
    result = timefreq.log_band_spectrogram(y, SR, n_fft=1024, hop_length=256, n_bands=64)
    centers = result["band_centers_hz"]
    band = int(np.argmax(np.mean(result["frames"], axis=0)))
    assert centers[band] == pytest.approx(1000.0, rel=0.15)


def test_entradas_invalidas():
    y = synthetic.tone(1000.0, 0.5, 0.1, SR)
    with pytest.raises(ValueError):
        timefreq.log_band_spectrogram(y, SR, n_fft=8)
    with pytest.raises(ValueError):
        timefreq.log_band_spectrogram(y, SR, n_bands=1)
    with pytest.raises(ValueError):
        timefreq.log_band_spectrogram(y, SR, fmin_hz=0.0)
    with pytest.raises(ValueError):
        timefreq.log_band_spectrogram(y, SR, fmax_hz=SR)
    with pytest.raises(ValueError):
        timefreq.log_band_spectrogram(np.zeros((100, 2)), SR)
