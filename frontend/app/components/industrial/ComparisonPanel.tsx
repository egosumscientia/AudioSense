"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  errorMessage,
  formatDate,
  formatNumber,
  getJson,
  KIND_LABEL,
  PROVENANCE_LABEL,
} from "./api";
import {
  gridsCompatible,
  METRICS,
  metricMeta,
  RequestTracker,
  spectrumPoints,
  validateComparisonForm,
  type ComparisonDraft,
} from "./logic";

type Outcome = { status: "loading" | "ready" | "error"; data?: any; error?: string };
type RunState = {
  query: Required<Omit<ComparisonDraft, "from" | "to">> & { from?: string; to?: string };
  metric: Outcome;
  signals: Outcome;
};

const EMPTY_DRAFT: ComparisonDraft = {
  baselineAsset: "",
  targetAsset: "",
  baselineSensor: "",
  targetSensor: "",
  baselineCondition: "",
  targetCondition: "",
  metric: "rms_dbfs",
  from: "",
  to: "",
};

export default function ComparisonPanel() {
  const [catalog, setCatalog] = useState<any>(null);
  const [catalogStatus, setCatalogStatus] = useState<"loading" | "ready" | "error">("loading");
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [draft, setDraft] = useState<ComparisonDraft>(EMPTY_DRAFT);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [run, setRun] = useState<RunState | null>(null);
  const [loading, setLoading] = useState(false);
  const loadingRef = useRef(false);
  const tracker = useRef(new RequestTracker());

  const loadCatalog = useCallback(async () => {
    setCatalogStatus("loading");
    setCatalogError(null);
    try {
      const payload = await getJson("/v3/platform/catalog");
      if (!payload || !Array.isArray(payload.assets) || !Array.isArray(payload.conditions)) {
        throw new Error("Respuesta de catálogo incompleta.");
      }
      const assets = payload.assets || [];
      const conditions = payload.conditions || [];
      const sensors = payload.sensors || [];
      setCatalog(payload);
      setCatalogStatus("ready");
      const firstAsset = assets[0]?.asset_id || "";
      const secondAsset = (assets[1] || assets[0])?.asset_id || "";
      const firstCondition = conditions[0]?.condition || "";
      const sensorFor = (assetId: string) =>
        sensors.find((item: any) => item.asset_id === assetId)?.sensor_id || "";
      setDraft((current) => ({
        ...current,
        baselineAsset: firstAsset,
        targetAsset: secondAsset,
        baselineSensor: sensorFor(firstAsset),
        targetSensor: sensorFor(secondAsset),
        baselineCondition: firstCondition,
        targetCondition: firstCondition,
      }));
    } catch (err) {
      setCatalogError(errorMessage(err, "No se pudo cargar el catálogo."));
      setCatalogStatus("error");
    }
  }, []);

  useEffect(() => {
    loadCatalog();
    return () => tracker.current.cancel();
  }, [loadCatalog]);

  const sensorsFor = (assetId: string) =>
    (catalog?.sensors || []).filter((item: any) => item.asset_id === assetId);

  const conditions = catalog?.conditions || [];
  const assets = catalog?.assets || [];

  const selectAsset = (side: "baseline" | "target", assetId: string) => {
    const firstSensor = sensorsFor(assetId)[0]?.sensor_id || "";
    if (side === "baseline") {
      setDraft((current) => ({
        ...current,
        baselineAsset: assetId,
        baselineSensor: firstSensor,
      }));
    } else {
      setDraft((current) => ({
        ...current,
        targetAsset: assetId,
        targetSensor: firstSensor,
      }));
    }
  };

  const runComparison = async (event?: React.FormEvent) => {
    event?.preventDefault();
    if (loadingRef.current) return;
    setFieldErrors({});
    const validation = validateComparisonForm(draft, catalog);
    if (!validation.ok || !validation.normalized) {
      setFieldErrors(validation.errors);
      return;
    }
    const query = validation.normalized;
    loadingRef.current = true;
    setLoading(true);
    const token = tracker.current.next();
    setRun({
      query,
      metric: { status: "loading" },
      signals: { status: "loading" },
    });

    const metricPromise = getJson("/v3/platform/compare", {
      metric: query.metric,
      baseline_asset: query.baselineAsset,
      target_asset: query.targetAsset,
      baseline_condition: query.baselineCondition,
      target_condition: query.targetCondition,
      baseline_sensor_id: query.baselineSensor,
      target_sensor_id: query.targetSensor,
      from: query.from,
      to: query.to,
    })
      .then((data) => ({ ok: true as const, data }))
      .catch((error) => ({ ok: false as const, error }));

    const signalsPromise = getJson("/v3/platform/compare/signals", {
      baseline_asset: query.baselineAsset,
      target_asset: query.targetAsset,
      baseline_condition: query.baselineCondition,
      target_condition: query.targetCondition,
      baseline_sensor_id: query.baselineSensor,
      target_sensor_id: query.targetSensor,
    })
      .then((data) => ({ ok: true as const, data }))
      .catch((error) => ({ ok: false as const, error }));

    const [metricOutcome, signalsOutcome] = await Promise.all([metricPromise, signalsPromise]);
    if (!tracker.current.isCurrent(token)) {
      loadingRef.current = false;
      return;
    }
    setRun({
      query,
      metric: metricOutcome.ok
        ? { status: "ready", data: metricOutcome.data }
        : { status: "error", error: errorMessage(metricOutcome.error, "No se pudo ejecutar la comparación del indicador.") },
      signals: signalsOutcome.ok
        ? (signalsOutcome.data &&
           signalsOutcome.data.baseline &&
           signalsOutcome.data.target &&
           signalsOutcome.data.spectrum &&
           Array.isArray(signalsOutcome.data.bands) &&
           Array.isArray(signalsOutcome.data.spectrum.baseline_freqs_hz) &&
           Array.isArray(signalsOutcome.data.spectrum.target_freqs_hz)
            ? { status: "ready", data: signalsOutcome.data }
            : { status: "error", error: "Respuesta de comparación de señales incompleta." })
        : { status: "error", error: errorMessage(signalsOutcome.error, "No se pudieron comparar las señales.") },
    });
    loadingRef.current = false;
    setLoading(false);
  };

  const metricData = run?.metric.status === "ready" ? run.metric.data : null;
  const signalsData = run?.signals.status === "ready" ? run.signals.data : null;

  const baselineSpectrum = useMemo(
    () =>
      spectrumPoints(
        signalsData?.spectrum?.baseline_freqs_hz,
        signalsData?.spectrum?.baseline_amplitude
      ),
    [signalsData]
  );
  const targetSpectrum = useMemo(
    () =>
      spectrumPoints(
        signalsData?.spectrum?.target_freqs_hz,
        signalsData?.spectrum?.target_amplitude
      ),
    [signalsData]
  );

  const gridsOk = useMemo(() => {
    if (!signalsData?.spectrum) return false;
    const baselineFreqs = signalsData.spectrum.baseline_freqs_hz || [];
    const targetFreqs = signalsData.spectrum.target_freqs_hz || [];
    const amplitudeOk =
      Array.isArray(signalsData.spectrum.baseline_amplitude) &&
      Array.isArray(signalsData.spectrum.target_amplitude) &&
      signalsData.spectrum.baseline_amplitude.length === baselineFreqs.length &&
      signalsData.spectrum.target_amplitude.length === targetFreqs.length;
    return amplitudeOk && gridsCompatible(baselineFreqs, targetFreqs);
  }, [signalsData]);

  let overall = "";
  if (loading) overall = "Comparando…";
  else if (run) {
    const metricFailed = run.metric.status === "error";
    const signalsFailed = run.signals.status === "error";
    if (metricFailed && signalsFailed) overall = "Resultado fallido";
    else if (metricFailed || signalsFailed) overall = "Resultado parcial";
    else if (metricData && !metricData.sample_sufficient) {
      overall = "Muestra insuficiente: no se emite conclusión comparativa";
    } else overall = "Resultado completo";
  }

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <h2 className="text-xl font-semibold text-cyan-200">Comparación de firmas e indicadores</h2>
        <p className="text-xs text-slate-300">
          Comparación descriptiva entre activos, sensores y condiciones del catálogo. Incluye
          intervalo de confianza, prueba de Welch, tamaño de efecto y suficiencia muestral. No
          identifica causas ni fallas.
        </p>
        {catalogStatus === "error" && (
          <div role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
            <p>{catalogError}</p>
            <button
              type="button"
              onClick={loadCatalog}
              className="mt-2 rounded border border-rose-400/60 px-2 py-1 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-rose-300"
            >
              Reintentar catálogo
            </button>
          </div>
        )}
        {catalogStatus === "loading" && (
          <p role="status" className="mt-3 text-sm text-slate-300">Cargando catálogo…</p>
        )}
        <form onSubmit={runComparison} aria-label="Configuración de comparación" className="mt-4 grid gap-3 md:grid-cols-3" noValidate>
          <Field label="Activo base" htmlFor="compare-baseline" error={fieldErrors.baselineAsset}>
            <select
              id="compare-baseline"
              value={draft.baselineAsset}
              onChange={(event) => selectAsset("baseline", event.target.value)}
              disabled={catalogStatus !== "ready"}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            >
              <option value="">Seleccione activo</option>
              {assets.map((asset: any) => (
                <option key={asset.asset_id} value={asset.asset_id}>
                  {asset.name} ({asset.asset_id})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Activo objetivo" htmlFor="compare-target" error={fieldErrors.targetAsset}>
            <select
              id="compare-target"
              value={draft.targetAsset}
              onChange={(event) => selectAsset("target", event.target.value)}
              disabled={catalogStatus !== "ready"}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            >
              <option value="">Seleccione activo</option>
              {assets.map((asset: any) => (
                <option key={asset.asset_id} value={asset.asset_id}>
                  {asset.name} ({asset.asset_id})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Indicador" htmlFor="compare-metric" error={fieldErrors.metric}>
            <select
              id="compare-metric"
              value={draft.metric}
              onChange={(event) => setDraft({ ...draft, metric: event.target.value })}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              {METRICS.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label} ({item.unit})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Sensor base" htmlFor="compare-baseline-sensor" error={fieldErrors.baselineSensor}>
            <select
              id="compare-baseline-sensor"
              value={draft.baselineSensor}
              onChange={(event) => setDraft({ ...draft, baselineSensor: event.target.value })}
              disabled={catalogStatus !== "ready"}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            >
              <option value="">Seleccione sensor</option>
              {sensorsFor(draft.baselineAsset).map((sensor: any) => (
                <option key={sensor.sensor_id} value={sensor.sensor_id}>
                  {sensor.sensor_id} · {KIND_LABEL[sensor.kind] || sensor.kind}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Condición base" htmlFor="compare-baseline-condition" error={fieldErrors.baselineCondition}>
            <select
              id="compare-baseline-condition"
              value={draft.baselineCondition}
              onChange={(event) => setDraft({ ...draft, baselineCondition: event.target.value })}
              disabled={catalogStatus !== "ready"}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            >
              <option value="">Seleccione condición</option>
              {conditions.map((item: any) => (
                <option key={item.condition} value={item.condition}>
                  {item.label} ({item.condition})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Sensor objetivo" htmlFor="compare-target-sensor" error={fieldErrors.targetSensor}>
            <select
              id="compare-target-sensor"
              value={draft.targetSensor}
              onChange={(event) => setDraft({ ...draft, targetSensor: event.target.value })}
              disabled={catalogStatus !== "ready"}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            >
              <option value="">Seleccione sensor</option>
              {sensorsFor(draft.targetAsset).map((sensor: any) => (
                <option key={sensor.sensor_id} value={sensor.sensor_id}>
                  {sensor.sensor_id} · {KIND_LABEL[sensor.kind] || sensor.kind}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Condición objetivo" htmlFor="compare-target-condition" error={fieldErrors.targetCondition}>
            <select
              id="compare-target-condition"
              value={draft.targetCondition}
              onChange={(event) => setDraft({ ...draft, targetCondition: event.target.value })}
              disabled={catalogStatus !== "ready"}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            >
              <option value="">Seleccione condición</option>
              {conditions.map((item: any) => (
                <option key={item.condition} value={item.condition}>
                  {item.label} ({item.condition})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Desde (opcional, solo indicador)" htmlFor="compare-from" error={fieldErrors.from}>
            <input
              id="compare-from"
              type="datetime-local"
              value={draft.from}
              onChange={(event) => setDraft({ ...draft, from: event.target.value })}
              aria-invalid={Boolean(fieldErrors.from)}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
            />
          </Field>
          <Field label="Hasta (opcional, solo indicador)" htmlFor="compare-to" error={fieldErrors.to}>
            <input
              id="compare-to"
              type="datetime-local"
              value={draft.to}
              onChange={(event) => setDraft({ ...draft, to: event.target.value })}
              aria-invalid={Boolean(fieldErrors.to)}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
            />
          </Field>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={loading || catalogStatus !== "ready"}
              className="w-full rounded-lg border border-cyan-500/60 bg-cyan-500/15 px-4 py-2 text-sm font-semibold text-cyan-100 hover:bg-cyan-500/25 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-50"
            >
              {loading ? "Comparando…" : "Comparar"}
            </button>
          </div>
          {fieldErrors.range && (
            <p role="alert" className="text-xs text-rose-200 md:col-span-3">{fieldErrors.range}</p>
          )}
        </form>
        <p className="mt-2 text-[11px] text-slate-300">
          El intervalo temporal se envía únicamente a la comparación del indicador, endpoint que
          lo soporta. Los espectros y bandas usan la lectura más reciente de cada activo, sensor y
          condición, sin filtro temporal (limitación del contrato del servidor).
        </p>
      </section>

      {run && (
        <section
          aria-label="Alcance de la comparación ejecutada"
          className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-lg font-semibold text-cyan-200">Comparación ejecutada</h3>
            <span className="rounded-full border border-slate-600 px-3 py-1 text-xs font-semibold text-slate-100">
              {overall}
            </span>
          </div>
          <p className="mt-2 text-xs text-slate-300">
            Base: activo {run.query.baselineAsset} · sensor {run.query.baselineSensor} · condición{" "}
            {run.query.baselineCondition} · desde{" "}
            {run.query.from ? formatDate(run.query.from) : "sin límite"} · hasta{" "}
            {run.query.to ? formatDate(run.query.to) : "sin límite"}.
          </p>
          <p className="text-xs text-slate-300">
            Objetivo: activo {run.query.targetAsset} · sensor {run.query.targetSensor} · condición{" "}
            {run.query.targetCondition}. Indicador: {metricMeta(run.query.metric).label} (
            {metricMeta(run.query.metric).unit}).
          </p>
        </section>
      )}

      {run?.metric.status === "error" && (
        <p role="alert" className="rounded-xl bg-rose-500/10 px-4 py-3 text-sm text-rose-100">
          Comparación del indicador fallida: {run.metric.error}
        </p>
      )}

      {run?.metric.status === "ready" && metricData && (
        <>
          <section aria-label="Resultado del indicador" className="grid gap-3 md:grid-cols-4">
            <Stat
              label="Media base (IC95)"
              value={`${formatNumber(metricData.baseline.mean, 4)} ${metricData.indicator.unit}`}
              detail={
                metricData.baseline.ci_low === null
                  ? "IC no estimable"
                  : `[${formatNumber(metricData.baseline.ci_low, 3)}, ${formatNumber(metricData.baseline.ci_high, 3)}]`
              }
            />
            <Stat
              label="Media objetivo (IC95)"
              value={`${formatNumber(metricData.target.mean, 4)} ${metricData.indicator.unit}`}
              detail={
                metricData.target.ci_low === null
                  ? "IC no estimable"
                  : `[${formatNumber(metricData.target.ci_low, 3)}, ${formatNumber(metricData.target.ci_high, 3)}]`
              }
            />
            <Stat
              label="Diferencia (base − objetivo)"
              value={`${formatNumber(metricData.comparison.difference, 4)} ${metricData.indicator.unit}`}
              detail={`IC95 [${formatNumber(metricData.comparison.ci_low, 3)}, ${formatNumber(metricData.comparison.ci_high, 3)}]`}
            />
            <Stat
              label="Valor p (Welch)"
              value={formatNumber(metricData.comparison.p_value, 5)}
              detail={`d de Cohen ${formatNumber(metricData.comparison.cohen_d, 3)} (${metricData.comparison.effect_label})`}
            />
          </section>

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-lg font-semibold text-cyan-200">Conclusión descriptiva del indicador</h3>
              <span
                className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                  metricData.sample_sufficient
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                    : "border-amber-500/40 bg-amber-500/10 text-amber-200"
                }`}
              >
                {metricData.sample_sufficient ? "Muestra suficiente" : "Muestra insuficiente"}
              </span>
            </div>
            {!metricData.sample_sufficient && (
              <p className="mt-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
                Muestra insuficiente: no se emite conclusión comparativa.
              </p>
            )}
            {metricData.comparison.reliable === false && (
              <p className="mt-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
                {metricData.comparison.numeric_warning || "Estimación no fiable por precisión numérica."}
              </p>
            )}
            <p className="mt-2 text-sm text-slate-100">{metricData.conclusion}</p>
            <dl className="mt-3 grid gap-2 text-xs text-slate-200 md:grid-cols-3">
              <div>
                <dt className="text-slate-400">Grupo base</dt>
                <dd>
                  {metricData.baseline.label} · n={metricData.baseline.n} · filtros:{" "}
                  {JSON.stringify(metricData.baseline.filters)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-400">Grupo objetivo</dt>
                <dd>
                  {metricData.target.label} · n={metricData.target.n} · filtros:{" "}
                  {JSON.stringify(metricData.target.filters)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-400">Tipo de resultado</dt>
                <dd>estimación heurística, no diagnóstico</dd>
              </div>
            </dl>
            <p className="mt-3 text-xs text-slate-300">
              Método: {metricData.method.confidence_interval}; {metricData.method.mean_test};{" "}
              {metricData.method.effect_size}. Criterio de suficiencia: {metricData.method.sufficiency}.
            </p>
          </section>
        </>
      )}

      {run?.signals.status === "error" && (
        <p role="alert" className="rounded-xl bg-rose-500/10 px-4 py-3 text-sm text-rose-100">
          Comparación de señales fallida: {run.signals.error}
        </p>
      )}

      {run?.signals.status === "ready" && signalsData && (
        <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
          <h3 className="text-lg font-semibold text-cyan-200">Espectros y bandas</h3>
          <div className="mt-2 grid gap-2 text-xs text-slate-300 md:grid-cols-2">
            <p>
              <span className="font-semibold text-slate-100">Base:</span>{" "}
              {signalsData.baseline.asset_id} · sensor {signalsData.baseline.sensor_id} · condición{" "}
              {signalsData.baseline.condition} · procedencia{" "}
              {PROVENANCE_LABEL[signalsData.baseline.provenance] || signalsData.baseline.provenance} ·
              lectura {signalsData.baseline.reading_id} · SHA-256{" "}
              <span className="break-all font-mono">{signalsData.baseline.signal_sha256}</span>
            </p>
            <p>
              <span className="font-semibold text-slate-100">Objetivo:</span>{" "}
              {signalsData.target.asset_id} · sensor {signalsData.target.sensor_id} · condición{" "}
              {signalsData.target.condition} · procedencia{" "}
              {PROVENANCE_LABEL[signalsData.target.provenance] || signalsData.target.provenance} ·
              lectura {signalsData.target.reading_id} · SHA-256{" "}
              <span className="break-all font-mono">{signalsData.target.signal_sha256}</span>
            </p>
          </div>
          <p className="mt-1 text-[11px] text-slate-300">
            Alcance de espectros y bandas: lectura más reciente por activo, sensor y condición; sin
            filtro temporal (no soportado por este endpoint).
          </p>

          <div className="mt-3 rounded-lg border border-slate-700 bg-slate-950/40 px-3 py-2 text-xs text-slate-200">
            {gridsOk ? (
              signalsData.spectrum.cosine_similarity === null ||
              signalsData.spectrum.cosine_similarity === undefined ? (
                <span>Similitud coseno no calculable por el servidor (norma nula).</span>
              ) : (
                <span>
                  Rejillas de frecuencias compatibles. Similitud coseno calculada por el backend
                  (descriptiva, no diagnóstica):{" "}
                  <strong>{formatNumber(signalsData.spectrum.cosine_similarity, 4)}</strong>.
                </span>
              )
            ) : (
              <span className="text-amber-200">
                Rejillas de frecuencias incompatibles entre base y objetivo: la similitud coseno
                del servidor no es interpretable y no se muestra. No se interpola ni se recalcula.
              </span>
            )}
          </div>

          <div className="mt-4 grid gap-6 lg:grid-cols-2">
            <figure>
              <figcaption className="mb-2 text-xs text-slate-300">
                Espectro base · {signalsData.baseline.asset_id} / {signalsData.baseline.sensor_id} ·{" "}
                {signalsData.spectrum.unit} frente a frecuencia (Hz) · {baselineSpectrum.length} puntos
              </figcaption>
              <div
                className="h-64 rounded-xl bg-slate-950/50 p-2"
                role="img"
                aria-label={`Espectro base de ${signalsData.baseline.reading_id}: frecuencia en hercios y amplitud en ${signalsData.spectrum.unit}, ${baselineSpectrum.length} puntos en su rejilla original.`}
              >
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={baselineSpectrum}>
                    <CartesianGrid strokeOpacity={0.15} vertical={false} />
                    <XAxis
                      dataKey="freq"
                      type="number"
                      domain={["dataMin", "dataMax"]}
                      tick={{ fill: "#cbd5e1", fontSize: 10 }}
                      tickFormatter={(value) => formatNumber(value, 0)}
                      label={{ value: "Frecuencia (Hz)", position: "insideBottom", offset: -4, fill: "#cbd5e1", fontSize: 10 }}
                    />
                    <YAxis
                      tick={{ fill: "#cbd5e1", fontSize: 10 }}
                      tickFormatter={(value) => formatNumber(value, 4)}
                      label={{ value: signalsData.spectrum.unit, angle: -90, position: "insideLeft", fill: "#cbd5e1", fontSize: 10 }}
                    />
                    <Tooltip
                      contentStyle={{ background: "#0f172a", border: "1px solid #475569", color: "#f1f5f9" }}
                      formatter={(value: any) => [formatNumber(value, 6), signalsData.spectrum.unit]}
                      labelFormatter={(value: any) => `${formatNumber(value, 1)} Hz`}
                    />
                    <Legend />
                    <Line
                      type="linear"
                      dataKey="amplitude"
                      name="Base"
                      stroke="#22d3ee"
                      dot={false}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </figure>
            <figure>
              <figcaption className="mb-2 text-xs text-slate-300">
                Espectro objetivo · {signalsData.target.asset_id} / {signalsData.target.sensor_id} ·{" "}
                {signalsData.spectrum.unit} frente a frecuencia (Hz) · {targetSpectrum.length} puntos
              </figcaption>
              <div
                className="h-64 rounded-xl bg-slate-950/50 p-2"
                role="img"
                aria-label={`Espectro objetivo de ${signalsData.target.reading_id}: frecuencia en hercios y amplitud en ${signalsData.spectrum.unit}, ${targetSpectrum.length} puntos en su rejilla original.`}
              >
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={targetSpectrum}>
                    <CartesianGrid strokeOpacity={0.15} vertical={false} />
                    <XAxis
                      dataKey="freq"
                      type="number"
                      domain={["dataMin", "dataMax"]}
                      tick={{ fill: "#cbd5e1", fontSize: 10 }}
                      tickFormatter={(value) => formatNumber(value, 0)}
                      label={{ value: "Frecuencia (Hz)", position: "insideBottom", offset: -4, fill: "#cbd5e1", fontSize: 10 }}
                    />
                    <YAxis
                      tick={{ fill: "#cbd5e1", fontSize: 10 }}
                      tickFormatter={(value) => formatNumber(value, 4)}
                      label={{ value: signalsData.spectrum.unit, angle: -90, position: "insideLeft", fill: "#cbd5e1", fontSize: 10 }}
                    />
                    <Tooltip
                      contentStyle={{ background: "#0f172a", border: "1px solid #475569", color: "#f1f5f9" }}
                      formatter={(value: any) => [formatNumber(value, 6), signalsData.spectrum.unit]}
                      labelFormatter={(value: any) => `${formatNumber(value, 1)} Hz`}
                    />
                    <Legend />
                    <Line
                      type="linear"
                      dataKey="amplitude"
                      name="Objetivo"
                      stroke="#f59e0b"
                      dot={false}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </figure>
          </div>

          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full text-left text-xs">
              <caption className="sr-only">
                Comparación de bandas relativas; diferencia objetivo menos base
              </caption>
              <thead className="text-slate-300">
                <tr>
                  <th className="px-2 py-2">Banda</th>
                  <th className="px-2 py-2">Base</th>
                  <th className="px-2 py-2">Objetivo</th>
                  <th className="px-2 py-2">Diferencia (objetivo − base)</th>
                  <th className="px-2 py-2">Unidad</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {(signalsData.bands || []).map((band: any) => (
                  <tr key={band.band}>
                    <td className="px-2 py-2 text-slate-200">{band.indicator.label}</td>
                    <td className="px-2 py-2 text-cyan-200">{formatNumber(band.baseline, 4)}</td>
                    <td className="px-2 py-2 text-amber-200">{formatNumber(band.target, 4)}</td>
                    <td className="px-2 py-2 text-slate-200">
                      {formatNumber(band.difference_target_minus_baseline, 4)}
                    </td>
                    <td className="px-2 py-2 text-slate-300">{band.indicator.unit}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}

function Field({
  label,
  htmlFor,
  error,
  children,
}: {
  label: string;
  htmlFor: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1 block text-[11px] uppercase tracking-wide text-slate-300">
        {label}
      </label>
      {children}
      {error && (
        <p role="alert" className="mt-1 text-[11px] text-rose-200">
          {error}
        </p>
      )}
    </div>
  );
}

function Stat({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <div className="rounded-xl border border-slate-700/60 bg-slate-900/60 p-4">
      <p className="text-[11px] uppercase tracking-wide text-slate-300">{label}</p>
      <p className="mt-1 text-lg font-semibold text-cyan-100">{value}</p>
      {detail && <p className="mt-1 text-[11px] text-slate-300">{detail}</p>}
    </div>
  );
}
