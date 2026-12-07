"""Contraste con soluciones analiticas y formulas independientes.

Los valores esperados se calculan con sumas DFT explicitas, formulas de
ventana publicadas, la respuesta analitica de Butterworth, un Welch directo y
las formulas ajustadas de asimetria/curtosis. No se derivan de las funciones
evaluadas ni de ``scipy.signal`` como unica autoridad.
"""

import math

import numpy as np
import pytest

from app.core import dsp, features_advanced, filters, spectral, synthetic

SR = 16000


def test_dft_directa_contra_fft_spectrum():
    n = 64
    sr = 64.0
    k0 = 8
    y = 0.5 * np.sin(2.0 * np.pi * k0 * np.arange(n) / n)
    window = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(n) / n)
    # DFT directa O(N^2), independiente de np.fft/scipy.fft.
    x = np.zeros(n // 2 + 1, dtype=complex)
    for k in range(n // 2 + 1):
        x[k] = np.sum(y * window * np.exp(-2j * np.pi * k * np.arange(n) / n))
    amplitude = 2.0 * np.abs(x) / window.sum()
    result = spectral.fft_spectrum(y, sr, window="hann")
    assert result.freqs_hz[k0] == pytest.approx(k0 * sr / n)
    assert result.amplitude[k0] == pytest.approx(amplitude[k0], rel=1e-12)


@pytest.mark.parametrize(
    "name,formula",
    [
        ("hann", lambda n: 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)),
        ("hamming", lambda n: 0.54 - 0.46 * np.cos(2 * np.pi * np.arange(n) / n)),
        (
            "blackman",
            lambda n: 0.42
            - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)
            + 0.08 * np.cos(4 * np.pi * np.arange(n) / n),
        ),
    ],
)
def test_ventanas_periodicas_contra_formula(name, formula):
    n = 128
    assert spectral.get_window_values(name, n) == pytest.approx(formula(n), abs=1e-12)


def test_butterworth_contra_analitico_prewarped():
    fc = 1000.0
    order = 4
    frequencies = np.array([100.0, 500.0, 1000.0, 2000.0, 4000.0])
    # Transformada bilineal: Omega = 2*fs*tan(pi*f/fs).
    omega = 2.0 * SR * np.tan(np.pi * frequencies / SR)
    omega_c = 2.0 * SR * np.tan(np.pi * fc / SR)
    low = filters.response_at(
        filters.design_sos("lowpass", SR, fc, order=order), SR, frequencies
    )
    expected_low = 1.0 / np.sqrt(1.0 + (omega / omega_c) ** (2 * order))
    assert low["magnitude"] == pytest.approx(expected_low, rel=1e-12)
    high = filters.response_at(
        filters.design_sos("highpass", SR, fc, order=order), SR, frequencies
    )
    expected_high = 1.0 / np.sqrt(1.0 + (omega_c / omega) ** (2 * order))
    assert high["magnitude"] == pytest.approx(expected_high, rel=1e-12)


def _direct_welch(y, sr, nperseg, noverlap, window="hann"):
    # Formula Hann publicada, independiente de spectral.get_window_values.
    assert window == "hann"
    w = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(nperseg) / nperseg)
    step = nperseg - noverlap
    freqs = np.fft.rfftfreq(nperseg, d=1.0 / sr)
    total = np.zeros(freqs.size)
    count = 0
    for start in range(0, y.size - nperseg + 1, step):
        segment = y[start : start + nperseg]
        segment = segment - np.mean(segment)
        spectrum = np.fft.rfft(segment * w)
        power = np.square(np.abs(spectrum)) / (sr * np.sum(np.square(w)))
        if nperseg % 2 == 0 and power.size > 2:
            power[1:-1] *= 2.0
        elif power.size > 1:
            power[1:] *= 2.0
        total += power
        count += 1
    return freqs, total / count


def test_welch_contra_implementacion_directa():
    rng = np.random.default_rng(7)
    y = rng.normal(0.0, 0.2, 4096)
    result = spectral.welch_psd(y, SR, nperseg=256, noverlap=128, window="hann")
    freqs, direct = _direct_welch(y, SR, 256, 128, "hann")
    assert result["freqs_hz"] == pytest.approx(freqs, abs=1e-12)
    assert result["psd"] == pytest.approx(direct, rel=1e-11, abs=1e-15)


def test_stft_primer_frame_contra_dft_directa():
    y = synthetic.tone(1000.0, 0.5, 1.0, SR)
    result = spectral.stft_spectrogram(y, SR, nperseg=256, noverlap=128)
    # Formula Hann publicada, independiente de spectral.get_window_values.
    w = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(256) / 256)
    segment = y[:256] - np.mean(y[:256])
    expected = np.fft.rfft(segment * w) / np.sum(w)
    assert result.magnitude[:, 0] == pytest.approx(np.abs(expected), rel=1e-12)
    # SciPy etiqueta el centro de la ventana, no su borde izquierdo.
    assert result.times_s[0] == pytest.approx(256.0 / (2.0 * SR))


def test_asimetria_y_curtosis_contra_formulas_ajustadas():
    rng = np.random.default_rng(11)
    y = rng.normal(size=100)
    n = y.size
    centered = y - np.mean(y)
    m2 = np.mean(centered**2)
    m3 = np.mean(centered**3)
    m4 = np.mean(centered**4)
    g1 = m3 / m2**1.5
    g2 = m4 / m2**2 - 3.0
    adjusted_skew = math.sqrt(n * (n - 1)) / (n - 2) * g1
    adjusted_kurt = (n - 1) / ((n - 2) * (n - 3)) * ((n + 1) * g2 + 6.0)
    result = features_advanced.time_features(y)
    assert result["skewness"] == pytest.approx(adjusted_skew, rel=1e-12)
    assert result["kurtosis_excess"] == pytest.approx(adjusted_kurt, rel=1e-12)


def test_dbfs_aes17_contra_definicion():
    # AES17: sinusoide a escala completa (RMS=1/sqrt2) -> 0 dBFS.
    assert dsp.rms_to_dbfs_aes17(1.0 / math.sqrt(2)) == pytest.approx(0.0, abs=1e-12)
    assert dsp.rms_to_dbfs_aes17(0.5 / math.sqrt(2)) == pytest.approx(
        20 * math.log10(0.5), abs=1e-12
    )
    # Relacion con la convencion legada (muestra a escala completa).
    rms = 0.25
    assert dsp.rms_to_dbfs_aes17(rms) == pytest.approx(
        dsp.amplitude_to_dbfs(rms) + 3.010299956639812, abs=1e-12
    )
