"""Caracteristicas temporales, espectrales, armonicos y bandas laterales."""

import math

import numpy as np
import pytest

from app.core import features_advanced, synthetic

SR = 16000


def test_caracteristicas_temporales_de_tono():
    y = synthetic.tone(1000.0, 0.5, 1.0, SR)
    result = features_advanced.time_features(y)
    assert result["rms_amplitude"] == pytest.approx(0.5 / math.sqrt(2), rel=1e-9)
    assert result["peak_amplitude"] == pytest.approx(0.5, rel=1e-9)
    assert result["crest_factor"] == pytest.approx(math.sqrt(2), rel=1e-6)
    assert result["skewness"] == pytest.approx(0.0, abs=0.05)
    assert result["kurtosis_excess"] == pytest.approx(-1.5, abs=0.05)
    assert result["zero_crossing_rate"] == pytest.approx(2000.0 / SR, rel=0.01)
    assert result["energy"] == pytest.approx(np.sum(y**2), rel=1e-12)


def test_impulso_aumenta_cresta_y_curtosis():
    y = synthetic.impulse_train(100.0, amplitude=1.0, seconds=1.0, sample_rate_hz=SR)
    result = features_advanced.time_features(y)
    assert result["crest_factor"] > 5.0
    assert result["kurtosis_excess"] > 10.0


def test_potencia_por_bandas_y_parseval():
    y = synthetic.tone(1000.0, 0.5, 1.0, SR)
    result = features_advanced.analyze_channel(
        y,
        SR,
        window="boxcar",
        bands_hz=[(0.0, 500.0), (500.0, 1500.0), (1500.0, 8000.0)],
    )
    powers = [band["power"] for band in result["bands"]]
    assert powers[0] == pytest.approx(0.0, abs=1e-15)
    assert powers[1] == pytest.approx(0.125, rel=1e-12)
    assert powers[2] == pytest.approx(0.0, abs=1e-15)
    assert sum(powers) == pytest.approx(float(np.mean(y**2)), rel=1e-12)
    assert result["bands"][1]["relative_power"] == pytest.approx(1.0)
    assert result["bands"][1]["rms_amplitude"] == pytest.approx(0.5 / math.sqrt(2))
    assert result["bands"][0]["rms_dbfs"] is None


def test_armonicos_y_thd():
    y = synthetic.harmonics(1000.0, [0.5, 0.25, 0.1], 1.0, SR)
    result = features_advanced.analyze_channel(
        y, SR, window="boxcar", f0_hz=1000.0, n_harmonics=3
    )
    amplitudes = [h["amplitude"] for h in result["harmonics"]["harmonics"]]
    assert amplitudes == pytest.approx([0.5, 0.25, 0.1], abs=1e-12)
    expected_thd = math.sqrt(0.25**2 + 0.1**2) / 0.5
    assert result["harmonics"]["thd_amplitude"] == pytest.approx(expected_thd, rel=1e-9)
    assert result["harmonics"]["thd_db"] == pytest.approx(
        20 * math.log10(expected_thd), rel=1e-9
    )


def test_bandas_laterales_am():
    y = synthetic.am_modulated(2000.0, 50.0, depth=0.5, amplitude=1.0, seconds=1.0, sample_rate_hz=SR)
    result = features_advanced.analyze_channel(
        y,
        SR,
        window="boxcar",
        carrier_hz=2000.0,
        modulation_hz=50.0,
    )
    sidebands = result["sidebands"]
    assert sidebands["carrier_amplitude"] == pytest.approx(1.0, abs=1e-12)
    assert [s["amplitude"] for s in sidebands["sidebands"]] == pytest.approx(
        [0.25, 0.25], abs=1e-12
    )
    assert sidebands["modulation_index_estimate"] == pytest.approx(0.5, rel=1e-9)


def test_descriptores_espectrales_de_tono_y_ruido():
    tone = synthetic.tone(1000.0, 0.5, 1.0, SR)
    result = features_advanced.analyze_channel(tone, SR, window="boxcar")
    spectral = result["spectral"]
    assert spectral["dominant_hz"] == pytest.approx(1000.0)
    assert spectral["centroid_hz"] == pytest.approx(1000.0, abs=1e-6)
    assert spectral["bandwidth_hz"] < 0.05
    assert spectral["rolloff85_hz"] == pytest.approx(1000.0)
    assert spectral["flatness"] < 0.01
    noise = synthetic.white_noise(1.0, SR, rms=0.1, seed=4)
    noise_features = features_advanced.analyze_channel(noise, SR, window="hann")
    assert noise_features["spectral"]["flatness"] > 0.3


def test_silencio_es_finito_y_sin_dbfs_arbitrario():
    result = features_advanced.analyze_channel(
        synthetic.silence(1.0, SR),
        SR,
        bands_hz=[(0.0, 1000.0)],
        f0_hz=100.0,
        carrier_hz=1000.0,
        modulation_hz=10.0,
    )
    assert result["time"]["crest_factor"] is None
    assert result["time"]["kurtosis_excess"] == 0.0
    assert result["spectral"]["total_power"] == 0.0
    assert result["bands"][0]["power"] == 0.0
    assert result["bands"][0]["rms_dbfs"] is None
    assert result["harmonics"]["harmonics"][0]["amplitude"] == 0.0
    assert result["harmonics"]["thd_amplitude"] is None
    assert result["sidebands"]["modulation_index_estimate"] is None
    assert result["sidebands"]["sidebands"][0]["relative_to_carrier"] is None


def test_senales_cortas_y_parametros_invalidos():
    assert features_advanced.time_features([0.5])["samples"] == 1
    with pytest.raises(ValueError):
        features_advanced.analyze_channel([0.5], SR)
    two = features_advanced.analyze_channel(np.array([0.5, -0.5]), SR)
    assert two["samples"] == 2
    with pytest.raises(ValueError):
        features_advanced.analyze_channel(
            synthetic.tone(1000.0, seconds=0.1, sample_rate_hz=SR),
            SR,
            bands_hz=[(1000.0, 500.0)],
        )
    with pytest.raises(ValueError):
        features_advanced.analyze_channel(
            synthetic.tone(1000.0, seconds=0.1, sample_rate_hz=SR), SR, f0_hz=0.0
        )
    with pytest.raises(ValueError):
        features_advanced.analyze_channel(
            synthetic.tone(1000.0, seconds=0.1, sample_rate_hz=SR),
            SR,
            carrier_hz=7900.0,
            modulation_hz=200.0,
        )
    with pytest.raises(ValueError):
        features_advanced.analyze_channel([0.0, np.inf, 0.0], SR)
