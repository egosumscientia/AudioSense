"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  CartesianGrid,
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
  PROVENANCE_LABEL,
  STATUS_LABEL,
} from "./api";
import {
  groupReadingSeries,
  historyQueryKey,
  METRICS,
  metricMeta,
  numericDomain,
  RequestTracker,
  validateHistoryFilters,
  type HistoryDraft,
} from "./logic";

type Props = {
  initialAsset?: string;
};

type NormalizedHistory = {
  asset_id?: string;
  sensor_id?: string;
  condition?: string;
  provenance?: string;
  from?: string;
  to?: string;
  per_page: number;
};

type QueryResult = {
  key: string;
  status: "loading" | "ready" | "error";
  data?: any;
  error?: string;
};

type DetailState = {
  reading: any;
  status: "loading" | "ready" | "error";
  payload?: any;
  error?: string;
};

const PROVENANCE_OPTIONS = [
  { id: "synthetic", label: "Sintética" },
  { id: "real", label: "Real" },
  { id: "unknown", label: "Desconocida" },
];

function emptyDraft(assetId = ""): HistoryDraft {
  return {
    asset_id: assetId,
    sensor_id: "",
    condition: "",
    provenance: "",
    from: "",
    to: "",
    per_page: 25,
  };
}

function normalizeDraft(draft: HistoryDraft): NormalizedHistory {
  return {
    asset_id: draft.asset_id || undefined,
    sensor_id: draft.sensor_id || undefined,
    condition: draft.condition || undefined,
    provenance: draft.provenance || undefined,
    from: draft.from ? new Date(draft.from).toISOString() : undefined,
    to: draft.to ? new Date(draft.to).toISOString() : undefined,
    per_page: Number(draft.per_page),
  };
}

export default function HistoryPanel({ initialAsset }: Props) {
  const [catalog, setCatalog] = useState<any>(null);
  const [catalogStatus, setCatalogStatus] = useState<"loading" | "ready" | "error">("loading");
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [filters, setFilters] = useState<HistoryDraft>(() => emptyDraft(initialAsset || ""));
  const [applied, setApplied] = useState<NormalizedHistory>(() =>
    normalizeDraft(emptyDraft(initialAsset || ""))
  );
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [page, setPage] = useState(1);
  const [queryResult, setQueryResult] = useState<QueryResult | null>(null);
  const [metric, setMetric] = useState("rms_dbfs");
  const [selectedSeriesKey, setSelectedSeriesKey] = useState("");
  const [detail, setDetail] = useState<DetailState | null>(null);
  const historyTracker = useRef(new RequestTracker());
  const detailTracker = useRef(new RequestTracker());

  useEffect(() => {
    let active = true;
    setCatalogStatus("loading");
    setCatalogError(null);
    getJson("/v3/platform/catalog")
      .then((payload) => {
        if (!active) return;
        if (!payload || !Array.isArray(payload.assets)) {
          throw new Error("Respuesta de catálogo incompleta.");
        }
        setCatalog(payload);
        setCatalogStatus("ready");
      })
      .catch((err) => {
        if (!active) return;
        setCatalogError(errorMessage(err, "No se pudo cargar el catálogo."));
        setCatalogStatus("error");
      });
    return () => {
      active = false;
    };
  }, []);

  const currentKey = historyQueryKey(applied, page);

  useEffect(() => {
    const token = historyTracker.current.next();
    setQueryResult({ key: currentKey, status: "loading" });
    getJson("/v3/platform/history", {
      asset_id: applied.asset_id || undefined,
      sensor_id: applied.sensor_id || undefined,
      condition: applied.condition || undefined,
      provenance: applied.provenance || undefined,
      from: applied.from,
      to: applied.to,
      page,
      per_page: applied.per_page,
      order: "asc",
    })
      .then((payload) => {
        if (!historyTracker.current.isCurrent(token)) return;
        if (!payload || !Array.isArray(payload.items)) {
          throw new Error("Respuesta de histórico incompleta.");
        }
        if (Number(payload.page) !== Number(page) || Number(payload.per_page) !== Number(applied.per_page)) {
          throw new Error("La respuesta del histórico no corresponde a la consulta efectiva.");
        }
        setQueryResult({ key: currentKey, status: "ready", data: payload });
      })
      .catch((err) => {
        if (!historyTracker.current.isCurrent(token)) return;
        setQueryResult({
          key: currentKey,
          status: "error",
          error: errorMessage(err, "No se pudo consultar el histórico."),
        });
      });
  }, [applied, page, currentKey]);

  useEffect(() => {
    return () => {
      historyTracker.current.cancel();
      detailTracker.current.cancel();
    };
  }, []);

  useEffect(() => {
    if (initialAsset === undefined) return;
    detailTracker.current.cancel();
    const next = emptyDraft(initialAsset || "");
    setFilters(next);
    setApplied(normalizeDraft(next));
    setFieldErrors({});
    setPage(1);
    setDetail(null);
    setSelectedSeriesKey("");
  }, [initialAsset]);

  const resultMatches = queryResult?.key === currentKey;
  const isLoading = !resultMatches || queryResult?.status === "loading";
  const data = resultMatches && queryResult?.status === "ready" ? queryResult.data : null;
  const queryError = resultMatches && queryResult?.status === "error" ? queryResult.error : null;

  const sensors = useMemo(
    () =>
      (catalog?.sensors || []).filter(
        (sensor: any) => !filters.asset_id || sensor.asset_id === filters.asset_id
      ),
    [catalog, filters.asset_id]
  );

  const seriesList = useMemo(
    () => groupReadingSeries(data?.items || [], metric),
    [data, metric]
  );

  const activeSeries = useMemo(() => {
    if (seriesList.length === 0) return null;
    return (
      seriesList.find((item) => item.key === selectedSeriesKey) || seriesList[0]
    );
  }, [seriesList, selectedSeriesKey]);

  const trendDomain = useMemo(
    () => numericDomain((activeSeries?.points || []).map((point) => point.ts)),
    [activeSeries]
  );

  const metricInfo = metricMeta(metric);

  const applyFilters = (event: React.FormEvent) => {
    event.preventDefault();
    const validation = validateHistoryFilters(filters, catalog);
    if (!validation.ok || !validation.normalized) {
      setFieldErrors(validation.errors);
      return;
    }
    setFieldErrors({});
    setApplied(validation.normalized as NormalizedHistory);
    setPage(1);
    setSelectedSeriesKey("");
    detailTracker.current.cancel();
    setDetail(null);
  };

  const resetFilters = () => {
    const empty = emptyDraft("");
    setFilters(empty);
    setApplied(normalizeDraft(empty));
    setFieldErrors({});
    setPage(1);
    setDetail(null);
    setSelectedSeriesKey("");
    detailTracker.current.cancel();
  };

  const showSignal = async (reading: any) => {
    const token = detailTracker.current.next();
    setDetail({ reading, status: "loading" });
    try {
      const payload = await getJson("/v3/platform/signals", {
        asset_id: reading.asset_id,
        reading_id: reading.reading_id,
      });
      if (!detailTracker.current.isCurrent(token)) return;
      const returned = payload?.reading;
      if (
        !returned ||
        returned.reading_id !== reading.reading_id ||
        returned.asset_id !== reading.asset_id ||
        returned.sensor_id !== reading.sensor_id
      ) {
        setDetail({
          reading,
          status: "error",
          error: "La señal recibida no corresponde a la lectura seleccionada.",
        });
        return;
      }
      if (
        !payload.waveform ||
        !payload.spectrum ||
        !Array.isArray(payload.waveform.times_s) ||
        !Array.isArray(payload.waveform.amplitude) ||
        !Array.isArray(payload.spectrum.freqs_hz) ||
        !Array.isArray(payload.spectrum.amplitude)
      ) {
        setDetail({ reading, status: "error", error: "Respuesta de señal incompleta." });
        return;
      }
      setDetail({ reading, status: "ready", payload });
    } catch (err) {
      if (!detailTracker.current.isCurrent(token)) return;
      setDetail({
        reading,
        status: "error",
        error: errorMessage(err, "No se pudo cargar la señal."),
      });
    }
  };

  const closeDetail = () => {
    detailTracker.current.cancel();
    setDetail(null);
  };

  const detailWaveform = useMemo(() => {
    if (!detail?.payload?.waveform) return [];
    return (detail.payload.waveform.times_s || []).map((time: number, index: number) => ({
      time,
      amplitude: detail.payload.waveform.amplitude[index],
    }));
  }, [detail]);

  const detailSpectrum = useMemo(() => {
    if (!detail?.payload?.spectrum) return [];
    return (detail.payload.spectrum.freqs_hz || []).map((freq: number, index: number) => ({
      freq,
      amplitude: detail.payload.spectrum.amplitude[index],
    }));
  }, [detail]);

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <h2 className="text-xl font-semibold text-cyan-200">Históricos y consultas cronológicas</h2>
        <p className="text-xs text-slate-300">
          Filtros validados, paginación y resultado determinista para la misma consulta y
          versión de datos. Los registros conservan procedencia y unidades.
        </p>
        {catalogStatus === "error" && (
          <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
            {catalogError} Los filtros de catálogo no están disponibles hasta recargar la página.
          </p>
        )}

        <form onSubmit={applyFilters} aria-label="Filtros de histórico" className="mt-4 grid gap-3 md:grid-cols-3" noValidate>
          <Field label="Activo" htmlFor="history-asset" error={fieldErrors.asset_id}>
            <select
              id="history-asset"
              value={filters.asset_id}
              onChange={(event) =>
                setFilters({ ...filters, asset_id: event.target.value, sensor_id: "" })
              }
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              <option value="">Todos los activos</option>
              {(catalog?.assets || []).map((asset: any) => (
                <option key={asset.asset_id} value={asset.asset_id}>
                  {asset.name} ({asset.asset_id})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Sensor" htmlFor="history-sensor" error={fieldErrors.sensor_id}>
            <select
              id="history-sensor"
              value={filters.sensor_id}
              onChange={(event) => setFilters({ ...filters, sensor_id: event.target.value })}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              <option value="">Todos los sensores</option>
              {sensors.map((sensor: any) => (
                <option key={sensor.sensor_id} value={sensor.sensor_id}>
                  {sensor.sensor_id} ({sensor.kind})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Condición operativa" htmlFor="history-condition" error={fieldErrors.condition}>
            <select
              id="history-condition"
              value={filters.condition}
              onChange={(event) => setFilters({ ...filters, condition: event.target.value })}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              <option value="">Todas</option>
              {(catalog?.conditions || []).map((condition: any) => (
                <option key={condition.condition} value={condition.condition}>
                  {condition.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Procedencia" htmlFor="history-provenance" error={fieldErrors.provenance}>
            <select
              id="history-provenance"
              value={filters.provenance}
              onChange={(event) => setFilters({ ...filters, provenance: event.target.value })}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              <option value="">Todas</option>
              {PROVENANCE_OPTIONS.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Desde (hora local, opcional)" htmlFor="history-from" error={fieldErrors.from}>
            <input
              id="history-from"
              type="datetime-local"
              value={filters.from}
              onChange={(event) => setFilters({ ...filters, from: event.target.value })}
              aria-invalid={Boolean(fieldErrors.from)}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
            />
          </Field>
          <Field label="Hasta (hora local, opcional)" htmlFor="history-to" error={fieldErrors.to}>
            <input
              id="history-to"
              type="datetime-local"
              value={filters.to}
              onChange={(event) => setFilters({ ...filters, to: event.target.value })}
              aria-invalid={Boolean(fieldErrors.to)}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
            />
          </Field>
          <div className="flex flex-wrap items-end gap-2 md:col-span-3">
            <button
              type="submit"
              className="rounded-lg border border-cyan-500/60 bg-cyan-500/15 px-4 py-2 text-sm font-semibold text-cyan-100 hover:bg-cyan-500/25 focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              Aplicar filtros
            </button>
            <button
              type="button"
              onClick={resetFilters}
              className="rounded-lg border border-slate-600 px-4 py-2 text-sm text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              Limpiar
            </button>
            <label className="ml-auto flex items-center gap-2 text-xs text-slate-300">
              Filas por página
              <select
                value={filters.per_page}
                onChange={(event) =>
                  setFilters({ ...filters, per_page: Number(event.target.value) })
                }
                className="rounded-md border border-slate-600 bg-slate-950 px-2 py-1 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
              >
                <option value={10}>10</option>
                <option value={25}>25</option>
                <option value={50}>50</option>
              </select>
            </label>
          </div>
          {fieldErrors.range && (
            <p role="alert" className="text-xs text-rose-200 md:col-span-3">
              {fieldErrors.range}
            </p>
          )}
        </form>
      </section>

      {queryError && (
        <p role="alert" className="rounded-xl bg-rose-500/10 px-4 py-3 text-sm text-rose-100">
          {queryError}
        </p>
      )}

      <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold text-cyan-200">Tendencia</h3>
            <p className="text-xs text-slate-300">
              {data
                ? `${data.total} lecturas · página ${data.page} de ${data.pages || 1}`
                : isLoading
                ? "Consultando…"
                : "Sin consulta"}
            </p>
          </div>
          <label className="text-xs text-slate-300">
            Indicador{" "}
            <select
              value={metric}
              onChange={(event) => {
                setMetric(event.target.value);
                setSelectedSeriesKey("");
              }}
              className="ml-2 rounded-md border border-slate-600 bg-slate-950 px-2 py-1 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              {METRICS.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label} ({item.unit})
                </option>
              ))}
            </select>
          </label>
        </div>

        {data?.filters && (
          <div className="mt-2 rounded-lg border border-slate-700/60 bg-slate-950/40 px-3 py-2 text-[11px] text-slate-300">
            <span className="font-semibold text-slate-200">Consulta efectiva:</span>{" "}
            activo {data.filters.asset_id || "todos"} · sensor {data.filters.sensor_id || "todos"} ·
            condición {data.filters.condition || "todas"} · procedencia{" "}
            {data.filters.provenance || "todas"} · desde{" "}
            {data.filters.from ? formatDate(data.filters.from) : "sin límite"} · hasta{" "}
            {data.filters.to ? formatDate(data.filters.to) : "sin límite"} ·{" "}
            {data.per_page} filas/página.
          </div>
        )}

        {seriesList.length > 1 && (
          <label className="mt-3 block text-xs text-slate-300">
            Serie de la página (las lecturas heterogéneas no se unen en una misma línea){" "}
            <select
              value={activeSeries?.key || ""}
              onChange={(event) => setSelectedSeriesKey(event.target.value)}
              className="ml-2 mt-1 rounded-md border border-slate-600 bg-slate-950 px-2 py-1 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              {seriesList.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.asset_id} · {item.sensor_id} · {item.condition_label} ·{" "}
                  {PROVENANCE_LABEL[item.provenance] || item.provenance} ({item.points.length} puntos)
                </option>
              ))}
            </select>
          </label>
        )}

        <div className="mt-3 h-64 rounded-xl bg-slate-950/50 p-2">
          {isLoading ? (
            <p role="status" className="p-4 text-sm text-slate-300">Consultando histórico…</p>
          ) : !data ? (
            <p className="p-4 text-sm text-slate-300">Sin resultados disponibles.</p>
          ) : !activeSeries || activeSeries.points.length === 0 ? (
            <p className="p-4 text-sm text-slate-300">
              Sin valores numéricos para {metricInfo.label} en la página actual.
            </p>
          ) : (
            <>
              <p className="px-2 text-[11px] text-slate-300">
                Serie mostrada: {activeSeries.asset_id} · {activeSeries.sensor_id} ·{" "}
                {activeSeries.condition_label} · procedencia{" "}
                {PROVENANCE_LABEL[activeSeries.provenance] || activeSeries.provenance} · solo
                lecturas de la página actual.
              </p>
              <div
                className="h-[85%]"
                role="img"
                aria-label={`Tendencia de ${metricInfo.label} (${metricInfo.unit}) frente a fecha y hora para ${activeSeries.sensor_id} en condición ${activeSeries.condition_label}, con ${activeSeries.points.length} puntos de la página actual.`}
              >
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={activeSeries.points}>
                    <CartesianGrid strokeOpacity={0.15} vertical={false} />
                    <XAxis
                      dataKey="ts"
                      type="number"
                      domain={trendDomain}
                      scale="time"
                      tick={{ fill: "#cbd5e1", fontSize: 10 }}
                      tickFormatter={(value) => formatDate(Number(value))}
                      label={{ value: "Fecha y hora", position: "insideBottom", offset: -4, fill: "#cbd5e1", fontSize: 10 }}
                    />
                    <YAxis
                      tick={{ fill: "#cbd5e1", fontSize: 10 }}
                      label={{
                        value: `${metricInfo.label} (${metricInfo.unit})`,
                        angle: -90,
                        position: "insideLeft",
                        fill: "#cbd5e1",
                        fontSize: 10,
                      }}
                    />
                    <Tooltip
                      contentStyle={{ background: "#0f172a", border: "1px solid #475569", color: "#f1f5f9" }}
                      labelFormatter={(value) => formatDate(Number(value))}
                      formatter={(value: any) => [
                        `${formatNumber(value, 4)} ${metricInfo.unit}`,
                        metricInfo.label,
                      ]}
                    />
                    <Line
                      type="linear"
                      dataKey="value"
                      stroke="#22d3ee"
                      dot={false}
                      strokeWidth={2}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </>
          )}
        </div>
        {data?.result_sha256 && (
          <p className="mt-2 text-[11px] text-slate-300">
            Resultado determinista de la consulta efectiva · SHA-256{" "}
            <span className="break-all font-mono">{data.result_sha256}</span>
          </p>
        )}
      </section>

      <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-lg font-semibold text-cyan-200">Lecturas</h3>
          <p role="status" className="text-xs text-slate-300">
            {isLoading
              ? "Consultando…"
              : data
              ? `${data.items.length} filas en esta página`
              : queryError
              ? "Consulta fallida"
              : ""}
          </p>
        </div>
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-full text-left text-xs">
            <caption className="sr-only">Lecturas filtradas con unidades y procedencia</caption>
            <thead className="text-slate-300">
              <tr>
                <th className="px-2 py-2">Fecha</th>
                <th className="px-2 py-2">Activo / sensor</th>
                <th className="px-2 py-2">Condición</th>
                <th className="px-2 py-2">Procedencia</th>
                <th className="px-2 py-2">RMS (dBFS)</th>
                <th className="px-2 py-2">Dominante (Hz)</th>
                <th className="px-2 py-2">Cresta (adimensional)</th>
                <th className="px-2 py-2">Señal</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {isLoading && (
                <tr>
                  <td colSpan={8} className="px-2 py-3 text-slate-300">
                    Consultando lecturas…
                  </td>
                </tr>
              )}
              {!isLoading &&
                data?.items.map((item: any) => (
                  <tr key={item.reading_id}>
                    <td className="px-2 py-2 text-slate-300">{formatDate(item.recorded_at)}</td>
                    <td className="px-2 py-2 text-slate-200">
                      {item.asset_id}
                      <span className="text-slate-400"> · {item.sensor_id}</span>
                    </td>
                    <td className="px-2 py-2 text-slate-300">{item.condition_label}</td>
                    <td className="px-2 py-2">
                      <span className="rounded border border-slate-600 px-1.5 py-0.5 text-[10px] uppercase text-slate-200">
                        {PROVENANCE_LABEL[item.provenance] || item.provenance}
                      </span>
                    </td>
                    <td className="px-2 py-2 text-cyan-200">
                      {formatNumber(item.indicators?.rms_dbfs)} dBFS
                    </td>
                    <td className="px-2 py-2 text-slate-300">
                      {formatNumber(item.indicators?.dominant_hz, 1)} Hz
                    </td>
                    <td className="px-2 py-2 text-slate-300">
                      {formatNumber(item.indicators?.crest_factor)}
                    </td>
                    <td className="px-2 py-2">
                      <button
                        type="button"
                        onClick={() => showSignal(item)}
                        className="rounded border border-slate-600 px-2 py-1 text-[11px] text-cyan-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                        aria-label={`Ver señal de ${item.reading_id}`}
                      >
                        Ver
                      </button>
                    </td>
                  </tr>
                ))}
              {!isLoading && data && data.items.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-2 py-3 text-slate-300">
                    No hay lecturas para los filtros aplicados.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <nav aria-label="Paginación de lecturas" className="mt-4 flex flex-wrap items-center justify-between gap-2 text-xs">
          <button
            type="button"
            disabled={!data?.has_prev || isLoading}
            onClick={() => setPage((value) => Math.max(1, value - 1))}
            className="rounded-md border border-slate-600 px-3 py-1 text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-40"
          >
            Anterior
          </button>
          <span className="text-slate-300">
            Página {data?.page ?? page} de {data?.pages ?? 1} · {data?.total ?? 0} lecturas
          </span>
          <button
            type="button"
            disabled={!data?.has_next || isLoading}
            onClick={() => setPage((value) => value + 1)}
            className="rounded-md border border-slate-600 px-3 py-1 text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-40"
          >
            Siguiente
          </button>
        </nav>
      </section>

      {detail && (
        <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-lg font-semibold text-cyan-200">
              Señal de la lectura {detail.reading.reading_id}
            </h3>
            <button
              type="button"
              onClick={closeDetail}
              className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              Cerrar
            </button>
          </div>
          {detail.status === "loading" ? (
            <p role="status" className="mt-3 text-sm text-slate-300">
              Cargando señal de {detail.reading.reading_id}…
            </p>
          ) : detail.status === "error" ? (
            <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
              {detail.error}
            </p>
          ) : detail.payload ? (
            <>
              <p className="mt-1 text-xs text-slate-300">
                Lectura devuelta: {detail.payload.reading.reading_id} ·{" "}
                {detail.payload.reading.asset_id} / {detail.payload.reading.sensor_id} ·{" "}
                {formatDate(detail.payload.reading.recorded_at)} · condición{" "}
                {detail.payload.reading.condition_label} · procedencia{" "}
                {PROVENANCE_LABEL[detail.payload.provenance] || detail.payload.provenance} ·
                calibración {detail.payload.calibration_status} · salud{" "}
                {STATUS_LABEL[detail.payload.reading.acquisition_health?.status] ||
                  detail.payload.reading.acquisition_health?.status ||
                  "—"}{" "}
                · {detail.payload.reconstructed ? "reconstruida desde semilla sintética" : "verificada"}
              </p>
              <p className="text-xs text-slate-300">
                {formatNumber(detail.payload.sample_rate_hz, 0)} Hz ·{" "}
                {detail.payload.samples} muestras · {formatNumber(detail.payload.duration_s, 3)} s ·
                clase {detail.payload.data_class} · {detail.payload.units_policy} · SHA-256{" "}
                <span className="break-all font-mono">{detail.payload.signal_sha256}</span>
              </p>
              <div className="mt-4 grid gap-6 lg:grid-cols-2">
                <figure>
                  <figcaption className="mb-2 text-xs text-slate-300">
                    Forma de onda · amplitud ({detail.payload.waveform.unit}) frente a tiempo (s)
                  </figcaption>
                  <div
                    className="h-52 rounded-xl bg-slate-950/50 p-2"
                    role="img"
                    aria-label={`Forma de onda de ${detail.payload.reading.reading_id}: tiempo en segundos y amplitud en ${detail.payload.waveform.unit}.`}
                  >
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={detailWaveform}>
                        <CartesianGrid strokeOpacity={0.15} vertical={false} />
                        <XAxis
                          dataKey="time"
                          type="number"
                          domain={["dataMin", "dataMax"]}
                          tick={{ fill: "#cbd5e1", fontSize: 10 }}
                          tickFormatter={(value) => formatNumber(value, 3)}
                          label={{ value: "Tiempo (s)", position: "insideBottom", offset: -4, fill: "#cbd5e1", fontSize: 10 }}
                        />
                        <YAxis
                          tick={{ fill: "#cbd5e1", fontSize: 10 }}
                          tickFormatter={(value) => formatNumber(value, 3)}
                          label={{ value: `Amplitud (${detail.payload.waveform.unit})`, angle: -90, position: "insideLeft", fill: "#cbd5e1", fontSize: 10 }}
                        />
                        <Tooltip
                          contentStyle={{ background: "#0f172a", border: "1px solid #475569", color: "#f1f5f9" }}
                          formatter={(value: any) => [formatNumber(value, 5), `amplitud (${detail.payload.waveform.unit})`]}
                          labelFormatter={(value: any) => `${formatNumber(value, 5)} s`}
                        />
                        <Line type="linear" dataKey="amplitude" stroke="#22d3ee" dot={false} isAnimationActive={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </figure>
                <figure>
                  <figcaption className="mb-2 text-xs text-slate-300">
                    Espectro · ventana {detail.payload.spectrum.window} ·{" "}
                    {detail.payload.spectrum.unit} frente a frecuencia (Hz)
                  </figcaption>
                  <div
                    className="h-52 rounded-xl bg-slate-950/50 p-2"
                    role="img"
                    aria-label={`Espectro de ${detail.payload.reading.reading_id}: frecuencia en hercios y amplitud en ${detail.payload.spectrum.unit}.`}
                  >
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={detailSpectrum}>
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
                          label={{ value: detail.payload.spectrum.unit, angle: -90, position: "insideLeft", fill: "#cbd5e1", fontSize: 10 }}
                        />
                        <Tooltip
                          contentStyle={{ background: "#0f172a", border: "1px solid #475569", color: "#f1f5f9" }}
                          formatter={(value: any) => [formatNumber(value, 6), detail.payload.spectrum.unit]}
                          labelFormatter={(value: any) => `${formatNumber(value, 1)} Hz`}
                        />
                        <Line type="linear" dataKey="amplitude" stroke="#f59e0b" dot={false} isAnimationActive={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </figure>
              </div>
            </>
          ) : null}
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
