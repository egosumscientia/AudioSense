"use client";

import { useEffect, useMemo, useState } from "react";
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
import { formatNumber, getJson, patchJson, STATUS_CLASS, STATUS_LABEL } from "./api";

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

const COLORS = ["#22d3ee", "#a78bfa", "#34d399", "#fbbf24"];

export default function DevicesPanel() {
  const [devices, setDevices] = useState<Device[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [channels, setChannels] = useState<any[]>([]);
  const [signal, setSignal] = useState<any>(null);
  const [variables, setVariables] = useState<any[]>([]);
  const [discovery, setDiscovery] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadDevices = async () => {
    setLoading(true);
    setError(null);
    try {
      const payload = await getJson("/v3/f09x/devices");
      setDevices(payload.devices || []);
      setSelected((current) => current || payload.devices?.[0]?.device_id || "");
    } catch (err: any) {
      setError(err?.message || "No se pudieron cargar los dispositivos");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDevices();
  }, []);

  useEffect(() => {
    if (!selected) return;
    let cancelled = false;
    Promise.all([
      getJson(`/v3/f09x/devices/${selected}/channels`),
      getJson("/v3/f09x/variables", { device_id: selected }).catch(() => ({ variables: [] })),
      getJson(`/v3/f09x/signals/${encodeURIComponent(`${selected}/signals`)}`, {
        max_points: 256,
      }).catch(() => null),
    ])
      .then(([channelPayload, variablePayload, signalPayload]) => {
        if (cancelled) return;
        setChannels(channelPayload.channels || []);
        setVariables(variablePayload.variables || []);
        setSignal(signalPayload);
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || "No se pudo cargar el dispositivo");
      });
    return () => {
      cancelled = true;
    };
  }, [selected]);

  const device = useMemo(
    () => devices.find((item) => item.device_id === selected) || null,
    [devices, selected]
  );

  const chartData = useMemo(() => {
    if (!signal?.series || !signal?.time_s) return [];
    return signal.time_s.map((time: number, index: number) => {
      const row: Record<string, any> = { time };
      for (const item of signal.series) {
        row[item.channel_id] = item.values[index];
      }
      return row;
    });
  }, [signal]);

  const changeState = async (state: string) => {
    if (!device) return;
    setError(null);
    try {
      const payload = await patchJson(`/v3/f09x/devices/${device.device_id}`, { state });
      setDevices((current) =>
        current.map((item) =>
          item.device_id === payload.device.device_id ? payload.device : item
        )
      );
    } catch (err: any) {
      setError(err?.message || "No se pudo configurar el dispositivo");
    }
  };

  const runDiscovery = async () => {
    setError(null);
    try {
      setDiscovery(await getJson("/v3/f09x/discovery"));
    } catch (err: any) {
      setError(err?.message || "No se pudo descubrir");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-[11px] uppercase tracking-[0.25em] text-cyan-400">F09 ampliada</p>
          <h2 className="text-xl font-semibold text-slate-100">Dispositivos y canales</h2>
          <p className="text-xs text-slate-400">
            Registro versionado, configuración, señales y variables operativas. Datos sintéticos; no es diagnóstico.
          </p>
        </div>
        <button
          onClick={runDiscovery}
          className="rounded-lg border border-cyan-500/50 bg-cyan-500/10 px-3 py-2 text-sm font-semibold text-cyan-100 focus:outline-none focus:ring-2 focus:ring-cyan-400"
        >
          Descubrir
        </button>
      </div>

      {error && (
        <p role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
          {error}
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <section aria-label="Dispositivos registrados" className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-4">
          <h3 className="text-sm font-semibold text-slate-200">Registro</h3>
          {loading ? (
            <p className="mt-2 text-sm text-slate-400">Cargando…</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {devices.map((item) => (
                <li key={item.device_id}>
                  <button
                    onClick={() => setSelected(item.device_id)}
                    aria-pressed={item.device_id === selected}
                    className={`w-full rounded-lg border px-3 py-2 text-left text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 ${
                      item.device_id === selected
                        ? "border-cyan-400 bg-cyan-500/10"
                        : "border-slate-700 bg-slate-950/40 hover:border-slate-500"
                    }`}
                  >
                    <span className="block font-mono text-xs text-cyan-300">{item.device_id}</span>
                    <span className="block text-slate-300">{item.manufacturer} · {item.model}</span>
                    <span className={`mt-1 inline-block rounded px-1.5 py-0.5 text-[10px] ${STATUS_CLASS[item.state] || "bg-slate-700 text-slate-200"}`}>
                      {STATUS_LABEL[item.state] || item.state}
                    </span>
                    <span className="ml-2 text-[10px] text-slate-500">v{item.version}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section aria-label="Detalle del dispositivo" className="space-y-4">
          {device && (
            <div className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-sm font-semibold text-slate-200">{device.model}</h3>
                  <p className="text-xs text-slate-400">
                    {device.interface} · {device.protocol} · adaptador <span className="font-mono">{device.adapter_id}</span>
                  </p>
                  <p className="text-xs text-slate-500">Procedencia: {device.provenance} · versión {device.version}</p>
                </div>
                <label className="text-xs text-slate-300">
                  Estado
                  <select
                    value={device.state}
                    onChange={(event) => changeState(event.target.value)}
                    className="ml-2 rounded border border-slate-600 bg-slate-950 px-2 py-1 text-slate-100"
                  >
                    {["unknown", "online", "degraded", "offline", "reconnecting"].map((state) => (
                      <option key={state} value={state}>{state}</option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {channels.map((channel) => (
                  <span key={channel.channel_id} className="rounded-full border border-slate-600 px-2 py-1 text-[11px] text-slate-300">
                    {channel.channel_id} · {channel.kind} · {channel.unit}
                  </span>
                ))}
              </div>
            </div>
          )}

          <div className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-4">
            <h3 className="text-sm font-semibold text-slate-200">Señal</h3>
            {signal ? (
              <>
                <p className="text-xs text-slate-400">
                  {signal.sample_rate_hz} Hz · {signal.points} puntos · {signal.provenance} ·{" "}
                  {signal.calibration_status} · no SPL
                </p>
                <div className="mt-3 h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
                      <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                      <XAxis dataKey="time" tickFormatter={(value) => `${formatNumber(value, 3)} s`} stroke="#64748b" />
                      <YAxis stroke="#64748b" />
                      <Tooltip
                        contentStyle={{ background: "#0f172a", border: "1px solid #334155", color: "#e2e8f0" }}
                        formatter={(value: any) => formatNumber(value, 4)}
                      />
                      <Legend />
                      {signal.series.map((item: any, index: number) => (
                        <Line
                          key={item.channel_id}
                          type="monotone"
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
            ) : (
              <p className="mt-2 text-sm text-slate-400">Este dispositivo no expone señal muestreada; consulte variables operativas.</p>
            )}
          </div>

          <div className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-4">
            <h3 className="text-sm font-semibold text-slate-200">Variables operativas</h3>
            {variables.length === 0 ? (
              <p className="mt-2 text-sm text-slate-400">Sin variables para este dispositivo.</p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-400">
                    <tr>
                      <th className="py-1 pr-3">Variable</th>
                      <th className="py-1 pr-3">Valor</th>
                      <th className="py-1 pr-3">Unidad</th>
                      <th className="py-1 pr-3">Secuencia</th>
                      <th className="py-1">Procedencia</th>
                    </tr>
                  </thead>
                  <tbody>
                    {variables.slice(-6).map((row: any, index: number) => (
                      <tr key={`${row.variable_id}-${row.sequence}-${index}`} className="border-t border-slate-800">
                        <td className="py-1 pr-3 font-mono text-cyan-300">{row.variable_id}</td>
                        <td className="py-1 pr-3">{formatNumber(row.value, 3)}</td>
                        <td className="py-1 pr-3">{row.unit}</td>
                        <td className="py-1 pr-3">{row.sequence}</td>
                        <td className="py-1">{row.provenance}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="mt-2 text-[11px] text-slate-500">Solo lectura. No se escriben valores ni comandos de actuación.</p>
          </div>

          {discovery && (
            <div className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-4">
              <h3 className="text-sm font-semibold text-slate-200">Descubrimiento</h3>
              <p className="text-xs text-slate-400">{discovery.candidates.length} candidatos; registro explícito requerido.</p>
              <ul className="mt-2 space-y-1 text-xs text-slate-300">
                {discovery.candidates.map((candidate: any) => (
                  <li key={`${candidate.adapter_id}-${candidate.device_id}`}>
                    <span className="font-mono text-cyan-300">{candidate.device_id}</span> · {candidate.manufacturer} {candidate.model}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
