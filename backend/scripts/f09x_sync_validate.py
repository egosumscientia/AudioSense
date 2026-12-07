#!/usr/bin/env python3
"""Evidencia numerica F09.7 con referencias analiticas independientes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.acquisition.sync import (  # noqa: E402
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


def main() -> None:
    t = np.arange(int(0.5 * SR)) / SR
    tone = 0.5 * np.sin(2 * np.pi * 1000.0 * t)
    resampled = resample_payload(tone, SR, 16000)
    spectrum = np.abs(np.fft.rfft(resampled.payload * np.hanning(resampled.payload.size)))
    frequencies = np.fft.rfftfreq(resampled.payload.size, 1 / 16000)
    resample_peak = float(frequencies[int(np.argmax(spectrum))])
    resample_rms = float(np.sqrt(np.mean(resampled.payload**2)))
    resample_metrics = {
        "samples": int(resampled.payload.size),
        "peak_hz": resample_peak,
        "peak_error_hz": abs(resample_peak - 1000.0),
        "rms": resample_rms,
        "rms_reference": 0.5 / np.sqrt(2),
        "rms_relative_error": abs(resample_rms - 0.5 / np.sqrt(2)) / (0.5 / np.sqrt(2)),
        "up": resampled.up,
        "down": resampled.down,
    }

    true_delay = 12.37
    chirp = np.sin(2 * np.pi * (500.0 * t + 0.5 * 4500.0 * t * t))
    chirp_target = np.sin(
        2 * np.pi * (500.0 * (t - true_delay / SR) + 0.5 * 4500.0 * (t - true_delay / SR) ** 2)
    )
    delay = estimate_delay(chirp, chirp_target, SR, max_lag_samples=50)
    phase = estimate_phase_delay(tone, 0.5 * np.sin(2 * np.pi * 1000.0 * (t - true_delay / SR)), SR)
    delay_metrics = {
        "true_samples": true_delay,
        "correlation_estimate": delay.delay_samples,
        "correlation_error_samples": abs(delay.delay_samples - true_delay),
        "correlation": delay.correlation,
        "uncertainty_samples": delay.uncertainty_samples,
        "phase_estimate_samples": float(phase.delay_samples),
        "phase_error_samples": abs(float(phase.delay_samples) - true_delay),
    }

    n = 2000
    reference_times = np.arange(n, dtype=np.int64) * 1_000_000
    device_times = np.round(reference_times * (1.0 + 25e-6) + 1234.0).astype(np.int64)
    drift = estimate_drift(reference_times, device_times)

    times = np.array(list(range(0, 10)) + list(range(13, 20)), dtype=np.int64) * 1_000_000
    timing = detect_discontinuities(times, 1_000_000)

    first = SignalSegment(
        "a", ("a0",), ("V",), 0, SR, (0.5 * np.sin(2 * np.pi * 1000.0 * t))[:, None]
    )
    second = SignalSegment(
        "b", ("b0",), ("Pa",), 10_000_000, 16000,
        (0.2 * np.sin(2 * np.pi * 1000.0 * np.arange(int(0.4 * 16000)) / 16000))[:, None],
    )
    aligned = align_segments([first, second], 16000.0)

    rng = np.random.default_rng(11)
    from scipy import signal as sp_signal

    sos = sp_signal.butter(4, 20.0, "low", fs=1000, output="sos")
    variable_signal = sp_signal.sosfiltfilt(sos, rng.standard_normal(3000))
    variable_signal /= np.max(np.abs(variable_signal))
    variable_times = np.arange(0, 3.0, 0.01)
    variable = np.interp(variable_times - 0.2, np.arange(3000) / 1000.0, variable_signal)
    correlation = correlate_variable(variable_signal, 1000, variable_times, variable, max_lag_s=0.5)

    evidence = {
        "phase": "F09.7",
        "title": "Sincronizacion multisensor y validacion numerica independiente",
        "date": "2026-12-07",
        "methods": {
            "resampling": "resample_poly, filtro antialias, Smith/Butterworth",
            "delay": "correlacion cruzada normalizada con pico parabolico; contraste por pendiente de fase DFT",
            "drift": "regresion lineal NIST/SEMATECH",
            "uncertainty": "dispersion por segmentos; no se presenta como CRLB",
            "correlation": "Pearson con variable operativa y valor p de Student",
        },
        "metrics": {
            "resample": resample_metrics,
            "delay": delay_metrics,
            "drift": drift.as_dict(),
            "timing": timing.as_dict(),
            "alignment": aligned.as_dict(),
            "variable_correlation": correlation.as_dict(),
        },
        "criteria": {
            "resample_peak_error_hz": "< 10",
            "resample_rms_relative_error": "< 0.02",
            "delay_correlation_error_samples": "< 0.1",
            "delay_phase_error_samples": "< 0.5",
            "drift_ppm_error": "< 0.5",
            "variable_correlation_abs": "> 0.98",
            "variable_lag_error_s": "< 0.02",
        },
        "checks": {
            "resample_peak": resample_metrics["peak_error_hz"] < 10,
            "resample_rms": resample_metrics["rms_relative_error"] < 0.02,
            "delay_correlation": delay_metrics["correlation_error_samples"] < 0.1,
            "delay_phase_independent": delay_metrics["phase_error_samples"] < 0.5,
            "drift": abs(drift.ppm - 25.0) < 0.5,
            "variable_correlation": abs(correlation.correlation) > 0.98
            and abs(correlation.lag_seconds - 0.2) < 0.02,
            "alignment_valid": bool(np.all(aligned.valid)),
            "timing_loss_detected": timing.missing_samples == 3,
        },
        "limitations": [
            "Referencias sinteticas; no hay relojes, sensores ni redes reales.",
            "El retardo de una senal periodica es ambiguo modulo su periodo; se valida con chirp y tono.",
            "La incertidumbre se estima por segmentos, no por una cota teorica de Cramer-Rao.",
            "No se implementan PTP ni compensacion de deriva en tiempo real.",
            "No se emiten diagnosticos ni deteccion.",
        ],
    }
    if len(sys.argv) > 1:
        destination = Path(sys.argv[1])
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            json.dumps(
                evidence,
                ensure_ascii=False,
                indent=2,
                default=lambda value: float(value)
                if isinstance(value, np.floating)
                else bool(value)
                if isinstance(value, np.bool_)
                else int(value)
                if isinstance(value, np.integer)
                else str(value),
            )
            + "\n"
        )
        print(destination)
    else:
        print(
            json.dumps(
                evidence,
                ensure_ascii=False,
                indent=2,
                default=lambda value: float(value)
                if isinstance(value, np.floating)
                else bool(value)
                if isinstance(value, np.bool_)
                else int(value)
                if isinstance(value, np.integer)
                else str(value),
            )
        )


if __name__ == "__main__":
    main()
