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
import { formatNumber, getJson } from "./api";

const METRICS = [
  { id: "rms_dbfs", label: "Nivel RMS (dBFS)" },
  { id: "crest_factor", label: "Factor de cresta" },
  { id: "dominant_hz", label: "Frecuencia dominante (Hz)" },
  { id: "centroid_hz", label: "Centroide espectral (Hz)" },
  { id: "flatness", label: "Planitud espectral" },
  { id: "envelope_cv", label: "Variación de envolvente" },
];

const CONDITIONS = [
  { id: "nominal", label: "Carga nominal" },
  { id: "carga_alta", label: "Carga alta" },
  { id: "carga_baja", label: "Carga baja" },
];

export default function ComparisonPanel() {
  const [catalog, setCatalog] = useState<any>(null);
  const [baseline, setBaseline] = useState("fan-01");
  const [target, setTarget] = useState("pump-01");
  const [condition, setCondition] = useState("nominal");
  const [kind, setKind] = useState("mic");
  const [metric, setMetric] = useState("rms_dbfs");
  const [result, setResult] = useState<any>(null);
  const [signals, setSignals] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getJson("/v3/platform/catalog")
      .then((payload) => {
        setCatalog(payload);
        if (payload.conditions?.[0]?.condition === "capture") {
          setBaseline(payload.assets[0].asset_id);
          setTarget((payload.assets[1] || payload.assets[0]).asset_id);
          setCondition("capture");
        }
      })
      .catch((err) => setError(err?.message || "No se pudo cargar el catálogo"));
  }, []);

  const run = async (event?: React.FormEvent) => {
    event?.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const sensorBase = `${baseline}-${kind}`;
      const sensorTarget = `${target}-${kind}`;
      const [metricResult, signalResult] = await Promise.all([
        getJson("/v3/platform/compare", {
          metric,
          baseline_asset: baseline,
          target_asset: target,
          baseline_condition: condition,
          target_condition: condition,
          baseline_sensor_id: sensorBase,
          target_sensor_id: sensorTarget,
        }),
        getJson("/v3/platform/compare/signals", {
          baseline_asset: baseline,
          target_asset: target,
          baseline_condition: condition,
          target_condition: condition,
          baseline_sensor_id: sensorBase,
          target_sensor_id: sensorTarget,
        }),
      ]);
      setResult(metricResult);
      setSignals(signalResult);
    } catch (err: any) {
      setError(err?.message || "No se pudo ejecutar la comparación");
    } finally {
      setLoading(false);
    }
  };

  const spectra = useMemo(() => {
    if (!signals) return [];
    const freqs = signals.spectrum?.baseline_freqs_hz || [];
    return freqs.map((freq: number, index: number) => ({
      freq,
      baseline: signals.spectrum.baseline_amplitude[index],
      target: signals.spectrum.target_amplitude[index],
    }));
  }, [signals]);

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <h2 className="text-xl font-semibold text-cyan-200">Comparación de firmas e indicadores</h2>
        <p className="text-xs text-slate-400">
          Comparación descriptiva entre activos o condiciones. Incluye intervalo de confianza,
          prueba de Welch, tamaño de efecto y suficiencia muestral. No identifica causas ni fallas.
        </p>
        <form onSubmit={run} aria-label="Configuración de comparación" className="mt-4 grid gap-3 md:grid-cols-3">
          <Field label="Activo base" htmlFor="compare-baseline">
            <select
              id="compare-baseline"
              value={baseline}
              onChange={(event) => setBaseline(event.target.value)}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
            >
              {(catalog?.assets || []).map((asset: any) => (
                <option key={asset.asset_id} value={asset.asset_id}>{asset.name}</option>
              ))}
            </select>
          </Field>
          <Field label="Activo objetivo" htmlFor="compare-target">
            <select
              id="compare-target"
              value={target}
              onChange={(event) => setTarget(event.target.value)}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
            >
              {(catalog?.assets || []).map((asset: any) => (
                <option key={asset.asset_id} value={asset.asset_id}>{asset.name}</option>
              ))}
            </select>
          </Field>
          <Field label="Condición operativa" htmlFor="compare-condition">
            <select
              id="compare-condition"
              value={condition}
              onChange={(event) => setCondition(event.target.value)}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
            >
              {(condition === "capture" ? [{ id: "capture", label: "Captura" }] : CONDITIONS).map((item) => (
                <option key={item.id} value={item.id}>{item.label}</option>
              ))}
            </select>
          </Field>
          <Field label="Sensor" htmlFor="compare-sensor">
            <select
              id="compare-sensor"
              value={kind}
              onChange={(event) => setKind(event.target.value)}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
            >
              <option value="mic">Micrófono</option>
              {condition !== "capture" && <option value="acc">Acelerómetro</option>}
            </select>
          </Field>
          <Field label="Indicador" htmlFor="compare-metric">
            <select
              id="compare-metric"
              value={metric}
              onChange={(event) => setMetric(event.target.value)}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
            >
              {METRICS.map((item) => (
                <option key={item.id} value={item.id}>{item.label}</option>
              ))}
            </select>
          </Field>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-lg border border-cyan-500/60 bg-cyan-500/15 px-4 py-2 text-sm font-semibold text-cyan-100 hover:bg-cyan-500/25 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-50"
            >
              {loading ? "Comparando…" : "Comparar"}
            </button>
          </div>
        </form>
        {error && (
          <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
            {error}
          </p>
        )}
      </section>

      {result && (
        <>
          <section aria-label="Resultado de la comparación" className="grid gap-3 md:grid-cols-4">
            <Stat label="Media base" value={`${formatNumber(result.baseline.mean, 4)} ${result.indicator.unit}`} />
            <Stat label="Media objetivo" value={`${formatNumber(result.target.mean, 4)} ${result.indicator.unit}`} />
            <Stat label="Diferencia (base − objetivo)" value={formatNumber(result.comparison.difference, 4)} />
            <Stat label="Valor p (Welch)" value={formatNumber(result.comparison.p_value, 5)} />
          </section>

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-lg font-semibold text-cyan-200">Conclusión descriptiva</h3>
              <span
                className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                  result.sample_sufficient
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                    : "border-amber-500/40 bg-amber-500/10 text-amber-200"
                }`}
              >
                {result.sample_sufficient ? "Muestra suficiente" : "Muestra insuficiente"}
              </span>
            </div>
            <p className="mt-2 text-sm text-slate-200">{result.conclusion}</p>
            <dl className="mt-3 grid gap-2 text-xs text-slate-300 md:grid-cols-4">
              <div><dt className="text-slate-500">d de Cohen</dt><dd>{formatNumber(result.comparison.cohen_d, 3)} ({result.comparison.effect_label})</dd></div>
              <div><dt className="text-slate-500">IC95 diferencia</dt><dd>[{formatNumber(result.comparison.ci_low, 3)}, {formatNumber(result.comparison.ci_high, 3)}]</dd></div>
              <div><dt className="text-slate-500">n base / objetivo</dt><dd>{result.baseline.n} / {result.target.n}</dd></div>
              <div><dt className="text-slate-500">Tipo de resultado</dt><dd>estimación heurística, no diagnóstico</dd></div>
            </dl>
            <p className="mt-3 text-xs text-slate-400">
              Método: {result.method.confidence_interval}; {result.method.mean_test};
              {result.method.effect_size}. Criterio de suficiencia: {result.method.sufficiency}.
            </p>
          </section>

          {signals && (
            <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
              <h3 className="text-lg font-semibold text-cyan-200">Espectros superpuestos</h3>
              <p className="text-xs text-slate-400">
                Similitud coseno: {formatNumber(signals.spectrum.cosine_similarity, 4)}.
                Firmas SHA-256: {String(signals.baseline.signal_sha256).slice(0, 10)}… vs{" "}
                {String(signals.target.signal_sha256).slice(0, 10)}…
              </p>
              <div className="mt-3 h-72 rounded-xl bg-slate-950/50 p-2">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={spectra}>
                    <CartesianGrid strokeOpacity={0.15} vertical={false} />
                    <XAxis dataKey="freq" tick={{ fill: "#94a3b8", fontSize: 10 }} unit=" Hz" />
                    <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                    <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155" }} />
                    <Legend />
                    <Line type="monotone" dataKey="baseline" name="Base" stroke="#22d3ee" dot={false} />
                    <Line type="monotone" dataKey="target" name="Objetivo" stroke="#f59e0b" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-4 overflow-x-auto">
                <table className="min-w-full text-left text-xs">
                  <caption className="sr-only">Comparación de bandas relativas</caption>
                  <thead className="text-slate-400">
                    <tr>
                      <th className="px-2 py-2">Banda</th>
                      <th className="px-2 py-2">Base</th>
                      <th className="px-2 py-2">Objetivo</th>
                      <th className="px-2 py-2">Diferencia</th>
                      <th className="px-2 py-2">Unidad</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {signals.bands.map((band: any) => (
                      <tr key={band.band}>
                        <td className="px-2 py-2 text-slate-200">{band.indicator.label}</td>
                        <td className="px-2 py-2 text-cyan-200">{formatNumber(band.baseline, 4)}</td>
                        <td className="px-2 py-2 text-amber-200">{formatNumber(band.target, 4)}</td>
                        <td className="px-2 py-2 text-slate-300">{formatNumber(band.difference_target_minus_baseline, 4)}</td>
                        <td className="px-2 py-2 text-slate-400">{band.indicator.unit}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}

function Field({ label, htmlFor, children }: { label: string; htmlFor: string; children: React.ReactNode }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1 block text-[11px] uppercase tracking-wide text-slate-400">
        {label}
      </label>
      {children}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-700/60 bg-slate-900/60 p-4">
      <p className="text-[11px] uppercase tracking-wide text-slate-400">{label}</p>
      <p className="mt-1 text-lg font-semibold text-cyan-100">{value}</p>
    </div>
  );
}
