"""F09.7: sincronizacion, remuestreo, retardo, deriva y correlacion."""

from __future__ import annotations

import numpy as np
import pytest

from app.acquisition.sync import (
    SignalSegment,
    align_segments,
    correlate_variable,
    detect_discontinuities,
    estimate_delay,
    estimate_drift,
    estimate_phase_delay,
    resample_payload,
)

SR = 48000


def tone(frequency, seconds, rate=SR, amplitude=0.5, delay_s=0.0, seed=1):
    t = np.arange(int(round(seconds * rate))) / rate
    return amplitude * np.sin(2.0 * np.pi * frequency * (t - delay_s))


def test_remuestreo_conserva_tono_y_amplitud():
    source = tone(1000.0, 0.25, SR)
    result = resample_payload(source, SR, 16000)
    assert result.payload.shape[0] == 4000
    assert result.up / result.down == pytest.approx(1 / 3, rel=1e-12)
    spectrum = np.abs(np.fft.rfft(result.payload * np.hanning(result.payload.size)))
    frequencies = np.fft.rfftfreq(result.payload.size, 1 / 16000)
    peak = frequencies[int(np.argmax(spectrum))]
    assert abs(peak - 1000.0) < 10.0
    rms = float(np.sqrt(np.mean(result.payload**2)))
    assert rms == pytest.approx(0.5 / np.sqrt(2), rel=0.02)


def test_retardo_correlacion_y_fase_independiente():
    delay_samples = 12.37
    reference = tone(1000.0, 0.5, SR)
    target = tone(1000.0, 0.5, SR, delay_s=delay_samples / SR)
    t = np.arange(reference.size) / SR
    chirp = np.sin(2 * np.pi * (500.0 * t + 0.5 * 4500.0 * t * t))
    chirp_target = np.sin(
        2 * np.pi * (500.0 * (t - delay_samples / SR)
                     + 0.5 * 4500.0 * (t - delay_samples / SR) ** 2)
    )
    estimate = estimate_delay(chirp, chirp_target, SR, max_lag_samples=50)
    assert estimate.delay_samples == pytest.approx(delay_samples, abs=0.08)
    assert estimate.correlation > 0.99
    assert np.isfinite(estimate.uncertainty_samples)
    independent = estimate_phase_delay(reference, target, SR)
    assert independent.delay_samples == pytest.approx(delay_samples, abs=0.5)
    assert independent.method == "dft_phase_single_bin_narrowband"


def test_deriva_recuperada_por_regresion():
    n = 1000
    reference = np.arange(n, dtype=np.int64) * 1_000_000
    device = np.round(reference * (1.0 + 25e-6) + 1234.0).astype(np.int64)
    estimate = estimate_drift(reference, device)
    assert estimate.ppm == pytest.approx(25.0, abs=0.5)
    assert estimate.residual_std_ns < 2.0
    assert estimate.n == n


def test_discontinuidades_y_perdida():
    times = list(range(0, 10)) + list(range(13, 20))
    report = detect_discontinuities(np.array(times, dtype=np.int64) * 1_000_000, 1_000_000)
    assert report.missing_samples == 3
    assert len(report.discontinuities) == 1
    assert report.discontinuities[0].kind == "gap"
    assert report.discontinuities[0].missing_samples == 3


def test_alineacion_multifrecuencia_y_mascara():
    first = SignalSegment(
        stream_id="a",
        channel_ids=("a0",),
        units=("V",),
        start_time_ns=0,
        sample_rate_hz=48000.0,
        payload=tone(1000.0, 0.2, 48000)[:, None],
    )
    second = SignalSegment(
        stream_id="b",
        channel_ids=("b0",),
        units=("Pa",),
        start_time_ns=10_000_000,
        sample_rate_hz=16000.0,
        payload=tone(1000.0, 0.15, 16000, amplitude=0.2)[:, None],
    )
    aligned = align_segments([first, second], 16000.0)
    assert aligned.data.shape[1] == 2
    assert aligned.valid.shape == aligned.data.shape
    assert np.all(aligned.valid)
    assert aligned.units == ("V", "Pa")
    assert np.max(np.abs(aligned.data[:, 0])) < 1.0
    assert abs(np.max(np.abs(aligned.data[:, 1])) - 0.2) < 0.02


def test_alineacion_sin_ventana_comun_falla():
    first = SignalSegment("a", ("a0",), ("V",), 0, 16000, np.zeros((10, 1)))
    second = SignalSegment("b", ("b0",), ("V",), 10_000_000, 16000, np.zeros((10, 1)))
    with pytest.raises(ValueError):
        align_segments([first, second], 16000)


def test_correlacion_con_variable_operativa():
    from scipy import signal as scipy_signal

    rate = 1000
    seconds = 3.0
    t = np.arange(int(rate * seconds)) / rate
    rng = np.random.default_rng(11)
    sos = scipy_signal.butter(4, 20.0, "low", fs=rate, output="sos")
    signal_values = scipy_signal.sosfiltfilt(sos, rng.standard_normal(t.size))
    signal_values /= np.max(np.abs(signal_values))
    variable_times = np.arange(0, seconds, 0.01)
    variable_values = np.interp(variable_times - 0.2, t, signal_values)
    result = correlate_variable(
        signal_values, rate, variable_times, variable_values, max_lag_s=0.5
    )
    assert result.correlation > 0.98
    assert result.lag_seconds == pytest.approx(0.2, abs=0.02)
    assert result.p_value < 1e-6
    assert result.n >= 8


def test_parametros_invalidos():
    with pytest.raises(ValueError):
        resample_payload([1.0, 2.0], 0, 16000)
    with pytest.raises(ValueError):
        estimate_delay([1.0, 2.0], [1.0, 2.0], 16000)
    with pytest.raises(ValueError):
        estimate_drift([1, 2, 3], [1, 2])
    with pytest.raises(ValueError):
        correlate_variable(
            np.ones(20), 1000, [0.0, 0.2, 0.1, 0.3], np.ones(4)
        )
