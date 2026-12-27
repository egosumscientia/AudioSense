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
  ApiError,
  errorMessage,
  formatDate,
  formatNumber,
  getJson,
  patchJson,
  PROVENANCE_LABEL,
  QUALITY_LABEL,
  STATUS_CLASS,
  STATUS_LABEL,
} from "./api";
import { RequestTracker } from "./logic";

type Device = {
  device_id: string;
  manufacturer: string;
  model: string;
  adapter_id: string;
  interface: string;
  protocol: string;
  provenance: string;
  state: string;
  version: number;
  capabilities?: Record<string, any>;
  channels?: any[];
};

type Loadable<T> = {
  status: "idle" | "loading" | "ready" | "empty" | "error";
  data?: T;
  error?: string;
};

type Props = {
  canWrite: boolean;
};

const COLORS = ["#22d3ee", "#a78bfa", "#34d399", "#fbbf24"];

export default function DevicesPanel({ canWrite }: Props) {
  const [devices, setDevices] = useState<Device[]>([]);
  const [devicesStatus, setDevicesStatus] = useState<"loading" | "ready" | "error">("loading");
  const [devicesError, setDevicesError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string>("");
  const [channels, setChannels] = useState<Loadable<any[]>>({ status: "idle" });
  const [variables, setVariables] = useState<Loadable<any[]>>({ status: "idle" });
  const [signal, setSignal] = useState<Loadable<any>>({ status: "idle" });
  const [message, setMessage] = useState<string>("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [pendingDevice, setPendingDevice] = useState<string | null>(null);
  const pendingRef = useRef<Set<string>>(new Set());
  const detailTracker = useRef(new RequestTracker());
  const [discovery, setDiscovery] = useState<any>(null);
  const [discoveryStatus, setDiscoveryStatus] = useState<"idle" | "loading" | "error">("idle");
  const [discoveryError, setDiscoveryError] = useState<string | null>(null);
  const discoveryInFlight = useRef(false);

  const loadDevices = useCallback(async () => {
    setDevicesStatus("loading");
    setDevicesError(null);
    try {
      const payload = await getJson("/v3/f09x/devices");
      if (!payload || !Array.isArray(payload.devices)) {
        throw new Error("Respuesta de dispositivos incompleta.");
      }
      setDevices(payload.devices);
      setSelected((current) =>
        payload.devices.some((item: Device) => item.device_id === current)
          ? current
          : payload.devices[0]?.device_id || ""
      );
      setDevicesStatus("ready");
    } catch (err) {
      setDevicesError(errorMessage(err, "No se pudieron cargar los dispositivos."));
      setDevicesStatus("error");
    }
  }, []);

  useEffect(() => {
    loadDevices();
    return () => detailTracker.current.cancel();
  }, [loadDevices]);

  useEffect(() => {
    if (!selected) {
      detailTracker.current.cancel();
      setChannels({ status: "idle" });
      setVariables({ status: "idle" });
      setSignal({ status: "idle" });
      return;
    }
    const token = detailTracker.current.next();
    const deviceId = selected;
    setChannels({ status: "loading" });
    setVariables({ status: "loading" });
    setSignal({ status: "loading" });
    setActionError(null);
    setMessage("");

    getJson(`/v3/f09x/devices/${encodeURIComponent(deviceId)}/channels`)
      .then((payload) => {
        if (!detailTracker.current.isCurrent(token)) return;
        if (!payload || !Array.isArray(payload.channels)) {
          throw new Error("Respuesta de canales incompleta.");
        }
        setChannels({ status: "ready", data: payload.channels });
      })
      .catch((err) => {
        if (!detailTracker.current.isCurrent(token)) return;
        setChannels({ status: "error", error: errorMessage(err, "No se pudieron cargar los canales.") });
      });

    getJson("/v3/f09x/variables", { device_id: deviceId })
      .then((payload) => {
        if (!detailTracker.current.isCurrent(token)) return;
        if (!payload || !Array.isArray(payload.variables)) {
          throw new Error("Respuesta de variables incompleta.");
        }
        setVariables({ status: "ready", data: payload.variables });
      })
      .catch((err) => {
        if (!detailTracker.current.isCurrent(token)) return;
        setVariables({ status: "error", error: errorMessage(err, "No se pudieron cargar las variables.") });
      });

    getJson(`/v3/f09x/signals/${encodeURIComponent(deviceId)}/signals`, {
      max_points: 256,
    })
      .then((payload) => {
        if (!detailTracker.current.isCurrent(token)) return;
        if (!payload || !Array.isArray(payload.series) || !Array.isArray(payload.time_s)) {
          throw new Error("Respuesta de señal incompleta.");
        }
        if (payload.series.length === 0) {
          setSignal({ status: "empty" });
          return;
        }
        if (payload.device_id && payload.device_id !== deviceId) {
          throw new Error("La señal recibida no corresponde al dispositivo seleccionado.");
        }
        setSignal({ status: "ready", data: payload });
      })
      .catch((err) => {
        if (!detailTracker.current.isCurrent(token)) return;
        if (err instanceof ApiError && err.status === 404) {
          setSignal({
            status: "empty",
            error: err.detail || "El dispositivo no expone señal muestreada.",
          });
          return;
        }
        setSignal({ status: "error", error: errorMessage(err, "No se pudo cargar la señal.") });
      });

    return () => {
      // Las respuestas tardías de otra selección se descartan por token.
    };
  }, [selected]);

  const device = useMemo(
    () => devices.find((item) => item.device_id === selected) || null,
    [devices, selected]
  );

  const chartData = useMemo(() => {
    const payload = signal.data;
    if (!payload?.series || !payload?.time_s) return [];
    return payload.time_s.map((time: number, index: number) => {
      const row: Record<string, any> = { time };
      for (const item of payload.series) {
        row[item.channel_id] = item.values?.[index];
      }
      return row;
    });
  }, [signal.data]);

  const changeState = async (state: string) => {
    if (!canWrite || !device) return;
    if (state === device.state) return;
    if (pendingRef.current.has(device.device_id)) return;
    pendingRef.current.add(device.device_id);
    setPendingDevice(device.device_id);
    setActionError(null);
    setMessage("");
    try {
      const payload = await patchJson(
        `/v3/f09x/devices/${encodeURIComponent(device.device_id)}`,
        { state }
      );
      if (!payload?.device || payload.device.device_id !== device.device_id) {
        throw new Error("Respuesta de configuración inválida.");
      }
      setDevices((current) =>
        current.map((item) =>
          item.device_id === payload.device.device_id ? payload.device : item
        )
      );
      setMessage(
        `Estado confirmado por el servidor para ${device.device_id}: ${
          STATUS_LABEL[payload.device.state] || payload.device.state
        } (versión ${payload.device.version}). Configuración demostrativa.`
      );
    } catch (err) {
      setActionError(errorMessage(err, "No se pudo configurar el dispositivo."));
    } finally {
      pendingRef.current.delete(device.device_id);
      setPendingDevice((current) => (current === device.device_id ? null : current));
    }
  };

  const runDiscovery = async () => {
    if (discoveryInFlight.current) return;
    discoveryInFlight.current = true;
    setDiscoveryStatus("loading");
    setDiscoveryError(null);
    try {
      const payload = await getJson("/v3/f09x/discovery");
      if (!payload || !Array.isArray(payload.candidates)) {
        throw new Error("Respuesta de descubrimiento incompleta.");
      }
      setDiscovery(payload);
      setDiscoveryStatus("idle");
    } catch (err) {
      setDiscoveryError(errorMessage(err, "No se pudo ejecutar el descubrimiento."));
      setDiscoveryStatus("error");
    } finally {
      discoveryInFlight.current = false;
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-100">Dispositivos y canales</h2>
          <p className="text-xs text-slate-300">
            Registro versionado, canales, señales y variables operativas en modo demostración.
          </p>
        </div>
        <button
          type="button"
          onClick={runDiscovery}
          disabled={discoveryStatus === "loading"}
          className="rounded-lg border border-cyan-500/50 bg-cyan-500/10 px-3 py-2 text-sm font-semibold text-cyan-100 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
        >
          {discoveryStatus === "loading" ? "Descubriendo…" : "Descubrir"}
        </button>
      </div>

      <p className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
        Datos demostrativos: los dispositivos, señales, variables y cambios de estado son
        simulados y no se persisten como configuración física; pueden reiniciarse al reiniciar
        el backend. No es diagnóstico ni medición calibrada (no SPL).
      </p>

      {(actionError || devicesError) && (
        <p role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
          {actionError || devicesError}
        </p>
      )}
      {message && (
        <p role="status" className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-100">
          {message}
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-[minmax(240px,320px)_1fr]">
        <section aria-label="Dispositivos registrados" className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-200">Registro</h3>
            <button
              type="button"
              onClick={loadDevices}
              disabled={devicesStatus === "loading"}
              className="rounded border border-slate-600 px-2 py-1 text-[11px] text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            >
              {devicesStatus === "loading" ? "Cargando…" : "Recargar"}
            </button>
          </div>
          {devicesStatus === "loading" && devices.length === 0 ? (
            <p role="status" className="mt-2 text-sm text-slate-300">Cargando dispositivos…</p>
          ) : devicesStatus === "ready" && devices.length === 0 ? (
            <p className="mt-2 text-sm text-slate-300">No hay dispositivos registrados.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {devices.map((item) => (
                <li key={item.device_id}>
                  <button
                    type="button"
                    onClick={() => setSelected(item.device_id)}
                    aria-pressed={item.device_id === selected}
                    className={`w-full rounded-lg border px-3 py-2 text-left text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 ${
                      item.device_id === selected
                        ? "border-cyan-400 bg-cyan-500/10"
                        : "border-slate-700 bg-slate-950/40 hover:border-slate-500"
                    }`}
                  >
                    <span className="block font-mono text-xs text-cyan-200">{item.device_id}</span>
                    <span className="block text-slate-200">{item.manufacturer} · {item.model}</span>
                    <span
                      className={`mt-1 inline-block rounded border px-1.5 py-0.5 text-[10px] ${
                        STATUS_CLASS[item.state] || STATUS_CLASS.unknown
                      }`}
                    >
                      {STATUS_LABEL[item.state] || item.state}
                    </span>
                    <span className="ml-2 text-[10px] text-slate-300">v{item.version}</span>
                    <span className="ml-2 text-[10px] text-slate-300">procedencia {item.provenance}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section aria-label="Detalle del dispositivo" className="min-w-0 space-y-4">
          {device && (
            <div className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-sm font-semibold text-slate-100">{device.model}</h3>
                  <p className="text-xs text-slate-300">
                    {device.device_id} · {device.interface} · {device.protocol} · adaptador{" "}
                    <span className="font-mono">{device.adapter_id}</span>
                  </p>
                  <p className="text-xs text-slate-300">
                    Procedencia: {PROVENANCE_LABEL[device.provenance] || device.provenance} ·
                    versión registrada {device.version} · demostración no persistente
                  </p>
                </div>
                {canWrite ? (
                  <label className="text-xs text-slate-200">
                    Estado (demostrativo)
                    <select
                      value={device.state}
                      disabled={pendingDevice === device.device_id}
                      onChange={(event) => changeState(event.target.value)}
                      className="ml-2 rounded border border-slate-600 bg-slate-950 px-2 py-1 text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                    >
                      {["unknown", "online", "degraded", "offline", "reconnecting"].map((state) => (
                        <option key={state} value={state}>
                          {STATUS_LABEL[state] || state} ({state})
                        </option>
                      ))}
                    </select>
                    {pendingDevice === device.device_id && (
                      <span role="status" className="ml-2 text-[11px] text-cyan-200">Guardando…</span>
                    )}
                  </label>
                ) : (
                  <p className="text-xs text-slate-300">
                    Estado: {STATUS_LABEL[device.state] || device.state} · solo lectura para su rol
                  </p>
                )}
              </div>

              <div className="mt-3">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-300">
                  Canales
                </h4>
                {channels.status === "loading" || channels.status === "idle" ? (
                  <p role="status" className="mt-1 text-xs text-slate-300">Cargando canales…</p>
                ) : channels.status === "error" ? (
                  <p role="alert" className="mt-1 text-xs text-rose-200">{channels.error}</p>
                ) : (channels.data || []).length === 0 ? (
                  <p className="mt-1 text-xs text-slate-300">Sin canales declarados.</p>
                ) : (
                  <ul className="mt-2 space-y-2">
                    {(channels.data || []).map((channel: any) => (
                      <li
                        key={channel.channel_id}
                        className="rounded-lg border border-slate-700 bg-slate-950/40 px-3 py-2 text-[11px] text-slate-200"
                      >
                        <span className="font-mono text-cyan-200">{channel.channel_id}</span> ·{" "}
                        {channel.name || "—"} · {channel.kind} · unidad {channel.unit} ·{" "}
                        {formatNumber(channel.sample_rate_hz, 0)} Hz · ancho{" "}
                        {formatNumber(channel.bandwidth_hz, 0)} Hz ·{" "}
                        {channel.resolution_bits ? `${channel.resolution_bits} bits` : "resolución —"}{" "}
                        · calibración{" "}
                        {channel.calibration?.status || "no declarada"} ·{" "}
                        {channel.enabled === false ? "deshabilitado" : "habilitado"}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}

          <div className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-4">
            <h3 className="text-sm font-semibold text-slate-200">Señal muestreada</h3>
            {!device ? (
              <p className="mt-2 text-sm text-slate-300">Seleccione un dispositivo.</p>
            ) : signal.status === "loading" || signal.status === "idle" ? (
              <p role="status" className="mt-2 text-sm text-slate-300">Cargando señal…</p>
            ) : signal.status === "error" ? (
              <p role="alert" className="mt-2 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
                {signal.error}
              </p>
            ) : signal.status === "empty" ? (
              <p className="mt-2 text-sm text-slate-300">
                Este dispositivo no expone señal muestreada; consulte variables operativas.
                {signal.error ? ` (${signal.error})` : ""}
              </p>
            ) : signal.data ? (
              <>
                <div className="mt-2 space-y-1 text-xs text-slate-300">
                  <p>
                    {formatNumber(signal.data.sample_rate_hz, 0)} Hz ·{" "}
                    {signal.data.points} puntos mostrados de {signal.data.sample_count} ·{" "}
                    procedencia {PROVENANCE_LABEL[signal.data.provenance] || signal.data.provenance} ·
                    calibración {signal.data.calibration_status} · no SPL
                  </p>
                  <p>
                    Unidades por canal:{" "}
                    {(signal.data.series || [])
                      .map((item: any) => `${item.channel_id}: ${item.unit}`)
                      .join(" · ")}
                  </p>
                  <p>
                    Calidad:{" "}
                    {(signal.data.quality || [])
                      .map(
                        (item: any) =>
                          `${item.channel_id}: ${QUALITY_LABEL[item.status] || item.status}${
                            item.flags?.length ? ` (${item.flags.join(", ")})` : ""
                          }`
                      )
                      .join(" · ") || "no declarada"}
                  </p>
                </div>
                <div
                  className="mt-3 h-72 w-full"
                  role="img"
                  aria-label={`Señal muestreada de ${signal.data.stream_id || device.device_id}: tiempo en segundos por canal, amplitud en las unidades declaradas por canal.`}
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData} margin={{ top: 8, right: 16, bottom: 20, left: 8 }}>
                      <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                      <XAxis
                        dataKey="time"
                        type="number"
                        domain={["dataMin", "dataMax"]}
                        tickFormatter={(value) => `${formatNumber(value, 3)}`}
                        stroke="#94a3b8"
                        tick={{ fill: "#cbd5e1", fontSize: 10 }}
                        label={{ value: "Tiempo (s)", position: "insideBottom", offset: -8, fill: "#cbd5e1", fontSize: 10 }}
                      />
                      <YAxis
                        stroke="#94a3b8"
                        tick={{ fill: "#cbd5e1", fontSize: 10 }}
                        label={{ value: "Amplitud (unidad por canal)", angle: -90, position: "insideLeft", fill: "#cbd5e1", fontSize: 10 }}
                      />
                      <Tooltip
                        contentStyle={{ background: "#0f172a", border: "1px solid #475569", color: "#f1f5f9" }}
                        formatter={(value: any, name: any) => {
                          const series = (signal.data?.series || []).find(
                            (entry: any) => entry.channel_id === name
                          );
                          const unit = series?.unit || "";
                          return [formatNumber(value, 4), `${name}${unit ? ` (${unit})` : ""}`];
                        }}
                        labelFormatter={(value: any) => `${formatNumber(value, 4)} s`}
                      />
                      <Legend formatter={(value: any) => {
                        const series = (signal.data?.series || []).find(
                          (entry: any) => entry.channel_id === value
                        );
                        return `${value}${series?.unit ? ` (${series.unit})` : ""}`;
                      }} />
                      {(signal.data.series || []).map((item: any, index: number) => (
                        <Line
                          key={item.channel_id}
                          type="linear"
                          dataKey={item.channel_id}
                          stroke={COLORS[index % COLORS.length]}
                          dot={false}
                          isAnimationActive={false}
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </>
            ) : null}
          </div>

          <div className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-4">
            <h3 className="text-sm font-semibold text-slate-200">Variables operativas</h3>
            {!device ? (
              <p className="mt-2 text-sm text-slate-300">Seleccione un dispositivo.</p>
            ) : variables.status === "loading" || variables.status === "idle" ? (
              <p role="status" className="mt-2 text-sm text-slate-300">Cargando variables…</p>
            ) : variables.status === "error" ? (
              <p role="alert" className="mt-2 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
                {variables.error}
              </p>
            ) : (variables.data || []).length === 0 ? (
              <p className="mt-2 text-sm text-slate-300">Sin variables para este dispositivo.</p>
            ) : (
              <>
                <p className="mt-1 text-[11px] text-slate-300">
                  Mostrando las últimas 6 de {(variables.data || []).length} muestras; solo lectura.
                </p>
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <caption className="sr-only">Últimas variables operativas por dispositivo</caption>
                    <thead className="text-slate-300">
                      <tr>
                        <th className="py-1 pr-3">Variable</th>
                        <th className="py-1 pr-3">Valor</th>
                        <th className="py-1 pr-3">Unidad</th>
                        <th className="py-1 pr-3">Calidad</th>
                        <th className="py-1 pr-3">Secuencia</th>
                        <th className="py-1 pr-3">Procedencia</th>
                        <th className="py-1">Calibración</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(variables.data || []).slice(-6).map((row: any, index: number) => (
                        <tr key={`${row.variable_id}-${row.sequence}-${index}`} className="border-t border-slate-800">
                          <td className="py-1 pr-3 font-mono text-cyan-200">
                            {row.variable_id}
                            <span className="block text-[10px] text-slate-400">
                              {row.timestamp_ns !== undefined
                                ? formatDate(Number(row.timestamp_ns) / 1e6)
                                : "—"}
                            </span>
                          </td>
                          <td className="py-1 pr-3">{formatNumber(row.value, 3)}</td>
                          <td className="py-1 pr-3">{row.unit}</td>
                          <td className="py-1 pr-3">{QUALITY_LABEL[row.quality] || row.quality || "—"}</td>
                          <td className="py-1 pr-3">{row.sequence}</td>
                          <td className="py-1 pr-3">{PROVENANCE_LABEL[row.provenance] || row.provenance || "—"}</td>
                          <td className="py-1">{row.calibration_status || "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            <p className="mt-2 text-[11px] text-slate-300">
              Solo lectura. No se escriben valores ni comandos de actuación.
            </p>
          </div>

          {discoveryError && (
            <p role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
              {discoveryError}
            </p>
          )}
          {discovery && (
            <div className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-4">
              <h3 className="text-sm font-semibold text-slate-200">Descubrimiento (demostrativo)</h3>
              <p className="text-xs text-slate-300">
                {discovery.candidates.length} candidatos; registro automático:{" "}
                {discovery.auto_registered ?? 0}; registro explícito requerido:{" "}
                {discovery.requires_explicit_registration ? "sí" : "no"}.
              </p>
              {(discovery.candidates || []).length === 0 ? (
                <p className="mt-2 text-xs text-slate-300">Sin candidatos de descubrimiento.</p>
              ) : (
                <ul className="mt-2 space-y-1 text-xs text-slate-200">
                  {discovery.candidates.map((candidate: any) => (
                    <li key={`${candidate.adapter_id}-${candidate.device_id}`}>
                      <span className="font-mono text-cyan-200">{candidate.device_id}</span> ·{" "}
                      {candidate.manufacturer} {candidate.model}
                    </li>
                  ))}
                </ul>
              )}
              {(discovery.errors || []).length > 0 && (
                <div className="mt-2 text-xs text-amber-200">
                  Errores del descubrimiento:{" "}
                  {JSON.stringify(discovery.errors)}
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
