"""F06.3: evaluacion confirmatoria unica sobre MIMII DG.

Lee directamente los ZIP originales de MIMII DG (sin extraer audio durable),
usa solo normales de referencia del mismo activo/seccion/dominio para ajustar
y umbral, y evalua una vez el test reservado. No usa MIMII DUE ni etiquetas de
test para ajuste.
"""

import io
import json
import sys
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

import numpy as np
import soundfile as sf

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core import detection, evaluation, timefreq  # noqa: E402

SR = 16000
N_FFT = 512
HOP = 256
N_BANDS = 64
SOURCE_REFERENCE_CAP = 200
BOOTSTRAP_N = 1000
BOOTSTRAP_SEED = 42
SCENARIOS = ("source_personalized", "target_fewshot", "cross_domain", "adapted_target")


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


def parse_member(name):
    parts = PurePosixPath(name).parts
    text = "/".join(parts).lower()
    family = parts[0].lower().replace(" ", "_") if parts else "unknown"
    section_match = __import__("re").search(r"section[_-]?(\d+)", text)
    section = section_match.group(1).zfill(2) if section_match else "unknown"
    domain = "source" if "source" in text else "target" if "target" in text else "unknown"
    condition = "anomaly" if ("anomaly" in text or "abnormal" in text) else "normal" if "normal" in text else "unknown"
    subset = "test" if "test" in text else "train" if "train" in text else "unknown"
    return {"family": family, "section": section, "domain": domain, "condition": condition, "subset": subset}


def frames_from_zip(zf, member, cache):
    if member in cache:
        return cache[member]
    with zf.open(member) as source:
        payload = source.read()
    data, sr = sf.read(io.BytesIO(payload), dtype="float32", always_2d=True)
    frames = timefreq.log_band_spectrogram(
        data[:, 0], sr, n_fft=N_FFT, hop_length=HOP, n_bands=N_BANDS
    )["frames"]
    delta = np.vstack([np.zeros((1, frames.shape[1])), np.diff(frames, axis=0)])
    cache[member] = np.hstack([frames, delta])
    return cache[member]


def fit_reference(zf, members, cache):
    frames = np.vstack([frames_from_zip(zf, member, cache) for member in members])
    return detection.fit_detector("mahalanobis", frames, [f"feature_{i}" for i in range(frames.shape[1])], random_state=42)


def clip_scores(detector, zf, members, aggregation, cache):
    return [
        aggregate(detector.score_matrix(frames_from_zip(zf, member, cache)), aggregation)
        for member in members
    ]


def score_scenario(detector, zf, reference_members, test_members, labels, aggregation, target_specificity, cache):
    reference_scores = clip_scores(detector, zf, reference_members, aggregation, cache)
    threshold = float(np.quantile(reference_scores, target_specificity, method="higher"))
    scores = clip_scores(detector, zf, test_members, aggregation, cache)
    metrics = evaluation.binary_metrics(labels, scores, threshold)
    ci = evaluation.bootstrap_ci(
        labels, scores, threshold,
        n_boot=BOOTSTRAP_N, seed=BOOTSTRAP_SEED,
    )
    return threshold, metrics, ci


def main():
    if len(sys.argv) < 4:
        raise SystemExit(
            "uso: f06_3_confirm.py <f06_3_root> <frozen_config> <dg_archives>"
        )
    root = Path(sys.argv[1]).resolve()
    frozen = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    archives = Path(sys.argv[3]).resolve()
    output = root / "confirmatory"
    output.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()

    # Inventario de miembros DG por familia/seccion/dominio/condicion/subset.
    index = defaultdict(lambda: defaultdict(list))
    archive_map = {}
    for archive in sorted(archives.glob("*.zip")):
        family = archive.stem.lower()
        archive_map[family] = archive
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                if not info.filename.lower().endswith(".wav"):
                    continue
                parsed = parse_member(info.filename)
                key = (parsed["section"], parsed["domain"], parsed["condition"], parsed["subset"])
                index[family][key].append(info.filename)
    # Orden determinista.
    for family in index:
        for key in index[family]:
            index[family][key] = sorted(index[family][key])

    results = {}
    for family in sorted(index):
        config = frozen["by_family"].get(family, frozen["default"])
        aggregation = config["aggregation"]
        target_specificity = float(config["target_specificity"])
        source_metrics = []
        target_metrics = []
        cross_metrics = []
        adapted_metrics = []
        asset_details = {}
        for section in sorted({key[0] for key in index[family]}):
            source_ref = index[family].get((section, "source", "normal", "train"), [])[:SOURCE_REFERENCE_CAP]
            target_ref = index[family].get((section, "target", "normal", "train"), [])
            source_test = index[family].get((section, "source", "normal", "test"), []) + index[family].get((section, "source", "anomaly", "test"), [])
            target_test = index[family].get((section, "target", "normal", "test"), []) + index[family].get((section, "target", "anomaly", "test"), [])
            if not source_ref or not target_ref or not source_test or not target_test:
                raise SystemExit(f"faltan miembros DG para {family}/{section}")
            source_labels = np.array([0] * len(index[family][(section, "source", "normal", "test")]) + [1] * len(index[family][(section, "source", "anomaly", "test")]))
            target_labels = np.array([0] * len(index[family][(section, "target", "normal", "test")]) + [1] * len(index[family][(section, "target", "anomaly", "test")]))
            cache = {}
            with zipfile.ZipFile(archive_map[family]) as zf:
                source_detector = fit_reference(zf, source_ref, cache)
                source_threshold, source_result, source_ci = score_scenario(
                    source_detector, zf, source_ref, source_test, source_labels, aggregation, target_specificity, cache
                )
                cross_threshold, cross_result, cross_ci = score_scenario(
                    source_detector, zf, source_ref, target_test, target_labels, aggregation, target_specificity, cache
                )
                target_detector = fit_reference(zf, target_ref, cache)
                target_threshold, target_result, target_ci = score_scenario(
                    target_detector, zf, target_ref, target_test, target_labels, aggregation, target_specificity, cache
                )
                adapted_detector = fit_reference(zf, source_ref + target_ref, cache)
                adapted_threshold, adapted_result, adapted_ci = score_scenario(
                    adapted_detector, zf, source_ref + target_ref, target_test, target_labels, aggregation, target_specificity, cache
                )
            source_metrics.append(source_result)
            target_metrics.append(target_result)
            cross_metrics.append(cross_result)
            adapted_metrics.append(adapted_result)
            asset_details[f"{family}/{section}"] = {
                "source_personalized": {"threshold": source_threshold, "metrics": source_result, "bootstrap_ci": source_ci},
                "target_fewshot": {"threshold": target_threshold, "metrics": target_result, "bootstrap_ci": target_ci},
                "cross_domain": {"threshold": cross_threshold, "metrics": cross_result, "bootstrap_ci": cross_ci},
                "adapted_target": {"threshold": adapted_threshold, "metrics": adapted_result, "bootstrap_ci": adapted_ci},
            }

        def pooled(metrics_list):
            tp = sum(m["tp"] for m in metrics_list)
            fp = sum(m["fp"] for m in metrics_list)
            tn = sum(m["tn"] for m in metrics_list)
            fn = sum(m["fn"] for m in metrics_list)
            sensitivity = tp / (tp + fn) if (tp + fn) else None
            specificity = tn / (tn + fp) if (tn + fp) else None
            precision = tp / (tp + fp) if (tp + fp) else None
            f1 = 2 * precision * sensitivity / (precision + sensitivity) if precision is not None and sensitivity is not None and (precision + sensitivity) > 0 else None
            aucs = [m["roc_auc"] for m in metrics_list if m["roc_auc"] is not None]
            prs = [m["pr_auc"] for m in metrics_list if m["pr_auc"] is not None]
            return {
                "sensitivity": sensitivity,
                "specificity": specificity,
                "precision": precision,
                "f1": f1,
                "roc_auc_median": float(np.median(aucs)) if aucs else None,
                "pr_auc_median": float(np.median(prs)) if prs else None,
                "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            }

        family_result = {
            "config": config,
            "source_personalized": pooled(source_metrics),
            "target_fewshot": pooled(target_metrics),
            "cross_domain": pooled(cross_metrics),
            "adapted_target": pooled(adapted_metrics),
            "assets": asset_details,
        }
        criteria = frozen["criteria"]
        for scenario in SCENARIOS:
            row = family_result[scenario]
            row["criteria"] = {
                "roc_auc_ok": row["roc_auc_median"] is not None and row["roc_auc_median"] >= criteria["roc_auc_min"],
                "pr_auc_ok": row["pr_auc_median"] is not None and row["pr_auc_median"] >= criteria["pr_auc_min"],
                "sensitivity_ok": row["sensitivity"] is not None and row["sensitivity"] >= criteria["sensitivity_min"],
                "specificity_ok": row["specificity"] is not None and row["specificity"] >= criteria["specificity_min"],
            }
            row["criteria"]["met"] = all(row["criteria"][key] for key in ("roc_auc_ok", "pr_auc_ok", "sensitivity_ok", "specificity_ok"))
        results[family] = family_result

    payload = {
        "protocol": {
            "datasets_used": "MIMII DG test y referencias normales de train; MIMII DUE no usado",
            "evaluation": "unica evaluacion confirmatoria",
            "primary_scenario": "source_personalized (misma seccion y dominio)",
            "secondary_scenarios": ["target_fewshot", "cross_domain", "adapted_target"],
            "reference_cap_source": SOURCE_REFERENCE_CAP,
            "bootstrap_n": BOOTSTRAP_N,
            "bootstrap_seed": BOOTSTRAP_SEED,
            "target_labels_used_for_fit": False,
        },
        "families": results,
        "primary_families_met": sorted(
            family for family, result in results.items()
            if result["source_personalized"]["criteria"]["met"]
        ),
        "elapsed_s": round(time.perf_counter() - started, 3),
    }
    (output / "confirmatory_metrics.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "primary_families_met": payload["primary_families_met"],
        "families": {
            family: result["source_personalized"] for family, result in results.items()
        },
        "elapsed_s": payload["elapsed_s"],
    }, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
