"""Validacion F05 con MIMII real: solo particion train, sin tocar evaluation."""

import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import soundfile as sf

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core import envelope, features_advanced, filters, spectral  # noqa: E402
from app.datasets.config import data_root  # noqa: E402
from app.datasets.manifest import load_manifest, sha256_file  # noqa: E402

BANDS = [(0.0, 500.0), (500.0, 1000.0), (1000.0, 2000.0), (2000.0, 4000.0), (4000.0, 8000.0)]


def main():
    root = data_root()
    manifests = root / "mimii" / "manifests"
    manifest = load_manifest(manifests / "mimii_all_12.json")
    partitions = load_manifest(manifests / "mimii_all_12.partitions.json")
    assignments = partitions["assignments"]
    selected = {}
    for entry in manifest["entries"]:
        split = assignments.get(entry["signal_id"])
        if split != "train":
            continue
        key = (
            entry["machine_family"],
            entry["noise_condition_db"],
            entry["condition"],
        )
        selected.setdefault(key, entry)
    entries = [selected[key] for key in sorted(selected)]
    if len(entries) != 24:
        raise SystemExit(f"se esperaban 24 muestras train, se obtuvieron {len(entries)}")
    if any(assignments[e["signal_id"]] != "train" for e in entries):
        raise SystemExit("seleccion fuera de train")

    results = []
    timings = []
    for entry in entries:
        start = time.perf_counter()
        path = root / "mimii" / "extracted" / entry["relative_path"]
        digest = sha256_file(path)
        if digest != entry["sha256"]:
            raise SystemExit(f"SHA-256 no coincide: {entry['signal_id']}")
        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
        if int(sr) != int(entry["sample_rate_hz"]) or data.shape[1] != entry["channels"]:
            raise SystemExit(f"metadatos de audio inconsistentes: {entry['signal_id']}")
        channel_results = features_advanced.analyze_channels(
            data, sr, channels=entry["channels"], window="hann", bands_hz=BANDS
        )
        channel0 = np.asarray(data[:, 0], dtype=float)
        filtered = filters.apply_filter(channel0, sr, "bandpass", (500.0, 2000.0), order=4)
        welch = spectral.welch_psd(channel0, sr, nperseg=1024, noverlap=512)
        stft = spectral.stft_spectrogram(channel0, sr, nperseg=512, noverlap=256)
        env = envelope.envelope(channel0)
        elapsed_ms = 1000.0 * (time.perf_counter() - start)
        timings.append(elapsed_ms)
        results.append(
            {
                "signal_id": entry["signal_id"],
                "machine_family": entry["machine_family"],
                "noise_condition_db": entry["noise_condition_db"],
                "condition": entry["condition"],
                "partition": "train",
                "sample_rate_hz": sr,
                "channels": int(data.shape[1]),
                "duration_s": float(data.shape[0] / sr),
                "sha256_verified": True,
                "channels_analysis": [
                    {
                        "channel_index": item["channel_index"],
                        "rms_amplitude": item["time"]["rms_amplitude"],
                        "crest_factor": item["time"]["crest_factor"],
                        "kurtosis_excess": item["time"]["kurtosis_excess"],
                        "dominant_hz": item["spectral"]["dominant_hz"],
                        "centroid_hz": item["spectral"]["centroid_hz"],
                        "flatness": item["spectral"]["flatness"],
                        "band_power": [band["power"] for band in item["bands"]],
                    }
                    for item in channel_results
                ],
                "filter_500_2000": {
                    "zero_phase": filtered.zero_phase,
                    "rms_before": float(np.sqrt(np.mean(channel0**2))),
                    "rms_after": float(np.sqrt(np.mean(filtered.y**2))),
                },
                "welch_peak_hz": float(welch["freqs_hz"][int(np.argmax(welch["psd"]))]),
                "welch_resolution_hz": welch["resolution_hz"],
                "stft_shape": list(stft.power.shape),
                "stft_resolution_hz": stft.resolution_hz,
                "stft_time_resolution_s": stft.time_resolution_s,
                "envelope_mean": float(np.mean(env)),
                "envelope_std": float(np.std(env)),
                "processing_ms": elapsed_ms,
            }
        )

    consumed = sum(len(item["channels_analysis"]) for item in results)
    finite = True
    for item in results:
        for channel in item["channels_analysis"]:
            for key in (
                "rms_amplitude",
                "crest_factor",
                "kurtosis_excess",
                "dominant_hz",
                "centroid_hz",
                "flatness",
            ):
                finite = finite and bool(np.isfinite(channel[key]))
            finite = finite and all(np.isfinite(channel["band_power"]))
        finite = finite and bool(np.isfinite(item["filter_500_2000"]["rms_before"]))
        finite = finite and bool(np.isfinite(item["filter_500_2000"]["rms_after"]))
        for key in ("welch_peak_hz", "envelope_mean", "envelope_std"):
            finite = finite and bool(np.isfinite(item[key]))
    summary = {
        "selection": "una muestra por familia x SNR x condicion en la particion train",
        "partition_used": "train",
        "evaluation_entries_used": 0,
        "files": len(results),
        "channel_analyses": consumed,
        "families": sorted({item["machine_family"] for item in results}),
        "noise_conditions_db": sorted({item["noise_condition_db"] for item in results}),
        "conditions": dict(Counter(item["condition"] for item in results)),
        "all_finite": bool(finite),
        "all_sha256_verified": all(item["sha256_verified"] for item in results),
        "zero_phase_filters": sum(
            1 for item in results if item["filter_500_2000"]["zero_phase"]
        ),
        "stft_shapes": sorted({tuple(item["stft_shape"]) for item in results}),
        "processing_ms_total": round(float(np.sum(timings)), 3),
        "processing_ms_mean": round(float(np.mean(timings)), 3),
        "processing_ms_max": round(float(np.max(timings)), 3),
    }
    output = {"summary": summary, "results": results}
    out_path = root / "mimii" / "experiments" / "f05_dsp_validation.json"
    out_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
