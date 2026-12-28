"""Alarmas deterministas sobre cambios medibles, no diagnósticos."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List

import numpy as np

COMPARATORS = ("above", "below")


@dataclass(frozen=True)
class AlarmRule:
    rule_id: str
    feature: str
    comparator: str
    threshold: float
    unit: str
    description: str = ""

    def __post_init__(self):
        if not self.rule_id or not self.feature or not self.unit:
            raise ValueError("rule_id, feature y unit son obligatorios")
        if self.comparator not in COMPARATORS:
            raise ValueError(f"comparator no soportado: {self.comparator!r}")
        if isinstance(self.threshold, (bool, np.bool_)) or not isinstance(
            self.threshold, (int, float, np.integer, np.floating)
        ):
            raise ValueError("threshold debe ser numerico finito")
        if not np.isfinite(float(self.threshold)):
            raise ValueError("threshold debe ser finito")


def evaluate_alarm(value: float, rule: AlarmRule) -> Dict[str, Any]:
    """Evalúa un umbral determinista; no infiere una causa ni un fallo."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(
        value, (int, float, np.integer, np.floating)
    ):
        raise ValueError("value debe ser numerico finito")
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("value debe ser numerico finito") from exc
    if not np.isfinite(value):
        raise ValueError("value debe ser finito")
    if rule.comparator == "above":
        triggered = value > rule.threshold
        margin = value - rule.threshold
    else:
        triggered = value < rule.threshold
        margin = rule.threshold - value
    return {
        "rule_id": rule.rule_id,
        "feature": rule.feature,
        "value": value,
        "threshold": rule.threshold,
        "comparator": rule.comparator,
        "unit": rule.unit,
        "triggered": bool(triggered),
        "margin": float(margin),
        "result_type": "measurement_change",
        "is_diagnosis": False,
        "claim": "cambio medible configurable; no es un diagnostico de falla",
    }


def evaluate_alarms(values: Dict[str, float], rules: Iterable[AlarmRule]) -> List[Dict[str, Any]]:
    results = []
    for rule in rules:
        if rule.feature not in values:
            raise ValueError(f"falta el valor de {rule.feature!r}")
        results.append(evaluate_alarm(values[rule.feature], rule))
    return results
