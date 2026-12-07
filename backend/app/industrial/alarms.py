"""Alarmas deterministas de F10: cambios medibles, nunca diagnosticos."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

from app.industrial.domain import Reading
from app.lab.alarms import AlarmRule, evaluate_alarms

DEFAULT_RULES = (
    AlarmRule(
        rule_id="f10-nivel-alto",
        feature="rms_dbfs",
        comparator="above",
        threshold=-13.0,
        unit="dBFS",
        description="Nivel RMS por encima del umbral configurado.",
    ),
    AlarmRule(
        rule_id="f10-nivel-bajo",
        feature="rms_dbfs",
        comparator="below",
        threshold=-20.0,
        unit="dBFS",
        description="Nivel RMS por debajo del umbral configurado.",
    ),
    AlarmRule(
        rule_id="f10-cresta-alta",
        feature="crest_factor",
        comparator="above",
        threshold=2.2,
        unit="adimensional",
        description="Factor de cresta por encima del umbral configurado.",
    ),
    AlarmRule(
        rule_id="f10-envolvente-alta",
        feature="envelope_cv",
        comparator="above",
        threshold=0.35,
        unit="adimensional",
        description="Variacion de envolvente por encima del umbral.",
    ),
)


def evaluate_reading(
    reading: Reading | Dict[str, Any],
    rules: Iterable[AlarmRule] = DEFAULT_RULES,
) -> List[Dict[str, Any]]:
    indicators = (
        reading.indicators if isinstance(reading, Reading) else reading["indicators"]
    )
    active_rules = tuple(rules)
    values = {
        rule.feature: float(indicators[rule.feature])
        for rule in active_rules
        if rule.feature in indicators
    }
    results = evaluate_alarms(
        values, [r for r in active_rules if r.feature in values]
    )
    return [
        {
            **result,
            "asset_id": (
                reading.asset_id
                if isinstance(reading, Reading)
                else reading["asset_id"]
            ),
            "sensor_id": (
                reading.sensor_id
                if isinstance(reading, Reading)
                else reading["sensor_id"]
            ),
            "reading_id": (
                reading.reading_id
                if isinstance(reading, Reading)
                else reading["reading_id"]
            ),
            "recorded_at": (
                reading.recorded_at
                if isinstance(reading, Reading)
                else reading["recorded_at"]
            ),
        }
        for result in results
    ]


def active_alarms(
    readings: Iterable[Reading | Dict[str, Any]],
    rules: Iterable[AlarmRule] = DEFAULT_RULES,
) -> List[Dict[str, Any]]:
    alarms = []
    for reading in readings:
        alarms.extend(
            alarm for alarm in evaluate_reading(reading, rules) if alarm["triggered"]
        )
    return alarms


def rules_as_dicts(rules: Iterable[AlarmRule] = DEFAULT_RULES) -> List[Dict[str, Any]]:
    return [
        {
            "rule_id": rule.rule_id,
            "feature": rule.feature,
            "comparator": rule.comparator,
            "threshold": rule.threshold,
            "unit": rule.unit,
            "description": rule.description,
            "result_type": "measurement_change",
            "is_diagnosis": False,
        }
        for rule in rules
    ]
