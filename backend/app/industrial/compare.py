"""Comparacion de firmas, bandas e indicadores F10.3.

Las comparaciones son estimaciones heuristicas con intervalo e incertidumbre;
no identifican causas ni fallos. Si la muestra es insuficiente se declara
explicitamente y no se emite conclusion.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np

from app.industrial import statistics
from app.industrial.dashboard import build_signal
from app.industrial.domain import INDICATOR_SPECS, PLATFORM_VERSION, SCHEMA_VERSION
from app.industrial.repository import PlatformRepository

BANDS = (
    "band_rel_0_500",
    "band_rel_500_1000",
    "band_rel_1000_2000",
    "band_rel_2000_4000",
    "band_rel_4000_8000",
)


def collect_values(
    repo: PlatformRepository, filters: Dict[str, Any], metric: str
) -> List[float]:
    if metric not in INDICATOR_SPECS:
        raise ValueError(f"indicador no declarado: {metric!r}")
    values: List[float] = []
    page = 1
    while True:
        result = repo.query_readings(
            asset_id=filters.get("asset_id"),
            sensor_id=filters.get("sensor_id"),
            from_ts=filters.get("from_ts"),
            to_ts=filters.get("to_ts"),
            provenance=filters.get("provenance"),
            condition=filters.get("condition"),
            page=page,
            per_page=200,
            order="asc",
        )
        for item in result["items"]:
            indicators = item.get("indicators")
            if not isinstance(indicators, dict) or metric not in indicators:
                raise ValueError(
                    f"lectura {item.get('reading_id')} sin indicador {metric}"
                )
            raw = indicators[metric]
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                raise ValueError(
                    f"lectura {item.get('reading_id')} con indicador no numerico {metric}"
                )
            try:
                number = float(raw)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(
                    f"lectura {item.get('reading_id')} con indicador invalido {metric}"
                ) from exc
            if not math.isfinite(number):
                raise ValueError(
                    f"lectura {item.get('reading_id')} con indicador no finito {metric}"
                )
            values.append(number)
        if not result["has_next"]:
            break
        page += 1
    if not values:
        raise LookupError("no hay lecturas para los filtros indicados")
    return values


def _label(filters: Dict[str, Any]) -> str:
    parts = []
    if filters.get("asset_id"):
        parts.append(str(filters["asset_id"]))
    if filters.get("condition"):
        parts.append(str(filters["condition"]))
    if filters.get("from_ts") or filters.get("to_ts"):
        parts.append(f"{filters.get('from_ts') or 'inicio'}..{filters.get('to_ts') or 'fin'}")
    return " / ".join(parts) or "grupo"


def compare_metric(
    repo: PlatformRepository,
    *,
    metric: str,
    baseline: Dict[str, Any],
    target: Dict[str, Any],
) -> Dict[str, Any]:
    baseline_values = collect_values(repo, baseline, metric)
    target_values = collect_values(repo, target, metric)
    baseline_stats = statistics.confidence_interval(baseline_values)
    target_stats = statistics.confidence_interval(target_values)
    try:
        test = statistics.welch_test(baseline_values, target_values)
    except ValueError as exc:
        test = {
            "difference": baseline_stats["mean"] - target_stats["mean"],
            "se": None,
            "df": None,
            "t": None,
            "p_value": None,
            "reliable": False,
            "numeric_warning": str(exc),
            "confidence": statistics.CONFIDENCE,
            "ci_low": None,
            "ci_high": None,
            "cohen_d": None,
            "effect_label": None,
            "n_first": len(baseline_values),
            "n_second": len(target_values),
            "mean_first": baseline_stats["mean"],
            "mean_second": target_stats["mean"],
            "result_type": "heuristic_estimate",
            "is_diagnosis": False,
        }
    sufficient = bool(
        baseline_stats["sufficient"] and target_stats["sufficient"]
    )
    if not test.get("reliable", True):
        conclusion = "estimacion no fiable por precision numerica; no se emite conclusion"
    elif not sufficient:
        conclusion = "sin muestra suficiente; no se emite conclusion"
    elif test["p_value"] < 0.05 and abs(test["cohen_d"] or 0.0) >= 0.2:
        conclusion = "diferencia medible entre grupos"
    else:
        conclusion = "sin diferencia concluyente en esta muestra"
    return {
        "schema_version": SCHEMA_VERSION,
        "platform_version": PLATFORM_VERSION,
        "metric": metric,
        "indicator": dict(INDICATOR_SPECS[metric]),
        "baseline": {"label": _label(baseline), "filters": baseline, **baseline_stats},
        "target": {"label": _label(target), "filters": target, **target_stats},
        "comparison": test,
        "sample_sufficient": sufficient,
        "conclusion": conclusion,
        "result_type": "heuristic_estimate",
        "is_diagnosis": False,
        "claim": "comparacion de magnitudes medidas; no es diagnostico de falla",
        "method": {
            "confidence_interval": "t de Student (Student 1908; NIST/SEMATECH)",
            "mean_test": "Welch (1947), varianzas desiguales",
            "effect_size": "d de Cohen (1988)",
            "sufficiency": "n>=3 y semiancho relativo <= 0.20",
        },
    }


def _cosine(first: List[float], second: List[float]) -> Optional[float]:
    a = np.asarray(first, dtype=float)
    b = np.asarray(second, dtype=float)
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denominator <= 0.0:
        return None
    return float(np.dot(a, b) / denominator)


def compare_signals(
    repo: PlatformRepository,
    *,
    baseline_asset: str,
    target_asset: str,
    sensor_id: Optional[str] = None,
    baseline_sensor_id: Optional[str] = None,
    target_sensor_id: Optional[str] = None,
    baseline_condition: Optional[str] = None,
    target_condition: Optional[str] = None,
) -> Dict[str, Any]:
    baseline_sensor = (
        baseline_sensor_id or sensor_id or f"{baseline_asset}-mic"
    )
    target_sensor = target_sensor_id or sensor_id or f"{target_asset}-mic"

    def latest(asset: str, sensor: str, condition: Optional[str]):
        result = repo.query_readings(
            asset_id=asset,
            sensor_id=sensor,
            condition=condition,
            page=1,
            per_page=1,
            order="desc",
        )
        if not result["items"]:
            raise LookupError("no hay lectura para la comparacion")
        return result["items"][0]

    baseline_reading = latest(baseline_asset, baseline_sensor, baseline_condition)
    target_reading = latest(target_asset, target_sensor, target_condition)
    baseline_signal = build_signal(
        repo, asset_id=baseline_asset, reading_id=baseline_reading["reading_id"]
    )
    target_signal = build_signal(
        repo, asset_id=target_asset, reading_id=target_reading["reading_id"]
    )
    def _bands_for(reading: Dict[str, Any]) -> Dict[str, float]:
        indicators = reading.get("indicators")
        if not isinstance(indicators, dict):
            raise ValueError("lectura sin indicadores para comparar bandas")
        result: Dict[str, float] = {}
        for band in BANDS:
            if band not in indicators:
                raise ValueError(f"lectura sin indicador de banda: {band}")
            raw = indicators[band]
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                raise ValueError(f"indicador de banda no numerico: {band}")
            try:
                number = float(raw)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"indicador de banda invalido: {band}") from exc
            if not math.isfinite(number):
                raise ValueError(f"indicador de banda no finito: {band}")
            result[band] = number
        return result

    baseline_bands = _bands_for(baseline_reading)
    target_bands = _bands_for(target_reading)
    band_comparison = [
        {
            "band": band,
            "indicator": dict(INDICATOR_SPECS[band]),
            "baseline": baseline_bands[band],
            "target": target_bands[band],
            "difference_target_minus_baseline": target_bands[band] - baseline_bands[band],
        }
        for band in BANDS
    ]
    amplitude_a = baseline_signal["spectrum"]["amplitude"]
    amplitude_b = target_signal["spectrum"]["amplitude"]
    similarity = _cosine(amplitude_a, amplitude_b)
    waveform_a = baseline_signal["waveform"]["amplitude"]
    waveform_b = target_signal["waveform"]["amplitude"]
    return {
        "schema_version": SCHEMA_VERSION,
        "platform_version": PLATFORM_VERSION,
        "baseline": {
            "asset_id": baseline_asset,
            "sensor_id": baseline_sensor,
            "reading_id": baseline_reading["reading_id"],
            "condition": baseline_reading["condition"],
            "provenance": baseline_reading["provenance"],
            "signal_sha256": baseline_reading["signal_sha256"],
        },
        "target": {
            "asset_id": target_asset,
            "sensor_id": target_sensor,
            "reading_id": target_reading["reading_id"],
            "condition": target_reading["condition"],
            "provenance": target_reading["provenance"],
            "signal_sha256": target_reading["signal_sha256"],
        },
        "bands": band_comparison,
        "spectrum": {
            "baseline_freqs_hz": baseline_signal["spectrum"]["freqs_hz"],
            "baseline_amplitude": amplitude_a,
            "target_freqs_hz": target_signal["spectrum"]["freqs_hz"],
            "target_amplitude": amplitude_b,
            "cosine_similarity": similarity,
            "unit": "amplitud lineal de la entrada",
        },
        "waveform": {
            "baseline_times_s": baseline_signal["waveform"]["times_s"],
            "baseline_amplitude": waveform_a,
            "target_times_s": target_signal["waveform"]["times_s"],
            "target_amplitude": waveform_b,
            "unit": "amplitud digital (FS=1.0)",
        },
        "result_type": "heuristic_estimate",
        "is_diagnosis": False,
        "claim": "comparacion descriptiva de firmas; no identifica falla",
    }
