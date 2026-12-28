"""Sincronizacion, alineacion y correlacion multisensor (F09.7).

Metodos implementados y contrastados numericamente:

- Remuestreo polifasico con filtro antialias (Smith, Spectral Audio Signal
  Processing; filtros de Smith/Butterworth).
- Retardo por correlacion cruzada normalizada y pico parabolico (teorema de
  correlacion de la DFT; NIST/SEMATECH para asociacion). La incertidumbre se
  estima por segmentos (Efron, bootstrap/jackknife); no se presenta como cota
  de Cramer-Rao.
- Retardo independiente por pendiente de fase DFT para validacion.
- Deriva por regresion lineal (NIST/SEMATECH) con error estandar.
- Correlacion de Pearson con variables operativas y valor p (Student).

No se emiten diagnosticos ni deteccion inteligente.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy import signal, stats

from app.acquisition.contracts import CalibrationStatus


@dataclass(frozen=True)
class SignalSegment:
    stream_id: str
    channel_ids: Tuple[str, ...]
    units: Tuple[str, ...]
    start_time_ns: int
    sample_rate_hz: float
    payload: np.ndarray = field(repr=False, compare=False)
    provenance: str = "synthetic"
    calibration_status: str = CalibrationStatus.UNKNOWN.value

    def __post_init__(self):
        if not self.stream_id or not self.channel_ids:
            raise ValueError("stream_id y channel_ids obligatorios")
        try:
            raw = np.asarray(self.payload)
        except Exception as exc:
            raise ValueError("payload invalido") from exc
        if raw.dtype.kind == "b" or raw.dtype.kind not in "iuf":
            raise ValueError("payload debe ser numerico no booleano")
        try:
            data = np.ascontiguousarray(np.asarray(self.payload, dtype=float))
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("payload invalido") from exc
        if data.ndim == 1:
            data = data.reshape(-1, 1)
        if data.ndim != 2 or data.shape[0] < 1 or data.shape[1] != len(self.channel_ids):
            raise ValueError("payload no coincide con channel_ids")
        if not np.all(np.isfinite(data)):
            raise ValueError("payload contiene valores no finitos")
        if isinstance(self.sample_rate_hz, bool) or not isinstance(self.sample_rate_hz, (int, float)) or not np.isfinite(self.sample_rate_hz) or self.sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz invalida")
        if isinstance(self.start_time_ns, bool) or not isinstance(self.start_time_ns, (int, np.integer)) or int(self.start_time_ns) < 0:
            raise ValueError("start_time_ns debe ser >= 0")
        if len(self.units) != len(self.channel_ids):
            raise ValueError("units no coincide con canales")
        if len(set(self.channel_ids)) != len(self.channel_ids):
            raise ValueError("channel_ids duplicados")
        if self.provenance not in ("real", "synthetic", "unknown"):
            raise ValueError("provenance invalida")
        object.__setattr__(self, "payload", data)
        object.__setattr__(self, "channel_ids", tuple(self.channel_ids))
        object.__setattr__(self, "units", tuple(self.units))

    @property
    def n_samples(self) -> int:
        return int(self.payload.shape[0])

    @property
    def duration_ns(self) -> int:
        return int(round(self.n_samples / self.sample_rate_hz * 1e9))

    @property
    def end_time_ns(self) -> int:
        return int(self.start_time_ns) + self.duration_ns

    def time_ns(self) -> np.ndarray:
        return self.start_time_ns + np.round(
            np.arange(self.n_samples) * 1e9 / self.sample_rate_hz
        ).astype(np.int64)


@dataclass(frozen=True)
class ResampleResult:
    payload: np.ndarray = field(repr=False, compare=False)
    source_rate_hz: float
    target_rate_hz: float
    up: int
    down: int

    def as_dict(self) -> Dict[str, Any]:
        return {
            "source_rate_hz": self.source_rate_hz,
            "target_rate_hz": self.target_rate_hz,
            "up": self.up,
            "down": self.down,
            "samples": int(self.payload.shape[0]),
        }


@dataclass(frozen=True)
class DelayEstimate:
    delay_samples: float
    delay_seconds: float
    correlation: float
    method: str
    uncertainty_samples: float
    segment_delays: Tuple[float, ...] = ()
    n_samples: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "delay_samples": self.delay_samples,
            "delay_seconds": self.delay_seconds,
            "correlation": self.correlation,
            "method": self.method,
            "uncertainty_samples": self.uncertainty_samples,
            "segment_delays": list(self.segment_delays),
            "n_samples": self.n_samples,
        }


@dataclass(frozen=True)
class DriftEstimate:
    ppm: float
    intercept_ns: float
    residual_std_ns: float
    max_abs_residual_ns: float
    slope_standard_error_ppm: float
    n: int

    def as_dict(self) -> Dict[str, Any]:
        return {
            "ppm": self.ppm,
            "intercept_ns": self.intercept_ns,
            "residual_std_ns": self.residual_std_ns,
            "max_abs_residual_ns": self.max_abs_residual_ns,
            "slope_standard_error_ppm": self.slope_standard_error_ppm,
            "n": self.n,
        }


@dataclass(frozen=True)
class DiscontinuityEvent:
    kind: str
    index: int
    delta_ns: int
    nominal_ns: int
    missing_samples: int

    def as_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "index": int(self.index),
            "delta_ns": int(self.delta_ns),
            "nominal_ns": int(self.nominal_ns),
            "missing_samples": int(self.missing_samples),
        }


@dataclass(frozen=True)
class TimingReport:
    samples: int
    duration_ns: int
    expected_samples: int
    missing_samples: int
    jitter_std_ns: float
    discontinuities: Tuple[DiscontinuityEvent, ...]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "samples": self.samples,
            "duration_ns": self.duration_ns,
            "expected_samples": self.expected_samples,
            "missing_samples": self.missing_samples,
            "jitter_std_ns": self.jitter_std_ns,
            "discontinuities": [event.as_dict() for event in self.discontinuities],
        }


@dataclass(frozen=True)
class AlignedSignals:
    time_ns: np.ndarray = field(repr=False, compare=False)
    time_s: np.ndarray = field(repr=False, compare=False)
    data: np.ndarray = field(repr=False, compare=False)
    valid: np.ndarray = field(repr=False, compare=False)
    channel_ids: Tuple[str, ...]
    units: Tuple[str, ...]
    stream_ids: Tuple[str, ...]
    sample_rate_hz: float

    def as_dict(self) -> Dict[str, Any]:
        return {
            "samples": int(self.data.shape[0]),
            "channels": int(self.data.shape[1]),
            "channel_ids": list(self.channel_ids),
            "units": list(self.units),
            "stream_ids": list(self.stream_ids),
            "sample_rate_hz": self.sample_rate_hz,
            "valid_samples": int(np.count_nonzero(self.valid)),
            "missing_samples": int(self.valid.size - np.count_nonzero(self.valid)),
            "start_time_ns": int(self.time_ns[0]) if self.time_ns.size else None,
            "end_time_ns": int(self.time_ns[-1]) if self.time_ns.size else None,
        }


@dataclass(frozen=True)
class VariableCorrelation:
    correlation: float
    lag_samples: int
    lag_seconds: float
    p_value: float
    n: int
    method: str = "pearson_cross_correlation"

    def as_dict(self) -> Dict[str, Any]:
        return {
            "correlation": self.correlation,
            "lag_samples": int(self.lag_samples),
            "lag_seconds": self.lag_seconds,
            "p_value": self.p_value,
            "n": int(self.n),
            "method": self.method,
        }


def _fraction_ratio(source_rate: float, target_rate: float) -> Tuple[int, int]:
    ratio = Fraction(float(target_rate) / float(source_rate)).limit_denominator(100_000)
    up, down = ratio.numerator, ratio.denominator
    if up > 100_000 or down > 100_000:
        raise ValueError("relacion de remuestreo excesiva")
    return up, down


def resample_payload(
    payload: Sequence[float] | np.ndarray,
    source_rate_hz: float,
    target_rate_hz: float,
    *,
    axis: int = 0,
) -> ResampleResult:
    """Remuestreo polifasico con filtro antialias incorporado."""

    data = np.asarray(payload, dtype=float)
    if not np.all(np.isfinite(data)):
        raise ValueError("payload no finito")
    if source_rate_hz <= 0 or target_rate_hz <= 0:
        raise ValueError("frecuencias deben ser > 0")
    if abs(source_rate_hz - target_rate_hz) < 1e-12:
        return ResampleResult(data.copy(), float(source_rate_hz), float(target_rate_hz), 1, 1)
    up, down = _fraction_ratio(source_rate_hz, target_rate_hz)
    resampled = signal.resample_poly(data, up, down, axis=axis, window=("kaiser", 8.0))
    return ResampleResult(
        np.asarray(resampled, dtype=float),
        float(source_rate_hz),
        float(target_rate_hz),
        up,
        down,
    )


def _cross_correlation(reference: np.ndarray, target: np.ndarray, max_lag: int):
    n = reference.size
    nfft = 1 << int(math.ceil(math.log2(max(2 * n, 2))))
    corr = np.fft.irfft(
        np.conj(np.fft.rfft(reference, nfft)) * np.fft.rfft(target, nfft), nfft
    )
    corr = np.concatenate((corr[-(n - 1) :], corr[:n])) if n > 1 else corr[:1]
    lags = np.arange(-(n - 1), n) if n > 1 else np.array([0])
    mask = np.abs(lags) <= max_lag
    corr = corr[mask]
    lags = lags[mask]
    denom = float(np.linalg.norm(reference) * np.linalg.norm(target))
    if denom <= 0:
        raise ValueError("señal nula: retardo indeterminado")
    return lags, corr / denom


def estimate_delay(
    reference: Sequence[float] | np.ndarray,
    target: Sequence[float] | np.ndarray,
    sample_rate_hz: float,
    *,
    max_lag_samples: Optional[int] = None,
    segment_count: int = 8,
) -> DelayEstimate:
    """Retardo de ``target`` respecto a ``reference`` (positivo = retraso).

    La incertidumbre es el error estandar entre los retardos por segmento;
    no es un bootstrap, un jackknife ni una cota de Cramer-Rao.
    """

    ref = np.asarray(reference, dtype=float)
    tgt = np.asarray(target, dtype=float)
    if ref.ndim != 1 or tgt.ndim != 1 or ref.size != tgt.size or ref.size < 8:
        raise ValueError("señales 1D de igual longitud y >= 8 muestras")
    if not np.all(np.isfinite(ref)) or not np.all(np.isfinite(tgt)):
        raise ValueError("señales deben ser finitas")
    max_lag = int(max_lag_samples if max_lag_samples is not None else ref.size - 1)
    if max_lag < 1:
        raise ValueError("max_lag_samples debe ser >= 1")
    lags, corr = _cross_correlation(ref, tgt, max_lag)
    peak = int(np.argmax(np.abs(corr)))
    delay = float(lags[peak])
    if 0 < peak < corr.size - 1:
        y0, y1, y2 = corr[peak - 1], corr[peak], corr[peak + 1]
        denom = y0 - 2 * y1 + y2
        if abs(denom) > 1e-15:
            delta = 0.5 * (y0 - y2) / denom
            if abs(delta) <= 1.0:
                delay += float(delta)
    segment_count = max(1, min(int(segment_count), ref.size // 8))
    segment_delays: List[float] = []
    if segment_count >= 2:
        edges = np.linspace(0, ref.size, segment_count + 1, dtype=int)
        for index in range(segment_count):
            start, end = int(edges[index]), int(edges[index + 1])
            if end - start < 8:
                continue
            seg_lags, seg_corr = _cross_correlation(
                ref[start:end], tgt[start:end], min(max_lag, (end - start) - 1)
            )
            seg_peak = int(np.argmax(np.abs(seg_corr)))
            segment_delays.append(float(seg_lags[seg_peak]))
    uncertainty = (
        float(np.std(segment_delays, ddof=1) / math.sqrt(len(segment_delays)))
        if len(segment_delays) >= 2
        else float("nan")
    )
    return DelayEstimate(
        delay_samples=delay,
        delay_seconds=delay / float(sample_rate_hz),
        correlation=float(corr[peak]),
        method="normalized_cross_correlation_parabolic",
        uncertainty_samples=uncertainty,
        segment_delays=tuple(segment_delays),
        n_samples=ref.size,
    )


def estimate_phase_delay(
    reference: Sequence[float] | np.ndarray,
    target: Sequence[float] | np.ndarray,
    sample_rate_hz: float,
) -> DelayEstimate:
    """Retardo por fase DFT en el bin dominante (banda estrecha).

    No ajusta una pendiente de fase entre frecuencias; usa un unico bin.
    """

    ref = np.asarray(reference, dtype=float)
    tgt = np.asarray(target, dtype=float)
    if ref.size != tgt.size or ref.size < 16:
        raise ValueError("señales de igual longitud y >= 16 muestras")
    window = np.hanning(ref.size)
    spectrum_ref = np.fft.rfft(ref * window)
    spectrum_tgt = np.fft.rfft(tgt * window)
    magnitude = np.abs(spectrum_ref)
    peak = int(np.argmax(magnitude[1:]) + 1)
    if magnitude[peak] <= 0:
        raise ValueError("referencia sin contenido espectral")
    frequencies = np.fft.rfftfreq(ref.size, 1.0 / float(sample_rate_hz))
    if peak >= len(frequencies) or frequencies[peak] <= 0:
        raise ValueError("frecuencia dominante invalida")
    phase = np.angle(spectrum_tgt[peak] * np.conj(spectrum_ref[peak]))
    delay = -phase / (2.0 * np.pi * frequencies[peak])
    corr = float(
        np.corrcoef(ref, tgt)[0, 1]
        if np.std(ref) > 0 and np.std(tgt) > 0
        else 0.0
    )
    return DelayEstimate(
        delay_samples=delay * sample_rate_hz,
        delay_seconds=delay,
        correlation=corr,
        method="dft_phase_single_bin_narrowband",
        uncertainty_samples=float("nan"),
        segment_delays=(),
        n_samples=ref.size,
    )


def estimate_drift(
    reference_times_ns: Sequence[int] | np.ndarray,
    device_times_ns: Sequence[int] | np.ndarray,
) -> DriftEstimate:
    """Deriva del reloj del dispositivo respecto a una referencia."""

    ref = np.asarray(reference_times_ns, dtype=float)
    dev = np.asarray(device_times_ns, dtype=float)
    if ref.ndim != 1 or dev.ndim != 1 or ref.size != dev.size or ref.size < 2:
        raise ValueError("se requieren >= 2 muestras de igual longitud")
    if not np.all(np.isfinite(ref)) or not np.all(np.isfinite(dev)):
        raise ValueError("tiempos no finitos")
    if np.all(np.diff(ref) <= 0):
        raise ValueError("reference_times_ns debe ser creciente")
    center = float(np.mean(ref))
    design = np.column_stack([ref - center, np.ones(ref.size)])
    coefficients, residuals, rank, _ = np.linalg.lstsq(design, dev, rcond=None)
    slope, intercept = float(coefficients[0]), float(coefficients[1])
    fitted = design @ coefficients
    residual = dev - fitted
    residual_std = float(np.std(residual, ddof=2)) if ref.size > 2 else 0.0
    if ref.size > 2:
        dof = ref.size - 2
        sigma2 = float(np.sum(residual**2) / dof)
        sxx = float(np.sum((ref - center) ** 2))
        slope_se = math.sqrt(sigma2 / sxx) if sxx > 0 else float("nan")
    else:
        slope_se = float("nan")
    return DriftEstimate(
        ppm=(slope - 1.0) * 1e6,
        intercept_ns=intercept,
        residual_std_ns=residual_std,
        max_abs_residual_ns=float(np.max(np.abs(residual))),
        slope_standard_error_ppm=slope_se * 1e6,
        n=int(ref.size),
    )


def detect_discontinuities(
    timestamps_ns: Sequence[int] | np.ndarray,
    nominal_period_ns: int,
    *,
    tolerance_fraction: float = 0.25,
) -> TimingReport:
    times = np.asarray(timestamps_ns, dtype=np.int64)
    if times.ndim != 1 or times.size < 2:
        raise ValueError("se requieren >= 2 timestamps")
    if int(nominal_period_ns) < 1:
        raise ValueError("nominal_period_ns debe ser >= 1")
    deltas = np.diff(times)
    nominal = int(nominal_period_ns)
    tolerance = float(tolerance_fraction) * nominal
    events: List[DiscontinuityEvent] = []
    missing = 0
    for index, delta in enumerate(deltas):
        if delta > nominal + tolerance:
            gap_samples = int(round(float(delta) / nominal)) - 1
            gap_samples = max(1, gap_samples)
            missing += gap_samples
            events.append(
                DiscontinuityEvent("gap", index + 1, int(delta), nominal, gap_samples)
            )
        elif delta < nominal - tolerance:
            events.append(
                DiscontinuityEvent("overlap", index + 1, int(delta), nominal, 0)
            )
    total_duration = int(times[-1] - times[0])
    expected = int(round(total_duration / nominal)) + 1 if total_duration > 0 else times.size
    jitter = float(np.std(deltas - nominal, ddof=1)) if deltas.size > 1 else 0.0
    return TimingReport(
        samples=int(times.size),
        duration_ns=total_duration,
        expected_samples=expected,
        missing_samples=int(missing),
        jitter_std_ns=jitter,
        discontinuities=tuple(events),
    )


def align_segments(
    segments: Sequence[SignalSegment],
    target_rate_hz: float,
    *,
    start_time_ns: Optional[int] = None,
    end_time_ns: Optional[int] = None,
) -> AlignedSignals:
    """Alinea segmentos de distinta frecuencia en una rejilla comun."""

    if not segments:
        raise ValueError("se requiere al menos un segmento")
    if target_rate_hz <= 0:
        raise ValueError("target_rate_hz debe ser > 0")
    common_start = int(start_time_ns) if start_time_ns is not None else max(
        segment.start_time_ns for segment in segments
    )
    common_end = int(end_time_ns) if end_time_ns is not None else min(
        segment.end_time_ns for segment in segments
    )
    if common_end <= common_start:
        raise ValueError("ventana comun vacia")
    count = int(math.floor((common_end - common_start) * target_rate_hz / 1e9))
    if count < 1:
        raise ValueError("rejilla comun sin muestras")
    grid_ns = common_start + np.round(
        np.arange(count) * 1e9 / target_rate_hz
    ).astype(np.int64)
    columns: List[np.ndarray] = []
    valid_columns: List[np.ndarray] = []
    channel_ids: List[str] = []
    units: List[str] = []
    stream_ids: List[str] = []
    for segment in segments:
        resampled = resample_payload(
            segment.payload, segment.sample_rate_hz, target_rate_hz, axis=0
        ).payload
        resampled_times = segment.start_time_ns + np.round(
            np.arange(resampled.shape[0]) * 1e9 / target_rate_hz
        ).astype(np.int64)
        for index, channel_id in enumerate(segment.channel_ids):
            values = resampled[:, index]
            inside = (grid_ns >= segment.start_time_ns) & (grid_ns <= segment.end_time_ns)
            interpolated = np.full(count, np.nan, dtype=float)
            if np.count_nonzero(inside) > 0:
                interpolated[inside] = np.interp(
                    grid_ns[inside].astype(float),
                    resampled_times.astype(float),
                    values,
                    left=np.nan,
                    right=np.nan,
                )
            valid = inside & np.isfinite(interpolated)
            invalid = inside & ~valid
            if np.any(invalid):
                raise ValueError(
                    f"cobertura insuficiente en {channel_id}: remuestreo incompleto"
                )
            columns.append(interpolated)
            valid_columns.append(valid)
            channel_ids.append(channel_id)
            units.append(segment.units[index])
            stream_ids.append(segment.stream_id)
    data = np.column_stack(columns)
    valid = np.column_stack(valid_columns)
    return AlignedSignals(
        time_ns=grid_ns,
        time_s=(grid_ns - common_start).astype(float) / 1e9,
        data=data,
        valid=valid,
        channel_ids=tuple(channel_ids),
        units=tuple(units),
        stream_ids=tuple(stream_ids),
        sample_rate_hz=float(target_rate_hz),
    )


def correlate_variable(
    signal_values: Sequence[float] | np.ndarray,
    sample_rate_hz: float,
    variable_times_s: Sequence[float] | np.ndarray,
    variable_values: Sequence[float] | np.ndarray,
    *,
    max_lag_s: float = 1.0,
) -> VariableCorrelation:
    """Correlacion de Pearson con variable operativa y retardo asociado."""

    values = np.asarray(signal_values, dtype=float)
    times = np.asarray(variable_times_s, dtype=float)
    variable = np.asarray(variable_values, dtype=float)
    if values.ndim != 1 or times.ndim != 1 or variable.ndim != 1:
        raise ValueError("entradas deben ser 1D")
    if values.size < 8 or times.size != variable.size or times.size < 4:
        raise ValueError("muestras insuficientes")
    if not np.all(np.isfinite(values)) or not np.all(np.isfinite(times)) or not np.all(np.isfinite(variable)):
        raise ValueError("entradas deben ser finitas")
    if sample_rate_hz <= 0 or max_lag_s < 0:
        raise ValueError("parametros invalidos")
    if np.any(np.diff(times) <= 0):
        raise ValueError("variable_times_s debe ser estrictamente creciente")
    signal_times = np.arange(values.size) / float(sample_rate_hz)
    interpolated = np.interp(signal_times, times, variable, left=np.nan, right=np.nan)
    max_lag = int(round(max_lag_s * sample_rate_hz))
    best = (0.0, 0, None)
    for lag in range(-max_lag, max_lag + 1):
        if lag >= 0:
            a = values[: values.size - lag] if lag else values
            b = interpolated[lag:]
        else:
            a = values[-lag:]
            b = interpolated[: interpolated.size + lag]
        mask = np.isfinite(a) & np.isfinite(b)
        if np.count_nonzero(mask) < 8:
            continue
        a_valid = a[mask]
        b_valid = b[mask]
        if np.std(a_valid) == 0 or np.std(b_valid) == 0:
            continue
        r = float(np.corrcoef(a_valid, b_valid)[0, 1])
        if abs(r) > abs(best[0]):
            best = (r, lag, int(np.count_nonzero(mask)))
    if best[2] is None:
        raise ValueError("sin solapamiento suficiente para correlacionar")
    r, lag, n = best
    r = max(-0.999999, min(0.999999, r))
    if n > 2:
        t_stat = r * math.sqrt((n - 2) / (1.0 - r * r))
        p_value = float(2.0 * stats.t.sf(abs(t_stat), df=n - 2))
    else:
        p_value = float("nan")
    return VariableCorrelation(
        correlation=r,
        lag_samples=int(lag),
        lag_seconds=float(lag) / float(sample_rate_hz),
        p_value=p_value,
        n=int(n),
    )
