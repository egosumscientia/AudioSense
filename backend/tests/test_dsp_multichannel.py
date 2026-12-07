"""Procesamiento independiente por canal, sin mezclas implicitas."""

import math

import numpy as np
import pytest

from app.core import dsp, features_advanced, synthetic

SR = 16000


def test_analyze_channels_procesa_cada_canal_sin_mezclar():
    y = synthetic.multichannel(
        [
            synthetic.tone(100.0, 0.5, 1.0, SR),
            synthetic.tone(1000.0, 0.25, 1.0, SR),
            synthetic.tone(4000.0, 0.125, 1.0, SR),
        ]
    )
    results = features_advanced.analyze_channels(y, SR, window="boxcar")
    assert len(results) == 3
    assert [r["channel_index"] for r in results] == [0, 1, 2]
    assert [r["spectral"]["dominant_hz"] for r in results] == pytest.approx(
        [100.0, 1000.0, 4000.0]
    )
    assert [r["time"]["rms_amplitude"] for r in results] == pytest.approx(
        [0.5 / math.sqrt(2), 0.25 / math.sqrt(2), 0.125 / math.sqrt(2)]
    )
    assert all(r["channel_policy"] == "independent_per_channel" for r in results)


def test_channel_matrix_rechaza_mezclas_y_formas_invalidas():
    vector = synthetic.tone(1000.0, 0.5, 0.1, SR)
    with pytest.raises(ValueError):
        features_advanced.channel_matrix(vector, channels=2)
    with pytest.raises(ValueError):
        features_advanced.channel_matrix(np.zeros((10, 2, 2)))
    with pytest.raises(ValueError):
        features_advanced.channel_matrix(np.zeros((10, 2)), channels=3)
    with pytest.raises(ValueError):
        features_advanced.channel_matrix([0.0, np.nan])
    assert features_advanced.channel_matrix(vector).shape == (vector.size, 1)


def test_dsp_basico_rechaza_matriz_sin_canal_explicito():
    with pytest.raises(ValueError):
        dsp.rms_amplitude(np.zeros((10, 2)))
    with pytest.raises(ValueError):
        dsp.as_signal(np.zeros((10, 1)))


def test_multichannel_sintetico_valida_longitudes():
    a = synthetic.tone(100.0, 0.5, 0.1, SR)
    b = synthetic.tone(200.0, 0.5, 0.1, SR)
    matrix = synthetic.multichannel([a, b])
    assert matrix.shape == (a.size, 2)
    with pytest.raises(ValueError):
        synthetic.multichannel([a, b[:-1]])
    with pytest.raises(ValueError):
        synthetic.multichannel([])
