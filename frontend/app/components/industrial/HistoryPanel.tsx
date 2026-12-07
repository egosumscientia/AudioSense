"use client";

import { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatDate, formatNumber, getJson } from "./api";

type Props = {
  initialAsset?: string;
};

const METRICS = [
  { id: "rms_dbfs", label: "Nivel RMS (dBFS)" },
  { id: "crest_factor", label: "Factor de cresta" },
  { id: "dominant_hz", label: "Frecuencia dominante (Hz)" },
  { id: "centroid_hz", label: "Centroide espectral (Hz)" },
  { id: "flatness", label: "Planitud espectral" },
  { id: "envelope_cv", label: "Variación de envolvente" },
];

function toIso(value: string): string | undefined {
  if (!value) return undefined;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

export default function HistoryPanel({ initialAsset }: Props) {
  const [catalog, setCatalog] = useState<any>(null);
  const [filters, setFilters] = useState<any>({
    asset_id: initialAsset || "",
    sensor_id: "",
    condition: "",
    provenance: "",
    from: "",
    to: "",
    per_page: 25,
  });
  const [applied, setApplied] = useState<any>({ ...filters, asset_id: initialAsset || "" });
  const [page, setPage] = useState(1);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [metric, setMetric] = useState("rms_dbfs");
  const [detail, setDetail] = useState<any>(null);

  useEffect(() => {
    getJson("/v3/platform/catalog")
      .then(setCatalog)
      .catch((err) => setError(err?.message || "No se pudo cargar el catálogo"));
  }, []);

  useEffect(() => {
    if (!initialAsset) return;
    const next = { ...filters, asset_id: initialAsset, sensor_id: "" };
    setFilters(next);
    setApplied(next);
    setPage(1);
    // Solo reacciona al activo solicitado desde el panel.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialAsset]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    getJson("/v3/platform/history", {
      asset_id: applied.asset_id || undefined,
      sensor_id: applied.sensor_id || undefined,
      condition: applied.condition || undefined,
      provenance: applied.provenance || undefined,
      from: toIso(applied.from),
      to: toIso(applied.to),
      page,
      per_page: applied.per_page,
      order: "asc",
    })
      .then((payload) => {
        if (!cancelled) setData(payload);
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || "No se pudo consultar el histórico");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [applied, page]);

  const sensors = useMemo(
    () =>
      (catalog?.sensors || []).filter(
        (sensor: any) => !filters.asset_id || sensor.asset_id === filters.asset_id
      ),
    [catalog, filters.asset_id]
  );

  const trend = useMemo(
    () =>
      (data?.items || []).map((item: any) => ({
        time: item.recorded_at,
        value: item.indicators?.[metric],
        asset: item.asset_id,
      })),
    [data, metric]
  );

  const applyFilters = (event: React.FormEvent) => {
    event.preventDefault();
    setApplied({ ...filters, sensor_id: filters.sensor_id });
    setPage(1);
  };

  const showSignal = async (reading: any) => {
    try {
      const signal = await getJson("/v3/platform/signals", {
        asset_id: reading.asset_id,
        reading_id: reading.reading_id,
      });
      setDetail(signal);
    } catch (err: any) {
      setError(err?.message || "No se pudo cargar la señal");
    }
  };

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <h2 className="text-xl font-semibold text-cyan-200">Históricos y consultas cronológicas</h2>
        <p className="text-xs text-slate-400">
          Filtros validados, paginación y resultado determinista para la misma consulta y
          versión de datos. Los registros conservan procedencia y unidades.
        </p>

        <form onSubmit={applyFilters} aria-label="Filtros de histórico" className="mt-4 grid gap-3 md:grid-cols-3">
          <Field label="Activo" htmlFor="history-asset">
            <select
              id="history-asset"
              value={filters.asset_id}
              onChange={(event) => setFilters({ ...filters, asset_id: event.target.value, sensor_id: "" })}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
            >
              <option value="">Todos los activos</option>
              {(catalog?.assets || []).map((asset: any) => (
                <option key={asset.asset_id} value={asset.asset_id}>
                  {asset.name} ({asset.asset_id})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Sensor" htmlFor="history-sensor">
            <select
              id="history-sensor"
              value={filters.sensor_id}
              onChange={(event) => setFilters({ ...filters, sensor_id: event.target.value })}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
            >
              <option value="">Todos los sensores</option>
              {sensors.map((sensor: any) => (
                <option key={sensor.sensor_id} value={sensor.sensor_id}>
                  {sensor.sensor_id} ({sensor.kind})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Condición operativa" htmlFor="history-condition">
            <select
              id="history-condition"
              value={filters.condition}
              onChange={(event) => setFilters({ ...filters, condition: event.target.value })}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
            >
              <option value="">Todas</option>
              {(catalog?.conditions || []).map((condition: any) => (
                <option key={condition.condition} value={condition.condition}>
                  {condition.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Procedencia" htmlFor="history-provenance">
            <select
              id="history-provenance"
              value={filters.provenance}
              onChange={(event) => setFilters({ ...filters, provenance: event.target.value })}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
            >
              <option value="">Todas</option>
              <option value="synthetic">Sintética</option>
              <option value="real">Real</option>
              <option value="unknown">Desconocida</option>
            </select>
          </Field>
          <Field label="Desde" htmlFor="history-from">
            <input
              id="history-from"
              type="datetime-local"
              value={filters.from}
              onChange={(event) => setFilters({ ...filters, from: event.target.value })}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
            />
          </Field>
          <Field label="Hasta" htmlFor="history-to">
            <input
              id="history-to"
              type="datetime-local"
              value={filters.to}
              onChange={(event) => setFilters({ ...filters, to: event.target.value })}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
            />
          </Field>
          <div className="flex items-end gap-2 md:col-span-3">
            <button
              type="submit"
              className="rounded-lg border border-cyan-500/60 bg-cyan-500/15 px-4 py-2 text-sm font-semibold text-cyan-100 hover:bg-cyan-500/25 focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              Aplicar filtros
            </button>
            <button
              type="button"
              onClick={() => {
                const reset = {
                  asset_id: "", sensor_id: "", condition: "", provenance: "",
                  from: "", to: "", per_page: 25,
                };
                setFilters(reset);
                setApplied(reset);
                setPage(1);
                setDetail(null);
              }}
              className="rounded-lg border border-slate-600 px-4 py-2 text-sm text-slate-300 hover:border-cyan-500/60"
            >
              Limpiar
            </button>
            <label className="ml-auto flex items-center gap-2 text-xs text-slate-400">
              Filas por página
              <select
                value={filters.per_page}
                onChange={(event) => {
                  const next = { ...filters, per_page: Number(event.target.value) };
                  setFilters(next);
                  setApplied(next);
                  setPage(1);
                }}
                className="rounded-md border border-slate-600 bg-slate-950 px-2 py-1 text-sm"
              >
                <option value={10}>10</option>
                <option value={25}>25</option>
                <option value={50}>50</option>
              </select>
            </label>
          </div>
        </form>
      </section>

      {error && (
        <p role="alert" className="rounded-xl bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          {error}
        </p>
      )}

      <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold text-cyan-200">Tendencia</h3>
            <p className="text-xs text-slate-400">
              {data ? `${data.total} lecturas · página ${data.page} de ${data.pages || 1}` : "Sin consulta"}
            </p>
          </div>
          <label className="text-xs text-slate-400">
            Indicador{" "}
            <select
              value={metric}
              onChange={(event) => setMetric(event.target.value)}
              className="ml-2 rounded-md border border-slate-600 bg-slate-950 px-2 py-1 text-sm"
            >
              {METRICS.map((item) => (
                <option key={item.id} value={item.id}>{item.label}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="mt-3 h-64 rounded-xl bg-slate-950/50 p-2">
          {trend.length === 0 ? (
            <p className="p-4 text-sm text-slate-400">Sin datos para los filtros aplicados.</p>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trend}>
                <CartesianGrid strokeOpacity={0.15} vertical={false} />
                <XAxis dataKey="time" tick={{ fill: "#94a3b8", fontSize: 10 }} tickFormatter={(value) => formatDate(value)} />
                <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                <Tooltip
                  contentStyle={{ background: "#0f172a", border: "1px solid #334155" }}
                  labelFormatter={(value) => formatDate(String(value))}
                  formatter={(value: any) => [
                    formatNumber(value, 4),
                    METRICS.find((item) => item.id === metric)?.label || metric,
                  ]}
                />
                <Line type="monotone" dataKey="value" stroke="#22d3ee" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
        {data?.result_sha256 && (
          <p className="mt-2 text-[11px] text-slate-500">
            Resultado determinista · SHA-256 {String(data.result_sha256).slice(0, 16)}…
          </p>
        )}
      </section>

      <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-lg font-semibold text-cyan-200">Lecturas</h3>
          <p role="status" className="text-xs text-slate-400">
            {loading ? "Consultando…" : data ? `${data.items.length} filas` : ""}
          </p>
        </div>
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-full text-left text-xs">
            <caption className="sr-only">Lecturas filtradas con unidades y procedencia</caption>
            <thead className="text-slate-400">
              <tr>
                <th className="px-2 py-2">Fecha</th>
                <th className="px-2 py-2">Activo / sensor</th>
                <th className="px-2 py-2">Condición</th>
                <th className="px-2 py-2">Procedencia</th>
                <th className="px-2 py-2">RMS</th>
                <th className="px-2 py-2">Dominante</th>
                <th className="px-2 py-2">Cresta</th>
                <th className="px-2 py-2">Señal</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {(data?.items || []).map((item: any) => (
                <tr key={item.reading_id}>
                  <td className="px-2 py-2 text-slate-300">{formatDate(item.recorded_at)}</td>
                  <td className="px-2 py-2 text-slate-200">
                    {item.asset_id}
                    <span className="text-slate-500"> · {item.sensor_id}</span>
                  </td>
                  <td className="px-2 py-2 text-slate-300">{item.condition_label}</td>
                  <td className="px-2 py-2">
                    <span className="rounded border border-slate-600 px-1.5 py-0.5 text-[10px] uppercase text-slate-300">
                      {item.provenance}
                    </span>
                  </td>
                  <td className="px-2 py-2 text-cyan-200">
                    {formatNumber(item.indicators.rms_dbfs)} dBFS
                  </td>
                  <td className="px-2 py-2 text-slate-300">
                    {formatNumber(item.indicators.dominant_hz, 1)} Hz
                  </td>
                  <td className="px-2 py-2 text-slate-300">
                    {formatNumber(item.indicators.crest_factor)}
                  </td>
                  <td className="px-2 py-2">
                    <button
                      type="button"
                      onClick={() => showSignal(item)}
                      className="rounded border border-slate-600 px-2 py-1 text-[11px] text-cyan-200 hover:border-cyan-500/60"
                      aria-label={`Ver señal de ${item.reading_id}`}
                    >
                      Ver
                    </button>
                  </td>
                </tr>
              ))}
              {data && data.items.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-2 py-3 text-slate-400">
                    No hay lecturas para los filtros aplicados.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <nav aria-label="Paginación de lecturas" className="mt-4 flex items-center justify-between gap-2 text-xs">
          <button
            type="button"
            disabled={!data?.has_prev || loading}
            onClick={() => setPage((value) => Math.max(1, value - 1))}
            className="rounded-md border border-slate-600 px-3 py-1 text-slate-300 disabled:opacity-40"
          >
            Anterior
          </button>
          <span className="text-slate-400">
            Página {data?.page ?? 1} de {data?.pages ?? 1} · {data?.total ?? 0} lecturas
          </span>
          <button
            type="button"
            disabled={!data?.has_next || loading}
            onClick={() => setPage((value) => value + 1)}
            className="rounded-md border border-slate-600 px-3 py-1 text-slate-300 disabled:opacity-40"
          >
            Siguiente
          </button>
        </nav>
      </section>

      {detail && (
        <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-lg font-semibold text-cyan-200">
              Señal {detail.reading.reading_id}
            </h3>
            <button
              type="button"
              onClick={() => setDetail(null)}
              className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-300"
            >
              Cerrar
            </button>
          </div>
          <p className="text-xs text-slate-400">
            {detail.sample_rate_hz} Hz · {detail.waveform.unit} · SHA-256{" "}
            {String(detail.signal_sha256).slice(0, 12)}…
          </p>
          <div className="mt-3 h-52 rounded-xl bg-slate-950/50 p-2">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={detail.waveform.times_s.map((time: number, index: number) => ({
                  time,
                  amplitude: detail.waveform.amplitude[index],
                }))}
              >
                <CartesianGrid strokeOpacity={0.15} vertical={false} />
                <XAxis dataKey="time" tick={{ fill: "#94a3b8", fontSize: 10 }} />
                <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155" }} />
                <Line type="monotone" dataKey="amplitude" stroke="#22d3ee" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      )}
    </div>
  );
}

function Field({
  label,
  htmlFor,
  children,
}: {
  label: string;
  htmlFor: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1 block text-[11px] uppercase tracking-wide text-slate-400">
        {label}
      </label>
      {children}
    </div>
  );
}
