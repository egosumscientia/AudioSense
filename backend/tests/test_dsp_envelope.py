"""Envolvente Hilbert, frecuencia instantanea y demodulacion AM."""

import numpy as np
import pytest

from app.core import envelope, synthetic

SR = 16000


def test_envolvente_am_coincide_con_teoria():
    y = synthetic.am_modulated(2000.0, 50.0, depth=0.5, amplitude=1.0, seconds=2.0, sample_rate_hz=SR)
    env = envelope.envelope(y)
    t = np.arange(y.size) / SR
    expected = 1.0 + 0.5 * np.cos(2.0 * np.pi * 50.0 * t)
    interior = slice(int(0.1 * SR), -int(0.1 * SR))
    error = np.max(np.abs(env[interior] - expected[interior]))
    assert error < 0.02
    assert np.all(env >= 0.0)


def test_espectro_de_envolvente_recupera_modulacion():
    y = synthetic.am_modulated(2000.0, 50.0, depth=0.5, amplitude=1.0, seconds=2.0, sample_rate_hz=SR)
    spectrum = envelope.envelope_spectrum(y, SR, window="boxcar")
    index = int(np.argmax(spectrum.amplitude[1:])) + 1
    assert spectrum.freqs_hz[index] == pytest.approx(50.0, abs=1.0)


def test_frecuencia_instantanea_de_tono():
    y = synthetic.tone(1000.0, 0.5, 1.0, SR)
    result = envelope.instantaneous_frequency(y, SR)
    interior = result[10:-10]
    assert float(np.mean(interior)) == pytest.approx(1000.0, abs=1.0)
    assert result.size == y.size - 1


def test_demodulacion_con_banda_rechaza_componente_ajena():
    am = synthetic.am_modulated(2000.0, 50.0, depth=0.5, amplitude=1.0, seconds=2.0, sample_rate_hz=SR)
    interference = synthetic.tone(6000.0, 0.4, 2.0, SR)
    result = envelope.demodulate_amplitude(
        am + interference,
        SR,
        band_hz=(1800.0, 2200.0),
        carrier_hz=2000.0,
        lowpass_hz=200.0,
    )
    assert result.zero_phase
    interior = slice(int(0.1 * SR), -int(0.1 * SR))
    assert float(np.mean(result.envelope[interior])) == pytest.approx(1.0, abs=0.05)
    assert float(np.max(result.envelope[interior])) == pytest.approx(1.5, abs=0.08)


def test_silencio_y_senal_corta():
    silence = synthetic.silence(1.0, SR)
    assert np.all(envelope.envelope(silence) == 0.0)
    assert np.all(envelope.envelope_spectrum(silence, SR).amplitude == 0.0)
    assert envelope.envelope([0.25]) == pytest.approx([0.25])
    with pytest.raises(ValueError):
        envelope.analytic_signal([0.25])
    with pytest.raises(ValueError):
        envelope.instantaneous_frequency([0.25], SR)


def test_parametros_invalidos_de_demodulacion():
    y = synthetic.tone(1000.0, seconds=0.5, sample_rate_hz=SR)
    with pytest.raises(ValueError):
        envelope.demodulate_amplitude(y, SR, band_hz=(2000.0, 1000.0))
    with pytest.raises(ValueError):
        envelope.demodulate_amplitude(y, SR, carrier_hz=SR)
    with pytest.raises(ValueError):
        envelope.demodulate_amplitude(y, SR, lowpass_hz=SR / 2.0)
