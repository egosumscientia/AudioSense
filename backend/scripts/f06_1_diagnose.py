"""F06.1: diagnostico focalizado con train/validation; evaluation no se usa."""

import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core import signatures  # noqa: E402
from app.datasets.config import data_root  # noqa: E402
from app.datasets.manifest import load_manifest  # noqa: E402

SR = 16000
SUBSET_PER_GROUP = 3
WINDOW_SECONDS = 1.0
FEATURES = signatures.FEATURE_NAMES


def write_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def shared_variance(values, groups):
    values = np.asarray(values, dtype=float)
    groups = np.asarray(groups)
    total = float(np.sum((values - values.mean()) ** 2))
    if total <= 0.0:
        return 0.0
    between = 0.0
    for group in np.unique(groups):
        subset = values[groups == group]
        between += subset.size * (subset.mean() - values.mean()) ** 2
    return float(between / total)


def univariate_auc(values, labels):
    values = np.asarray(values, dtype=float)
    labels = np.asarray(labels, dtype=int)
    if np.unique(labels).size < 2 or np.allclose(values, values[0]):
        return None
    score = float(roc_auc_score(labels, values))
    return {"signed": score, "discriminability": max(score, 1.0 - score)}


def main():
    started = time.perf_counter()
    root = data_root()
    manifests = root / "mimii" / "manifests" / "f06"
    manifest = load_manifest(manifests / "mimii_all_12.json")
    partitions = load_manifest(manifests / "mimii_all_12.partitions.json")
    cache = json.loads((root / "mimii" / "experiments" / "f06_features.json").read_text(encoding="utf-8"))
    features = cache["features"]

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
        raise SystemExit("evaluation no debe usarse en F06.1")

    # 1. Separabilidad univariada por familia, activo y SNR.
    separability = {}
    for family in sorted({r["machine_family"] for r in records}):
        subset = [r for r in records if r["machine_family"] == family]
        labels = np.array([1 if r["condition"] == "abnormal" else 0 for r in subset])
        per_feature = {}
        for feature in FEATURES:
            values = [features[r["signal_id"]][feature] for r in subset]
            auc = univariate_auc(values, labels)
            per_feature[feature] = auc
        by_asset = {}
        for asset in sorted({r["asset_id"] for r in subset}):
            asset_rows = [r for r in subset if r["asset_id"] == asset]
            asset_labels = np.array([1 if r["condition"] == "abnormal" else 0 for r in asset_rows])
            asset_aucs = []
            for feature in FEATURES:
                auc = univariate_auc([features[r["signal_id"]][feature] for r in asset_rows], asset_labels)
                if auc:
                    asset_aucs.append(auc["discriminability"])
            by_asset[asset] = {
                "clips": len(asset_rows),
                "median_best_discriminability": float(np.median(sorted(asset_aucs)[-5:])) if asset_aucs else None,
            }
        by_snr = {}
        for noise in sorted({r["noise_condition_db"] for r in subset}):
            snr_rows = [r for r in subset if r["noise_condition_db"] == noise]
            snr_labels = np.array([1 if r["condition"] == "abnormal" else 0 for r in snr_rows])
            snr_aucs = []
            for feature in FEATURES:
                auc = univariate_auc([features[r["signal_id"]][feature] for r in snr_rows], snr_labels)
                if auc:
                    snr_aucs.append(auc["discriminability"])
            by_snr[f"{noise:g} dB"] = {
                "clips": len(snr_rows),
                "median_best_discriminability": float(np.median(sorted(snr_aucs)[-5:])) if snr_aucs else None,
            }
        ranked = sorted(
            ((value["discriminability"], name, value["signed"]) for name, value in per_feature.items() if value),
            reverse=True,
        )
        separability[family] = {
            "clips": len(subset),
            "top_features": [
                {"feature": name, "discriminability": disc, "signed_auc": signed}
                for disc, name, signed in ranked[:5]
            ],
            "by_asset": by_asset,
            "by_snr": by_snr,
        }

    # 2. Cuanta varianza explican activo, condicion y SNR.
    variance = {}
    for feature in FEATURES:
        values = [features[r["signal_id"]][feature] for r in records]
        variance[feature] = {
            "asset_share": shared_variance(values, [r["asset_id"] for r in records]),
            "condition_share": shared_variance(values, [r["condition"] for r in records]),
            "snr_share": shared_variance(values, [r["noise_condition_db"] for r in records]),
        }
    variance_summary = {
        "mean_asset_share": float(np.mean([v["asset_share"] for v in variance.values()])),
        "mean_condition_share": float(np.mean([v["condition_share"] for v in variance.values()])),
        "mean_snr_share": float(np.mean([v["snr_share"] for v in variance.values()])),
        "top_asset_features": sorted(variance.items(), key=lambda item: item[1]["asset_share"], reverse=True)[:8],
    }

    # 3. Clasificador de dominio (train vs validation) y de SNR.
    train_rows = [r for r in records if r["split"] == "train"]
    val_rows = [r for r in records if r["split"] == "validation"]
    X_train = np.array([[features[r["signal_id"]][f] for f in FEATURES] for r in train_rows])
    X_val = np.array([[features[r["signal_id"]][f] for f in FEATURES] for r in val_rows])
    X_all = np.vstack([X_train, X_val])
    domain_labels = np.array([0] * len(train_rows) + [1] * len(val_rows))
    domain = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    domain_scores = cross_val_predict(
        domain,
        X_all,
        domain_labels,
        cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=42),
        method="predict_proba",
    )[:, 1]
    domain_auc = float(roc_auc_score(domain_labels, domain_scores))
    snr_model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    snr_model.fit(X_train, [r["noise_condition_db"] for r in train_rows])
    snr_pred = snr_model.predict(X_val)
    snr_accuracy = float(np.mean(snr_pred == np.array([r["noise_condition_db"] for r in val_rows])))
    domain_classifier = {
        "train_rows": len(train_rows),
        "validation_rows": len(val_rows),
        "domain_auc_train_vs_validation": domain_auc,
        "snr_accuracy_validation": snr_accuracy,
        "snr_confusion": {
            f"{actual}->{predicted}": count
            for (actual, predicted), count in Counter(
                zip([r["noise_condition_db"] for r in val_rows], snr_pred.tolist())
            ).items()
        },
    }

    # 4. Perdida por agregacion temporal y seleccion de canal en subconjunto acotado.
    groups = defaultdict(list)
    for record in records:
        groups[(record["asset_id"], record["condition"], record["noise_condition_db"])].append(record)
    subset = []
    for key in sorted(groups):
        subset.extend(sorted(groups[key], key=lambda r: r["signal_id"])[:SUBSET_PER_GROUP])
    subset = subset[:240]
    clip_rows = {f: [] for f in FEATURES}
    window_cv = {f: [] for f in FEATURES}
    window_z = {f: [] for f in FEATURES}
    window_mean = {f: [] for f in FEATURES}
    window_max = {f: [] for f in FEATURES}
    channel_best = {channel: [] for channel in range(8)}
    channel_features = {channel: [] for channel in range(8)}
    labels_subset = []
    for record in subset:
        data, sr = sf.read(str(root / "mimii" / "extracted" / record["relative_path"]), dtype="float32", always_2d=True)
        y = data[:, 0]
        step = int(WINDOW_SECONDS * sr)
        windows = [signatures.extract_signature(y[i : i + step], sr)["features"] for i in range(0, len(y) - step + 1, step)]
        matrix = np.array([[w[f] for f in FEATURES] for w in windows])
        for index, feature in enumerate(FEATURES):
            values = matrix[:, index]
            clip_rows[feature].append(features[record["signal_id"]][feature])
            window_cv[feature].append(float(np.std(values) / (abs(np.mean(values)) + 1e-12)))
            med = np.median(values)
            iqr = np.quantile(values, 0.75) - np.quantile(values, 0.25)
            window_z[feature].append(float(np.max(np.abs((values - med) / (iqr + 1e-12)))))
            window_mean[feature].append(float(np.mean(values)))
            window_max[feature].append(float(np.max(values)))
        labels_subset.append(1 if record["condition"] == "abnormal" else 0)
        for channel in range(8):
            channel_features[channel].append(
                signatures.extract_signature(data[:, channel], sr)["features"]
            )
    labels_subset = np.array(labels_subset)
    temporal = {}
    for feature in FEATURES:
        temporal[feature] = {
            "clip_auc": univariate_auc(clip_rows[feature], labels_subset),
            "window_mean_auc": univariate_auc(window_mean[feature], labels_subset),
            "window_max_auc": univariate_auc(window_max[feature], labels_subset),
            "window_cv_auc": univariate_auc(window_cv[feature], labels_subset),
            "window_maxz_auc": univariate_auc(window_z[feature], labels_subset),
        }
    channel = {}
    for channel_index, rows in channel_features.items():
        best = []
        for feature in FEATURES:
            auc = univariate_auc([row[feature] for row in rows], labels_subset)
            if auc:
                best.append(auc["discriminability"])
        channel[channel_index] = {
            "median_best_discriminability": float(np.median(sorted(best)[-5:])) if best else None,
            "max_discriminability": float(max(best)) if best else None,
        }
    # Correlacion entre canales sobre el vector concatenado de firmas.
    channel_vectors = {
        channel_index: np.array([[row[f] for f in FEATURES] for row in rows])
        for channel_index, rows in channel_features.items()
    }
    correlations = {}
    for channel_index in range(1, 8):
        a = channel_vectors[0].ravel()
        b = channel_vectors[channel_index].ravel()
        correlations[str(channel_index)] = float(np.corrcoef(a, b)[0, 1]) if np.std(a) > 0 and np.std(b) > 0 else None

    payload = {
        "protocol": {
            "partitions_used": ["train", "validation"],
            "evaluation_used": False,
            "subset_clips": len(subset),
            "subset_per_group": SUBSET_PER_GROUP,
            "window_seconds": WINDOW_SECONDS,
            "channel_used_for_main_analysis": 0,
        },
        "counts": {
            "train": len(train_rows),
            "validation": len(val_rows),
            "assets": len({r["asset_id"] for r in records}),
        },
        "separability": separability,
        "variance_shares": {"per_feature": variance, "summary": variance_summary},
        "domain_classifier": domain_classifier,
        "temporal_aggregation": temporal,
        "channel_selection": {"per_channel": channel, "correlation_channel0_vs_others": correlations},
        "elapsed_s": round(time.perf_counter() - started, 3),
    }
    out = root / "mimii" / "experiments" / "f06_1_diagnostics.json"
    write_json(out, payload)
    print(json.dumps({
        "separability_families": {f: (v["top_features"][0] if v["top_features"] else None) for f, v in separability.items()},
        "variance_summary": variance_summary,
        "domain_classifier": domain_classifier,
        "temporal_top": sorted(
            ((v["window_max_auc"]["discriminability"] if v["window_max_auc"] else 0, f) for f, v in temporal.items()),
            reverse=True,
        )[:3],
        "channel": channel,
        "elapsed_s": payload["elapsed_s"],
    }, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
