"""Filtros Butterworth: respuesta, atenuacion y validaciones."""

import math

import numpy as np
import pytest

from app.core import filters, spectral, synthetic

SR = 16000


def amplitude_at(signal, frequency):
    spectrum = spectral.fft_spectrum(signal, SR, window="boxcar")
    index = int(np.argmin(np.abs(spectrum.freqs_hz - frequency)))
    return float(spectrum.amplitude[index])


def test_lowpass_conserva_paso_y_atenua_stopband():
    low = synthetic.tone(100.0, 0.5, 2.0, SR)
    high = synthetic.tone(4000.0, 0.5, 2.0, SR)
    result = filters.apply_filter(low + high, SR, "lowpass", 500.0, order=4)
    assert result.zero_phase
    assert amplitude_at(result.y, 100.0) == pytest.approx(0.5, rel=1e-3)
    # Butterworth orden 4 en 8*fc: 1/sqrt(1+8^8) ~ -96 dB.
    assert amplitude_at(result.y, 4000.0) < 0.5 * 10 ** (-40 / 20)


def test_highpass_conserva_stopband_superior():
    low = synthetic.tone(100.0, 0.5, 2.0, SR)
    high = synthetic.tone(4000.0, 0.5, 2.0, SR)
    result = filters.apply_filter(low + high, SR, "highpass", 1000.0, order=4)
    assert amplitude_at(result.y, 4000.0) == pytest.approx(0.5, rel=1e-3)
    assert amplitude_at(result.y, 100.0) < 0.5 * 10 ** (-40 / 20)


@pytest.mark.parametrize(
    "kind,cutoff,inside,outside",
    [
        ("bandpass", (800.0, 1200.0), 1000.0, 3000.0),
        ("bandstop", (800.0, 1200.0), 3000.0, 1000.0),
    ],
)
def test_bandpass_y_bandstop(kind, cutoff, inside, outside):
    inside_signal = synthetic.tone(inside, 0.5, 2.0, SR)
    outside_signal = synthetic.tone(outside, 0.5, 2.0, SR)
    result = filters.apply_filter(
        inside_signal + outside_signal, SR, kind, cutoff, order=4
    )
    assert amplitude_at(result.y, inside) == pytest.approx(0.5, rel=2e-3)
    assert amplitude_at(result.y, outside) < 0.5 * 10 ** (-40 / 20)


def test_respuesta_en_corte_es_menos_3_db():
    sos = filters.design_sos("lowpass", SR, 1000.0, order=4)
    response = filters.response_at(sos, SR, [1000.0])
    assert 20 * math.log10(float(response["magnitude"][0])) == pytest.approx(
        -3.0103, abs=1e-4
    )
    highpass = filters.design_sos("highpass", SR, 1000.0, order=4)
    response = filters.response_at(highpass, SR, [1000.0])
    assert 20 * math.log10(float(response["magnitude"][0])) == pytest.approx(
        -3.0103, abs=1e-4
    )


def test_respuesta_en_frecuencia_es_consistente():
    sos = filters.design_sos("lowpass", SR, 1000.0, order=4)
    response = filters.frequency_response(sos, SR, worN=2048)
    assert response["freqs_hz"].size == 2048
    assert np.all(np.isfinite(response["magnitude"]))
    assert response["magnitude_db"][0] == pytest.approx(0.0, abs=1e-9)
    assert np.all(np.diff(response["freqs_hz"]) > 0)
    assert np.all(response["magnitude"] >= 0.0)


def test_senal_corta_usa_filtrado_causal_declarado():
    short = synthetic.tone(1000.0, 0.5, 10.0 / SR, SR)
    result = filters.apply_filter(short, SR, "lowpass", 2000.0, order=4)
    assert result.zero_phase is False
    assert result.y.shape == short.shape
    assert np.all(np.isfinite(result.y))
    assert result.padlen > short.size


@pytest.mark.parametrize(
    "kind,cutoff,order",
    [
        ("notch", 1000.0, 4),
        ("lowpass", 0.0, 4),
        ("lowpass", SR / 2.0, 4),
        ("highpass", -1.0, 4),
        ("bandpass", (1000.0, 500.0), 4),
        ("bandpass", (0.0, 500.0), 4),
        ("lowpass", 1000.0, 0),
        ("lowpass", 1000.0, 13),
        ("lowpass", (1000.0, 1200.0), 4),
    ],
)
def test_parametros_invalidos(kind, cutoff, order):
    with pytest.raises(ValueError):
        filters.apply_filter(synthetic.tone(1000.0, seconds=0.1), SR, kind, cutoff, order=order)


def test_entradas_invalidas():
    with pytest.raises(ValueError):
        filters.apply_filter([], SR, "lowpass", 1000.0)
    with pytest.raises(ValueError):
        filters.apply_filter([0.0, np.nan, 0.0], SR, "lowpass", 1000.0)
    with pytest.raises(ValueError):
        filters.design_sos("lowpass", 0.0, 1000.0)
    with pytest.raises(ValueError):
        filters.frequency_response(filters.design_sos("lowpass", SR, 1000.0), SR, worN=1)
