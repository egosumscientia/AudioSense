"""F06.4: autoencoder oficial DCASE 2022, un unico experimento acotado.

Entrena solo con normales de MIMII original train+validation, en las mismas
particiones de test que F06.3. Excluye evaluation, MIMII DG y MIMII DUE.
"""

import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core import evaluation  # noqa: E402
from app.datasets.manifest import load_manifest  # noqa: E402
from app.reference import dcase_ae  # noqa: E402

SR = 16000
CLIPS_PER_SNR = 40
EPOCHS = 100
BATCH_SIZE = 512
LEARNING_RATE = 1e-3
SEED = 42
EARLY_STOPPING_PATIENCE = 5
TIME_BUDGET_SECONDS = 30 * 60


def write_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def selected_records(records):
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


def vectors_for(record, extracted_root):
    data, sr = sf.read(str(extracted_root / record["relative_path"]), dtype="float32", always_2d=True)
    return dcase_ae.log_mel_vectors(data[:, 0], sr)


def scores_per_file(model, arrays):
    if not arrays:
        return []
    lengths = [len(array) for array in arrays]
    concatenated = np.vstack(arrays)
    predicted = model.predict(concatenated, verbose=0)
    squared = np.mean(np.square(concatenated - predicted), axis=1)
    scores = []
    start = 0
    for length in lengths:
        scores.append(float(np.mean(squared[start : start + length])))
        start += length
    return scores


def main():
    if len(sys.argv) < 5:
        raise SystemExit(
            "uso: f06_4_ae.py <f06_4_root> <mimii_manifest> <mimii_extracted> <f06_3_frozen_config>"
        )
    root = Path(sys.argv[1]).resolve()
    manifest = load_manifest(Path(sys.argv[2]))
    extracted_root = Path(sys.argv[3]).resolve()
    frozen_f06_3 = json.loads(Path(sys.argv[4]).read_text(encoding="utf-8"))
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
        raise SystemExit("evaluation no debe usarse en F06.4")

    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
    import tensorflow as tf

    tf.keras.utils.set_random_seed(SEED)
    experiment_start = time.perf_counter()
    families = sorted({record["machine_family"] for record in records})
    results = {}
    models_dir = root / "models"
    results_dir = root / "results"
    models_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    for family in families:
        family_records = [record for record in records if record["machine_family"] == family]
        train_normal = []
        test_records = []
        assets = sorted({record["asset_id"] for record in family_records})
        for asset in assets:
            asset_records = [record for record in family_records if record["asset_id"] == asset]
            normals = selected_records([r for r in asset_records if r["condition"] == "normal"])
            abnormals = selected_records([r for r in asset_records if r["condition"] == "abnormal"])
            fit, calib, test_normal = split_normals(normals)
            _, test_abnormal = split_abnormals(abnormals)
            train_normal.extend(fit + calib)
            test_records.extend(test_normal + test_abnormal)
        train_arrays = [vectors_for(record, extracted_root) for record in train_normal]
        train_data = np.vstack(train_arrays)
        model = dcase_ae.build_autoencoder(train_data.shape[1], learning_rate=LEARNING_RATE, seed=SEED)
        callbacks = [
            tf.keras.callbacks.EarlyStopping(
                monitor="val_loss", patience=EARLY_STOPPING_PATIENCE,
                restore_best_weights=True, verbose=0,
            ),
        ]

        class Budget(tf.keras.callbacks.Callback):
            def on_epoch_end(self, epoch, logs=None):
                if time.perf_counter() - experiment_start > TIME_BUDGET_SECONDS:
                    self.model.stop_training = True
                    self.budget_exhausted = True

        budget_callback = Budget()
        callbacks.append(budget_callback)
        train_start = time.perf_counter()
        history = model.fit(
            train_data, train_data,
            epochs=EPOCHS, batch_size=BATCH_SIZE, shuffle=True,
            validation_split=0.1, verbose=0, callbacks=callbacks,
        )
        train_seconds = time.perf_counter() - train_start
        model_path = models_dir / f"dcase2022_ae_{family}.keras"
        model.save(model_path)
        gamma_scores = scores_per_file(model, train_arrays)
        gamma = dcase_ae.gamma_threshold(gamma_scores, 0.90)
        test_arrays = [vectors_for(record, extracted_root) for record in test_records]
        inference_start = time.perf_counter()
        test_scores = scores_per_file(model, test_arrays)
        inference_seconds = time.perf_counter() - inference_start
        labels = np.array([1 if record["condition"] == "abnormal" else 0 for record in test_records])
        metrics = evaluation.binary_metrics(labels, test_scores, gamma["threshold"])
        ci = evaluation.bootstrap_ci(labels, test_scores, gamma["threshold"], n_boot=1000, seed=SEED)
        criteria = {
            "roc_auc_ok": metrics["roc_auc"] is not None and metrics["roc_auc"] >= 0.75,
            "pr_auc_ok": metrics["pr_auc"] is not None and metrics["pr_auc"] >= 0.65,
            "sensitivity_ok": metrics["sensitivity"] is not None and metrics["sensitivity"] >= 0.60,
            "specificity_ok": metrics["specificity"] is not None and metrics["specificity"] >= 0.80,
        }
        criteria["met"] = all(criteria[key] for key in ("roc_auc_ok", "pr_auc_ok", "sensitivity_ok", "specificity_ok"))
        per_asset = {}
        for asset in assets:
            indices = [i for i, record in enumerate(test_records) if record["asset_id"] == asset]
            asset_labels = labels[indices]
            asset_scores = [test_scores[i] for i in indices]
            per_asset[asset] = evaluation.binary_metrics(asset_labels, asset_scores, gamma["threshold"])
        comparison = frozen_f06_3["by_family"].get(family)
        if family == "slider":
            comparison = frozen_f06_3["by_family"].get("slide_rail", comparison)
        results[family] = {
            "architecture": "DCASE2022_AE_4x128_8_4x128",
            "input_dim": int(train_data.shape[1]),
            "train_clips": len(train_normal),
            "test_clips": len(test_records),
            "train_samples": int(train_data.shape[0]),
            "epochs_run": len(history.history.get("loss", [])),
            "budget_exhausted": bool(getattr(budget_callback, "budget_exhausted", False)),
            "train_seconds": round(train_seconds, 3),
            "inference_seconds": round(inference_seconds, 3),
            "model_path": model_path.name,
            "gamma": gamma,
            "metrics": metrics,
            "bootstrap_ci": ci,
            "criteria": criteria,
            "per_asset": per_asset,
            "f06_3_comparison": comparison,
        }
        print(json.dumps({"family": family, "epochs": results[family]["epochs_run"], "metrics": {k: metrics[k] for k in ("roc_auc", "pr_auc", "sensitivity", "specificity")}}, sort_keys=True), flush=True)

    payload = {
        "protocol": {
            "model": "autoencoder oficial DCASE 2022",
            "features": "128 mel, 5 frames, log; canal 0 explicito",
            "training_data": "MIMII original train+validation normales; evaluation excluida",
            "excluded": ["MIMII evaluation", "MIMII DG", "MIMII DUE"],
            "epochs_max": EPOCHS,
            "batch_size": BATCH_SIZE,
            "learning_rate": LEARNING_RATE,
            "seed": SEED,
            "early_stopping_patience": EARLY_STOPPING_PATIENCE,
            "time_budget_seconds": TIME_BUDGET_SECONDS,
            "threshold": "gamma fit sobre scores por archivo de normales; cuantil 0.90",
        },
        "families": results,
        "families_meeting_criteria": sorted(f for f, r in results.items() if r["criteria"]["met"]),
        "total_wall_seconds": round(time.perf_counter() - experiment_start, 3),
    }
    write_json(results_dir / "ae_metrics.json", payload)
    print(json.dumps({
        "families_meeting_criteria": payload["families_meeting_criteria"],
        "total_wall_seconds": payload["total_wall_seconds"],
    }, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
