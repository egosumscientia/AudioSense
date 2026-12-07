"""F06.1: alternativa tiempo-frecuencia con referencia normal por activo.

Intra-activo: se ajusta con normales del mismo activo (fit/calibracion/test
por clip). Entre activos: se ajusta con otros activos del mismo familia y se
prueba en un activo retenido. Solo se usan train+validation; evaluation se
excluye y no se reutiliza.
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

from app.core import detection, evaluation, timefreq  # noqa: E402
from app.datasets.config import data_root  # noqa: E402
from app.datasets.manifest import load_manifest  # noqa: E402

SR = 16000
N_PER_SNR = 10
N_FFT = 512
HOP = 256
N_BANDS = 64
FEATURE_NAMES = [f"band_{index:02d}" for index in range(N_BANDS)]
PRIMARY_AGGREGATION = "mean"


def write_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def select(records, condition, split):
    selected = []
    by_snr = defaultdict(list)
    for record in records:
        if record["condition"] == condition and record["split"] == split:
            by_snr[record["noise_condition_db"]].append(record)
    for noise in sorted(by_snr):
        selected.extend(sorted(by_snr[noise], key=lambda r: r["signal_id"])[:N_PER_SNR])
    return selected


def frames_for(record, root, cache):
    key = record["signal_id"]
    if key not in cache:
        data, sr = sf.read(str(root / "mimii" / "extracted" / record["relative_path"]), dtype="float32", always_2d=True)
        cache[key] = timefreq.log_band_spectrogram(
            data[:, 0], sr, n_fft=N_FFT, hop_length=HOP, n_bands=N_BANDS
        )["frames"]
    return cache[key]


def clip_score(detector, frames):
    return float(np.mean(detector.score_matrix(frames)))


def fit_and_score(fit_records, calib_records, test_records, root, cache):
    X_fit = np.vstack([frames_for(record, root, cache) for record in fit_records])
    detector = detection.fit_detector("mahalanobis", X_fit, FEATURE_NAMES, random_state=42)
    calib_scores = [clip_score(detector, frames_for(record, root, cache)) for record in calib_records]
    threshold = float(np.quantile(calib_scores, 0.90, method="higher"))
    scores = [clip_score(detector, frames_for(record, root, cache)) for record in test_records]
    labels = np.array([1 if record["condition"] == "abnormal" else 0 for record in test_records])
    metrics = evaluation.binary_metrics(labels, scores, threshold)
    ci = evaluation.bootstrap_ci(labels, scores, threshold, n_boot=1000, seed=42)
    return threshold, metrics, ci, detector


def split_normal_by_snr(records):
    fit, calib, test = [], [], []
    by_snr = defaultdict(list)
    for record in records:
        by_snr[record["noise_condition_db"]].append(record)
    for noise in sorted(by_snr):
        ordered = sorted(by_snr[noise], key=lambda r: r["signal_id"])
        fit.extend(ordered[:4])
        calib.extend(ordered[4:7])
        test.extend(ordered[7:10])
    return fit, calib, test


def main():
    started = time.perf_counter()
    root = data_root()
    manifest = load_manifest(root / "mimii" / "manifests" / "f06" / "mimii_all_12.json")
    partitions = load_manifest(root / "mimii" / "manifests" / "f06" / "mimii_all_12.partitions.json")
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
    cache = {}
    intra = {}
    cross = {}
    families = sorted({r["machine_family"] for r in records})
    for family in families:
        family_records = [r for r in records if r["machine_family"] == family]
        assets = sorted({r["asset_id"] for r in family_records})
        intra_assets = []
        for asset in assets:
            asset_records = [r for r in family_records if r["asset_id"] == asset]
            normal = []
            for split in ("train", "validation"):
                normal.extend(select(asset_records, "normal", split))
            abnormal = []
            for split in ("train", "validation"):
                abnormal.extend(select(asset_records, "abnormal", split))
            fit, calib, normal_test = split_normal_by_snr(normal)
            test = normal_test + abnormal
            threshold, metrics, ci, _ = fit_and_score(fit, calib, test, root, cache)
            intra_assets.append(
                {
                    "asset_id": asset,
                    "counts": {"fit_normal": len(fit), "calib_normal": len(calib), "test_normal": len(normal_test), "test_abnormal": len(abnormal)},
                    "threshold": threshold,
                    "metrics": metrics,
                    "bootstrap_ci": ci,
                }
            )
        # Generalizacion entre activos: dejar un activo fuera.
        cross_assets = []
        for target in assets:
            sources = [asset for asset in assets if asset != target]
            source_normal = []
            target_normal = []
            target_abnormal = []
            for source in sources:
                source_records = [r for r in family_records if r["asset_id"] == source]
                for split in ("train", "validation"):
                    for record in select(source_records, "normal", split):
                        source_normal.append(record)
            target_records = [r for r in family_records if r["asset_id"] == target]
            for split in ("train", "validation"):
                target_normal.extend(select(target_records, "normal", split))
                target_abnormal.extend(select(target_records, "abnormal", split))
            # Calibracion con una parte de las normales fuente.
            source_fit, source_calib, _ = split_normal_by_snr(source_normal)
            test = target_normal + target_abnormal
            threshold, metrics, ci, _ = fit_and_score(source_fit, source_calib, test, root, cache)
            cross_assets.append(
                {
                    "target_asset_id": target,
                    "counts": {"source_fit": len(source_fit), "source_calib": len(source_calib), "target_normal": len(target_normal), "target_abnormal": len(target_abnormal)},
                    "threshold": threshold,
                    "metrics": metrics,
                    "bootstrap_ci": ci,
                }
            )
        intra[family] = {
            "assets": intra_assets,
            "median_auc": float(np.median([a["metrics"]["roc_auc"] for a in intra_assets if a["metrics"]["roc_auc"] is not None])),
            "median_sensitivity": float(np.median([a["metrics"]["sensitivity"] for a in intra_assets if a["metrics"]["sensitivity"] is not None])),
            "median_specificity": float(np.median([a["metrics"]["specificity"] for a in intra_assets if a["metrics"]["specificity"] is not None])),
        }
        cross[family] = {
            "assets": cross_assets,
            "median_auc": float(np.median([a["metrics"]["roc_auc"] for a in cross_assets if a["metrics"]["roc_auc"] is not None])),
            "median_sensitivity": float(np.median([a["metrics"]["sensitivity"] for a in cross_assets if a["metrics"]["sensitivity"] is not None])),
            "median_specificity": float(np.median([a["metrics"]["specificity"] for a in cross_assets if a["metrics"]["specificity"] is not None])),
        }
    payload = {
        "protocol": {
            "representation": "log10(potencia media por 64 bandas log) de STFT, canal 0",
            "n_fft": N_FFT,
            "hop_length": HOP,
            "n_bands": N_BANDS,
            "clips_per_snr_per_condition": N_PER_SNR,
            "primary_aggregation": PRIMARY_AGGREGATION,
            "partitions_used": ["train", "validation"],
            "evaluation_used": False,
            "intra_asset": "referencia normal del mismo activo; split fit/calibracion/test por clip",
            "cross_asset": "referencia normal de los otros activos de la familia; activo objetivo retenido",
        },
        "families": families,
        "intra_asset": intra,
        "cross_asset": cross,
        "aggregate": {
            "intra_median_auc_mean": float(np.mean([v["median_auc"] for v in intra.values()])),
            "cross_median_auc_mean": float(np.mean([v["median_auc"] for v in cross.values()])),
        },
        "elapsed_s": round(time.perf_counter() - started, 3),
    }
    out = root / "mimii" / "experiments" / "f06_1_tf_experiment.json"
    write_json(out, payload)
    print(json.dumps({
        "intra": {f: {"auc": round(v["median_auc"], 3), "sens": round(v["median_sensitivity"], 3), "spec": round(v["median_specificity"], 3)} for f, v in intra.items()},
        "cross": {f: {"auc": round(v["median_auc"], 3), "sens": round(v["median_sensitivity"], 3), "spec": round(v["median_specificity"], 3)} for f, v in cross.items()},
        "elapsed_s": payload["elapsed_s"],
    }, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
