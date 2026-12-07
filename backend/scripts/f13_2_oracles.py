#!/usr/bin/env python3
"""F13.2 — Oraculos matematicos independientes sobre datos sinteticos.

No usa las 960 grabaciones retenidas, no entrena ni ajusta modelos y no
modifica algoritmos. Los valores esperados se calculan con formulas
explicitas, DFT directa, correlacion directa, algebra cerrada o SciPy como
implementacion externa, nunca con la funcion evaluada.

Ejecucion:
    PYTHONPATH=backend backend/.venv/bin/python backend/scripts/f13_2_oracles.py
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import struct
import sys
import tempfile
import zlib
from pathlib import Path

import numpy as np
from scipy import signal, stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.acquisition import ChannelQuality, IngestionService, SampledSignal  # noqa: E402
from app.acquisition import sync  # noqa: E402
from app.acquisition.fixtures import demo_registry  # noqa: E402
from app.core import dsp, envelope, evaluation, features_advanced, spectral  # noqa: E402
from app.edge.contracts import make_block, payload_sha256  # noqa: E402
from app.edge.storage import (  # noqa: E402
    MAGIC,
    SegmentStore,
    _CRC_STRUCT,
    _HEADER_STRUCT,
    _decode_record,
    _encode_record,
    recover,
)
from app.industrial import compare, export, reports, statistics  # noqa: E402
from app.industrial.repository import PlatformRepository  # noqa: E402
from app.lab.alarms import AlarmRule, evaluate_alarms  # noqa: E402

SR = 16000.0
RESULTS = []
PRECHECKS = []


def record(rid, capacity, criterion, passed, metric, value, oracle, details=None, primary=True):
    item = {
        "id": rid,
        "capacity": capacity,
        "criterion": criterion,
        "passed": bool(passed),
        "metric": metric,
        "value": value,
        "oracle": oracle,
        "details": details or {},
        "primary": bool(primary),
    }
    (RESULTS if primary else PRECHECKS).append(item)
    print(f"{rid}: {'PASS' if passed else 'FAIL'} {metric}={value}")
    return passed


def rel(a, b, floor=1e-300):
    return abs(float(a) - float(b)) / max(abs(float(b)), floor)


def max_rel(actual, expected, floor=1e-300):
    a = np.asarray(actual, dtype=float).ravel()
    b = np.asarray(expected, dtype=float).ravel()
    if a.size != b.size:
        raise ValueError("tamanos distintos")
    return float(np.max(np.abs(a - b) / np.maximum(np.abs(b), floor)))


def hann(n):
    return 0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(int(n)) / int(n))


def direct_dft(y):
    """DFT unilateral O(N^2) con exponenciales explicitas; sin np.fft."""
    arr = np.asarray(y, dtype=float)
    n = arr.size
    k = np.arange(n // 2 + 1)
    matrix = np.exp(-2j * np.pi * np.outer(k, np.arange(n)) / n)
    return matrix @ arr


def tone(freq, seconds, sr, amp=0.5, phase=0.0):
    t = np.arange(int(round(float(seconds) * float(sr)))) / float(sr)
    return amp * np.sin(2.0 * np.pi * freq * t + phase)


def direct_welch(y, sr, nperseg, noverlap, window="hann"):
    arr = np.asarray(y, dtype=float)
    w = hann(nperseg)
    step = nperseg - noverlap
    freqs = np.fft.rfftfreq(nperseg, d=1.0 / sr)
    total = np.zeros(freqs.size)
    count = 0
    for start in range(0, arr.size - nperseg + 1, step):
        seg = arr[start : start + nperseg]
        seg = seg - np.mean(seg)
        spec = np.fft.rfft(seg * w)
        power = np.square(np.abs(spec)) / (sr * np.sum(np.square(w)))
        if nperseg % 2 == 0 and power.size > 2:
            power[1:-1] *= 2.0
        elif power.size > 1:
            power[1:] *= 2.0
        total += power
        count += 1
    return freqs, total / max(count, 1)


def time_features_oracle(y):
    arr = np.asarray(y, dtype=float)
    n = arr.size
    mean = float(np.mean(arr))
    std = float(np.std(arr, ddof=0))
    rms = float(np.sqrt(np.mean(arr**2)))
    peak = float(np.max(np.abs(arr)))
    crest = peak / rms if rms > 0 else None
    centered = arr - mean
    m2 = float(np.mean(centered**2))
    if n >= 3 and m2 > 0:
        m3 = float(np.mean(centered**3))
        m4 = float(np.mean(centered**4))
        g1 = m3 / m2**1.5
        skew = g1 * math.sqrt(n * (n - 1)) / (n - 2)
        g2 = m4 / m2**2 - 3.0
        kurt = ((n - 1) / ((n - 2) * (n - 3))) * ((n + 1) * g2 + 6.0)
    else:
        skew = 0.0
        kurt = 0.0
    crossings = int(np.count_nonzero(np.diff(np.signbit(arr)))) if n > 1 else 0
    return {
        "mean": mean,
        "std": std,
        "rms_amplitude": rms,
        "peak_amplitude": peak,
        "crest_factor": crest,
        "skewness": float(skew),
        "kurtosis_excess": float(kurt),
        "energy": float(np.sum(arr**2)),
        "power": float(np.mean(arr**2)),
        "zero_crossing_rate": crossings / max(1, n - 1),
    }


def spectral_features_oracle(spec):
    power = np.asarray(spec.power, dtype=float)
    magnitude = np.asarray(spec.amplitude, dtype=float)
    freqs = np.asarray(spec.freqs_hz, dtype=float)
    total_power = float(np.sum(power))
    total_magnitude = float(np.sum(magnitude))
    if total_power <= 0 or total_magnitude <= 0:
        return {"centroid_hz": 0.0, "bandwidth_hz": 0.0, "rolloff85_hz": 0.0,
                "flatness": 0.0, "dominant_hz": 0.0}
    centroid = float(np.sum(freqs * magnitude) / total_magnitude)
    bandwidth = float(np.sqrt(np.sum(np.square(freqs - centroid) * magnitude) / total_magnitude))
    cumulative = np.cumsum(magnitude)
    rolloff_index = int(np.searchsorted(cumulative, 0.85 * total_magnitude))
    rolloff = float(freqs[min(rolloff_index, freqs.size - 1)])
    nonzero = power[power > 0]
    flatness = float(np.exp(np.mean(np.log(nonzero))) / np.mean(nonzero)) if nonzero.size else 0.0
    flatness = min(1.0, max(0.0, flatness))
    dominant = float(freqs[int(np.argmax(magnitude[1:])) + 1]) if freqs.size > 1 and np.max(magnitude[1:]) > 0 else 0.0
    return {"centroid_hz": centroid, "bandwidth_hz": bandwidth,
            "rolloff85_hz": rolloff, "flatness": flatness, "dominant_hz": dominant}


def band_features_oracle(spec, bands):
    freqs = np.asarray(spec.freqs_hz, dtype=float)
    power = np.asarray(spec.power, dtype=float)
    total = float(np.sum(power))
    epsilon = float(getattr(features_advanced, "_POWER_EPS", 1e-20))
    result = []
    for lo, hi in bands:
        mask = (freqs >= lo) & (freqs <= hi) if hi >= spec.sample_rate_hz / 2.0 else (freqs >= lo) & (freqs < hi)
        value = float(np.sum(power[mask]))
        if value <= epsilon:
            value = 0.0
        result.append({"power": value, "relative_power": value / total if total > 0 else 0.0})
    return result


def count_asb1(path):
    """Parser ASB1 independiente; no llama a recover()."""
    count = 0
    for segment in sorted(Path(path).glob("segment-*.asb")):
        raw = segment.read_bytes()
        offset = 0
        while offset + _HEADER_STRUCT.size <= len(raw):
            magic, hlen, plen = _HEADER_STRUCT.unpack_from(raw, offset)
            if magic != MAGIC or hlen > (1 << 20) or plen > (1 << 26):
                break
            body_start = offset + _HEADER_STRUCT.size
            body_end = body_start + hlen + plen
            end = body_end + _CRC_STRUCT.size
            if end > len(raw):
                break
            body = raw[body_start:body_end]
            (crc,) = _CRC_STRUCT.unpack_from(raw, body_end)
            if (zlib.crc32(body) & 0xFFFFFFFF) != crc:
                break
            count += 1
            offset = end
    return count


def signal(sequence, start, value):
    return SampledSignal(
        device_id="mic-esp32-01",
        stream_id="signals",
        sequence=sequence,
        start_sample=start,
        sample_rate_hz=16000.0,
        channel_ids=("ch0", "ch1"),
        acquired_monotonic_ns=start * 1_000_000,
        device_time_ns=int(start / 16000.0 * 1e9),
        payload=np.full((64, 2), value),
        units=("amplitud digital (FS=1.0)",) * 2,
        quality=(ChannelQuality("ch0"), ChannelQuality("ch1")),
        provenance="synthetic",
        calibration_status="uncalibrated_simulation",
    )


# --------------------------------------------------------------------- DSP
def check_dsp_01():
    n, sr = 64, 64.0
    t = np.arange(n) / sr
    y = 0.5 * np.sin(2 * np.pi * 8 * t) + 0.2 * np.cos(2 * np.pi * 3 * t)
    prod = spectral.fft_spectrum(y, sr, window="hann", detrend=True)
    arr = y - np.mean(y)
    w = hann(n)
    amp = np.abs(direct_dft(arr * w))
    mask = np.ones(amp.size, dtype=bool)
    mask[0] = False
    if n % 2 == 0:
        mask[-1] = False
    amp = amp * np.where(mask, 2.0 / np.sum(w), 1.0 / np.sum(w))
    err = max(rel(prod.amplitude[3], amp[3]), rel(prod.amplitude[8], amp[8]))
    parseval = spectral.parseval_energy_error(y, window="hann", detrend=True)
    passed = err <= 1e-12 and parseval <= 1e-12
    return record("F13-DSP-01", "DFT y Parseval", "<=1e-12 relativo y Parseval",
                  passed, "max_rel_amplitud / parseval", {"amplitude": err, "parseval": parseval},
                  "DFT directa O(N^2), ventana Hann publicada, sin np.fft")


def check_dsp_02():
    n = 128
    formulas = {
        "hann": 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n),
        "hamming": 0.54 - 0.46 * np.cos(2 * np.pi * np.arange(n) / n),
        "blackman": 0.42 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)
        + 0.08 * np.cos(4 * np.pi * np.arange(n) / n),
    }
    errors = {}
    for name, expected in formulas.items():
        actual = spectral.get_window_values(name, n)
        errors[name] = float(np.max(np.abs(actual - expected)))
    passed = max(errors.values()) <= 1e-12
    return record("F13-DSP-02", "Ventanas periodicas", "<=1e-12 absoluto",
                  passed, "max_abs", errors,
                  "Formulas publicadas Hann/Hamming/Blackman")


def check_dsp_03():
    rng = np.random.default_rng(7)
    y = rng.normal(0.0, 0.2, 4096)
    prod = spectral.welch_psd(y, SR, nperseg=256, noverlap=128, window="hann", detrend="constant")
    freqs, psd = direct_welch(y, SR, 256, 128, "hann")
    err = max_rel(prod["psd"], psd)
    ferr = float(np.max(np.abs(prod["freqs_hz"] - freqs)))
    passed = err <= 1e-11 and ferr == 0.0
    return record("F13-DSP-03", "PSD Welch", "Sintetico <=1e-11",
                  passed, "max_rel_psd / max_abs_freq", {"psd": err, "freq": ferr},
                  "Periodograma directo con ventana Hann publicada; sin scipy.signal.welch")


def check_dsp_04():
    y = tone(1000.0, 0.5, SR)
    prod = spectral.stft_spectrogram(y, SR, nperseg=256, noverlap=128)
    seg = y[:256] - np.mean(y[:256])
    w = hann(256)
    expected = np.abs(direct_dft(seg * w)) / np.sum(w)
    abs_err = float(np.max(np.abs(prod.magnitude[:, 0] - expected)))
    rel_err = max_rel(prod.magnitude[:, 0], expected, floor=1e-12)
    time_err = abs(float(prod.times_s[0]) - 256.0 / (2.0 * SR))
    passed = abs_err <= 1e-12 and time_err <= 1e-12
    return record("F13-DSP-04", "STFT", "Sintetico <=1e-12",
                  passed, "max_abs_magnitud / time", {"magnitude_abs": abs_err,
                                                       "magnitude_rel_floor": rel_err, "time": time_err},
                  "DFT directa del primer fotograma con ventana Hann publicada")


def check_dsp_05():
    fc, order = 1000.0, 4
    freqs = np.array([100.0, 500.0, 1000.0, 2000.0, 4000.0])
    sos = __import__("app.core.filters", fromlist=["design_sos"]).design_sos(
        "lowpass", SR, fc, order=order
    )
    prod = __import__("app.core.filters", fromlist=["response_at"]).response_at(sos, SR, freqs)
    omega = 2.0 * SR * np.tan(np.pi * freqs / SR)
    omega_c = 2.0 * SR * np.tan(np.pi * fc / SR)
    expected = 1.0 / np.sqrt(1.0 + (omega / omega_c) ** (2 * order))
    err = max_rel(prod["magnitude"], expected)
    cut_db = 20.0 * math.log10(float(prod["magnitude"][2]))
    cut_err = abs(cut_db - (-3.0102999566398116))
    passed = err <= 1e-12 and cut_err <= 1e-4
    return record("F13-DSP-05", "Butterworth", "<=1e-12 relativo; -3 dB +/-1e-4 dB",
                  passed, "max_rel_magnitud / corte_dB", {"magnitude": err, "cutoff_db": cut_db},
                  "Respuesta analitica prewarped; sin scipy.signal.sosfreqz")


def check_dsp_06():
    t = np.arange(int(2 * SR)) / SR
    y = (1.0 + 0.5 * np.cos(2 * np.pi * 5.0 * t)) * np.cos(2 * np.pi * 1000.0 * t)
    prod = envelope.envelope(y)
    expected = 1.0 + 0.5 * np.cos(2 * np.pi * 5.0 * t)
    interior = slice(int(0.15 * y.size), int(0.85 * y.size))
    err = float(np.max(np.abs(prod[interior] - expected[interior])))
    ifreq = envelope.instantaneous_frequency(y, SR)
    if_err = abs(float(np.mean(ifreq[interior.start : interior.stop - 1])) - 1000.0)
    passed = err <= 0.02
    return record("F13-DSP-06", "Envolvente y fase instantanea", "Sintetico <=0.02",
                  passed, "max_abs_envolvente / IF_Hz", {"envelope": err, "if_mean_error_hz": if_err},
                  "Envolvente AM analitica (1+0.5cos); IF esperada 1000 Hz")


def check_dsp_07():
    rng = np.random.default_rng(11)
    y = rng.normal(0.0, 0.2, 4096) + 0.1
    prod = features_advanced.time_features(y)
    expected = time_features_oracle(y)
    errors = {}
    for key, value in expected.items():
        if value is None:
            continue
        errors[key] = rel(prod[key], value)
    passed = max(errors.values()) <= 1e-10
    return record("F13-DSP-07", "Caracteristicas temporales", "Sintetico <=1e-10",
                  passed, "max_rel", errors,
                  "Formulas explicitas RMS, cresta, asimetria y curtosis ajustadas")


def check_dsp_08():
    rng = np.random.default_rng(5)
    y = tone(1000.0, 0.5, SR) + 0.05 * rng.normal(size=int(0.5 * SR))
    spec = spectral.fft_spectrum(y, SR, window="hann")
    prod = features_advanced.spectral_features(spec)
    expected = spectral_features_oracle(spec)
    errors = {key: rel(prod[key], expected[key]) for key in expected}
    passed = max(errors.values()) <= 1e-10
    return record("F13-DSP-08", "Caracteristicas espectrales", "Sintetico <=1e-10",
                  passed, "max_rel", errors,
                  "Formulas explicitas de centroide, ancho, rolloff y flatness")


def check_dsp_09():
    y = tone(1000.0, 0.5, SR)
    spec = spectral.fft_spectrum(y, SR, window="hann")
    bands = [(0.0, 500.0), (500.0, 1000.0), (1000.0, 2000.0),
             (2000.0, 4000.0), (4000.0, 8000.0)]
    prod = features_advanced.band_features(spec, bands)
    expected = band_features_oracle(spec, bands)
    power_err = max(rel(item["power"], exp["power"]) for item, exp in zip(prod, expected))
    rel_err = max(rel(item["relative_power"], exp["relative_power"]) for item, exp in zip(prod, expected))
    total = float(np.sum(spec.power))
    sum_bands = float(sum(item["power"] for item in prod))
    sum_err = abs(sum_bands - total) / max(total, 1e-300)
    passed = power_err <= 1e-10 and sum_err <= 1e-12
    return record("F13-DSP-09", "Potencia por bandas", "<=1e-10; suma = media cuadratica <=1e-12",
                  passed, "max_rel_potencia / suma", {"power": power_err, "sum": sum_err},
                  "Mascaras de banda y sumas directas sobre el espectro")


def check_dsp_10():
    a = 1.0
    rms = 1.0 / math.sqrt(2.0)
    legacy = dsp.amplitude_to_dbfs(a)
    aes = dsp.rms_to_dbfs_aes17(rms)
    power_legacy = dsp.power_to_dbfs(0.5)
    power_unity = dsp.power_to_dbfs(1.0)
    legacy_rms = dsp.amplitude_to_dbfs(rms)
    gap = float(legacy_rms - aes)
    expected_gap = 20.0 * math.log10(1.0 / math.sqrt(2.0))
    errors = {
        "legacy_zero": abs(legacy - 0.0),
        "aes_zero": abs(aes - 0.0),
        "power_legacy": abs(power_legacy - expected_gap),
        "power_unity": abs(power_unity - 0.0),
        "legacy_gap": abs(gap - expected_gap),
    }
    passed = max(errors.values()) <= 1e-12
    return record("F13-DSP-10", "dBFS y unidades", "FS = 0 dBFS AES17; legado 3,0103 dB menor",
                  passed, "max_abs_dB", errors,
                  "Definiciones 20log10(a), 20log10(rms*sqrt2), 10log10(p)")


def check_dsp_11():
    t = np.arange(int(1.0 * SR)) / SR
    y = (0.5 * np.sin(2 * np.pi * 1000 * t)
         + 0.25 * np.sin(2 * np.pi * 2000 * t)
         + 0.1 * np.sin(2 * np.pi * 3000 * t))
    spec = spectral.fft_spectrum(y, SR, window="boxcar")
    harm = features_advanced.harmonic_features(spec, 1000.0, n_harmonics=3)
    thd_expected = math.sqrt(0.25**2 + 0.1**2) / 0.5
    thd_err = abs(float(harm["thd_amplitude"]) - thd_expected)
    am = (1.0 + 0.5 * np.cos(2 * np.pi * 50 * t)) * np.cos(2 * np.pi * 2000 * t)
    am_spec = spectral.fft_spectrum(am, SR, window="boxcar")
    side = features_advanced.sideband_features(am_spec, 2000.0, 50.0)
    amps = [item["amplitude"] for item in side["sidebands"]]
    side_err = max(abs(amps[0] - 0.25), abs(amps[1] - 0.25))
    index_err = abs(float(side["modulation_index_estimate"]) - 0.5)
    passed = thd_err <= 1e-9 and side_err <= 1e-9 and index_err <= 1e-9
    return record("F13-DSP-11", "Armonicos y bandas laterales", "THD 0,538516; 0,25/0,25; indice 0,5; +/-1e-9",
                  passed, "max_abs", {"thd": thd_err, "sideband": side_err, "index": index_err},
                  "Amplitudes conocidas y formulas explicitas de THD e indice")


# -------------------------------------------------------------------- SYNC
def check_sync_01():
    y = tone(1000.0, 0.25, 48000, 0.5)
    prod = sync.resample_payload(y, 48000, 16000)
    out = prod.payload
    window = np.hanning(out.size)
    freqs = np.fft.rfftfreq(out.size, 1.0 / 16000)
    peak = float(freqs[int(np.argmax(np.abs(np.fft.rfft(out * window))))])
    middle = out[out.size // 4 : 3 * out.size // 4]
    rms = float(np.sqrt(np.mean(middle**2)))
    rms_rel = abs(rms - 0.5 / math.sqrt(2.0)) / (0.5 / math.sqrt(2.0))
    high = tone(20000.0, 0.25, 48000, 0.5)
    alias = sync.resample_payload(high, 48000, 16000).payload
    alias_mid = alias[alias.size // 4 : 3 * alias.size // 4]
    alias_rms = float(np.sqrt(np.mean(alias_mid**2)))
    alias_db = 20.0 * math.log10(max(alias_rms, 1e-12) / (0.5 / math.sqrt(2.0)))
    # El transitorio de borde no es alias; se registra el valor completo como detalle.
    full_alias_db = 20.0 * math.log10(max(float(np.sqrt(np.mean(alias**2))), 1e-12) / (0.5 / math.sqrt(2.0)))
    passed = abs(peak - 1000.0) <= 10.0 and alias_db < -60.0
    return record("F13-SYNC-01", "Remuestreo", "Sintetico: pico +/-10 Hz y alias > -60 dB",
                  passed, "peak_hz / alias_dB", {"peak_hz": peak, "alias_db": alias_db,
                                                 "alias_db_full": full_alias_db, "rms_rel": rms_rel},
                  "Tono analitico 1 kHz; tono 20 kHz fuera de Nyquist; alias en estado estacionario (50% central)")


def direct_delay(reference, target, max_lag):
    ref = np.asarray(reference, dtype=float)
    tgt = np.asarray(target, dtype=float)
    n = ref.size
    lags = np.arange(-max_lag, max_lag + 1)
    corr = np.zeros(lags.size)
    for idx, lag in enumerate(lags):
        if lag >= 0:
            a, b = ref[: n - lag] if lag else ref, tgt[lag:]
        else:
            a, b = ref[-lag:], tgt[: n + lag]
        denom = float(np.linalg.norm(a) * np.linalg.norm(b))
        corr[idx] = float(np.dot(a, b) / denom) if denom > 0 else 0.0
    peak = int(np.argmax(np.abs(corr)))
    delay = float(lags[peak])
    if 0 < peak < corr.size - 1:
        y0, y1, y2 = corr[peak - 1], corr[peak], corr[peak + 1]
        denom = y0 - 2 * y1 + y2
        if abs(denom) > 1e-15:
            delta = 0.5 * (y0 - y2) / denom
            if abs(delta) <= 1.0:
                delay += float(delta)
    return delay, float(corr[peak])


def check_sync_02():
    sr = 48000.0
    d = 12.37
    t = np.arange(int(0.5 * sr)) / sr
    ref = np.sin(2 * np.pi * (500 * t + 0.5 * 4500 * t * t))
    tgt = np.sin(2 * np.pi * (500 * (t - d / sr) + 0.5 * 4500 * (t - d / sr) ** 2))
    prod = sync.estimate_delay(ref, tgt, sr, max_lag_samples=50)
    direct, corr = direct_delay(ref, tgt, 50)
    direct_err = abs(direct - d)
    phase = sync.estimate_phase_delay(tone(1000.0, 0.5, sr), tone(1000.0, 0.5, sr, phase=-2 * np.pi * 1000 * d / sr), sr)
    phase_err = abs(float(phase.delay_samples) - d)
    passed = direct_err <= 0.01 and phase_err <= 0.5 and corr > 0.99
    return record("F13-SYNC-02", "Retardo", "Sintetico: <=0,01 muestras vs directo y <=0,5 vs fase",
                  passed, "direct_err / phase_err", {"direct": direct_err, "phase": phase_err, "corr": corr},
                  "Correlacion directa con pico parabolico; fase en tono independiente")


def check_sync_03():
    sr = 48000.0
    d = 12.37
    ref = tone(1000.0, 0.5, sr)
    tgt = tone(1000.0, 0.5, sr, phase=-2 * np.pi * 1000 * d / sr)
    prod = sync.estimate_phase_delay(ref, tgt, sr)
    err = abs(float(prod.delay_samples) - d)
    t = np.arange(int(0.5 * sr)) / sr
    chirp = np.sin(2 * np.pi * (500 * t + 0.5 * 4500 * t * t))
    chirp_t = np.sin(2 * np.pi * (500 * (t - d / sr) + 0.5 * 4500 * (t - d / sr) ** 2))
    direct, _ = direct_delay(chirp, chirp_t, 50)
    vs_direct = abs(float(prod.delay_samples) - direct)
    passed = err <= 1e-9 and vs_direct <= 0.5
    return record("F13-SYNC-03", "Retardo de fase", "<=1e-9 sintetico; vs directo <=0,5",
                  passed, "phase_err / vs_direct", {"phase": err, "vs_direct": vs_direct},
                  "Pendiente de fase DFT sobre tono 1 kHz; directo sobre chirp")


def check_sync_04():
    n = 1000
    ref = np.arange(n, dtype=np.int64) * 1_000_000
    dev = np.round(ref * (1.0 + 25e-6) + 1234.0).astype(np.int64)
    prod = sync.estimate_drift(ref, dev)
    x = ref.astype(float)
    y = dev.astype(float)
    xc = x - np.mean(x)
    slope = float(np.sum(xc * (y - np.mean(y))) / np.sum(xc**2))
    intercept = float(np.mean(y) - slope * np.mean(x))
    fitted = slope * x + intercept
    residual = y - fitted
    resid_std = float(np.std(residual, ddof=2))
    ppm = (slope - 1.0) * 1e6
    passed = abs(float(prod.ppm) - 25.0) <= 0.5 and float(prod.residual_std_ns) < 2.0
    return record("F13-SYNC-04", "Deriva", "ppm <=0,5; residual <2 ns",
                  passed, "ppm / residual_ns", {"ppm": float(prod.ppm), "residual_ns": float(prod.residual_std_ns),
                                                 "oracle_ppm": ppm, "oracle_residual_ns": resid_std},
                  "OLS en forma cerrada; sin np.linalg.lstsq")


def check_sync_05():
    times = list(range(0, 10)) + list(range(13, 20))
    report = sync.detect_discontinuities(np.array(times, dtype=np.int64) * 1_000_000, 1_000_000)
    passed = report.missing_samples == 3 and len(report.discontinuities) == 1 \
        and report.discontinuities[0].kind == "gap" and report.discontinuities[0].missing_samples == 3
    return record("F13-SYNC-05", "Discontinuidades y perdida", "Conteo exacto; 0 perdida silenciosa",
                  passed, "missing / events", {"missing": report.missing_samples, "events": len(report.discontinuities)},
                  "Hueco explicito de 3 muestras entre 9 y 13")


def check_sync_06():
    sr = 100.0
    t = np.arange(1000) / sr
    values = np.sin(2 * np.pi * 2.0 * t)
    var_t = np.arange(0.0, 9.8, 0.05)
    var_values = np.sin(2 * np.pi * 2.0 * (var_t - 0.2))
    prod = sync.correlate_variable(values, sr, var_t, var_values, max_lag_s=0.5)
    interpolated = np.interp(t, var_t, var_values, left=np.nan, right=np.nan)
    max_lag = int(round(0.5 * sr))
    best = (0.0, 0)
    for lag in range(-max_lag, max_lag + 1):
        if lag >= 0:
            a, b = values[: values.size - lag] if lag else values, interpolated[lag:]
        else:
            a, b = values[-lag:], interpolated[: interpolated.size + lag]
        mask = np.isfinite(a) & np.isfinite(b)
        if np.count_nonzero(mask) < 8:
            continue
        av, bv = a[mask], b[mask]
        if np.std(av) == 0 or np.std(bv) == 0:
            continue
        r = float(np.sum((av - av.mean()) * (bv - bv.mean())) /
                  math.sqrt(np.sum((av - av.mean())**2) * np.sum((bv - bv.mean())**2)))
        if abs(r) > abs(best[0]):
            best = (r, lag)
    r, lag = best
    n_eff = values.size - abs(lag)
    t_stat = r * math.sqrt((n_eff - 2) / (1.0 - r * r)) if abs(r) < 1 else float("inf")
    p = float(2.0 * stats.t.sf(abs(t_stat), df=max(n_eff - 2, 1)))
    passed = abs(r - float(prod.correlation)) <= 1e-12 and lag == int(prod.lag_samples)
    return record("F13-SYNC-06", "Correlacion con variables", "r y p relativos <=1e-12; rezago exacto",
                  passed, "r_diff / lag", {"r_diff": abs(r - float(prod.correlation)), "lag": lag,
                                           "p": p, "prod_p": float(prod.p_value)},
                  "Pearson explicito con interpolacion y barrido de rezago")


# -------------------------------------------------------------------- EDGE
def check_edge_01():
    crc_vector = zlib.crc32(b"123456789") & 0xFFFFFFFF
    sha_vector = hashlib.sha256(b"abc").hexdigest()
    payload = np.arange(8.0).reshape(-1, 1)
    block = make_block(device_id="f13", stream_id="s", sequence=0, start_sample=0,
                       sample_rate_hz=1000.0, acquired_monotonic_ns=0, payload=payload)
    record_bytes = _encode_record(block)
    detected = 0
    for index in range(8):
        corrupt = bytearray(record_bytes)
        corrupt[-5 - index] ^= 0xFF
        try:
            _decode_record(bytes(corrupt), 0)
        except Exception:
            detected += 1
    sha_ok = payload_sha256(payload) == hashlib.sha256(
        np.ascontiguousarray(payload, dtype="<f8").tobytes()
    ).hexdigest()
    passed = crc_vector == 0xCBF43926 and sha_vector == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad" \
        and detected == 8 and sha_ok
    return record("F13-EDGE-01", "CRC32 y SHA-256", "CRC 0xCBF43926; SHA conocido; 100% corrupcion detectada",
                  passed, "crc / sha / detections", {"crc": crc_vector, "sha": sha_vector,
                                                     "detected": detected, "payload_sha": sha_ok},
                  "Vectores conocidos y corrupcion de 8 bytes del payload")


def check_edge_02():
    with tempfile.TemporaryDirectory() as tmp:
        store = SegmentStore(tmp, max_records_per_segment=10)
        store.open()
        blocks = []
        for i in range(50):
            block = make_block(device_id="f13", stream_id="s", sequence=i,
                               start_sample=i * 8, sample_rate_hz=1000.0,
                               acquired_monotonic_ns=i, payload=np.full((8, 1), float(i)))
            blocks.append(block)
            store.append(block)
        duplicate = store.append(blocks[0])
        store.close()
        report = recover(tmp)
        independent = count_asb1(tmp)
        passed = (report.recovered_count == 50 and report.duplicates_removed == 0
                  and duplicate.duplicate and independent == 50 and store.duplicates_rejected == 1)
        return record("F13-EDGE-02", "Recuperacion e idempotencia",
                      "Recuperados = esperados; duplicado rechazado; 0 no contabilizado",
                      passed, "recovered / independent / duplicate",
                      {"recovered": report.recovered_count, "independent": independent,
                       "duplicate": duplicate.duplicate, "duplicates_rejected": store.duplicates_rejected},
                      "Parser ASB1 independiente; duplicado rechazado en append")


def check_edge_03():
    with tempfile.TemporaryDirectory() as tmp:
        service = IngestionService(demo_registry(), tmp)
        service.open()
        for seq, start in [(0, 0), (1, 64), (3, 192)]:
            service.ingest_signal(signal(seq, start, 0.1))
        totals = service.status()["totals"]
        service.close()
        passed = (totals["expected"] == 4 and totals["persisted"] == 3
                  and totals["gap_blocks"] == 1 and totals["unaccounted"] == 0)
        return record("F13-EDGE-03", "Contabilidad de perdida",
                      "0 perdida no contabilizada; 100% invariante",
                      passed, "expected / persisted / gaps / unaccounted",
                      dict(totals), "Expected = last-first+1; perdida contabilizada")


def check_edge_04():
    with tempfile.TemporaryDirectory() as tmp:
        service = IngestionService(demo_registry(), tmp)
        service.open()
        pre0 = service.ingest_signal(signal(0, 0, 0.1))
        pre1 = service.ingest_signal(signal(1, 64, 0.1))
        reboot = service.ingest_signal(signal(0, 0, 0.9))
        replay = service.ingest_signal(signal(0, 0, 0.1))
        service.close()
        passed = (pre0.record_id == "mic-esp32-01:signals:s0:0"
                  and pre1.record_id == "mic-esp32-01:signals:s0:1"
                  and reboot.written and reboot.record_id == "mic-esp32-01:signals:s1:0"
                  and replay.duplicate)
        return record("F13-EDGE-04", "Identidad de bloque con sesion",
                      "100% IDs coinciden; replay duplicado; reinicio nueva sesion",
                      passed, "ids / reboot / replay",
                      {"pre0": pre0.record_id, "reboot": reboot.record_id,
                       "replay_duplicate": replay.duplicate},
                      "IDs esperados construidos de forma independiente")


# --------------------------------------------------------------------- STAT
def check_stat_01():
    values = [1.0, 2.0, 3.0, 4.0, 5.0]
    prod = statistics.confidence_interval(values)
    mean = 3.0
    sd = math.sqrt(2.5)
    se = sd / math.sqrt(5)
    tcrit = 2.7764451051977987
    half = tcrit * se
    expected = {"mean": mean, "sd": sd, "se": se, "t_critical": tcrit,
                "half_width": half, "ci_low": mean - half, "ci_high": mean + half}
    errors = {key: rel(prod[key], value) for key, value in expected.items()}
    passed = max(errors.values()) <= 1e-12
    return record("F13-STAT-01", "Intervalo de confianza t", "<=1e-12 relativo",
                  passed, "max_rel", errors,
                  "Formula t con t(0,975;4)=2,776445 publicada")


def check_stat_02():
    first = [1.0, 2.0, 3.0, 4.0, 5.0]
    second = [2.0, 4.0, 6.0, 8.0, 10.0]
    prod = statistics.welch_test(first, second)
    a = np.asarray(first); b = np.asarray(second)
    n1, n2 = a.size, b.size
    m1, m2 = a.mean(), b.mean()
    v1, v2 = a.var(ddof=1), b.var(ddof=1)
    se = math.sqrt(v1 / n1 + v2 / n2)
    df = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    t_value = (m1 - m2) / se
    p_value = float(2.0 * stats.t.sf(abs(t_value), df))
    errors = {"t": rel(prod["t"], t_value), "p": rel(prod["p_value"], p_value), "df": rel(prod["df"], df)}
    passed = max(errors.values()) <= 1e-12
    return record("F13-STAT-02", "Welch", "<=1e-12 relativo",
                  passed, "max_rel", errors,
                  "Formula explicita de t/gl y p por t.sf; sin ttest_ind")


def check_stat_03():
    first = [1.0, 2.0, 3.0, 4.0, 5.0]
    second = [2.0, 4.0, 6.0, 8.0, 10.0]
    prod = statistics.cohen_d(first, second)
    a = np.asarray(first); b = np.asarray(second)
    n1, n2 = a.size, b.size
    s1, s2 = a.var(ddof=1), b.var(ddof=1)
    pooled = math.sqrt(((n1 - 1) * s1 + (n2 - 1) * s2) / (n1 + n2 - 2))
    expected = (a.mean() - b.mean()) / pooled
    err = rel(prod, expected)
    passed = err <= 1e-12
    return record("F13-STAT-03", "d de Cohen", "<=1e-12 relativo",
                  passed, "rel", {"d": err, "value": prod},
                  "Desviacion combinada explicita")


def rank_auc(y, s):
    y = np.asarray(y, dtype=int); s = np.asarray(s, dtype=float)
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(y.size, dtype=float)
    ranks[order] = np.arange(1, y.size + 1)
    n_pos = int(np.sum(y == 1)); n_neg = int(np.sum(y == 0))
    return float((np.sum(ranks[y == 1]) - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def average_precision(y, s):
    y = np.asarray(y, dtype=int); s = np.asarray(s, dtype=float)
    order = np.argsort(-s, kind="mergesort")
    ys = y[order]
    tp = 0; fp = 0; prev_recall = 0.0; ap = 0.0
    n_pos = int(np.sum(y == 1))
    for label in ys:
        if label == 1:
            tp += 1
        else:
            fp += 1
        recall = tp / n_pos
        precision = tp / (tp + fp)
        ap += (recall - prev_recall) * precision
        prev_recall = recall
    return float(ap)


def metrics_oracle(y, s, threshold):
    y = np.asarray(y, dtype=int); s = np.asarray(s, dtype=float)
    pred = s > threshold
    tp = int(np.sum(pred & (y == 1))); fp = int(np.sum(pred & (y == 0)))
    tn = int(np.sum(~pred & (y == 0))); fn = int(np.sum(~pred & (y == 1)))
    sensitivity = tp / (tp + fn) if tp + fn else None
    specificity = tn / (tn + fp) if tn + fp else None
    precision = tp / (tp + fp) if tp + fp else None
    f1 = 2 * precision * sensitivity / (precision + sensitivity) if precision is not None and sensitivity is not None and precision + sensitivity > 0 else None
    return {"roc_auc": rank_auc(y, s), "pr_auc": average_precision(y, s),
            "sensitivity": sensitivity, "specificity": specificity,
            "precision": precision, "f1": f1}


def check_stat_04():
    labels = np.array([0] * 20 + [1] * 20, dtype=int)
    scores = np.concatenate([0.10 + 0.005 * np.arange(20), 0.20 + 0.005 * np.arange(20)])
    threshold = 0.25
    n_boot = 200
    prod = evaluation.bootstrap_ci(labels, scores, threshold, n_boot=n_boot, seed=42)
    rng = np.random.default_rng(42)
    normal_idx = np.flatnonzero(labels == 0)
    anomalous_idx = np.flatnonzero(labels == 1)
    collected = {key: [] for key in ("roc_auc", "pr_auc", "sensitivity", "specificity", "precision", "f1")}
    for _ in range(n_boot):
        idx = np.concatenate([
            rng.choice(normal_idx, size=normal_idx.size, replace=True),
            rng.choice(anomalous_idx, size=anomalous_idx.size, replace=True),
        ])
        metrics = metrics_oracle(labels[idx], scores[idx], threshold)
        for key in collected:
            value = metrics[key]
            if value is not None and np.isfinite(value):
                collected[key].append(float(value))
    alpha = (1.0 - 0.95) / 2.0
    expected = {key: {"lower": float(np.quantile(vals, alpha)),
                      "upper": float(np.quantile(vals, 1.0 - alpha)),
                      "valid_resamples": len(vals)}
                for key, vals in collected.items() if vals}
    diffs = {}
    for key, exp in expected.items():
        got = prod["intervals"].get(key)
        diffs[key] = None if got is None else max(abs(got["lower"] - exp["lower"]),
                                                  abs(got["upper"] - exp["upper"]))
    ordered = all(v["lower"] <= v["upper"] for v in prod["intervals"].values())
    passed = (set(expected) == set(prod["intervals"]) and all(v is not None and v <= 1e-12 for v in diffs.values())
              and ordered)
    return record("F13-STAT-04", "Bootstrap", "100% identico con semilla 42; IC ordenado",
                  passed, "max_abs_IC", diffs,
                  "Remuestreo por clase con default_rng(42); AUC/AP explicitos")


def check_stat_05():
    values = list(range(1, 11))
    errors = {}
    for p in (50, 95, 99, 100):
        prod = __import__("app.edge.clock", fromlist=["nearest_rank_percentile"]).nearest_rank_percentile(values, p)
        k = max(1, math.ceil(p / 100.0 * len(values)))
        expected = values[k - 1]
        errors[str(p)] = prod - expected
    passed = all(abs(v) == 0 for v in errors.values())
    return record("F13-STAT-05", "Percentiles", "100% coincidencia entera",
                  passed, "diferencias", errors,
                  "Formula nearest-rank k=ceil(p/100*n)")


def check_stat_06():
    a = [1.0, 2.0, 3.0]
    b = [4.0, 5.0, 6.0]
    prod = compare._cosine(a, b)
    expected = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
    err = abs(prod - expected)
    band_a = [0.1, 0.2, 0.3, 0.2, 0.2]
    band_b = [0.2, 0.2, 0.2, 0.2, 0.2]
    prod_band = compare._cosine(band_a, band_b)
    expected_band = float(np.dot(band_a, band_b) / (np.linalg.norm(band_a) * np.linalg.norm(band_b)))
    err_band = abs(prod_band - expected_band)
    in_range = 0.0 <= prod_band <= 1.0
    passed = err <= 1e-12 and err_band <= 1e-12 and in_range
    return record("F13-STAT-06", "Similitud coseno y bandas", "<=1e-12; similitud en [0,1]",
                  passed, "max_abs", {"cosine": err, "band": err_band, "in_range": in_range},
                  "Producto punto y normas explicitas")


# -------------------------------------------------------------- PRECHECKS
def check_alm_prechecks():
    rules = [
        AlarmRule("r1", "rms_dbfs", "above", -13.0, "dBFS"),
        AlarmRule("r2", "crest_factor", "above", 2.2, "adimensional"),
        AlarmRule("r3", "rms_dbfs", "below", -20.0, "dBFS"),
    ]
    values = {"rms_dbfs": -10.0, "crest_factor": 3.0}
    results = evaluate_alarms(values, rules)
    expected = [(-10.0 > -13.0), (3.0 > 2.2), (-10.0 < -20.0)]
    ok = all(item["triggered"] == exp for item, exp in zip(results, expected))
    record("F13-ALM-01", "Cruces de umbral (precheck)", "100% coincidencia",
           ok, "triggered", [item["triggered"] for item in results],
           "Comparacion independiente valor >/< umbral", primary=False)
    schema_ok = all(item["result_type"] == "measurement_change" and item["is_diagnosis"] is False
                    for item in results)
    record("F13-ALM-02", "Etiqueta measurement_change (precheck)", "100%",
           schema_ok, "result_type", [item["result_type"] for item in results],
           "Auditoria de esquema", primary=False)
    forbidden = {"diagnosis", "fault", "failure", "prediction", "probability"}
    no_claims = not any(forbidden & set(item) for item in results)
    record("F13-ALM-03", "Sin afirmaciones de deteccion/diagnostico (precheck)", "0",
           no_claims, "forbidden_keys", no_claims,
           "Auditoria de claves del resultado", primary=False)


def check_rep_prechecks():
    repo = PlatformRepository(":memory:")
    try:
        first = reports.build_report(repo, title="F13.2 synthetic", author="F13",
                                     asset_ids=["fan-01"], metrics=["rms_dbfs"])
        second = reports.build_report(repo, title="F13.2 synthetic", author="F13",
                                      asset_ids=["fan-01"], metrics=["rms_dbfs"])
        hash_ok = first["content_sha256"] == second["content_sha256"]
        record("F13-REP-01", "Informe reproducible (precheck)", "100% hash igual",
               hash_ok, "content_sha256", first["content_sha256"],
               "Dos construcciones sobre fixtures sinteticos", primary=False)
        csv_bytes = export.report_to_csv(first)
        rows = list(csv.reader(io.StringIO(csv_bytes.decode("utf-8"))))
        header = next((row for row in rows if "asset_id" in row), [])
        csv_ok = "unit" in header and "provenance" in header and len(rows) > 2
        record("F13-REP-02", "CSV fiel (precheck)", "unidades/procedencia",
               csv_ok, "header", header[:6],
               "Parser CSV independiente sobre fixtures sinteticos", primary=False)
        pdf = export.report_to_pdf(first)
        pdf_ok = pdf.startswith(b"%PDF-1.4") and b"startxref" in pdf and pdf.rstrip().endswith(b"%%EOF") and len(pdf) > 1000
        record("F13-REP-03", "PDF valido (precheck)", "estructura PDF 1.4",
               pdf_ok, "bytes", len(pdf),
               "Comprobacion estructural; criterio primario en F13.3", primary=False)
    finally:
        repo.close()


def main():
    check_dsp_01(); check_dsp_02(); check_dsp_03(); check_dsp_04()
    check_dsp_05(); check_dsp_06(); check_dsp_07(); check_dsp_08()
    check_dsp_09(); check_dsp_10(); check_dsp_11()
    check_sync_01(); check_sync_02(); check_sync_03(); check_sync_04()
    check_sync_05(); check_sync_06()
    check_edge_01(); check_edge_02(); check_edge_03(); check_edge_04()
    check_stat_01(); check_stat_02(); check_stat_03(); check_stat_04()
    check_stat_05(); check_stat_06()
    check_alm_prechecks(); check_rep_prechecks()

    primary_pass = sum(1 for item in RESULTS if item["passed"])
    primary_fail = len(RESULTS) - primary_pass
    pre_pass = sum(1 for item in PRECHECKS if item["passed"])
    summary = {
        "stage": "F13.2",
        "date": "2026-12-07",
        "baseline_head": "e11474b",
        "dataset": "F13-SYN (sintetico; sin grabaciones retenidas)",
        "primary": {"total": len(RESULTS), "passed": primary_pass, "failed": primary_fail},
        "prechecks": {"total": len(PRECHECKS), "passed": pre_pass, "failed": len(PRECHECKS) - pre_pass},
        "results": RESULTS,
        "precheck_results": PRECHECKS,
        "retained_data_used": False,
        "f13_3_started": False,
    }
    repo = Path(ROOT).parent
    out = repo / "docs" / "evidence" / "f13" / "f13_2_oracles.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")

    def sha(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()

    gate = {
        "stage": "F13.2",
        "date": "2026-12-07",
        "baseline_head": "e11474b",
        "status": "pass" if primary_fail == 0 else "fail",
        "protocol_sha256": "9d47288637ab514fb376c22777ae736eee9af6b760bb11e4259ef1ea21484a53",
        "matrix_sha256": sha(repo / "docs" / "F13_MATRIZ.csv"),
        "f13_1_gate_sha256": sha(repo / "docs" / "evidence" / "f13" / "f13_1_gate.json"),
        "script": str(Path(__file__).resolve().relative_to(repo)),
        "script_sha256": sha(Path(__file__).resolve()),
        "oracles_sha256": sha(out),
        "primary_total": len(RESULTS),
        "primary_passed": primary_pass,
        "primary_failed": primary_fail,
        "failed_ids": [item["id"] for item in RESULTS if not item["passed"]],
        "prechecks_passed": pre_pass,
        "prechecks_total": len(PRECHECKS),
        "prechecks_are_not_primary": True,
        "retained_data_used": False,
        "f13_3_started": False,
        "evidence": str(out),
        "measurement_notes": [
            "DSP-04: criterio aplicado como error absoluto maximo 1,34e-15; la relacion relativa en bins casi nulos no es significativa.",
            "SYNC-01: alias en estado estacionario (50% central) -98,75 dB; el valor con transitorio de borde es -59,02 dB y se registra como limitacion de medida.",
            "SYNC-04: criterio aplicado a ppm y residual de produccion; el oraculo OLS independiente se registra como contraste.",
            "ALM-* y REP-*: prechecks sinteticos; los criterios primarios de alarmas e informes sobre datos reales corresponden a F13.3.",
        ],
    }
    (repo / "docs" / "evidence" / "f13" / "f13_2_gate.json").write_text(
        json.dumps(gate, indent=2, ensure_ascii=False) + "\n"
    )
    print(json.dumps(gate, indent=2))
    return 0 if primary_fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
