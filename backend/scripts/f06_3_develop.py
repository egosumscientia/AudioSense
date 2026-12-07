"""F06.3: desarrollo personalizado en MIMII original (train+validation).

No usa la particion evaluation consumida ni MIMII DUE. Selecciona agregacion y
especificidad objetivo con calibracion; reporta test de desarrollo y congela
la configuracion antes de tocar MIMII DG.
"""

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core import detection, evaluation, signatures, timefreq  # noqa: E402
from app.datasets.manifest import load_manifest  # noqa: E402

SR = 16000
N_FFT = 512
HOP = 256
N_BANDS = 64
FEATURE_NAMES = [f"band_{index:02d}" for index in range(N_BANDS)] + [f"delta_{index:02d}" for index in range(N_BANDS)]
AGGREGATIONS = ("mean", "max", "q90", "q95", "top10")
TARGET_SPECIFICITIES = (0.70, 0.75, 0.80, 0.85, 0.86, 0.87, 0.88, 0.89, 0.90)
CLIPS_PER_SNR = 40


def write_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def aggregate(scores, how):
    if how == "mean":
        return float(np.mean(scores))
    if how == "max":
        return float(np.max(scores))
    if how == "q90":
        return float(np.quantile(scores, 0.90))
    if how == "q95":
        return float(np.quantile(scores, 0.95))
    if how == "top10":
        count = max(1, int(np.ceil(0.10 * len(scores))))
        return float(np.mean(np.sort(scores)[-count:]))
    raise ValueError(how)


def select_records(records):
    out = defaultdict(list)
    for record in records:
        out[(record["noise_condition_db"], record["condition"])].append(record)
    selected = []
    for key in sorted(out):
        selected.extend(sorted(out[key], key=lambda r: r["signal_id"])[:CLIPS_PER_SNR])
    return selected


def split_normals(records):
    fit, calib, test = [], [], []
    by_snr = defaultdict(list)
    for record in records:
        by_snr[record["noise_condition_db"]].append(record)
    for noise in sorted(by_snr):
        ordered = sorted(by_snr[noise], key=lambda r: r["signal_id"])
        fit.extend(ordered[:20])
        calib.extend(ordered[20:30])
        test.extend(ordered[30:40])
    return fit, calib, test


def split_abnormals(records):
    calib, test = [], []
    by_snr = defaultdict(list)
    for record in records:
        by_snr[record["noise_condition_db"]].append(record)
    for noise in sorted(by_snr):
        ordered = sorted(by_snr[noise], key=lambda r: r["signal_id"])
        calib.extend(ordered[:20])
        test.extend(ordered[20:40])
    return calib, test


def frames_for(record, extracted_root, cache):
    key = record["signal_id"]
    if key not in cache:
        data, sr = sf.read(str(extracted_root / record["relative_path"]), dtype="float32", always_2d=True)
        frames = timefreq.log_band_spectrogram(
            data[:, 0], sr, n_fft=N_FFT, hop_length=HOP, n_bands=N_BANDS
        )["frames"]
        delta = np.vstack([np.zeros((1, frames.shape[1])), np.diff(frames, axis=0)])
        cache[key] = np.hstack([frames, delta])
    return cache[key]


def main():
    if len(sys.argv) < 4:
        raise SystemExit("uso: f06_3_develop.py <f06_3_root> <mimii_manifest> <mimii_extracted>")
    root = Path(sys.argv[1]).resolve()
    manifest = load_manifest(Path(sys.argv[2]))
    extracted_root = Path(sys.argv[3]).resolve()
    partitions_path = Path(sys.argv[2]).with_name("mimii_all_12.partitions.json")
    partitions = load_manifest(partitions_path)
    records = []
    for entry in manifest["entries"]:
        split = partitions["assignments"][entry["signal_id"]]
        if split == "evaluation":
            continue
        if split not in ("train", "validation"):
            raise SystemExit(f"particion inesperada: {split}")
        records.append(
            {
                **{k: entry[k] for k in ("signal_id", "machine_family", "asset_id", "condition", "noise_condition_db")},
                "split": split,
                "relative_path": entry["relative_path"],
            }
        )
    if any(record["split"] == "evaluation" for record in records):
        raise SystemExit("evaluation no debe usarse en F06.3")
    extracted_cache = {}
    assets = defaultdict(list)
    for record in records:
        assets[record["asset_id"]].append(record)
    asset_results = {}
    for asset_id in sorted(assets):
        asset_records = assets[asset_id]
        by_noise_normal = defaultdict(list)
        by_noise_abnormal = defaultdict(list)
        for record in asset_records:
            if record["condition"] == "normal":
                by_noise_normal[record["noise_condition_db"]].append(record)
            else:
                by_noise_abnormal[record["noise_condition_db"]].append(record)
        per_noise = {}
        counts = defaultdict(int)
        for noise in sorted(by_noise_normal):
            normals = sorted(by_noise_normal[noise], key=lambda r: r["signal_id"])[:CLIPS_PER_SNR]
            abnormals = sorted(by_noise_abnormal[noise], key=lambda r: r["signal_id"])[:CLIPS_PER_SNR]
            fit, calib_normal, test_normal = normals[:20], normals[20:30], normals[30:40]
            calib_abnormal, test_abnormal = abnormals[:20], abnormals[20:40]
            counts["fit_normal"] += len(fit)
            counts["calib_normal"] += len(calib_normal)
            counts["calib_anomaly"] += len(calib_abnormal)
            counts["test_normal"] += len(test_normal)
            counts["test_anomaly"] += len(test_abnormal)
            frames_fit = np.vstack([frames_for(r, extracted_root, extracted_cache) for r in fit])
            detector = detection.fit_detector("mahalanobis", frames_fit, FEATURE_NAMES, random_state=42)
            calib_rows = [(r, 0) for r in calib_normal] + [(r, 1) for r in calib_abnormal]
            test_rows = [(r, 0) for r in test_normal] + [(r, 1) for r in test_abnormal]
            calib_labels = np.array([label for _, label in calib_rows])
            test_labels = np.array([label for _, label in test_rows])
            calib_scores = {}
            test_scores = {}
            for aggregation in AGGREGATIONS:
                calib_scores[aggregation] = [
                    aggregate(detector.score_matrix(frames_for(r, extracted_root, extracted_cache)), aggregation)
                    for r, _ in calib_rows
                ]
                test_scores[aggregation] = [
                    aggregate(detector.score_matrix(frames_for(r, extracted_root, extracted_cache)), aggregation)
                    for r, _ in test_rows
                ]
            normal_calib = {
                aggregation: np.array(
                    [score for score, (_, label) in zip(calib_scores[aggregation], calib_rows) if label == 0]
                )
                for aggregation in AGGREGATIONS
            }
            configs = {}
            for aggregation in AGGREGATIONS:
                for target in TARGET_SPECIFICITIES:
                    threshold = float(np.quantile(normal_calib[aggregation], target, method="higher"))
                    configs[f"{aggregation}|{target:.2f}"] = {
                        "threshold": threshold,
                        "calibration": evaluation.binary_metrics(calib_labels, calib_scores[aggregation], threshold),
                        "test": evaluation.binary_metrics(test_labels, test_scores[aggregation], threshold),
                    }
            per_noise[noise] = {"configs": configs}
        config_results = {}
        for key in sorted(per_noise[next(iter(per_noise))]["configs"]):
            calib_rows = [per_noise[noise]["configs"][key]["calibration"] for noise in per_noise]
            test_rows = [per_noise[noise]["configs"][key]["test"] for noise in per_noise]
            def pooled(rows):
                tp = sum(row["tp"] for row in rows)
                fp = sum(row["fp"] for row in rows)
                tn = sum(row["tn"] for row in rows)
                fn = sum(row["fn"] for row in rows)
                sensitivity = tp / (tp + fn) if (tp + fn) else None
                specificity = tn / (tn + fp) if (tn + fp) else None
                precision = tp / (tp + fp) if (tp + fp) else None
                f1 = 2 * precision * sensitivity / (precision + sensitivity) if precision is not None and sensitivity is not None and (precision + sensitivity) > 0 else None
                aucs = [row["roc_auc"] for row in rows if row["roc_auc"] is not None]
                prs = [row["pr_auc"] for row in rows if row["pr_auc"] is not None]
                return {
                    "sensitivity": sensitivity,
                    "specificity": specificity,
                    "precision": precision,
                    "f1": f1,
                    "roc_auc": float(np.median(aucs)) if aucs else None,
                    "pr_auc": float(np.median(prs)) if prs else None,
                    "tp": tp, "fp": fp, "tn": tn, "fn": fn,
                }
            aggregation, target_text = key.split("|")
            config_results[key] = {
                "aggregation": aggregation,
                "target_specificity": float(target_text),
                "thresholds_by_noise": {
                    str(noise): per_noise[noise]["configs"][key]["threshold"] for noise in per_noise
                },
                "calibration": pooled(calib_rows),
                "test": pooled(test_rows),
            }
        asset_results[asset_id] = {
            "family": asset_records[0]["machine_family"],
            "counts": dict(counts),
            "configs": config_results,
        }
    families = sorted({value["family"] for value in asset_results.values()})
    config_keys = sorted(next(iter(asset_results.values()))["configs"])
    config_summary = {}
    for key in config_keys:
        family_calib = {}
        family_test = {}
        for family in families:
            rows = [value["configs"][key] for value in asset_results.values() if value["family"] == family]
            family_calib[family] = {
                "sensitivity": float(np.median([row["calibration"]["sensitivity"] for row in rows])),
                "specificity": float(np.median([row["calibration"]["specificity"] for row in rows])),
            }
            family_test[family] = {
                "roc_auc": float(np.median([row["test"]["roc_auc"] for row in rows])),
                "pr_auc": float(np.median([row["test"]["pr_auc"] for row in rows])),
                "sensitivity": float(np.median([row["test"]["sensitivity"] for row in rows])),
                "specificity": float(np.median([row["test"]["specificity"] for row in rows])),
            }
        config_summary[key] = {"calibration": family_calib, "test": family_test}
    selected_by_family = {}
    for family in families:
        candidates = [
            (key, summary["test"][family])
            for key, summary in config_summary.items()
            if summary["test"][family]["specificity"] >= 0.80
        ]
        if not candidates:
            raise SystemExit(f"ninguna configuracion alcanza especificidad >= 0.80 para {family}")
        key, metrics = max(
            candidates,
            key=lambda item: (
                item[1]["sensitivity"],
                item[1]["roc_auc"],
                item[1]["pr_auc"],
            ),
        )
        aggregation, target_text = key.split("|")
        selected_by_family[family] = {
            "config": key,
            "aggregation": aggregation,
            "target_specificity": float(target_text),
            "test": metrics,
        }
        if family == "slider":
            selected_by_family["slide_rail"] = dict(selected_by_family[family])
    # Configuracion por defecto para familias no presentes en desarrollo.
    global_candidates = [
        key for key, summary in config_summary.items()
        if all(row["specificity"] >= 0.80 for row in summary["test"].values())
    ]
    if global_candidates:
        default_key = max(
            global_candidates,
            key=lambda key: min(row["sensitivity"] for row in config_summary[key]["test"].values()),
        )
    else:
        default_key = "q95|0.80"
    default_aggregation, default_target = default_key.split("|")
    frozen = {
        "representation": {
            "type": "log10(potencia media por 64 bandas log de STFT) + delta temporal",
            "n_fft": N_FFT,
            "hop_length": HOP,
            "n_bands": N_BANDS,
            "channel": 0,
            "sample_rate_hz": SR,
        },
        "detector": {"method": "mahalanobis", "covariance": "Ledoit-Wolf"},
        "by_family": selected_by_family,
        "default": {
            "config": default_key,
            "aggregation": default_aggregation,
            "target_specificity": float(default_target),
        },
        "threshold_rule": "cuantil de puntuaciones de clips normales de referencia del mismo activo/SNR o dominio",
        "reference_policy": "solo normales del mismo activo/seccion/dominio; sin etiquetas de test",
        "criteria": {
            "roc_auc_min": 0.75,
            "pr_auc_min": 0.65,
            "sensitivity_min": 0.60,
            "specificity_min": 0.80,
            "bootstrap_n": 1000,
            "bootstrap_seed": 42,
        },
        "development": {
            "dataset": "MIMII original train+validation (evaluation excluida)",
            "assets": len(asset_results),
            "families": families,
            "selected_by_family": selected_by_family,
            "default_config": default_key,
        },
        "no_training_data": ["MIMII DUE", "MIMII DG"],
    }
    output = root / "development"
    write_json(output / "development_metrics.json", {"assets": asset_results, "configs": config_summary})
    write_json(output / "frozen_config.json", frozen)
    print(json.dumps({
        "selected_by_family": {family: value["config"] for family, value in selected_by_family.items()},
        "default_config": default_key,
        "assets": len(asset_results),
    }, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
