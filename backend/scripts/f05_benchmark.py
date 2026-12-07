"""Benchmark indicativo F05 (sin garantias de rendimiento en otro hardware)."""

import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core import envelope, features_advanced, filters, spectral, synthetic  # noqa: E402

SR = 16000
SECONDS = 10


def measure(fn, repeats=3):
    values = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        values.append(1000.0 * (time.perf_counter() - start))
    return {"min_ms": round(min(values), 3), "mean_ms": round(float(np.mean(values)), 3)}


def main():
    mono = synthetic.tone(1000.0, 0.5, SECONDS, SR)
    eight = synthetic.multichannel([mono] * 8)
    bands = [(0.0, 500.0), (500.0, 2000.0), (2000.0, 8000.0)]
    results = {
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "signal": {"sample_rate_hz": SR, "seconds": SECONDS, "channels": 8},
        "operations": {
            "fft_spectrum": measure(lambda: spectral.fft_spectrum(mono, SR)),
            "welch_psd_nperseg1024": measure(
                lambda: spectral.welch_psd(mono, SR, nperseg=1024, noverlap=512)
            ),
            "stft_nperseg1024": measure(
                lambda: spectral.stft_spectrogram(mono, SR, nperseg=1024, noverlap=512)
            ),
            "butterworth_bandpass_order4": measure(
                lambda: filters.apply_filter(mono, SR, "bandpass", (500.0, 2000.0), order=4)
            ),
            "hilbert_envelope": measure(lambda: envelope.envelope(mono)),
            "features_8_channels": measure(
                lambda: features_advanced.analyze_channels(
                    eight, SR, channels=8, bands_hz=bands
                )
            ),
        },
        "note": "Tiempos indicativos del equipo de desarrollo; no son umbrales de aceptacion.",
    }
    print(json.dumps(results, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
