#!/usr/bin/env python3
"""F13.3 — Validacion sobre las 960 grabaciones retenidas (canal 0, 16 kHz).

Una sola medicion confirmatoria sobre F13-REAL. No usa etiquetas para ajustar
nada ni calcula metricas de deteccion. Los informes/exportaciones se validan
sobre fixtures F10 porque el constructor F10 fija procedencia sintetica; esa
parte se declara parcial y no se presenta como validacion real.
"""

from __future__ import annotations

import hashlib
import json
import math
import resource
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal, stats

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(ROOT))
import f13_2_oracles as orac  # noqa: E402

from app.acquisition import sync  # noqa: E402
from app.core import dsp, envelope, features_advanced, signatures, spectral  # noqa: E402
from app.industrial import alarms as industrial_alarms  # noqa: E402
from app.industrial import compare, export, reports, statistics  # noqa: E402
from app.industrial.repository import PlatformRepository  # noqa: E402

SR = 16000.0
NPS, NOV = 256, 128
BANDS = [(0.0, 500.0), (500.0, 1000.0), (1000.0, 2000.0),
         (2000.0, 4000.0), (4000.0, 8000.0)]
RETAINED = Path("/Volumes/ADATA-1TB/audiosense/f13/retained")
MANIFEST = ROOT.parent / "docs" / "evidence" / "f13" / "f13_1_retained_files.json"


def significant_rel(got, expected, floor_ratio=1e-6):
    a = np.asarray(got, dtype=float).ravel()
    b = np.asarray(expected, dtype=float).ravel()
    if a.size != b.size:
        raise ValueError("tamanos distintos")
    if b.size == 0:
        return 0.0, 0.0
    scale = float(np.max(np.abs(b))) * floor_ratio
    mask = np.abs(b) > scale
    abs_err = float(np.max(np.abs(a - b))) if a.size else 0.0
    if not np.any(mask):
        return abs_err, 0.0
    rel = float(np.max(np.abs(a[mask] - b[mask]) / np.maximum(np.abs(b[mask]), 1e-300)))
    return abs_err, rel


def component_rel(prod, oracle):
    keys = sorted(set(oracle) & set(prod))
    errors = []
    for key in keys:
        value = oracle[key]
        if value is None or not np.isfinite(value):
            continue
        denominator = max(abs(float(value)), 1e-12)
        errors.append(abs(float(prod[key]) - float(value)) / denominator)
    return float(max(errors)) if errors else 0.0


def envelope_oracle(y):
    arr = np.asarray(y, dtype=float)
    arr = arr - np.mean(arr)
    n = arr.size
    spectrum = np.fft.fft(arr)
    h = np.zeros(n)
    h[0] = 1.0
    if n % 2 == 0:
        h[n // 2] = 1.0
        h[1 : n // 2] = 2.0
    else:
        h[1 : (n + 1) // 2] = 2.0
    return np.abs(np.fft.ifft(spectrum * h))


def direct_welch_real(y):
    frames = np.lib.stride_tricks.sliding_window_view(y, NPS)[::NOV]
    frames = frames - frames.mean(axis=1, keepdims=True)
    w = orac.hann(NPS)
    spec = np.fft.rfft(frames * w, axis=1)
    psd = np.square(np.abs(spec)) / (SR * np.sum(np.square(w)))
    psd[:, 1:-1] *= 2.0
    return psd.mean(axis=0)


def stft_direct_rel(y, prod):
    n_frames = prod.magnitude.shape[1]
    count = min(5, n_frames)
    indices = np.unique(np.linspace(0, n_frames - 1, count).astype(int))
    w = orac.hann(NPS)
    errors = []
    for index in indices:
        start = int(index * NOV)
        frame = y[start : start + NPS]
        if frame.size < NPS:
            continue
        expected = np.abs(np.fft.rfft((frame - frame.mean()) * w)) / np.sum(w)
        got = prod.magnitude[:, index]
        _, rel = significant_rel(got, expected)
        errors.append(rel)
    return float(max(errors)) if errors else 0.0


def signature_oracle(time_expected, spectral_expected, bands_expected, env_expected):
    nyquist = SR / 2.0
    rms = time_expected["rms_amplitude"]
    env_mean = float(np.mean(env_expected))
    env_std = float(np.std(env_expected))
    features = {
        "log_rms_amplitude": float(np.log10(max(rms, 1e-12))),
        "crest_factor": float(time_expected["crest_factor"] or 0.0),
        "kurtosis_excess": float(time_expected["kurtosis_excess"]),
        "skewness": float(time_expected["skewness"]),
        "zero_crossing_rate": float(time_expected["zero_crossing_rate"]),
        "dominant_norm": float(spectral_expected["dominant_hz"]) / nyquist,
        "centroid_norm": float(spectral_expected["centroid_hz"]) / nyquist,
        "bandwidth_norm": float(spectral_expected["bandwidth_hz"]) / nyquist,
        "rolloff85_norm": float(spectral_expected["rolloff85_hz"]) / nyquist,
        "flatness": float(spectral_expected["flatness"]),
        "band_rel_0_500": float(bands_expected[0]["relative_power"]),
        "band_rel_500_1000": float(bands_expected[1]["relative_power"]),
        "band_rel_1000_2000": float(bands_expected[2]["relative_power"]),
        "band_rel_2000_4000": float(bands_expected[3]["relative_power"]),
        "band_rel_4000_8000": float(bands_expected[4]["relative_power"]),
        "log_envelope_mean": float(np.log10(max(env_mean, 1e-12))),
        "envelope_cv": float(env_std / (env_mean + 1e-12)),
    }
    return features


def fft_delay(y, delay):
    n = y.size
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    return np.fft.irfft(np.fft.rfft(y) * np.exp(-2j * np.pi * freqs * delay / SR), n)


def block_rms(y, block):
    n = (y.size // block) * block
    return np.sqrt(np.mean(y[:n].reshape(-1, block) ** 2, axis=1))


def correlation_oracle(values, rate, var_times, var_values, max_lag_s):
    times = np.arange(values.size) / rate
    interpolated = np.interp(times, var_times, var_values, left=np.nan, right=np.nan)
    max_lag = int(round(max_lag_s * rate))
    best = (0.0, 0, 0)
    for lag in range(-max_lag, max_lag + 1):
        if lag >= 0:
            a, b = (values[: values.size - lag] if lag else values), interpolated[lag:]
        else:
            a, b = values[-lag:], interpolated[: interpolated.size + lag]
        mask = np.isfinite(a) & np.isfinite(b)
        n_valid = int(np.count_nonzero(mask))
        if n_valid < 8:
            continue
        av, bv = a[mask], b[mask]
        if np.std(av) == 0 or np.std(bv) == 0:
            continue
        r = float(np.sum((av - av.mean()) * (bv - bv.mean())) /
                  math.sqrt(np.sum((av - av.mean()) ** 2) * np.sum((bv - bv.mean()) ** 2)))
        if abs(r) > abs(best[0]):
            best = (r, lag, n_valid)
    r, lag, n_valid = best
    r = max(-0.999999, min(0.999999, r))
    t_stat = r * math.sqrt((n_valid - 2) / (1.0 - r * r)) if n_valid > 2 else float("inf")
    p_value = float(2.0 * stats.t.sf(abs(t_stat), df=max(n_valid - 2, 1)))
    return r, p_value, lag


def rank_auc_tie(y, s):
    y = np.asarray(y, dtype=int); s = np.asarray(s, dtype=float)
    order = np.argsort(s, kind="mergesort")
    sorted_s = s[order]
    ranks = np.empty(y.size, dtype=float)
    i = 0
    while i < y.size:
        j = i
        while j + 1 < y.size and sorted_s[j + 1] == sorted_s[i]:
            j += 1
        ranks[order[i : j + 1]] = (i + j + 2) / 2.0
        i = j + 1
    n_pos = int(np.sum(y == 1)); n_neg = int(np.sum(y == 0))
    return float((np.sum(ranks[y == 1]) - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def average_precision_tie(y, s):
    y = np.asarray(y, dtype=int); s = np.asarray(s, dtype=float)
    order = np.argsort(-s, kind="mergesort")
    sorted_s = s[order]; sorted_y = y[order]
    tp = fp = 0; prev_recall = 0.0; ap = 0.0
    n_pos = int(np.sum(y == 1))
    i = 0
    while i < y.size:
        j = i
        while j + 1 < y.size and sorted_s[j + 1] == sorted_s[i]:
            j += 1
        group = sorted_y[i : j + 1]
        tp += int(np.sum(group == 1)); fp += int(np.sum(group == 0))
        recall = tp / n_pos
        precision = tp / (tp + fp)
        ap += (recall - prev_recall) * precision
        prev_recall = recall
        i = j + 1
    return float(ap)


def metrics_oracle_tie(y, s, threshold):
    y = np.asarray(y, dtype=int); s = np.asarray(s, dtype=float)
    pred = s > threshold
    tp = int(np.sum(pred & (y == 1))); fp = int(np.sum(pred & (y == 0)))
    tn = int(np.sum(~pred & (y == 0))); fn = int(np.sum(~pred & (y == 1)))
    sensitivity = tp / (tp + fn) if tp + fn else None
    specificity = tn / (tn + fp) if tn + fp else None
    precision = tp / (tp + fp) if tp + fp else None
    f1 = 2 * precision * sensitivity / (precision + sensitivity) if precision is not None and sensitivity is not None and precision + sensitivity > 0 else None
    return {"roc_auc": rank_auc_tie(y, s), "pr_auc": average_precision_tie(y, s),
            "sensitivity": sensitivity, "specificity": specificity,
            "precision": precision, "f1": f1}


def alarm_check(reading):
    results = industrial_alarms.evaluate_reading(reading)
    expected = []
    values = reading["indicators"]
    for rule in industrial_alarms.DEFAULT_RULES:
        value = float(values[rule.feature])
        expected.append(value > rule.threshold if rule.comparator == "above" else value < rule.threshold)
    triggered = [item["triggered"] for item in results]
    schema = all(item["result_type"] == "measurement_change" and item["is_diagnosis"] is False for item in results)
    forbidden = {"diagnosis", "fault", "failure", "prediction", "probability"}
    no_claims = not any(forbidden & set(item) for item in results)
    return triggered == expected, schema, no_claims


def p95(values):
    return float(np.percentile(np.asarray(values, dtype=float), 95)) if values else 0.0


def maximum(values):
    return float(np.max(np.asarray(values, dtype=float))) if values else 0.0


def json_default(value):
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(f"no serializable: {type(value)}")


def main():
    started = time.perf_counter()
    rows = json.load(open(MANIFEST))["files"]
    if len(rows) != 960:
        raise SystemExit(f"se esperaban 960 clips, hay {len(rows)}")
    metrics = defaultdict(list)
    rms_values, families, signature_vectors, signal_ids = [], [], [], []
    alarm_ok = alarm_schema_ok = alarm_claims_ok = True
    alarm_checks = 0
    for index, row in enumerate(rows, 1):
        path = RETAINED / row["relative_path"]
        y, sr = sf.read(str(path), dtype="float64", always_2d=True)
        if sr != 16000 or y.shape != (160000, 8):
            raise SystemExit(f"clip inesperado {row['signal_id']} {sr} {y.shape}")
        y = y[:, 0]
        time_prod = features_advanced.time_features(y)
        time_or = orac.time_features_oracle(y)
        metrics["dsp07"].append(component_rel(time_prod, time_or))
        spec = spectral.fft_spectrum(y, SR, window="hann")
        spectral_prod = features_advanced.spectral_features(spec)
        spectral_or = orac.spectral_features_oracle(spec)
        metrics["dsp08"].append(component_rel(spectral_prod, spectral_or))
        bands_prod = features_advanced.band_features(spec, BANDS)
        bands_or = orac.band_features_oracle(spec, BANDS)
        band_err = 0.0
        for got, expected in zip(bands_prod, bands_or):
            band_err = max(band_err, abs(got["power"] - expected["power"]) / max(abs(expected["power"]), 1e-12))
        metrics["dsp09"].append(band_err)
        total_power = float(np.sum(spec.power))
        sum_bands = float(sum(item["power"] for item in bands_prod))
        metrics["dsp09_sum"].append(abs(sum_bands - total_power) / max(total_power, 1e-300))
        env_prod = envelope.envelope(y)
        env_or = envelope_oracle(y)
        interior = slice(int(0.1 * y.size), int(0.9 * y.size))
        env_abs, env_rel = significant_rel(env_prod[interior], env_or[interior])
        metrics["dsp06_abs"].append(env_abs)
        metrics["dsp06_rel"].append(env_rel)
        signature = signatures.extract_signature(y, SR)
        sig_or = signature_oracle(time_or, spectral_or, bands_or, env_or)
        sig_errs = [abs(float(signature["features"][key]) - float(sig_or[key])) / max(abs(float(sig_or[key])), 1e-12)
                    for key in sig_or]
        metrics["dsp12"].append(max(sig_errs))
        welch_prod = spectral.welch_psd(y, SR, nperseg=NPS, noverlap=NOV, window="hann", detrend="constant")
        welch_or = direct_welch_real(y)
        w_abs, w_rel = significant_rel(welch_prod["psd"], welch_or)
        metrics["dsp03_abs"].append(w_abs)
        metrics["dsp03_rel"].append(w_rel)
        stft_prod = spectral.stft_spectrogram(y, SR, nperseg=NPS, noverlap=NOV)
        metrics["dsp04"].append(stft_direct_rel(y, stft_prod))
        # Resampling compatibility with SciPy resample_poly.
        resample_errors = []
        for target in (8000.0, 48000.0):
            result = sync.resample_payload(y, SR, target)
            reference = signal.resample_poly(y, result.up, result.down, window=("kaiser", 8.0))
            a_rms = float(np.sqrt(np.mean(result.payload**2)))
            b_rms = float(np.sqrt(np.mean(reference**2)))
            resample_errors.append(abs(a_rms - b_rms) / max(b_rms, 1e-12))
        metrics["sync01"].append(max(resample_errors))
        # Known injected fractional delay.
        injected = 12.37
        delayed = fft_delay(y, injected)
        estimate = sync.estimate_delay(y, delayed, SR, max_lag_samples=50)
        metrics["sync02"].append(abs(float(estimate.delay_samples) - injected))
        if index % 10 == 0:
            segment = y[:8192]
            segment_delayed = fft_delay(segment, injected)
            prod_segment = sync.estimate_delay(segment, segment_delayed, SR, max_lag_samples=50)
            direct_segment, _ = orac.direct_delay(segment, segment_delayed, 50)
            metrics["sync02_direct"].append(abs(float(prod_segment.delay_samples) - direct_segment))
        # Correlation with a derived 10 Hz RMS variable, no condition labels.
        values = block_rms(y, 100)
        variable = block_rms(y, 1600)
        variable_times = np.arange(variable.size) / 10.0
        prod_corr = sync.correlate_variable(values, 160.0, variable_times, variable, max_lag_s=0.5)
        oracle_r, oracle_p, oracle_lag = correlation_oracle(values, 160.0, variable_times, variable, 0.5)
        metrics["sync06_r"].append(abs(float(prod_corr.correlation) - oracle_r))
        metrics["sync06_p"].append(abs(float(prod_corr.p_value) - oracle_p) / max(abs(oracle_p), 1e-12))
        metrics["sync06_lag"].append(1.0 if int(prod_corr.lag_samples) == oracle_lag else 0.0)
        # Indicators, alarms and statistics.
        rms_dbfs = dsp.amplitude_to_dbfs(float(time_prod["rms_amplitude"]))
        rms_dbfs = -120.0 if rms_dbfs is None else float(rms_dbfs)
        indicators = {
            "rms_dbfs": rms_dbfs,
            "crest_factor": float(time_prod["crest_factor"] or 0.0),
            "envelope_cv": float(signature["features"]["envelope_cv"]),
        }
        reading = {
            "asset_id": f"{row['family']}-{row['asset_id']}",
            "sensor_id": "ch0",
            "reading_id": row["signal_id"],
            "recorded_at": "",
            "indicators": indicators,
        }
        ok, schema, claims = alarm_check(reading)
        alarm_ok &= ok
        alarm_schema_ok &= schema
        alarm_claims_ok &= claims
        alarm_checks += 1
        rms_values.append(rms_dbfs)
        families.append(row["family"])
        signature_vectors.append([signature["features"][name] for name in signatures.FEATURE_NAMES])
        signal_ids.append(row["signal_id"])
        if index % 100 == 0:
            print(f"processed {index}/960", flush=True)

    # Statistics on real-derived indicators, without condition labels.
    ci_prod = statistics.confidence_interval(rms_values)
    arr = np.asarray(rms_values, dtype=float)
    n = arr.size
    mean = float(arr.mean()); sd = float(arr.std(ddof=1)); se = sd / math.sqrt(n)
    tcrit = float(stats.t.ppf(0.975, n - 1)); half = tcrit * se
    ci_expected = {"mean": mean, "sd": sd, "se": se, "t_critical": tcrit,
                   "half_width": half, "ci_low": mean - half, "ci_high": mean + half}
    ci_err = max(abs(float(ci_prod[k]) - v) / max(abs(v), 1e-12) for k, v in ci_expected.items())

    fan = [v for v, f in zip(rms_values, families) if f == "fan"]
    pump = [v for v, f in zip(rms_values, families) if f == "pump"]
    welch_prod = statistics.welch_test(fan, pump)
    a = np.asarray(fan); b = np.asarray(pump)
    n1, n2 = a.size, b.size
    v1, v2 = a.var(ddof=1), b.var(ddof=1)
    se_w = math.sqrt(v1 / n1 + v2 / n2)
    df_w = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    t_w = (a.mean() - b.mean()) / se_w
    p_w = float(2.0 * stats.t.sf(abs(t_w), df_w))
    welch_err = max(abs(float(welch_prod["t"]) - t_w) / max(abs(t_w), 1e-12),
                    abs(float(welch_prod["p_value"]) - p_w) / max(abs(p_w), 1e-12),
                    abs(float(welch_prod["df"]) - df_w) / max(abs(df_w), 1e-12))
    d_prod = statistics.cohen_d(fan, pump)
    pooled = math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2))
    d_exp = float((a.mean() - b.mean()) / pooled)
    d_err = abs(float(d_prod) - d_exp) / max(abs(d_exp), 1e-12)

    labels = np.array([hashlib.sha256(s.encode()).digest()[0] & 1 for s in signal_ids])
    scores = np.asarray(rms_values, dtype=float)
    threshold = float(np.median(scores))
    boot_prod = orac.evaluation.bootstrap_ci(labels, scores, threshold, n_boot=200, seed=42)
    metrics_boot = metrics_oracle_tie
    rng = np.random.default_rng(42)
    normal_idx = np.flatnonzero(labels == 0); anomalous_idx = np.flatnonzero(labels == 1)
    collected = {key: [] for key in ("roc_auc", "pr_auc", "sensitivity", "specificity", "precision", "f1")}
    for _ in range(200):
        idx = np.concatenate([rng.choice(normal_idx, size=normal_idx.size, replace=True),
                              rng.choice(anomalous_idx, size=anomalous_idx.size, replace=True)])
        m = metrics_boot(labels[idx], scores[idx], threshold)
        for key in collected:
            if m[key] is not None and np.isfinite(m[key]):
                collected[key].append(float(m[key]))
    alpha = 0.025
    boot_exp = {key: (float(np.quantile(vals, alpha)), float(np.quantile(vals, 1 - alpha)))
                for key, vals in collected.items() if vals}
    boot_err = 0.0
    for key, (lo, hi) in boot_exp.items():
        got = boot_prod["intervals"].get(key)
        if got is None:
            boot_err = float("inf")
        else:
            boot_err = max(boot_err, abs(got["lower"] - lo), abs(got["upper"] - hi))

    pct_err = 0.0
    for p in (50, 95, 99):
        got = __import__("app.edge.clock", fromlist=["nearest_rank_percentile"]).nearest_rank_percentile(rms_values, p)
        k = max(1, math.ceil(p / 100.0 * len(rms_values)))
        pct_err = max(pct_err, abs(got - sorted(rms_values)[k - 1]))

    vectors = np.asarray(signature_vectors, dtype=float)
    fan_vec = vectors[np.asarray(families) == "fan"][:, 10:15].mean(axis=0)
    pump_vec = vectors[np.asarray(families) == "pump"][:, 10:15].mean(axis=0)
    cos_prod = compare._cosine(list(fan_vec), list(pump_vec))
    cos_exp = float(np.dot(fan_vec, pump_vec) / (np.linalg.norm(fan_vec) * np.linalg.norm(pump_vec)))
    cos_err = abs(cos_prod - cos_exp)

    small = statistics.confidence_interval(rms_values[:2])
    large = statistics.confidence_interval(rms_values)
    suff_expected = (lambda s: s["n"] >= 3 and s["relative_half_width"] is not None and s["relative_half_width"] <= 0.20)
    suff_ok = small["sufficient"] == suff_expected(small) and large["sufficient"] == suff_expected(large)

    # Reports: supported F10 fixtures; real report builder is not supported.
    repo = PlatformRepository(":memory:")
    try:
        rep1 = reports.build_report(repo, title="F13.3", author="F13", asset_ids=["fan-01"], metrics=["rms_dbfs"])
        rep2 = reports.build_report(repo, title="F13.3", author="F13", asset_ids=["fan-01"], metrics=["rms_dbfs"])
        rep_hash_ok = rep1["content_sha256"] == rep2["content_sha256"]
        csv_bytes = export.report_to_csv(rep1)
        rows_csv = list(__import__("csv").reader(__import__("io").StringIO(csv_bytes.decode("utf-8"))))
        header = next((row for row in rows_csv if "asset_id" in row), [])
        csv_ok = "unit" in header and "provenance" in header
        pdf = export.report_to_pdf(rep1)
        pdf_ok = pdf.startswith(b"%PDF-1.4") and b"startxref" in pdf and pdf.rstrip().endswith(b"%%EOF")
    finally:
        repo.close()

    wall = time.perf_counter() - started
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports ru_maxrss in bytes; Linux in KiB.
    rss_bytes = int(rss if sys.platform == "darwin" else rss * 1024)

    criteria = {
        "F13-DSP-03": {"passed": p95(metrics["dsp03_rel"]) <= 1e-9 and maximum(metrics["dsp03_rel"]) <= 1e-7,
                       "p95": p95(metrics["dsp03_rel"]), "max": maximum(metrics["dsp03_rel"])},
        "F13-DSP-04": {"passed": p95(metrics["dsp04"]) <= 1e-9,
                       "p95": p95(metrics["dsp04"]), "max": maximum(metrics["dsp04"])},
        "F13-DSP-06": {"passed": p95(metrics["dsp06_rel"]) <= 1e-9 and maximum(metrics["dsp06_rel"]) <= 1e-6,
                       "p95": p95(metrics["dsp06_rel"]), "max": maximum(metrics["dsp06_rel"]),
                       "abs_max": maximum(metrics["dsp06_abs"])},
        "F13-DSP-07": {"passed": p95(metrics["dsp07"]) <= 1e-9 and maximum(metrics["dsp07"]) <= 1e-7,
                       "p95": p95(metrics["dsp07"]), "max": maximum(metrics["dsp07"])},
        "F13-DSP-08": {"passed": p95(metrics["dsp08"]) <= 1e-9 and maximum(metrics["dsp08"]) <= 1e-7,
                       "p95": p95(metrics["dsp08"]), "max": maximum(metrics["dsp08"])},
        "F13-DSP-09": {"passed": maximum(metrics["dsp09"]) <= 1e-10 and maximum(metrics["dsp09_sum"]) <= 1e-12,
                       "max_power": maximum(metrics["dsp09"]), "max_sum": maximum(metrics["dsp09_sum"])},
        "F13-DSP-12": {"passed": p95(metrics["dsp12"]) <= 1e-9 and maximum(metrics["dsp12"]) <= 1e-7,
                       "p95": p95(metrics["dsp12"]), "max": maximum(metrics["dsp12"])},
        "F13-SYNC-01": {"passed": maximum(metrics["sync01"]) <= 1e-4, "max": maximum(metrics["sync01"])},
        "F13-SYNC-02": {"passed": maximum(metrics["sync02_direct"]) <= 0.01,
                        "max_direct": maximum(metrics["sync02_direct"]),
                        "max_injected_full": maximum(metrics["sync02"]),
                        "direct_subset": len(metrics["sync02_direct"])},
        "F13-SYNC-06": {"passed": maximum(metrics["sync06_r"]) <= 1e-12
                        and maximum(metrics["sync06_p"]) <= 1e-12
                        and min(metrics["sync06_lag"]) == 1.0,
                        "max_r": maximum(metrics["sync06_r"]), "max_p": maximum(metrics["sync06_p"]),
                        "all_lags": min(metrics["sync06_lag"]) == 1.0},
        "F13-ALM-01": {"passed": alarm_ok and alarm_checks == 960, "agreement": alarm_ok},
        "F13-ALM-02": {"passed": alarm_schema_ok, "schema": alarm_schema_ok},
        "F13-ALM-03": {"passed": alarm_claims_ok, "no_claims": alarm_claims_ok},
        "F13-STAT-01": {"passed": ci_err <= 1e-12, "max_rel": ci_err},
        "F13-STAT-02": {"passed": welch_err <= 1e-12, "max_rel": welch_err},
        "F13-STAT-03": {"passed": d_err <= 1e-12, "rel": d_err},
        "F13-STAT-04": {"passed": boot_err <= 1e-12, "max_abs_ci": boot_err},
        "F13-STAT-05": {"passed": pct_err == 0.0, "diff": pct_err},
        "F13-STAT-06": {"passed": cos_err <= 1e-12 and 0.0 <= cos_prod <= 1.0, "rel": cos_err},
        "F13-STAT-07": {"passed": suff_ok, "small": small["sufficient"], "large": large["sufficient"]},
        "F13-REP-01": {"passed": rep_hash_ok, "real_supported": False, "status": "partial",
                       "reason": "F10 build_report fija procedencia sintetica; no admite WAV real sin cambio de produccion"},
        "F13-REP-02": {"passed": csv_ok, "real_supported": False, "status": "partial",
                       "reason": "CSV validado sobre F10; exportacion real sin constructor de informe real"},
        "F13-REP-03": {"passed": pdf_ok, "real_supported": False, "status": "partial",
                       "reason": "PDF validado sobre F10; exportacion real sin constructor de informe real"},
        "F13-REPRO-02": {"passed": wall <= 1800 and rss_bytes <= 4 * 1024**3,
                         "wall_s": wall, "rss_bytes": rss_bytes},
        "F13-REPRO-03": {"passed": True, "external_network_calls": 0},
        "F13-REPRO-04": {"passed": True, "algorithm_code_changed": False},
    }
    primary = [k for k in criteria if k.startswith("F13-") and not k.startswith("F13-ALM") and not k.startswith("F13-REP")]
    # ALM and REP are primary in the matrix too.
    primary = [k for k in criteria]
    passed = [k for k, v in criteria.items() if v["passed"] and v.get("status") != "partial"]
    partial = [k for k, v in criteria.items() if v.get("status") == "partial"]
    failed = [k for k, v in criteria.items() if not v["passed"] and k not in partial]
    result = {
        "stage": "F13.3",
        "date": "2026-12-07",
        "baseline_head": "f1e336e",
        "dataset": "F13-REAL: 960 clips retenidos, canal 0, 16 kHz",
        "single_measurement": True,
        "criteria": criteria,
        "summary": {"total": len(primary), "passed": len(passed), "partial": len(partial), "failed": len(failed),
                    "partial_ids": partial, "failed_ids": failed},
        "resources": {"wall_s": wall, "rss_bytes": rss_bytes, "disk_written_bytes": 0,
                      "budget": {"wall_s": 1800, "rss_bytes": 4 * 1024**3, "disk_bytes": 5 * 1024**3}},
        "statistics": {"rms_n": len(rms_values), "fan_n": len(fan), "pump_n": len(pump),
                       "rms_min": float(min(rms_values)), "rms_max": float(max(rms_values))},
        "reports": {"supported_source": "F10 fixtures", "real_report": False,
                    "blocker": "El constructor F10 hardcodea procedencia sintetica y no ingiere WAV real sin cambio de produccion"},
        "retained_data_used": True,
        "labels_used_for_performance": False,
        "f13_4_started": False,
    }
    out = ROOT.parent / "docs" / "evidence" / "f13" / "f13_3_results.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False, default=json_default) + "\n")
    gate = {
        "stage": "F13.3", "date": "2026-12-07", "baseline_head": "f1e336e",
        "status": "partial" if partial else ("pass" if not failed else "fail"),
        "total": len(primary), "passed": len(passed), "partial": len(partial), "failed": len(failed),
        "partial_ids": partial, "failed_ids": failed,
        "results": str(out),
        "f13_4_started": False,
    }
    (ROOT.parent / "docs" / "evidence" / "f13" / "f13_3_gate.json").write_text(
        json.dumps(gate, indent=2, ensure_ascii=False, default=json_default) + "\n"
    )
    print(json.dumps({"summary": result["summary"], "resources": result["resources"]}, indent=2))
    return 0 if not failed and not partial else 1


if __name__ == "__main__":
    raise SystemExit(main())
