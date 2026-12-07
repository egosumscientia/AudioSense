"""Pruebas con senales sinteticas de resultado fisico conocido."""

import math

import numpy as np
import pytest

from app.utils import units

SR = 48000


def tone(freq=1000.0, amp=0.5, seconds=1.0, sr=SR):
    t = np.arange(int(sr * seconds)) / sr
    return amp * np.sin(2.0 * np.pi * freq * t)


def test_rms_y_dbfs_de_tono_conocido():
    y = tone(amp=0.5)
    # RMS de A*sin = A/sqrt(2)
    assert units.rms_amplitude(y) == pytest.approx(0.5 / math.sqrt(2), rel=1e-6)
    # 20*log10(0.353553) = -9.0309 dBFS
    assert units.amplitude_to_dbfs(units.rms_amplitude(y)) == pytest.approx(
        -9.0309, abs=1e-3
    )


def test_dbfs_de_referencias():
    assert units.amplitude_to_dbfs(1.0) == pytest.approx(0.0)
    assert units.amplitude_to_dbfs(0.5) == pytest.approx(-6.0206, abs=1e-4)
    assert units.amplitude_to_dbfs(0.0) is None
    assert units.power_to_dbfs(0.0) is None


def test_dbfs_aes17_referencia_sinusoide_escala_completa():
    assert units.rms_to_dbfs_aes17(1.0 / math.sqrt(2)) == pytest.approx(0.0, abs=1e-9)
    assert units.rms_to_dbfs_aes17(0.5 / math.sqrt(2)) == pytest.approx(-6.0206, abs=1e-4)
    assert units.rms_to_dbfs_aes17(1.0) == pytest.approx(3.0103, abs=1e-4)
    assert units.rms_to_dbfs_aes17(0.0) is None


def test_frecuencia_dominante_de_tono():
    y = tone(freq=1000.0)
    assert units.dominant_frequency(y, SR) == pytest.approx(1000.0, abs=1.0)


def test_frecuencia_dominante_ignora_dc():
    y = tone(freq=1500.0) + 5.0
    assert units.dominant_frequency(y, SR) == pytest.approx(1500.0, abs=1.0)


def test_flatness_distingue_tono_de_ruido():
    rng = np.random.default_rng(0)
    noise = rng.normal(0.0, 0.1, SR)
    assert units.spectral_flatness(tone()) < 0.01
    # Un periodograma exponencial de ruido blanco da ~e^-gamma = 0.5615,
    # no 1.0 exacto; debe ser claramente mayor que un tono.
    assert units.spectral_flatness(noise) > 0.4


def test_flatness_de_silencio_es_cero():
    assert units.spectral_flatness(np.zeros(SR)) == 0.0
    assert units.dominant_frequency(np.zeros(SR), SR) == 0.0
    assert units.rms_amplitude(np.zeros(SR)) == 0.0
    assert units.amplitude_to_dbfs(0.0) is None


def test_snr_estimado_contra_valor_teorico():
    sr = 8000
    rng = np.random.default_rng(0)
    seconds = 1.0
    signal = tone(freq=1000.0, amp=0.5, seconds=seconds, sr=sr)
    noise = rng.normal(0.0, 0.05, signal.size)
    # Potencia senal = A^2/2 ; potencia ruido = sigma^2 -> 16.99 dB
    expected = 10.0 * math.log10((0.5**2 / 2.0) / (0.05**2))
    assert units.estimate_snr_db(signal + noise) == pytest.approx(expected, abs=1.5)


def test_snr_no_medible_en_tono_puro_o_ruido_puro():
    rng = np.random.default_rng(1)
    assert units.estimate_snr_db(tone()) is None
    assert units.estimate_snr_db(rng.normal(0.0, 0.1, SR)) is None


def test_niveles_por_banda_coinciden_con_parseval():
    y = tone(freq=1000.0, amp=0.5)
    levels = units.band_power_levels_dbfs(
        y, SR, [0.0, 500.0, 1000.0, 4000.0, 8000.0, 12000.0]
    )
    # El tono cae en [1000, 4000); su nivel RMS es -9.03 dBFS.
    assert levels[2] == pytest.approx(-9.0309, abs=0.1)
    assert levels[0] is None and levels[1] is None
    assert levels[4] is None  # sin energia fuera de escala


def test_bandas_por_encima_de_nyquist_son_none():
    y = tone(freq=1000.0, sr=8000)
    levels = units.band_power_levels_dbfs(
        y, 8000, [0.0, 500.0, 1000.0, 4000.0, 8000.0, 12000.0]
    )
    assert levels[2] == pytest.approx(-9.0309, abs=0.1)
    # [4000, 8000] y [8000, 12000] quedan fuera de Nyquist (4000 Hz).
    assert levels[3] is None
    assert levels[4] is None


def test_bandas_invalidas():
    y = tone()
    with pytest.raises(ValueError):
        units.band_power_levels_dbfs(y, SR, [1000.0, 500.0])
    with pytest.raises(ValueError):
        units.band_power_levels_dbfs(y, SR, [1000.0])


def test_validaciones_de_entrada():
    with pytest.raises(ValueError):
        units.rms_amplitude([])
    with pytest.raises(ValueError):
        units.rms_amplitude([0.0, float("nan")])
    with pytest.raises(ValueError):
        units.validate_sample_rate(0)
    with pytest.raises(ValueError):
        units.dominant_frequency(tone(), 0)


def test_crest_factor_de_seno_es_sqrt2():
    # Seno puro: pico/RMS = sqrt(2).
    assert units.crest_factor(tone()) == pytest.approx(math.sqrt(2.0), rel=1e-6)
    assert units.crest_factor(np.zeros(10)) is None
