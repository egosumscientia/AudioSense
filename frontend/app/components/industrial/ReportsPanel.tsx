"use client";

import { useEffect, useState } from "react";
import { downloadFile, formatNumber, getJson, postJson } from "./api";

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

function toIso(value: string): string | undefined {
  if (!value) return undefined;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

export default function ReportsPanel() {
  const [catalog, setCatalog] = useState<any>(null);
  const [title, setTitle] = useState("Informe técnico de activos");
  const [author, setAuthor] = useState("Operación AudioSense");
  const [assetIds, setAssetIds] = useState<string[]>(["fan-01"]);
  const [conditions, setConditions] = useState<string[]>(["nominal"]);
  const [metrics, setMetrics] = useState<string[]>(["rms_dbfs", "crest_factor"]);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [report, setReport] = useState<any>(null);
  const [recent, setRecent] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState<"csv" | "pdf" | null>(null);

  const handleDownload = async (kind: "csv" | "pdf") => {
    if (!report) return;
    setError(null);
    setDownloading(kind);
    try {
      const path =
        kind === "csv"
          ? `/v3/platform/reports/${report.report_id}/csv`
          : `/v3/platform/reports/${report.report_id}/pdf`;
      await downloadFile(path, `${report.report_id}.${kind}`);
    } catch (err: any) {
      setError(err?.message || "No se pudo descargar el informe");
    } finally {
      setDownloading(null);
    }
  };

  const loadRecent = () => {
    getJson("/v3/platform/reports")
      .then((payload) => setRecent(payload.items || []))
      .catch(() => setRecent([]));
  };

  useEffect(() => {
    getJson("/v3/platform/catalog")
      .then((payload) => {
        setCatalog(payload);
        if (payload.conditions?.[0]?.condition === "capture") {
          setAssetIds([payload.assets[0].asset_id]);
          setConditions(["capture"]);
        }
      })
      .catch((err) => setError(err?.message || "No se pudo cargar el catálogo"));
    loadRecent();
  }, []);

  const toggle = (list: string[], setList: (value: string[]) => void, id: string) => {
    setList(list.includes(id) ? list.filter((item) => item !== id) : [...list, id]);
  };

  const generate = async (event: React.FormEvent) => {
    event.preventDefault();
    if (assetIds.length === 0) {
      setError("Seleccione al menos un activo");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const payload = await postJson("/v3/platform/reports", {
        title,
        author,
        asset_ids: assetIds,
        conditions: conditions.length ? conditions : undefined,
        metrics: metrics.length ? metrics : undefined,
        from_ts: toIso(from),
        to_ts: toIso(to),
      });
      setReport(payload);
      loadRecent();
    } catch (err: any) {
      setError(err?.message || "No se pudo generar el informe");
    } finally {
      setLoading(false);
    }
  };

  const loadReport = async (reportId: string) => {
    try {
      setReport(await getJson(`/v3/platform/reports/${reportId}`));
    } catch (err: any) {
      setError(err?.message || "No se pudo cargar el informe");
    }
  };

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <h2 className="text-xl font-semibold text-cyan-200">Informes técnicos reproducibles</h2>
        <p className="text-xs text-slate-400">
          El informe declara alcance, unidades, procedencia, versiones, evidencia, incertidumbre,
          suficiencia muestral y limitaciones. El SHA-256 de contenido es reproducible.
        </p>
        <form onSubmit={generate} aria-label="Configuración del informe" className="mt-4 space-y-4">
          <div className="grid gap-3 md:grid-cols-2">
            <Field label="Título" htmlFor="report-title">
              <input
                id="report-title"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                required
                className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
              />
            </Field>
            <Field label="Autor" htmlFor="report-author">
              <input
                id="report-author"
                value={author}
                onChange={(event) => setAuthor(event.target.value)}
                required
                className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
              />
            </Field>
            <Field label="Desde (opcional)" htmlFor="report-from">
              <input
                id="report-from"
                type="datetime-local"
                value={from}
                onChange={(event) => setFrom(event.target.value)}
                className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
              />
            </Field>
            <Field label="Hasta (opcional)" htmlFor="report-to">
              <input
                id="report-to"
                type="datetime-local"
                value={to}
                onChange={(event) => setTo(event.target.value)}
                className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm"
              />
            </Field>
          </div>

          <fieldset className="border-0">
            <legend className="mb-1 text-[11px] uppercase tracking-wide text-slate-400">Activos</legend>
            <div className="flex flex-wrap gap-2">
              {(catalog?.assets || []).map((asset: any) => (
                <label key={asset.asset_id} className="flex items-center gap-2 rounded-md border border-slate-600 bg-slate-950/60 px-2 py-1 text-xs text-slate-200">
                  <input
                    type="checkbox"
                    checked={assetIds.includes(asset.asset_id)}
                    onChange={() => toggle(assetIds, setAssetIds, asset.asset_id)}
                    className="accent-cyan-500"
                  />
                  {asset.name}
                </label>
              ))}
            </div>
          </fieldset>

          <div className="grid gap-3 md:grid-cols-2">
            <fieldset className="border-0">
              <legend className="mb-1 text-[11px] uppercase tracking-wide text-slate-400">Condiciones</legend>
              <div className="flex flex-wrap gap-2">
                {(catalog?.conditions?.[0]?.condition === "capture" ? [{ id: "capture", label: "Captura" }] : CONDITIONS).map((item) => (
                  <label key={item.id} className="flex items-center gap-2 rounded-md border border-slate-600 bg-slate-950/60 px-2 py-1 text-xs text-slate-200">
                    <input
                      type="checkbox"
                      checked={conditions.includes(item.id)}
                      onChange={() => toggle(conditions, setConditions, item.id)}
                      className="accent-cyan-500"
                    />
                    {item.label}
                  </label>
                ))}
              </div>
            </fieldset>
            <fieldset className="border-0">
              <legend className="mb-1 text-[11px] uppercase tracking-wide text-slate-400">Indicadores</legend>
              <div className="flex flex-wrap gap-2">
                {METRICS.map((item) => (
                  <label key={item.id} className="flex items-center gap-2 rounded-md border border-slate-600 bg-slate-950/60 px-2 py-1 text-xs text-slate-200">
                    <input
                      type="checkbox"
                      checked={metrics.includes(item.id)}
                      onChange={() => toggle(metrics, setMetrics, item.id)}
                      className="accent-cyan-500"
                    />
                    {item.label}
                  </label>
                ))}
              </div>
            </fieldset>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="rounded-lg border border-cyan-500/60 bg-cyan-500/15 px-4 py-2 text-sm font-semibold text-cyan-100 hover:bg-cyan-500/25 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-50"
          >
            {loading ? "Generando…" : "Generar informe"}
          </button>
        </form>
        {error && (
          <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
            {error}
          </p>
        )}
      </section>

      {recent.length > 0 && (
        <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
          <h3 className="text-lg font-semibold text-cyan-200">Informes registrados</h3>
          <ul className="mt-2 space-y-1 text-xs">
            {recent.map((item: any) => (
              <li key={item.report_id}>
                <button
                  type="button"
                  onClick={() => loadReport(item.report_id)}
                  className="text-cyan-300 underline-offset-2 hover:underline"
                >
                  {item.report_id}
                </button>
                <span className="text-slate-500"> · {item.created_at}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {report && (
        <>
          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-xl font-semibold text-slate-100">{report.title}</h3>
                <p className="text-xs text-slate-400">
                  {report.report_id} · {report.author} · {report.created_at}
                </p>
                <p className="text-xs text-cyan-300">
                  SHA-256 reproducible: {report.reproducible_sha256}
                </p>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => handleDownload("csv")}
                  disabled={downloading !== null}
                  className="rounded-md border border-slate-600 px-3 py-2 text-xs text-slate-200 hover:border-cyan-500/60 disabled:opacity-60"
                >
                  {downloading === "csv" ? "Descargando…" : "Descargar CSV"}
                </button>
                <button
                  type="button"
                  onClick={() => handleDownload("pdf")}
                  disabled={downloading !== null}
                  className="rounded-md border border-slate-600 px-3 py-2 text-xs text-slate-200 hover:border-cyan-500/60 disabled:opacity-60"
                >
                  {downloading === "pdf" ? "Descargando…" : "Descargar PDF"}
                </button>
              </div>
            </div>
            <dl className="mt-4 grid gap-2 text-xs text-slate-300 md:grid-cols-3">
              <div><dt className="text-slate-500">Alcance</dt><dd>{report.scope.asset_ids.join(", ")}</dd></div>
              <div><dt className="text-slate-500">Lecturas</dt><dd>{report.scope.readings}</dd></div>
              <div><dt className="text-slate-500">Versiones</dt><dd>plataforma {report.platform_version}; datos {report.data_version}</dd></div>
              <div><dt className="text-slate-500">Procedencia</dt><dd>{JSON.stringify(report.provenance.counts)}</dd></div>
              <div><dt className="text-slate-500">Suficiencia</dt><dd>{report.sample_sufficiency.all_sufficient ? "suficiente" : "insuficiente"}</dd></div>
              <div><dt className="text-slate-500">Evidencia</dt><dd>{String(report.evidence.signal_sha256_digest).slice(0, 16)}…</dd></div>
            </dl>
          </section>

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <h3 className="text-lg font-semibold text-cyan-200">Métricas e incertidumbre</h3>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full text-left text-xs">
                <caption className="sr-only">Métricas del informe con unidad, media e intervalo de confianza</caption>
                <thead className="text-slate-400">
                  <tr>
                    <th className="px-2 py-2">Activo</th>
                    <th className="px-2 py-2">Indicador</th>
                    <th className="px-2 py-2">n</th>
                    <th className="px-2 py-2">Media</th>
                    <th className="px-2 py-2">IC95</th>
                    <th className="px-2 py-2">Unidad</th>
                    <th className="px-2 py-2">Suficiencia</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {report.metrics.map((item: any) => (
                    <tr key={`${item.asset_id}-${item.metric}`}>
                      <td className="px-2 py-2 text-slate-200">{item.asset_id}</td>
                      <td className="px-2 py-2 text-slate-200">{item.indicator.label}</td>
                      <td className="px-2 py-2 text-slate-300">{item.n}</td>
                      <td className="px-2 py-2 text-cyan-200">{formatNumber(item.mean, 4)}</td>
                      <td className="px-2 py-2 text-slate-300">
                        {item.ci_low === null ? "no estimable" : `[${formatNumber(item.ci_low, 3)}, ${formatNumber(item.ci_high, 3)}]`}
                      </td>
                      <td className="px-2 py-2 text-slate-400">{item.indicator.unit}</td>
                      <td className="px-2 py-2">
                        <span className={item.sample_sufficient ? "text-emerald-300" : "text-amber-300"}>
                          {item.sample_sufficient ? "suficiente" : "insuficiente"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {report.comparisons?.length > 0 && (
            <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
              <h3 className="text-lg font-semibold text-cyan-200">Comparaciones</h3>
              <ul className="mt-2 space-y-1 text-xs text-slate-300">
                {report.comparisons.map((item: any) => (
                  <li key={item.metric}>
                    {item.metric}: {item.baseline.label} vs {item.target.label} · p={formatNumber(item.comparison.p_value, 5)} ·
                    d={formatNumber(item.comparison.cohen_d, 3)} · {item.conclusion}
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <h3 className="text-lg font-semibold text-cyan-200">Limitaciones y fuentes</h3>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-300">
              {report.limitations.map((item: string) => <li key={item}>{item}</li>)}
            </ul>
            <p className="mt-3 text-xs text-slate-400">
              Fuentes: {report.scientific_sources.join(", ")}. Modelo: {report.model_version}.
            </p>
            <p className="mt-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
              {report.claim}. No es diagnóstico, pronóstico ni medición calibrada.
            </p>
          </section>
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
