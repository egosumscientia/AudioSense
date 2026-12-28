"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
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
  errorMessage,
  formatDate,
  formatNumber,
  getJson,
  KIND_LABEL,
  PROVENANCE_LABEL,
  STATUS_CLASS,
  STATUS_LABEL,
} from "./api";
import { RequestTracker } from "./logic";

type Props = {
  onSelectAsset?: (assetId: string) => void;
};

type SignalState = {
  key: string;
  status: "loading" | "ready" | "error";
  payload?: any;
  error?: string;
};

const REFRESH_MS = 15_000;
const STALE_MS = 40_000;

export default function DashboardPanel({ onSelectAsset }: Props) {
  const [data, setData] = useState<any>(null);
  const [selectedAsset, setSelectedAsset] = useState<string>("");
  const [selectedSensor, setSelectedSensor] = useState<string>("");
  const [signalState, setSignalState] = useState<SignalState | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<number | null>(null);
  const dashboardTracker = useRef(new RequestTracker());
  const signalTracker = useRef(new RequestTracker());
  const dashboardInFlight = useRef(false);
  const mountedRef = useRef(true);

  const loadDashboard = useCallback(async () => {
    if (dashboardInFlight.current) return;
    dashboardInFlight.current = true;
    const token = dashboardTracker.current.next();
    setLoading(true);
    try {
      const payload = await getJson("/v3/platform/dashboard");
      if (!dashboardTracker.current.isCurrent(token) || !mountedRef.current) return;
      if (!payload || !Array.isArray(payload.assets) || !payload.kpis) {
        throw new Error("Respuesta del panel incompleta.");
      }
      setData(payload);
      setError(null);
      setLastUpdated(Date.now());
      setSelectedAsset((current) =>
        payload.assets.some((item: any) => item.asset_id === current)
          ? current
          : payload.assets[0]?.asset_id || ""
      );
    } catch (err) {
      if (!dashboardTracker.current.isCurrent(token) || !mountedRef.current) return;
      setError(errorMessage(err, "No se pudo cargar el panel."));
    } finally {
      dashboardInFlight.current = false;
      if (dashboardTracker.current.isCurrent(token) && mountedRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    loadDashboard();
    const timer = setInterval(loadDashboard, REFRESH_MS);
    return () => {
      mountedRef.current = false;
      clearInterval(timer);
      dashboardTracker.current.cancel();
      signalTracker.current.cancel();
    };
  }, [loadDashboard]);

  const asset = useMemo(
    () => data?.assets?.find((item: any) => item.asset_id === selectedAsset) || null,
    [data, selectedAsset]
  );

  const activeSensor = useMemo(() => {
    if (!asset?.sensors?.length) return null;
    return (
      asset.sensors.find((item: any) => item.sensor_id === selectedSensor) ||
      asset.sensors[0]
    );
  }, [asset, selectedSensor]);

  const signalAssetId = asset?.asset_id || "";
  const signalSensorId = activeSensor?.sensor_id || "";
  const signalReadingId = activeSensor?.latest_reading_id || "";
  const signalKey =
    signalAssetId && signalSensorId
      ? `${signalAssetId}|${signalSensorId}|${signalReadingId}`
      : "";

  useEffect(() => {
    if (!signalAssetId || !signalSensorId) {
      signalTracker.current.cancel();
      setSignalState(null);
      return;
    }
    const key = `${signalAssetId}|${signalSensorId}|${signalReadingId}`;
    const token = signalTracker.current.next();
    setSignalState({ key, status: "loading" });
    getJson("/v3/platform/signals", {
      asset_id: signalAssetId,
      sensor_id: signalSensorId,
      reading_id: signalReadingId || undefined,
    })
      .then((payload) => {
        if (!signalTracker.current.isCurrent(token)) return;
        const reading = payload?.reading;
        if (
          !reading ||
          reading.asset_id !== signalAssetId ||
          reading.sensor_id !== signalSensorId ||
          (signalReadingId && reading.reading_id !== signalReadingId)
        ) {
          setSignalState({
            key,
            status: "error",
            error: "La señal recibida no corresponde al activo, sensor y lectura seleccionados.",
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
          setSignalState({ key, status: "error", error: "Respuesta de señal incompleta." });
          return;
        }
        setSignalState({ key, status: "ready", payload });
      })
      .catch((err) => {
        if (!signalTracker.current.isCurrent(token)) return;
        setSignalState({
          key,
          status: "error",
          error: errorMessage(err, "No se pudo cargar la señal."),
        });
      });
  }, [signalAssetId, signalSensorId, signalReadingId]);

  const signal = signalState && signalState.key === signalKey ? signalState : null;
  const signalPayload = signal?.status === "ready" ? signal.payload : null;

  const waveform = useMemo(
    () =>
      (signalPayload?.waveform?.times_s || []).map((time: number, index: number) => ({
        time,
        amplitude: signalPayload.waveform.amplitude[index],
      })),
    [signalPayload]
  );

  const spectrum = useMemo(
    () =>
      (signalPayload?.spectrum?.freqs_hz || []).map((freq: number, index: number) => ({
        freq,
        amplitude: signalPayload.spectrum.amplitude[index],
      })),
    [signalPayload]
  );

  const alarms = data?.active_alarms || [];
  const stale = Boolean(data) && (Boolean(error) || (lastUpdated !== null && Date.now() - lastUpdated > STALE_MS));

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-cyan-200">Panel operativo</h2>
            <p className="text-xs text-slate-300">
              {data?.provenance_policy?.statement || "Procedencia declarada por el servidor"} ·
              sin diagnóstico implícito
            </p>
          </div>
          <button
            type="button"
            onClick={loadDashboard}
            disabled={loading}
            className="rounded-lg border border-cyan-500/50 bg-cyan-500/10 px-4 py-2 text-sm font-semibold text-cyan-100 hover:bg-cyan-500/20 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
          >
            {loading && data ? "Actualizando…" : "Actualizar"}
          </button>
        </div>
        <p className="mt-3 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
          Niveles en <strong>dBFS</strong> sobre escala completa digital. No son SPL ni
          mediciones calibradas. Las alarmas indican cambios medibles, no fallas.
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-300">
          <span>Última actualización correcta: {lastUpdated ? formatDate(lastUpdated) : "—"}</span>
          <span>· actualización automática cada {REFRESH_MS / 1000} s</span>
          {stale && (
            <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-semibold text-amber-100">
              Datos desactualizados
            </span>
          )}
        </div>
        {error && (
          <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
            {error}
            {data ? " Se muestran los últimos datos recibidos, marcados como desactualizados." : ""}
          </p>
        )}
        {loading && !data && !error && (
          <p role="status" className="mt-3 text-sm text-slate-300">
            Cargando panel…
          </p>
        )}
        {!loading && !data && !error && (
          <p className="mt-3 text-sm text-slate-300">Sin datos de panel disponibles.</p>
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

          {data.assets.length === 0 ? (
            <p className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5 text-sm text-slate-300">
              No hay activos registrados en el panel.
            </p>
          ) : (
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
                        <p className="text-xs text-slate-300">
                          {item.asset_id} · {item.zone}
                        </p>
                      </div>
                      <span
                        className={`rounded-full border px-2 py-1 text-xs font-semibold ${
                          STATUS_CLASS[item.status] || STATUS_CLASS.unknown
                        }`}
                      >
                        {STATUS_LABEL[item.status] || item.status}
                      </span>
                    </div>
                    <div className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-200">
                      <span>Última señal: {formatDate(item.last_seen)}</span>
                      <span>Alertas: {item.active_alarms?.length ?? 0}</span>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {(item.sensors || []).map((sensor: any) => {
                        const isActive =
                          active &&
                          sensor.sensor_id === activeSensor?.sensor_id;
                        return (
                          <button
                            key={sensor.sensor_id}
                            type="button"
                            aria-pressed={isActive}
                            onClick={() => {
                              setSelectedAsset(item.asset_id);
                              setSelectedSensor(sensor.sensor_id);
                            }}
                            className={`rounded-md border px-2 py-1 text-xs focus:outline-none focus:ring-2 focus:ring-cyan-400 ${
                              isActive
                                ? "border-cyan-400 bg-cyan-500/20 text-cyan-100"
                                : "border-slate-600 bg-slate-800/60 text-slate-200 hover:border-cyan-400/60"
                            }`}
                          >
                            {sensor.sensor_id} ·{" "}
                            {KIND_LABEL[sensor.sensor?.kind] || sensor.sensor?.kind || "sensor"} ·
                            salud{" "}
                            {STATUS_LABEL[sensor.health?.status] || sensor.health?.status || "desconocida"}
                          </button>
                        );
                      })}
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedAsset(item.asset_id);
                          if (
                            selectedSensor &&
                            !item.sensors?.some((sensor: any) => sensor.sensor_id === selectedSensor)
                          ) {
                            setSelectedSensor("");
                          }
                        }}
                        className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                      >
                        Ver señal
                      </button>
                      {onSelectAsset && (
                        <button
                          type="button"
                          onClick={() => onSelectAsset(item.asset_id)}
                          className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                        >
                          Ver histórico
                        </button>
                      )}
                    </div>
                  </article>
                );
              })}
            </section>
          )}

          {asset && (
            <section
              aria-label="Detalle del sensor seleccionado"
              className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5"
            >
              <h3 className="text-lg font-semibold text-cyan-200">
                Sensor seleccionado · {asset.name}
              </h3>
              {!activeSensor ? (
                <p className="mt-2 text-sm text-slate-300">
                  Este activo no tiene sensores registrados.
                </p>
              ) : (
                <div className="mt-3 space-y-4">
                  <dl className="grid gap-2 text-xs text-slate-200 md:grid-cols-3">
                    <div>
                      <dt className="text-slate-400">Identificador</dt>
                      <dd className="font-mono">{activeSensor.sensor_id}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-400">Tipo</dt>
                      <dd>
                        {KIND_LABEL[activeSensor.sensor?.kind] ||
                          activeSensor.sensor?.kind ||
                          "—"}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-400">Lectura</dt>
                      <dd className="font-mono">{activeSensor.latest_reading_id}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-400">Fecha de la lectura</dt>
                      <dd>{formatDate(activeSensor.recorded_at)}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-400">Condición</dt>
                      <dd>{activeSensor.condition_label || activeSensor.condition}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-400">Procedencia</dt>
                      <dd>
                        {PROVENANCE_LABEL[activeSensor.provenance] || activeSensor.provenance}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-400">Calibración del sensor</dt>
                      <dd>{activeSensor.sensor?.calibration_status || "—"}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-400">Salud de adquisición</dt>
                      <dd>
                        {STATUS_LABEL[activeSensor.health?.status] ||
                          activeSensor.health?.status ||
                          "desconocida"}{" "}
                        · bloques perdidos {activeSensor.health?.lost_blocks ?? "—"} · huecos{" "}
                        {activeSensor.health?.source_gaps ?? "—"}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-400">Muestreo / ancho de banda</dt>
                      <dd>
                        {formatNumber(activeSensor.sensor?.sample_rate_hz, 0)} Hz ·{" "}
                        {formatNumber(activeSensor.sensor?.bandwidth_hz, 0)} Hz ·{" "}
                        {activeSensor.sensor?.channels ?? "—"} canal(es)
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-400">Unidad del sensor</dt>
                      <dd>{activeSensor.sensor?.unit || "amplitud digital (FS=1.0)"} (no SPL)</dd>
                    </div>
                    <div>
                      <dt className="text-slate-400">Huella de la señal</dt>
                      <dd className="break-all font-mono">
                        SHA-256 {activeSensor.signal_sha256}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-400">Vigencia</dt>
                      <dd>
                        {stale
                          ? "Datos desactualizados: la última actualización falló o quedó atrás."
                          : "Vigente según la última actualización correcta."}
                      </dd>
                    </div>
                  </dl>

                  <div>
                    <h4 className="text-sm font-semibold text-slate-200">Indicadores</h4>
                    <div className="mt-2 grid grid-cols-2 gap-2 md:grid-cols-4">
                      {Object.entries(activeSensor.indicators || {}).map(
                        ([key, indicator]: any) => (
                          <div key={key} className="rounded-lg bg-slate-800/50 px-2 py-1">
                            <p className="text-[10px] uppercase tracking-wide text-slate-300">
                              {indicator.label}
                            </p>
                            <p className="text-sm text-slate-100">
                              {formatNumber(indicator.value)}{" "}
                              <span className="text-[10px] text-slate-300">
                                {indicator.unit}
                              </span>
                            </p>
                          </div>
                        )
                      )}
                    </div>
                  </div>
                </div>
              )}
            </section>
          )}

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-lg font-semibold text-cyan-200">
                Señal y espectro · {signalPayload?.reading?.reading_id || "sin lectura"}
              </h3>
              {signalPayload && (
                <p className="text-xs text-slate-300">
                  {formatNumber(signalPayload.sample_rate_hz, 0)} Hz ·{" "}
                  {signalPayload.reading.condition_label} · procedencia{" "}
                  {PROVENANCE_LABEL[signalPayload.provenance] || signalPayload.provenance} ·
                  calibración {signalPayload.calibration_status} ·{" "}
                  {signalPayload.reconstructed
                    ? "señal reconstruida desde semilla sintética"
                    : "señal verificada por SHA-256"}{" "}
                  · SHA-256 {String(signalPayload.signal_sha256).slice(0, 12)}…
                </p>
              )}
            </div>
            {!asset || !activeSensor ? (
              <p className="mt-3 text-sm text-slate-300">Seleccione un activo con sensores.</p>
            ) : !signal || signal.status === "loading" ? (
              <p role="status" className="mt-3 text-sm text-slate-300">
                Cargando señal de {activeSensor.sensor_id}…
              </p>
            ) : signal.status === "error" ? (
              <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
                {signal.error}
              </p>
            ) : signalPayload ? (
              <>
                <p className="mt-2 text-xs text-slate-300">{signalPayload.units_policy}</p>
                <p className="text-xs text-slate-300">
                  {signalPayload.data_class} · {signalPayload.samples} muestras ·{" "}
                  {formatNumber(signalPayload.duration_s, 3)} s · no SPL
                  {signalPayload.not_spl === false ? " (declarado por el registro)" : ""}
                </p>
                <div className="mt-4 grid gap-6 lg:grid-cols-2">
                  <figure>
                    <figcaption className="mb-2 text-xs text-slate-300">
                      Forma de onda · amplitud ({signalPayload.waveform.unit}) frente a tiempo (s)
                    </figcaption>
                    <div
                      className="h-60 rounded-xl bg-slate-950/50 p-2"
                      role="img"
                      aria-label={`Forma de onda de la lectura ${signalPayload.reading.reading_id}: ${signalPayload.waveform.points} puntos, tiempo en segundos y amplitud en ${signalPayload.waveform.unit}.`}
                    >
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={waveform}>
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
                            label={{ value: `Amplitud (${signalPayload.waveform.unit})`, angle: -90, position: "insideLeft", fill: "#cbd5e1", fontSize: 10 }}
                          />
                          <Tooltip
                            contentStyle={{ background: "#0f172a", border: "1px solid #475569", color: "#f1f5f9" }}
                            formatter={(value: any) => [formatNumber(value, 5), `amplitud (${signalPayload.waveform.unit})`]}
                            labelFormatter={(value: any) => `${formatNumber(value, 5)} s`}
                          />
                          <Line
                            type="linear"
                            dataKey="amplitude"
                            stroke="#22d3ee"
                            dot={false}
                            strokeWidth={1.5}
                            isAnimationActive={false}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </figure>
                  <figure>
                    <figcaption className="mb-2 text-xs text-slate-300">
                      Espectro de amplitud · ventana {signalPayload.spectrum.window} ·{" "}
                      {signalPayload.spectrum.unit} frente a frecuencia (Hz) · resolución{" "}
                      {formatNumber(signalPayload.spectrum.resolution_hz, 3)} Hz
                    </figcaption>
                    <div
                      className="h-60 rounded-xl bg-slate-950/50 p-2"
                      role="img"
                      aria-label={`Espectro de la lectura ${signalPayload.reading.reading_id}: frecuencia en hercios y amplitud en ${signalPayload.spectrum.unit}.`}
                    >
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={spectrum}>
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
                            label={{ value: signalPayload.spectrum.unit, angle: -90, position: "insideLeft", fill: "#cbd5e1", fontSize: 10 }}
                          />
                          <Tooltip
                            contentStyle={{ background: "#0f172a", border: "1px solid #475569", color: "#f1f5f9" }}
                            formatter={(value: any) => [formatNumber(value, 6), signalPayload.spectrum.unit]}
                            labelFormatter={(value: any) => `${formatNumber(value, 1)} Hz`}
                          />
                          <Area
                            type="linear"
                            dataKey="amplitude"
                            stroke="#f59e0b"
                            fill="#f59e0b22"
                            isAnimationActive={false}
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </figure>
                </div>
              </>
            ) : null}
          </section>

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <h3 className="text-lg font-semibold text-cyan-200">Alertas deterministas</h3>
            <p className="text-xs text-slate-300">
              Cambio medible respecto a un umbral configurable. No identifica causa,
              fallo ni gravedad.
            </p>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full text-left text-xs">
                <caption className="sr-only">Alarmas activas por activo y regla</caption>
                <thead className="text-slate-300">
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
                      <td colSpan={6} className="px-2 py-3 text-slate-300">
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
      <p className="text-[11px] uppercase tracking-wide text-slate-300">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{formatNumber(value, 0)}</p>
    </div>
  );
}
