"""Informes tecnicos reproducibles F10.4.

El contenido canonico excluye la marca temporal y el identificador derivado;
asi, los mismos filtros y la misma version de datos producen el mismo SHA-256.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from app.industrial import statistics
from app.industrial.alarms import evaluate_reading, rules_as_dicts
from app.industrial.compare import compare_metric
from app.industrial.dashboard import build_signal
from app.industrial.domain import (
    DATA_CLASSES,
    DATA_VERSION,
    INDICATOR_SPECS,
    PLATFORM_VERSION,
    SCHEMA_VERSION,
)
from app.industrial.repository import PlatformRepository

DEFAULT_REPORT_METRICS = (
    "rms_dbfs",
    "crest_factor",
    "dominant_hz",
    "centroid_hz",
    "flatness",
    "envelope_cv",
)

SCIENTIFIC_SOURCES = [
    "nist_handbook151",
    "nist_sematech_percentiles",
    "student1908",
    "welch1947",
    "cohen1988",
]

LIMITATIONS = [
    "Datos sinteticos de laboratorio; no son mediciones fisicas de campo.",
    "Sensores simulados sin calibracion metrologica.",
    "Niveles en dBFS; no son SPL.",
    "Las comparaciones y alarmas indican cambios medibles, no diagnosticos.",
    "Sin ensayos instrumentales ni validacion industrial.",
]

_REFERENCE_LIMITATIONS = [
    "Grabaciones reales de referencia; no son mediciones fisicas de campo.",
    "Sensores de referencia sin calibracion metrologica.",
    "Niveles en dBFS; no son SPL.",
    "Las comparaciones y alarmas indican cambios medibles, no diagnosticos.",
    "Sin ensayos instrumentales ni validacion industrial.",
    "Audio MIMII de referencia; no se redistribuye.",
]

_FIELD_LIMITATIONS = [
    "Mediciones fisicas de campo; calibracion metrologica segun el registro de la medicion.",
    "Niveles dBFS o SPL segun calibracion declarada.",
    "Las comparaciones y alarmas indican cambios medibles, no diagnosticos.",
    "Sin validacion industrial completa declarada.",
]

_MIXED_LIMITATIONS = [
    "Mezcla de datos sinteticos, grabaciones reales de referencia y/o mediciones de campo; ver conteos.",
    "Sensores simulados o de referencia sin calibracion metrologica cuando corresponda.",
    "Niveles en dBFS; no son SPL salvo calibracion declarada.",
    "Las comparaciones y alarmas indican cambios medibles, no diagnosticos.",
    "Sin ensayos instrumentales ni validacion industrial.",
]

_UNKNOWN_LIMITATIONS = [
    "Procedencia desconocida; no se presenta como medicion fisica.",
    "Sensores sin calibracion metrologica declarada.",
    "Niveles en dBFS; no son SPL.",
    "Las comparaciones y alarmas indican cambios medibles, no diagnosticos.",
    "Sin ensayos instrumentales ni validacion industrial.",
]

_REFERENCE_SOURCES = SCIENTIFIC_SOURCES + ["mimii2019", "mimii_dataset"]
_FIELD_SOURCES = SCIENTIFIC_SOURCES + ["iso16063_1", "nist_sp811e2008"]
_MIXED_SOURCES = SCIENTIFIC_SOURCES + ["mimii2019", "mimii_dataset", "iso16063_1"]


def _data_class(reading: Dict[str, Any]) -> str:
    metadata = reading.get("metadata") or {}
    value = metadata.get("data_class")
    if value in DATA_CLASSES:
        return value
    provenance = reading.get("provenance")
    if provenance == "synthetic":
        return "synthetic"
    if provenance == "real":
        return "reference_recording"
    return "unknown"


def _provenance_block(
    readings: Iterable[Dict[str, Any]], counts: Dict[str, int]
) -> tuple:
    classes = Counter(_data_class(reading) for reading in readings)
    keys = set(classes)
    if keys == {"synthetic"}:
        return (
            {"counts": counts, "statement": "Datos sinteticos; no son mediciones de campo."},
            list(LIMITATIONS),
            list(SCIENTIFIC_SOURCES),
        )
    if keys == {"reference_recording"}:
        return (
            {
                "counts": counts,
                "statement": "Grabaciones reales de referencia; no son mediciones fisicas de campo.",
                "data_classes": dict(sorted(classes.items())),
            },
            list(_REFERENCE_LIMITATIONS),
            list(_REFERENCE_SOURCES),
        )
    if keys == {"field_measurement"}:
        return (
            {
                "counts": counts,
                "statement": "Mediciones fisicas de campo; calibracion metrologica segun registro.",
                "data_classes": dict(sorted(classes.items())),
            },
            list(_FIELD_LIMITATIONS),
            list(_FIELD_SOURCES),
        )
    if keys == {"unknown"}:
        return (
            {
                "counts": counts,
                "statement": "Procedencia desconocida; no se presenta como medicion fisica.",
                "data_classes": dict(sorted(classes.items())),
            },
            list(_UNKNOWN_LIMITATIONS),
            list(SCIENTIFIC_SOURCES),
        )
    return (
        {
            "counts": counts,
            "statement": "Mezcla de datos sinteticos, grabaciones reales de referencia y/o mediciones de campo; ver conteos.",
            "data_classes": dict(sorted(classes.items())),
        },
        list(_MIXED_LIMITATIONS),
        list(_MIXED_SOURCES),
    )


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _collect(repo: PlatformRepository, **filters: Any) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    page = 1
    while True:
        result = repo.query_readings(page=page, per_page=200, order="asc", **filters)
        items.extend(result["items"])
        if not result["has_next"]:
            break
        page += 1
    return items


def _alarm_summary(readings: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    counts: Dict[str, int] = {}
    examples: List[Dict[str, Any]] = []
    evaluated = 0
    for reading in readings:
        evaluated += 1
        for alarm in evaluate_reading(reading):
            if alarm["triggered"]:
                counts[alarm["rule_id"]] = counts.get(alarm["rule_id"], 0) + 1
                if len(examples) < 20:
                    examples.append(alarm)
    return {
        "readings_evaluated": evaluated,
        "triggered_by_rule": counts,
        "examples": examples,
        "rules": rules_as_dicts(),
        "result_type": "measurement_change",
        "is_diagnosis": False,
    }


def _metric_value(reading: Dict[str, Any], metric: str) -> float:
    indicators = reading.get("indicators")
    if not isinstance(indicators, dict) or metric not in indicators:
        raise ValueError(
            f"lectura {reading.get('reading_id')} sin indicador {metric}"
        )
    raw = indicators[metric]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError(
            f"lectura {reading.get('reading_id')} con indicador no numerico {metric}"
        )
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            f"lectura {reading.get('reading_id')} con indicador invalido {metric}"
        ) from exc
    if not math.isfinite(value):
        raise ValueError(
            f"lectura {reading.get('reading_id')} con indicador no finito {metric}"
        )
    return value


def build_report(
    repo: PlatformRepository,
    *,
    title: str,
    author: str,
    asset_ids: List[str],
    from_ts: Optional[str] = None,
    to_ts: Optional[str] = None,
    conditions: Optional[List[str]] = None,
    metrics: Optional[List[str]] = None,
    capture_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    if not isinstance(title, str) or not isinstance(author, str):
        raise ValueError("title y author deben ser texto")
    if not title.strip() or not author.strip():
        raise ValueError("title y author son obligatorios")
    if not isinstance(asset_ids, list) or not asset_ids:
        raise ValueError("asset_ids no puede estar vacio")
    if any(not isinstance(item, str) or not item for item in asset_ids):
        raise ValueError("asset_ids invalido")
    if len(set(asset_ids)) != len(asset_ids):
        raise ValueError("asset_ids contiene duplicados")
    selected_assets = []
    for asset_id in asset_ids:
        asset = repo.get_asset(asset_id)
        if asset is None:
            raise LookupError(f"activo no encontrado: {asset_id}")
        selected_assets.append(asset)
    if metrics is not None and not isinstance(metrics, list):
        raise ValueError("metrics debe ser una lista")
    if metrics is not None and len(metrics) == 0:
        raise ValueError("metrics no puede estar vacio")
    selected_metrics = list(metrics if metrics is not None else DEFAULT_REPORT_METRICS)
    for metric in selected_metrics:
        if not isinstance(metric, str) or metric not in INDICATOR_SPECS:
            raise ValueError(f"indicador no declarado: {metric!r}")
    if len(set(selected_metrics)) != len(selected_metrics):
        raise ValueError("metrics contiene duplicados")
    if conditions is not None and not isinstance(conditions, list):
        raise ValueError("conditions debe ser una lista")
    conditions = list(conditions or [])
    for condition in conditions:
        if not isinstance(condition, str) or not condition or len(condition) > 32:
            raise ValueError("condicion invalida")
    if len(set(conditions)) != len(conditions):
        raise ValueError("conditions contiene duplicados")

    readings: List[Dict[str, Any]] = []
    if capture_ids is not None:
        if (
            not repo.capture_scope or len(asset_ids) != 1
            or not isinstance(capture_ids, list) or not capture_ids
            or any(not isinstance(key, str) or not key for key in capture_ids)
            or len(set(capture_ids)) != len(capture_ids)
        ):
            raise ValueError("lote de captura invalido")
        for key in capture_ids:
            row = repo.get_reading(key)
            if not row or row["asset_id"] != asset_ids[0] or row["provenance"] != repo.capture_scope["provenance"]:
                raise ValueError("lectura ajena al lote")
            readings.append(row)
        if len({r["metadata"].get("session_key") for r in readings}) != 1:
            raise ValueError("sesiones distintas")
        from_ts, to_ts = min(r["recorded_at"] for r in readings), max(r["recorded_at"] for r in readings)
        conditions = ["capture"]
    for asset in ([] if capture_ids is not None else selected_assets):
        if conditions:
            for condition in conditions:
                readings.extend(
                    _collect(
                        repo,
                        asset_id=asset["asset_id"],
                        from_ts=from_ts,
                        to_ts=to_ts,
                        condition=condition,
                    )
                )
        else:
            readings.extend(
                _collect(
                    repo, asset_id=asset["asset_id"], from_ts=from_ts, to_ts=to_ts
                )
            )
    if not readings:
        raise LookupError("no hay lecturas en el alcance del informe")
    readings.sort(key=lambda r: (r["recorded_at"], r["asset_id"], r["sensor_id"]))

    metrics_block = []
    for asset in selected_assets:
        asset_readings = [r for r in readings if r["asset_id"] == asset["asset_id"]]
        for metric in selected_metrics:
            values = [_metric_value(r, metric) for r in asset_readings]
            stats = statistics.confidence_interval(values)
            metrics_block.append(
                {
                    "asset_id": asset["asset_id"],
                    "asset_name": asset["name"],
                    "metric": metric,
                    "indicator": dict(INDICATOR_SPECS[metric]),
                    "n": stats["n"],
                    "mean": stats["mean"],
                    "sd": stats["sd"],
                    "se": stats["se"],
                    "ci_low": stats["ci_low"],
                    "ci_high": stats["ci_high"],
                    "confidence": stats["confidence"],
                    "relative_half_width": stats["relative_half_width"],
                    "sample_sufficient": stats["sufficient"],
                }
            )

    comparisons = []
    if len(selected_assets) >= 2:
        baseline = selected_assets[0]["asset_id"]
        target = selected_assets[1]["asset_id"]
        for metric in selected_metrics:
            try:
                comparisons.append(
                    compare_metric(
                        repo,
                        metric=metric,
                        baseline={
                            "asset_id": baseline,
                            "from_ts": from_ts,
                            "to_ts": to_ts,
                            "condition": conditions[0] if conditions else None,
                        },
                        target={
                            "asset_id": target,
                            "from_ts": from_ts,
                            "to_ts": to_ts,
                            "condition": conditions[0] if conditions else None,
                        },
                    )
                )
            except (LookupError, ValueError):
                continue

    evidence_digest = hashlib.sha256(
        _canonical(
            [
                {"reading_id": r["reading_id"], "signal_sha256": r["signal_sha256"]}
                for r in readings
            ]
        )
    ).hexdigest()
    signals_block = []
    unavailable_signals = []
    for asset in selected_assets:
        candidates = [
            r for r in readings if r["asset_id"] == asset["asset_id"]
        ]
        if not candidates:
            continue
        candidates.sort(
            key=lambda r: (r["recorded_at"], r["sensor_id"]), reverse=True
        )
        signal = None
        representative = None
        last_error = None
        for candidate in candidates:
            try:
                signal = build_signal(
                    repo,
                    asset_id=asset["asset_id"],
                    reading_id=candidate["reading_id"],
                )
                representative = candidate
                break
            except (LookupError, ValueError, RuntimeError) as exc:
                last_error = exc
        if signal is None or representative is None:
            unavailable_signals.append(
                {
                    "asset_id": asset["asset_id"],
                    "reading_id": candidates[0]["reading_id"],
                    "reason": str(last_error) if last_error else "senal no disponible",
                }
            )
            continue
        signals_block.append(
            {
                "asset_id": asset["asset_id"],
                "asset_name": asset["name"],
                "reading_id": representative["reading_id"],
                "sensor_id": representative["sensor_id"],
                "recorded_at": representative["recorded_at"],
                "condition": representative["condition"],
                "provenance": representative["provenance"],
                "signal_sha256": signal["signal_sha256"],
                "sample_rate_hz": signal["sample_rate_hz"],
                "samples": signal["samples"],
                "waveform": signal["waveform"],
                "spectrum": {
                    "freqs_hz": signal["spectrum"]["freqs_hz"],
                    "amplitude": signal["spectrum"]["amplitude"],
                    "unit": signal["spectrum"]["unit"],
                    "peak_hz": signal["spectrum"]["peak_hz"],
                    "window": signal["spectrum"]["window"],
                },
                "not_spl": bool(signal.get("not_spl", True)),
            }
        )
    provenance_counts: Dict[str, int] = {}
    for reading in readings:
        provenance_counts[reading["provenance"]] = (
            provenance_counts.get(reading["provenance"], 0) + 1
        )
    provenance_block, limitations_block, sources_block = _provenance_block(
        readings, provenance_counts
    )

    content = {
        "schema_version": SCHEMA_VERSION,
        "platform_version": PLATFORM_VERSION,
        "data_version": DATA_VERSION,
        "report_type": "technical_report",
        "title": title.strip(),
        "author": author.strip(),
        "scope": {
            "asset_ids": [a["asset_id"] for a in selected_assets],
            "asset_names": [a["name"] for a in selected_assets],
            "from": from_ts,
            "to": to_ts,
            "conditions": conditions,
            "metrics": selected_metrics,
            "readings": len(readings),
            "sensors": sorted({r["sensor_id"] for r in readings}),
        },
        "provenance": provenance_block,
        "units": {
            metric: dict(INDICATOR_SPECS[metric]) for metric in selected_metrics
        },
        "metrics": metrics_block,
        "comparisons": comparisons,
        "alarms": _alarm_summary(readings),
        "sample_sufficiency": {
            "criterion": "n>=3 y semiancho relativo del IC95 <= 0.20",
            "all_sufficient": all(m["sample_sufficient"] for m in metrics_block),
        },
        "evidence": {
            "reading_ids": [r["reading_id"] for r in readings],
            "signal_sha256_digest": evidence_digest,
            "signal_hashes": sorted({r["signal_sha256"] for r in readings}),
        },
        "signals": signals_block,
        "unavailable_signals": unavailable_signals,
        "limitations": limitations_block,
        "scientific_sources": sources_block,
        "model_version": "not_applicable_no_inference_model",
        "result_type": "heuristic_estimate",
        "not_a_diagnosis": True,
        "claim": "informe descriptivo de magnitudes medidas; no es diagnostico",
    }
    if repo.capture_scope:
        content["evidence"]["capture"] = [
            {"reading_id": r["reading_id"], "recorded_at": r["recorded_at"],
             "asset_id": r["asset_id"], **r["metadata"]} for r in readings
        ]
    content_sha = hashlib.sha256(_canonical(content)).hexdigest()
    report_id = f"RPT-{content_sha[:12]}"
    created_at = datetime.now(timezone.utc).isoformat()
    payload = {
        **content,
        "report_id": report_id,
        "created_at": created_at,
        "content_sha256": content_sha,
        "reproducible_sha256": content_sha,
        "reproducibility": (
            "Mismo alcance, filtros y version de datos producen el mismo "
            "content_sha256; created_at no forma parte del hash."
        ),
    }
    stored, created = repo.save_report(
        report_id=report_id,
        content_sha256=content_sha,
        created_at=created_at,
        payload=payload,
    )
    return {**stored, "created_now": created}


def report_text_lines(report: Dict[str, Any]) -> List[str]:
    lines = [
        f"AudioSense - {report['title']}",
        f"Autor: {report['author']}",
        f"Informe: {report['report_id']}",
        f"Version plataforma: {report['platform_version']}",
        f"Version datos: {report['data_version']}",
        f"SHA-256 reproducible: {report['reproducible_sha256']}",
        "",
        "ALCANCE",
        f"Activos: {', '.join(report['scope']['asset_ids'])}",
        f"Lecturas: {report['scope']['readings']}",
        f"Periodo: {report['scope']['from'] or 'inicio'} a {report['scope']['to'] or 'fin'}",
        f"Condiciones: {', '.join(report['scope']['conditions']) or 'todas'}",
        f"Modelo: {report['model_version']}",
        f"Evidencia: {len(report['evidence']['reading_ids'])} lecturas; "
        f"digest SHA-256 {report['evidence']['signal_sha256_digest']}",
        "",
        "METRICAS (media e IC95)",
    ]
    for item in report["metrics"]:
        ci_low = item["ci_low"]
        ci_high = item["ci_high"]
        interval = (
            f"[{ci_low:.6g}, {ci_high:.6g}]"
            if ci_low is not None and ci_high is not None
            else "no estimable"
        )
        lines.append(
            f"{item['asset_id']} | {item['metric']} | n={item['n']} | "
            f"media={item['mean']:.6g} | IC95={interval} | "
            f"{'suficiente' if item['sample_sufficient'] else 'insuficiente'}"
        )
    lines.extend(["", "COMPARACIONES"])
    if report["comparisons"]:
        for comp in report["comparisons"]:
            lines.append(
                f"{comp['metric']} | {comp['baseline']['label']} vs "
                f"{comp['target']['label']} | p={comp['comparison']['p_value']:.4g} | "
                f"d={comp['comparison']['cohen_d']} | {comp['conclusion']}"
            )
    else:
        lines.append("Sin comparacion entre activos en este alcance.")
    lines.extend(["", "SENALES REPRESENTATIVAS"])
    if report.get("signals"):
        for item in report["signals"]:
            lines.append(
                f"{item['asset_id']} | {item['reading_id']} | "
                f"{item['condition']} | {item['sample_rate_hz']:.0f} Hz | "
                f"pico {item['spectrum']['peak_hz']:.1f} Hz | "
                f"SHA-256 {item['signal_sha256']}"
            )
    else:
        lines.append("Sin senales representativas en este alcance.")
    lines.extend(["", "ALARMAS (cambio medible, no diagnostico)"])
    counts = report["alarms"]["triggered_by_rule"]
    if counts:
        for rule_id, count in sorted(counts.items()):
            lines.append(f"{rule_id}: {count} activaciones")
    else:
        lines.append("Sin activaciones en el alcance.")
    lines.extend(["", "UNIDADES Y PROCEDENCIA"])
    for metric, meta in report["units"].items():
        lines.append(f"{metric}: {meta['unit']} - {meta['description']}")
    lines.append(
        f"Procedencia: {report['provenance']['statement']}"
    )
    lines.extend(["", "LIMITACIONES"])
    lines.extend(f"- {item}" for item in report["limitations"])
    lines.extend(["", "FUENTES CIENTIFICAS"])
    lines.extend(f"- {item}" for item in report["scientific_sources"])
    lines.append("")
    lines.append(
        "Resultado heuristico y descriptivo. No es diagnostico ni prediccion."
    )
    return lines
