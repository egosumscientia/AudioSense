"""F06: firmas, seleccion en validacion y evaluacion retenida MIMII."""

import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core import detection, evaluation, signatures, synthetic  # noqa: E402
from app.datasets.config import data_root  # noqa: E402
from app.datasets.manifest import load_manifest  # noqa: E402

SR = 16000
FEATURE_CACHE_VERSION = signatures.SIGNATURE_VERSION
METHODS = list(detection.DETECTION_METHODS)
CRITERIA = {
    "target_specificity": 0.90,
    "roc_auc_min": 0.75,
    "pr_auc_min": 0.65,
    "sensitivity_min": 0.60,
    "specificity_min": 0.80,
    "brier_max": 0.25,
    "ece_max": 0.10,
    "bootstrap_n": 1000,
    "bootstrap_seed": 42,
}


def write_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def load_feature_cache(path: Path):
    if path.is_file():
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("signature_version") == FEATURE_CACHE_VERSION:
            return payload["features"], payload.get("hashes", {})
    return {}, {}


def extract_features(entries, root: Path):
    cache_path = root / "mimii" / "experiments" / "f06_features.json"
    features, hashes = load_feature_cache(cache_path)
    started = time.perf_counter()
    extracted = 0
    for index, entry in enumerate(entries, start=1):
        signal_id = entry["signal_id"]
        if signal_id in features and hashes.get(signal_id) == entry["sha256"]:
            continue
        path = root / "mimii" / "extracted" / entry["relative_path"]
        if not path.is_file():
            raise SystemExit(f"archivo ausente: {signal_id}")
        # La integridad SHA-256/audio ya fue verificada al importar F06
        # (import_summary.json); no se repite el hash de 9,6 GB.
        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
        if int(sr) != int(entry["sample_rate_hz"]):
            raise SystemExit(f"frecuencia inconsistente: {signal_id}")
        result = signatures.extract_signature(data[:, 0], sr)
        features[signal_id] = result["features"]
        hashes[signal_id] = entry["sha256"]
        extracted += 1
        if index % 400 == 0:
            print(json.dumps({"features_extracted": index}), flush=True)
    elapsed = time.perf_counter() - started
    write_json(
        cache_path,
        {
            "signature_version": FEATURE_CACHE_VERSION,
            "channels_used": "channel 0 explicit",
            "features": features,
            "hashes": hashes,
        },
    )
    return features, {
        "feature_extraction_s": round(elapsed, 3),
        "new_signals": extracted,
        "cached_signals": len(features) - extracted,
    }


def arrays(records, features, names=signatures.FEATURE_NAMES):
    X = signatures.feature_matrix(records, features, names)
    labels = np.asarray([1 if r["condition"] == "abnormal" else 0 for r in records])
    return X, labels


def evaluate_detector(detector, X, labels, *, bootstrap_n, seed):
    scores = detector.score_matrix(X)
    probabilities = (
        [detector.probability(score) for score in scores]
        if detector.calibration
        else None
    )
    metrics = evaluation.binary_metrics(
        labels, scores, detector.threshold, probabilities=probabilities
    )
    ci = evaluation.bootstrap_ci(
        labels,
        scores,
        detector.threshold,
        probabilities=probabilities,
        n_boot=bootstrap_n,
        seed=seed,
    )
    return metrics, ci, scores, probabilities


def select_method(validation_results):
    ordered = sorted(
        validation_results.items(),
        key=lambda item: (
            -(item[1]["pr_auc"] if item[1]["pr_auc"] is not None else -1.0),
            -(item[1]["roc_auc"] if item[1]["roc_auc"] is not None else -1.0),
            0 if item[0] == "mahalanobis" else 1,
        ),
    )
    return ordered[0][0]


def family_pipeline(records, features, family):
    names = signatures.FEATURE_NAMES
    train = [r for r in records if r["machine_family"] == family and r["split"] == "train" and r["condition"] == "normal"]
    validation = [r for r in records if r["machine_family"] == family and r["split"] == "validation"]
    test = [r for r in records if r["machine_family"] == family and r["split"] == "evaluation"]
    if not train or not validation or not test:
        raise SystemExit(f"particiones insuficientes para {family}")
    X_train, _ = arrays(train, features)
    X_val, y_val = arrays(validation, features)
    X_test, y_test = arrays(test, features)

    detectors = {}
    validation_results = {}
    for method in METHODS:
        detector = detection.fit_detector(
            method, X_train, list(names), random_state=42
        )
        val_metrics = detection.validation_scores(detector, X_val, y_val)["metrics"]
        validation_results[method] = val_metrics
        detectors[method] = detector
    selected = select_method(validation_results)
    selected_detector = detectors[selected]
    threshold_info = detection.calibrate_threshold(
        selected_detector, X_val, y_val,
        target_specificity=CRITERIA["target_specificity"],
    )
    calibration = detection.fit_probability_calibration(selected_detector, X_val, y_val)

    method_results = {}
    for method, detector in detectors.items():
        if method != selected:
            detection.calibrate_threshold(
                detector, X_val, y_val,
                target_specificity=CRITERIA["target_specificity"],
            )
            detection.fit_probability_calibration(detector, X_val, y_val)
        metrics, ci, _, _ = evaluate_detector(
            detector, X_test, y_test,
            bootstrap_n=CRITERIA["bootstrap_n"],
            seed=CRITERIA["bootstrap_seed"],
        )
        method_results[method] = {
            "validation": validation_results[method],
            "threshold": detector.threshold,
            "calibration": detector.calibration,
            "evaluation": metrics,
            "bootstrap_ci": ci,
        }

    selected_result = method_results[selected]
    metrics = selected_result["evaluation"]
    calibration_metrics = metrics.get("calibration") or {}
    criteria = {
        "roc_auc_ok": metrics["roc_auc"] is not None and metrics["roc_auc"] >= CRITERIA["roc_auc_min"],
        "pr_auc_ok": metrics["pr_auc"] is not None and metrics["pr_auc"] >= CRITERIA["pr_auc_min"],
        "sensitivity_ok": metrics["sensitivity"] is not None and metrics["sensitivity"] >= CRITERIA["sensitivity_min"],
        "specificity_ok": metrics["specificity"] is not None and metrics["specificity"] >= CRITERIA["specificity_min"],
        "brier_ok": metrics["brier_score"] is not None and metrics["brier_score"] <= CRITERIA["brier_max"],
        "ece_ok": calibration_metrics.get("ece") is not None and calibration_metrics.get("ece") <= CRITERIA["ece_max"],
    }
    criteria["detection_met"] = all(
        criteria[key] for key in ("roc_auc_ok", "pr_auc_ok", "sensitivity_ok", "specificity_ok")
    )
    criteria["calibration_met"] = bool(criteria["brier_ok"] and criteria["ece_ok"])

    per_snr = {}
    for noise in sorted({r["noise_condition_db"] for r in test}):
        subset = [r for r in test if r["noise_condition_db"] == noise]
        X_sub, y_sub = arrays(subset, features)
        metrics_sub, ci_sub, _, _ = evaluate_detector(
            selected_detector, X_sub, y_sub,
            bootstrap_n=CRITERIA["bootstrap_n"],
            seed=CRITERIA["bootstrap_seed"],
        )
        per_snr[f"{noise:g} dB"] = {
            "n": len(subset),
            "metrics": metrics_sub,
            "bootstrap_ci": ci_sub,
        }

    return {
        "family": family,
        "counts": {
            "train_normal": len(train),
            "validation": len(validation),
            "validation_normal": int(np.sum(y_val == 0)),
            "validation_anomalous": int(np.sum(y_val == 1)),
            "evaluation": len(test),
            "evaluation_normal": int(np.sum(y_test == 0)),
            "evaluation_anomalous": int(np.sum(y_test == 1)),
        },
        "selected_method": selected,
        "selection_basis": "PR-AUC de validacion; desempate ROC-AUC; desempate Mahalanobis",
        "validation": validation_results,
        "threshold": threshold_info,
        "calibration": calibration,
        "evaluation": metrics,
        "bootstrap_ci": selected_result["bootstrap_ci"],
        "per_snr": per_snr,
        "criteria": criteria,
        "methods_evaluated": method_results,
    }


def synthetic_pipeline():
    rng = np.random.default_rng(2026)
    def normal():
        f0 = float(rng.uniform(150.0, 2500.0))
        amp = float(rng.uniform(0.2, 0.8))
        y = synthetic.tone(f0, amp, 1.0, SR)
        y += synthetic.harmonics(
            f0, [amp * float(rng.uniform(0.0, 0.2)), amp * float(rng.uniform(0.0, 0.1))], 1.0, SR
        )
        y += synthetic.white_noise(1.0, SR, rms=float(rng.uniform(0.005, 0.03)), seed=int(rng.integers(0, 1_000_000)))
        return y
    def anomaly():
        kind = int(rng.integers(0, 4))
        if kind == 0:
            return synthetic.impulse_train(float(rng.uniform(50.0, 300.0)), float(rng.uniform(0.3, 1.0)), 1.0, SR)
        if kind == 1:
            return synthetic.damped_resonance(float(rng.uniform(300.0, 6000.0)), float(rng.uniform(2.0, 30.0)), float(rng.uniform(0.3, 1.0)), 1.0, SR)
        if kind == 2:
            return synthetic.am_modulated(float(rng.uniform(500.0, 4000.0)), float(rng.uniform(20.0, 200.0)), float(rng.uniform(0.5, 1.0)), float(rng.uniform(0.3, 0.9)), 1.0, SR)
        return synthetic.white_noise(1.0, SR, rms=float(rng.uniform(0.2, 0.6)), seed=int(rng.integers(0, 1_000_000))) + synthetic.tone(float(rng.uniform(200.0, 3000.0)), 0.2, 1.0, SR)

    def extract_many(signals):
        return [signatures.extract_signature(signal, SR)["features"] for signal in signals]

    train = extract_many([normal() for _ in range(300)])
    val_normal = extract_many([normal() for _ in range(150)])
    val_anomaly = extract_many([anomaly() for _ in range(150)])
    test_normal = extract_many([normal() for _ in range(150)])
    test_anomaly = extract_many([anomaly() for _ in range(150)])
    names = signatures.FEATURE_NAMES
    X_train = np.vstack([[row[name] for name in names] for row in train])
    X_val = np.vstack([[row[name] for name in names] for row in val_normal + val_anomaly])
    y_val = np.array([0] * len(val_normal) + [1] * len(val_anomaly))
    X_test = np.vstack([[row[name] for name in names] for row in test_normal + test_anomaly])
    y_test = np.array([0] * len(test_normal) + [1] * len(test_anomaly))
    detectors = {
        method: detection.fit_detector(method, X_train, list(names), random_state=42)
        for method in METHODS
    }
    validation_results = {
        method: detection.validation_scores(detector, X_val, y_val)["metrics"]
        for method, detector in detectors.items()
    }
    selected = select_method(validation_results)
    detector = detectors[selected]
    detection.calibrate_threshold(detector, X_val, y_val, target_specificity=CRITERIA["target_specificity"])
    detection.fit_probability_calibration(detector, X_val, y_val)
    metrics, ci, _, _ = evaluate_detector(
        detector, X_test, y_test,
        bootstrap_n=CRITERIA["bootstrap_n"],
        seed=CRITERIA["bootstrap_seed"],
    )
    return {
        "signals": {"train_normal": len(train), "validation": len(y_val), "evaluation": len(y_test)},
        "selected_method": selected,
        "validation": validation_results,
        "threshold": detector.threshold,
        "calibration": detector.calibration,
        "evaluation": metrics,
        "bootstrap_ci": ci,
        "generators": ["tono armonico + ruido", "impulsos", "resonancia amortiguada", "AM", "ruido de banda ancha"],
    }


def main():
    root = data_root()
    manifests = root / "mimii" / "manifests" / "f06"
    manifest = load_manifest(manifests / "mimii_all_12.json")
    partitions = load_manifest(manifests / "mimii_all_12.partitions.json")
    assignments = partitions["assignments"]
    records = []
    for entry in manifest["entries"]:
        records.append(
            {
                "signal_id": entry["signal_id"],
                "machine_family": entry["machine_family"],
                "asset_id": entry["asset_id"],
                "condition": entry["condition"],
                "noise_condition_db": entry["noise_condition_db"],
                "split": assignments[entry["signal_id"]],
                "sha256": entry["sha256"],
            }
        )
    features, feature_meta = extract_features(manifest["entries"], root)
    experiments = root / "mimii" / "experiments"
    experiments.mkdir(parents=True, exist_ok=True)

    families = sorted({record["machine_family"] for record in records})
    family_results = [
        family_pipeline(records, features, family) for family in families
    ]

    by_asset = signatures.summarize_signatures(
        records, features,
        group_fields=("machine_family", "asset_id", "condition", "noise_condition_db"),
    )
    by_family = signatures.summarize_signatures(
        records, features,
        group_fields=("machine_family", "condition", "noise_condition_db"),
    )
    split_counts = {
        split: dict(Counter(record["machine_family"] for record in records if record["split"] == split))
        for split in ("train", "validation", "evaluation")
    }
    dataset_summary = {
        "signals": len(records),
        "families": families,
        "assets": len({record["asset_id"] for record in records}),
        "conditions": dict(Counter(record["condition"] for record in records)),
        "noise_conditions_db": sorted({record["noise_condition_db"] for record in records}),
        "split_counts_by_family": split_counts,
        "partition_group_counts": partitions.get("group_counts"),
        "partition_stratify_by": partitions.get("stratify_by"),
        "signature_version": signatures.SIGNATURE_VERSION,
        "feature_names": signatures.FEATURE_NAMES,
        "channel_policy": "channel 0 explicit",
        "integrity_reference": "F06 import validation: verify_files + verify_audio",
        "criteria_preregistered": CRITERIA,
        "feature_extraction": feature_meta,
    }
    model_selection = {
        "criteria": CRITERIA,
        "families": {
            item["family"]: {
                "selected_method": item["selected_method"],
                "selection_basis": item["selection_basis"],
                "validation": item["validation"],
                "threshold": item["threshold"],
                "calibration": item["calibration"],
                "counts": item["counts"],
            }
            for item in family_results
        },
    }
    evaluation_metrics = {
        "criteria": CRITERIA,
        "families": {item["family"]: item for item in family_results},
        "families_meeting_detection": [
            item["family"] for item in family_results if item["criteria"]["detection_met"]
        ],
        "families_meeting_calibration": [
            item["family"] for item in family_results if item["criteria"]["calibration_met"]
        ],
    }
    synthetic_result = synthetic_pipeline()
    write_json(experiments / "f06_dataset_summary.json", dataset_summary)
    write_json(experiments / "f06_signatures.json", {"by_asset": by_asset, "by_family": by_family})
    write_json(experiments / "f06_model_selection.json", model_selection)
    write_json(experiments / "f06_evaluation_metrics.json", evaluation_metrics)
    write_json(experiments / "f06_synthetic_validation.json", synthetic_result)
    print(json.dumps({
        "signals": len(records),
        "families_meeting_detection": evaluation_metrics["families_meeting_detection"],
        "families_meeting_calibration": evaluation_metrics["families_meeting_calibration"],
        "synthetic_auc": synthetic_result["evaluation"]["roc_auc"],
        "synthetic_pr_auc": synthetic_result["evaluation"]["pr_auc"],
        "feature_meta": feature_meta,
    }, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
