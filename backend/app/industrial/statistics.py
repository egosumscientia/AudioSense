"""Estimadores estadisticos de F10 con fundamento externo.

- Intervalo de confianza de la media con distribucion t de Student
  (Student, 1908; NIST/SEMATECH, seccion 7.1.3).
- Comparacion de dos medias con varianzas distintas (Welch, 1947).
- Tamano de efecto d de Cohen (Cohen, 1988).

La implementacion usa SciPy como biblioteca numerica; las pruebas contrastan
los resultados con calculos analiticos y con la propia funcion de referencia.
"""

from __future__ import annotations

import math
import warnings
from typing import Any, Dict, Iterable, Optional, Sequence

import numpy as np
from scipy import stats

CONFIDENCE = 0.95
SUFFICIENCY_RELATIVE_HALF_WIDTH = 0.20
MIN_SUFFICIENT_N = 3


def _values(values: Iterable[float]) -> np.ndarray:
    converted = []
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError("la muestra contiene valores no numericos")
        try:
            number = float(v)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("la muestra contiene valores no numericos") from exc
        converted.append(number)
    arr = np.asarray(converted, dtype=float)
    if arr.size == 0:
        raise ValueError("la muestra no puede estar vacia")
    if not np.all(np.isfinite(arr)):
        raise ValueError("la muestra contiene NaN/Inf")
    return arr


def confidence_interval(
    values: Iterable[float], *, confidence: float = CONFIDENCE
) -> Dict[str, Any]:
    """Media, desviacion muestral, error estandar e intervalo t."""
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise ValueError("confidence debe estar en (0, 1)")
    try:
        conf = float(confidence)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("confidence debe estar en (0, 1)") from exc
    if not math.isfinite(conf) or not 0.0 < conf < 1.0:
        raise ValueError("confidence debe estar en (0, 1)")
    confidence = conf
    arr = _values(values)
    n = int(arr.size)
    mean = float(np.mean(arr))
    if n < 2:
        return {
            "n": n,
            "mean": mean,
            "sd": None,
            "se": None,
            "confidence": float(confidence),
            "t_critical": None,
            "ci_low": None,
            "ci_high": None,
            "half_width": None,
            "relative_half_width": None,
            "sufficient": False,
        }
    sd = float(np.std(arr, ddof=1))
    se = sd / math.sqrt(n)
    alpha = 1.0 - float(confidence)
    t_critical = float(stats.t.ppf(1.0 - alpha / 2.0, n - 1))
    half = t_critical * se
    relative = half / max(abs(mean), 1e-12)
    sufficient = n >= MIN_SUFFICIENT_N and relative <= SUFFICIENCY_RELATIVE_HALF_WIDTH
    return {
        "n": n,
        "mean": mean,
        "sd": sd,
        "se": se,
        "confidence": float(confidence),
        "t_critical": t_critical,
        "ci_low": mean - half,
        "ci_high": mean + half,
        "half_width": half,
        "relative_half_width": relative,
        "sufficient": bool(sufficient),
    }


def cohen_d(first: Iterable[float], second: Iterable[float]) -> Optional[float]:
    """d de Cohen con desviacion combinada; None si no hay dispersion."""
    a = _values(first)
    b = _values(second)
    if a.size < 2 or b.size < 2:
        return None
    n1, n2 = int(a.size), int(b.size)
    s1, s2 = float(np.var(a, ddof=1)), float(np.var(b, ddof=1))
    pooled = math.sqrt(((n1 - 1) * s1 + (n2 - 1) * s2) / (n1 + n2 - 2))
    if pooled <= 0.0:
        return None
    return float((float(np.mean(a)) - float(np.mean(b))) / pooled)


def effect_label(value: Optional[float]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(numeric):
        return None
    magnitude = abs(numeric)
    if magnitude < 0.2:
        return "insignificante"
    if magnitude < 0.5:
        return "pequeno"
    if magnitude < 0.8:
        return "mediano"
    return "grande"


def welch_test(
    first: Iterable[float], second: Iterable[float], *, confidence: float = CONFIDENCE
) -> Dict[str, Any]:
    """Diferencia de medias (primera - segunda) con correccion de Welch."""
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise ValueError("confidence debe estar en (0, 1)")
    try:
        conf = float(confidence)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("confidence debe estar en (0, 1)") from exc
    if not math.isfinite(conf) or not 0.0 < conf < 1.0:
        raise ValueError("confidence debe estar en (0, 1)")
    confidence = conf
    a = _values(first)
    b = _values(second)
    if a.size < 2 or b.size < 2:
        raise ValueError("Welch requiere al menos 2 observaciones por grupo")
    n1, n2 = int(a.size), int(b.size)
    m1, m2 = float(np.mean(a)), float(np.mean(b))
    v1, v2 = float(np.var(a, ddof=1)), float(np.var(b, ddof=1))
    se = math.sqrt(v1 / n1 + v2 / n2)
    if se <= 0.0:
        raise ValueError("la diferencia no es estimable: error estandar nulo")
    numerator = (v1 / n1 + v2 / n2) ** 2
    denominator = (v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1)
    df = numerator / denominator
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        result = stats.ttest_ind(a, b, equal_var=False)
    numeric_warning = any(
        issubclass(item.category, RuntimeWarning) for item in caught
    )
    t_value = float(result.statistic)
    p_value = float(result.pvalue)
    alpha = 1.0 - float(confidence)
    t_critical = float(stats.t.ppf(1.0 - alpha / 2.0, df))
    difference = m1 - m2
    half = t_critical * se
    d = cohen_d(a, b)
    return {
        "difference": difference,
        "se": se,
        "df": df,
        "t": t_value,
        "p_value": p_value,
        "reliable": not numeric_warning,
        "numeric_warning": (
            "precision numerica insuficiente; datos casi identicos"
            if numeric_warning
            else None
        ),
        "confidence": float(confidence),
        "ci_low": difference - half,
        "ci_high": difference + half,
        "cohen_d": d,
        "effect_label": effect_label(d),
        "n_first": n1,
        "n_second": n2,
        "mean_first": m1,
        "mean_second": m2,
        "result_type": "heuristic_estimate",
        "is_diagnosis": False,
    }


def finite_or_none(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def aggregate(values: Sequence[float]) -> Dict[str, Any]:
    return confidence_interval(values)
