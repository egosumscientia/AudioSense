"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  formatDate,
  formatNumber,
  getJson,
  STATUS_CLASS,
  STATUS_LABEL,
} from "./api";

type Props = {
  onSelectAsset?: (assetId: string) => void;
};

export default function DashboardPanel({ onSelectAsset }: Props) {
  const [data, setData] = useState<any>(null);
  const [selectedAsset, setSelectedAsset] = useState<string>("");
  const [selectedSensor, setSelectedSensor] = useState<string>("");
  const [signal, setSignal] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = async () => {
    setLoading(true);
    setError(null);
    try {
      const payload = await getJson("/v3/platform/dashboard");
      setData(payload);
      setSelectedAsset((current) => current || payload.assets?.[0]?.asset_id || "");
    } catch (err: any) {
      setError(err?.message || "No se pudo cargar el panel");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard();
    const timer = setInterval(loadDashboard, 15000);
    return () => clearInterval(timer);
  }, []);

  const asset = useMemo(
    () => data?.assets?.find((item: any) => item.asset_id === selectedAsset) || null,
    [data, selectedAsset]
  );

  useEffect(() => {
    if (!asset) return;
    const sensor = asset.sensors.find((item: any) => item.sensor_id === selectedSensor)
      || asset.sensors[0];
    if (!sensor) return;
    if (sensor.sensor_id !== selectedSensor) setSelectedSensor(sensor.sensor_id);
    let cancelled = false;
    getJson("/v3/platform/signals", {
      asset_id: asset.asset_id,
      sensor_id: sensor.sensor_id,
    })
      .then((payload) => {
        if (!cancelled) setSignal(payload);
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || "No se pudo cargar la señal");
      });
    return () => {
      cancelled = true;
    };
  }, [asset, selectedSensor]);

  const waveform = useMemo(
    () =>
      (signal?.waveform?.times_s || []).map((time: number, index: number) => ({
        time,
        amplitude: signal.waveform.amplitude[index],
      })),
    [signal]
  );

  const spectrum = useMemo(
    () =>
      (signal?.spectrum?.freqs_hz || []).map((freq: number, index: number) => ({
        freq,
        amplitude: signal.spectrum.amplitude[index],
      })),
    [signal]
  );

  const alarms = data?.active_alarms || [];

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-cyan-200">Panel operativo</h2>
            <p className="text-xs text-slate-400">
              {data?.provenance_policy?.statement} · procedencia declarada · sin diagnóstico implícito
            </p>
          </div>
          <button
            type="button"
            onClick={loadDashboard}
            className="rounded-lg border border-cyan-500/50 bg-cyan-500/10 px-4 py-2 text-sm font-semibold text-cyan-200 hover:bg-cyan-500/20 focus:outline-none focus:ring-2 focus:ring-cyan-400"
          >
            Actualizar
          </button>
        </div>
        <p className="mt-3 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          Niveles en <strong>dBFS</strong> sobre escala completa digital. No son SPL ni
          mediciones calibradas. Las alarmas indican cambios medibles, no fallas.
        </p>
        {error && (
          <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
            {error}
          </p>
        )}
        {loading && !data && (
          <p role="status" className="mt-3 text-sm text-slate-400">
            Cargando panel…
          </p>
        )}
      </section>

      {data && (
        <>
          <section aria-label="Indicadores clave" className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Kpi label="Activos" value={data.kpis.assets_total} />
            <Kpi label="En línea" value={data.kpis.assets_online} tone="emerald" />
            <Kpi label="Degradados" value={data.kpis.assets_degraded} tone="amber" />
            <Kpi label="Alertas activas" value={data.kpis.active_alarms} tone="rose" />
          </section>

          <section aria-label="Activos industriales" className="grid gap-4 lg:grid-cols-2">
            {data.assets.map((item: any) => {
              const active = item.asset_id === selectedAsset;
              return (
                <article
                  key={item.asset_id}
                  className={`rounded-2xl border p-4 transition ${
                    active
                      ? "border-cyan-400/70 bg-slate-900/80"
                      : "border-slate-700/60 bg-slate-900/40"
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="text-base font-semibold text-slate-100">{item.name}</h3>
                      <p className="text-xs text-slate-400">
                        {item.asset_id} · {item.zone}
                      </p>
                    </div>
                    <span className={`rounded-full border px-2 py-1 text-xs font-semibold ${STATUS_CLASS[item.status] || STATUS_CLASS.unknown}`}>
                      {STATUS_LABEL[item.status] || item.status}
                    </span>
                  </div>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-300">
                    <span>Última señal: {formatDate(item.last_seen)}</span>
                    <span>Alertas: {item.active_alarms.length}</span>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {item.sensors.map((sensor: any) => (
                      <button
                        key={sensor.sensor_id}
                        type="button"
                        aria-pressed={sensor.sensor_id === selectedSensor && active}
                        onClick={() => {
                          setSelectedAsset(item.asset_id);
                          setSelectedSensor(sensor.sensor_id);
                        }}
                        className={`rounded-md border px-2 py-1 text-xs ${
                          sensor.sensor_id === selectedSensor && active
                            ? "border-cyan-400 bg-cyan-500/20 text-cyan-100"
                            : "border-slate-600 bg-slate-800/60 text-slate-300 hover:border-cyan-500/60"
                        }`}
                      >
                        {sensor.sensor.sensor_id} · {sensor.sensor.kind === "microphone" ? "micrófono" : "acelerómetro"}
                      </button>
                    ))}
                  </div>
                  {item.sensors.map((sensor: any) => (
                    <div key={`${sensor.sensor_id}-indicators`} className="mt-3 grid grid-cols-2 gap-2">
                      {Object.entries(sensor.indicators).slice(0, 6).map(([key, indicator]: any) => (
                        <div key={key} className="rounded-lg bg-slate-800/50 px-2 py-1">
                          <p className="text-[10px] uppercase tracking-wide text-slate-400">
                            {indicator.label}
                          </p>
                          <p className="text-sm text-slate-100">
                            {formatNumber(indicator.value)} <span className="text-[10px] text-slate-400">{indicator.unit}</span>
                          </p>
                        </div>
                      ))}
                    </div>
                  ))}
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => setSelectedAsset(item.asset_id)}
                      className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 hover:border-cyan-500/60"
                    >
                      Ver señal
                    </button>
                    {onSelectAsset && (
                      <button
                        type="button"
                        onClick={() => onSelectAsset(item.asset_id)}
                        className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 hover:border-cyan-500/60"
                      >
                        Ver histórico
                      </button>
                    )}
                  </div>
                </article>
              );
            })}
          </section>

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-lg font-semibold text-cyan-200">
                Señal y espectro · {signal?.reading?.reading_id || "sin selección"}
              </h3>
              {signal && (
                <p className="text-xs text-slate-400">
                  {signal.sample_rate_hz} Hz · {signal.reading.condition_label} ·
                  SHA-256 {String(signal.signal_sha256).slice(0, 12)}…
                </p>
              )}
            </div>
            {!signal ? (
              <p className="mt-3 text-sm text-slate-400">Seleccione un sensor.</p>
            ) : (
              <div className="mt-4 grid gap-6 lg:grid-cols-2">
                <figure>
                  <figcaption className="mb-2 text-xs text-slate-400">
                    Forma de onda · {signal.waveform.unit}
                  </figcaption>
                  <div className="h-60 rounded-xl bg-slate-950/50 p-2">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={waveform}>
                        <CartesianGrid strokeOpacity={0.15} vertical={false} />
                        <XAxis dataKey="time" tick={{ fill: "#94a3b8", fontSize: 10 }} unit=" s" />
                        <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                        <Tooltip
                          contentStyle={{ background: "#0f172a", border: "1px solid #334155" }}
                          formatter={(value: any) => [formatNumber(value, 4), "amplitud"]}
                          labelFormatter={(value: any) => `${formatNumber(value, 4)} s`}
                        />
                        <Line type="monotone" dataKey="amplitude" stroke="#22d3ee" dot={false} strokeWidth={1.5} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </figure>
                <figure>
                  <figcaption className="mb-2 text-xs text-slate-400">
                    Espectro de amplitud · ventana {signal.spectrum.window} · {signal.spectrum.unit}
                  </figcaption>
                  <div className="h-60 rounded-xl bg-slate-950/50 p-2">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={spectrum}>
                        <CartesianGrid strokeOpacity={0.15} vertical={false} />
                        <XAxis dataKey="freq" tick={{ fill: "#94a3b8", fontSize: 10 }} unit=" Hz" />
                        <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                        <Tooltip
                          contentStyle={{ background: "#0f172a", border: "1px solid #334155" }}
                          formatter={(value: any) => [formatNumber(value, 5), "amplitud"]}
                          labelFormatter={(value: any) => `${formatNumber(value, 1)} Hz`}
                        />
                        <Area type="monotone" dataKey="amplitude" stroke="#f59e0b" fill="#f59e0b22" />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </figure>
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <h3 className="text-lg font-semibold text-cyan-200">Alertas deterministas</h3>
            <p className="text-xs text-slate-400">
              Cambio medible respecto a un umbral configurable. No identifica causa,
              fallo ni gravedad.
            </p>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full text-left text-xs">
                <caption className="sr-only">Alarmas activas por activo y regla</caption>
                <thead className="text-slate-400">
                  <tr>
                    <th className="px-2 py-2">Activo</th>
                    <th className="px-2 py-2">Regla</th>
                    <th className="px-2 py-2">Valor</th>
                    <th className="px-2 py-2">Umbral</th>
                    <th className="px-2 py-2">Unidad</th>
                    <th className="px-2 py-2">Tipo</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {alarms.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-2 py-3 text-slate-400">
                        Sin alertas activas.
                      </td>
                    </tr>
                  ) : (
                    alarms.map((alarm: any) => (
                      <tr key={`${alarm.reading_id}-${alarm.rule_id}`}>
                        <td className="px-2 py-2 text-slate-200">{alarm.asset_id}</td>
                        <td className="px-2 py-2 text-slate-200">{alarm.rule_id}</td>
                        <td className="px-2 py-2 text-amber-200">{formatNumber(alarm.value, 3)}</td>
                        <td className="px-2 py-2 text-slate-300">{formatNumber(alarm.threshold, 3)}</td>
                        <td className="px-2 py-2 text-slate-300">{alarm.unit}</td>
                        <td className="px-2 py-2 text-cyan-200">cambio medible</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function Kpi({ label, value, tone = "cyan" }: { label: string; value: any; tone?: string }) {
  const tones: Record<string, string> = {
    cyan: "border-cyan-500/40 text-cyan-200",
    emerald: "border-emerald-500/40 text-emerald-200",
    amber: "border-amber-500/40 text-amber-200",
    rose: "border-rose-500/40 text-rose-200",
  };
  return (
    <div className={`rounded-xl border bg-slate-900/60 p-4 ${tones[tone] || tones.cyan}`}>
      <p className="text-[11px] uppercase tracking-wide text-slate-400">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{formatNumber(value, 0)}</p>
    </div>
  );
}
