"""Referencia DCASE 2022: forma de features, arquitectura y umbral."""

import numpy as np
import pytest

from app.core import synthetic
from app.reference import dcase_ae

tf = pytest.importorskip("tensorflow")


def test_vectores_log_mel_5_frames():
    y = synthetic.tone(1000.0, 0.5, 1.0, 16000)
    vectors = dcase_ae.log_mel_vectors(y, 16000)
    assert vectors.ndim == 2
    assert vectors.shape[1] == 640
    assert vectors.shape[0] > 1
    assert np.all(np.isfinite(vectors))


def test_arquitectura_entrada_salida():
    model = dcase_ae.build_autoencoder(640, learning_rate=1e-3, seed=3)
    assert model.input_shape == (None, 640)
    assert model.output_shape == (None, 640)
    names = [layer.name for layer in model.layers]
    assert "bottleneck" in names
    assert names[-1] == "output"
    dense_units = [layer.units for layer in model.layers if layer.__class__.__name__ == "Dense"]
    assert dense_units == [128, 128, 128, 128, 8, 128, 128, 128, 128, 640]


def test_umbral_gamma_o_fallback():
    rng = np.random.default_rng(0)
    result = dcase_ae.gamma_threshold(rng.gamma(2.0, 1.0, 1000), 0.90)
    assert result["method"] in {"gamma_fit", "empirical_quantile_fallback"}
    assert np.isfinite(result["threshold"])
    assert result["threshold"] > 0


def test_entradas_invalidas():
    with pytest.raises(ValueError):
        dcase_ae.log_mel_vectors(np.zeros((100, 2)), 16000)
    with pytest.raises(ValueError):
        dcase_ae.gamma_threshold([])
    with pytest.raises(ValueError):
        dcase_ae.gamma_threshold([1.0, 2.0], 1.0)
