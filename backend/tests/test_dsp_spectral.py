"""Espectros, PSD, STFT y Parseval con normalizacion explicita."""

import numpy as np
import pytest

from app.core import spectral, synthetic

SR = 16000


def test_fft_tono_amplitud_y_frecuencia_con_boxcar():
    y = synthetic.tone(1000.0, 0.5, 1.0, SR)
    spectrum = spectral.fft_spectrum(y, SR, window="boxcar")
    assert spectrum.resolution_hz == pytest.approx(1.0)
    index = int(np.argmax(spectrum.amplitude))
    assert spectrum.freqs_hz[index] == pytest.approx(1000.0)
    assert spectrum.amplitude[index] == pytest.approx(0.5, abs=1e-12)
    assert float(np.sum(spectrum.power)) == pytest.approx(np.mean(y**2), rel=1e-12)


def test_fft_tono_con_hann_conserva_amplitud():
    y = synthetic.tone(1000.0, 0.5, 1.0, SR)
    spectrum = spectral.fft_spectrum(y, SR, window="hann")
    index = int(np.argmax(spectrum.amplitude))
    assert spectrum.freqs_hz[index] == pytest.approx(1000.0)
    assert spectrum.amplitude[index] == pytest.approx(0.5, abs=1e-3)


@pytest.mark.parametrize("window", ["boxcar", "hann", "blackman"])
def test_parseval_exacto_para_ventanas(window):
    rng = np.random.default_rng(3)
    y = rng.normal(0.0, 0.2, 4096)
    assert spectral.parseval_energy_error(y, window=window) < 1e-12


def test_integral_psd_coincide_con_potencia_media():
    y = synthetic.tone(1000.0, 0.5, 1.0, SR)
    spectrum = spectral.fft_spectrum(y, SR, window="boxcar")
    assert spectral.psd_integral(spectrum) == pytest.approx(
        float(np.mean(y**2)), rel=1e-12
    )


def test_welch_psd_tono_y_resolucion():
    y = synthetic.tone(1000.0, 0.5, 2.0, SR)
    result = spectral.welch_psd(y, SR, nperseg=1024, noverlap=512)
    assert result["nperseg"] == 1024
    assert result["resolution_hz"] == pytest.approx(SR / 1024)
    index = int(np.argmax(result["psd"]))
    assert result["freqs_hz"][index] == pytest.approx(1000.0, abs=SR / 1024)
    integral = float(np.sum(result["psd"]) * result["resolution_hz"])
    assert integral == pytest.approx(float(np.mean(y**2)), rel=5e-2)
    assert result["units"]["psd"] == "entrada^2/Hz"


def test_stft_ejes_y_tono():
    y = synthetic.tone(1000.0, 0.5, 1.0, SR)
    result = spectral.stft_spectrogram(y, SR, nperseg=512, noverlap=256)
    assert result.nperseg == 512
    assert result.resolution_hz == pytest.approx(SR / 512)
    assert result.time_resolution_s == pytest.approx(512 / SR)
    assert result.power.shape == (result.freqs_hz.size, result.times_s.size)
    assert np.all(np.isfinite(result.power))
    peak = result.freqs_hz[int(np.argmax(np.mean(result.magnitude, axis=1)))]
    assert peak == pytest.approx(1000.0, abs=SR / 512)


def test_silencio_produce_ceros_finitos():
    y = synthetic.silence(1.0, SR)
    spectrum = spectral.fft_spectrum(y, SR)
    assert np.all(spectrum.amplitude == 0.0)
    assert np.all(spectrum.power == 0.0)
    assert np.all(spectrum.psd == 0.0)
    assert spectral.parseval_energy_error(y) == 0.0
    welch = spectral.welch_psd(y, SR, nperseg=256)
    assert np.all(welch["psd"] == 0.0)
    stft = spectral.stft_spectrogram(y, SR, nperseg=256)
    assert np.all(stft.power == 0.0)


def test_dc_explicito_y_eliminacion_de_media():
    y = synthetic.dc_signal(0.5, 1.0, SR)
    raw = spectral.fft_spectrum(y, SR, window="boxcar", detrend=False)
    assert raw.freqs_hz[0] == 0.0
    assert raw.amplitude[0] == pytest.approx(0.5)
    centered = spectral.fft_spectrum(y, SR, window="boxcar", detrend=True)
    assert centered.amplitude[0] == pytest.approx(0.0, abs=1e-12)


def test_nyquist_no_se_duplica():
    y = np.where(np.arange(SR) % 2 == 0, 1.0, -1.0)
    spectrum = spectral.fft_spectrum(y, SR, window="boxcar", detrend=False)
    assert spectrum.freqs_hz[-1] == pytest.approx(SR / 2.0)
    assert spectrum.amplitude[-1] == pytest.approx(1.0, abs=1e-12)
    assert spectrum.power[-1] == pytest.approx(1.0, abs=1e-12)


def test_senales_cortas_y_entradas_invalidas():
    with pytest.raises(ValueError):
        spectral.fft_spectrum([0.5], SR)
    short = np.array([0.5, -0.5])
    assert spectral.fft_spectrum(short, SR, window="boxcar").n_fft == 2
    assert spectral.welch_psd(short, SR)["nperseg"] == 2
    assert spectral.stft_spectrogram(short, SR).nperseg == 2
    with pytest.raises(ValueError):
        spectral.fft_spectrum([], SR)
    with pytest.raises(ValueError):
        spectral.fft_spectrum([0.0, np.nan], SR)
    with pytest.raises(ValueError):
        spectral.fft_spectrum(synthetic.tone(1000.0, seconds=0.1, sample_rate_hz=SR), SR, window="no-existe")
    with pytest.raises(ValueError):
        spectral.welch_psd(synthetic.tone(1000.0, seconds=0.1, sample_rate_hz=SR), SR, nperseg=1)
    with pytest.raises(ValueError):
        spectral.stft_spectrogram(synthetic.tone(1000.0, seconds=0.1, sample_rate_hz=SR), SR, noverlap=-1)
