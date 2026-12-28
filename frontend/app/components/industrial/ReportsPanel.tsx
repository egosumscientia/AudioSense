"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  downloadFile,
  errorMessage,
  formatDate,
  formatNumber,
  getJson,
  postJson,
  PROVENANCE_LABEL,
} from "./api";
import {
  METRICS,
  metricMeta,
  RequestTracker,
  validateReportForm,
} from "./logic";

const DEFAULT_METRICS = ["rms_dbfs", "crest_factor"];

type Props = {
  canWrite: boolean;
};

type FormState = {
  title: string;
  author: string;
  assetIds: string[];
  conditions: string[];
  metrics: string[];
  from: string;
  to: string;
};

const INITIAL_FORM: FormState = {
  title: "Informe técnico de activos",
  author: "Operación AudioSense",
  assetIds: [],
  conditions: [],
  metrics: DEFAULT_METRICS,
  from: "",
  to: "",
};

export default function ReportsPanel({ canWrite }: Props) {
  const [catalog, setCatalog] = useState<any>(null);
  const [catalogStatus, setCatalogStatus] = useState<"loading" | "ready" | "error">("loading");
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [form, setForm] = useState<FormState>(INITIAL_FORM);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [report, setReport] = useState<any>(null);
  const [openingId, setOpeningId] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const generatingRef = useRef(false);
  const openingRef = useRef(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string>("");
  const [recent, setRecent] = useState<any[]>([]);
  const [recentStatus, setRecentStatus] = useState<"loading" | "ready" | "error">("loading");
  const [recentError, setRecentError] = useState<string | null>(null);
  const [downloadState, setDownloadState] = useState<{ kind: "csv" | "pdf"; reportId: string } | null>(null);
  const downloadRef = useRef(false);
  const displayTracker = useRef(new RequestTracker());
  const recentTracker = useRef(new RequestTracker());
  const recentInFlight = useRef(false);

  const loadRecent = useCallback(async () => {
    if (recentInFlight.current) return;
    recentInFlight.current = true;
    const token = recentTracker.current.next();
    setRecentStatus("loading");
    setRecentError(null);
    try {
      const payload = await getJson("/v3/platform/reports");
      if (!recentTracker.current.isCurrent(token)) return;
      if (!payload || !Array.isArray(payload.items)) {
        throw new Error("Respuesta de informes registrados incompleta.");
      }
      setRecent(payload.items);
      setRecentStatus("ready");
    } catch (err) {
      if (!recentTracker.current.isCurrent(token)) return;
      setRecentError(errorMessage(err, "No se pudieron consultar los informes registrados."));
      setRecentStatus("error");
    } finally {
      recentInFlight.current = false;
    }
  }, []);

  const loadCatalog = useCallback(async () => {
    setCatalogStatus("loading");
    setCatalogError(null);
    try {
      const payload = await getJson("/v3/platform/catalog");
      if (!payload || !Array.isArray(payload.assets) || !Array.isArray(payload.conditions)) {
        throw new Error("Respuesta de catálogo incompleta.");
      }
      setCatalog(payload);
      setCatalogStatus("ready");
      const assets = payload.assets || [];
      const conditions = payload.conditions || [];
      const validAssetIds = new Set(assets.map((item: any) => item.asset_id));
      const validConditions = new Set(conditions.map((item: any) => item.condition));
      setForm((current) => {
        const filteredAssets = current.assetIds.filter((id) => validAssetIds.has(id));
        const filteredConditions = current.conditions.filter((id) => validConditions.has(id));
        return {
          ...current,
          assetIds:
            filteredAssets.length > 0
              ? filteredAssets
              : assets[0]?.asset_id
              ? [assets[0].asset_id]
              : [],
          conditions:
            filteredConditions.length > 0
              ? filteredConditions
              : conditions[0]?.condition
              ? [conditions[0].condition]
              : [],
        };
      });
    } catch (err) {
      setCatalogError(errorMessage(err, "No se pudo cargar el catálogo."));
      setCatalogStatus("error");
    }
  }, []);

  useEffect(() => {
    loadCatalog();
    loadRecent();
    return () => {
      displayTracker.current.cancel();
      recentTracker.current.cancel();
    };
  }, [loadCatalog, loadRecent]);

  const toggle = (list: string[], setList: (value: string[]) => void, id: string) => {
    setList(list.includes(id) ? list.filter((item) => item !== id) : [...list, id]);
  };

  const captureScope =
    (catalog?.conditions?.length === 1 &&
      catalog?.conditions?.[0]?.condition === "capture") ||
    form.conditions.includes("capture");

  const generate = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!canWrite) {
      setError("Su rol permite consultar y exportar informes, no generarlos.");
      return;
    }
    if (generatingRef.current) return;
    setError(null);
    setMessage("");
    const validation = validateReportForm(
      {
        title: form.title,
        author: form.author,
        assetIds: form.assetIds,
        conditions: form.conditions,
        metrics: form.metrics,
        from: form.from,
        to: form.to,
      },
      catalog
    );
    if (!validation.ok || !validation.normalized) {
      setFieldErrors(validation.errors);
      return;
    }
    setFieldErrors({});
    const payload = validation.normalized;
    const token = displayTracker.current.next();
    generatingRef.current = true;
    setGenerating(true);
    try {
      const created = await postJson("/v3/platform/reports", {
        title: payload.title,
        author: payload.author,
        asset_ids: payload.assetIds,
        conditions: payload.conditions,
        metrics: payload.metrics,
        from_ts: payload.from_ts,
        to_ts: payload.to_ts,
      });
      if (!created?.report_id || !created?.scope) {
        throw new Error("Respuesta de generación de informe incompleta.");
      }
      if (displayTracker.current.isCurrent(token)) {
        setReport(created);
        setOpeningId(null);
        setMessage(
          created.created_now === false
            ? `Ya existía un informe con contenido idéntico (${created.report_id}); se muestra el informe registrado.`
            : `Informe generado y confirmado por el servidor: ${created.report_id}.`
        );
      } else {
        setMessage(
          `Informe generado (${created.report_id}), pero se muestra el informe abierto posteriormente.`
        );
      }
      await loadRecent();
    } catch (err) {
      if (displayTracker.current.isCurrent(token)) {
        setError(errorMessage(err, "No se pudo generar el informe."));
      }
    } finally {
      generatingRef.current = false;
      setGenerating(false);
    }
  };

  const loadReport = async (reportId: string) => {
    if (openingRef.current) return;
    openingRef.current = true;
    setError(null);
    setMessage("");
    const token = displayTracker.current.next();
    setReport(null);
    setOpeningId(reportId);
    try {
      const payload = await getJson(`/v3/platform/reports/${encodeURIComponent(reportId)}`);
      if (!displayTracker.current.isCurrent(token)) return;
      if (
        !payload?.report_id ||
        !payload?.scope ||
        typeof payload.scope !== "object" ||
        !Array.isArray(payload.scope.asset_ids) ||
        !Array.isArray(payload.scope.conditions) ||
        !Array.isArray(payload.scope.metrics) ||
        !Array.isArray(payload.scope.sensors) ||
        !Array.isArray(payload.metrics) ||
        !Array.isArray(payload.signals) ||
        !Array.isArray(payload.limitations)
      ) {
        throw new Error("Respuesta de informe incompleta.");
      }
      if (payload.report_id !== reportId) {
        throw new Error("El informe recibido no corresponde al solicitado.");
      }
      setReport(payload);
    } catch (err) {
      if (!displayTracker.current.isCurrent(token)) return;
      setReport(null);
      setError(errorMessage(err, `No se pudo abrir el informe ${reportId}.`));
    } finally {
      openingRef.current = false;
      setOpeningId((current) => (current === reportId ? null : current));
    }
  };

  const handleDownload = async (kind: "csv" | "pdf") => {
    if (!report || downloadRef.current) return;
    const reportId = report.report_id;
    const filename = `${reportId}.${kind}`;
    const path =
      kind === "csv"
        ? `/v3/platform/reports/${encodeURIComponent(reportId)}/csv`
        : `/v3/platform/reports/${encodeURIComponent(reportId)}/pdf`;
    downloadRef.current = true;
    setDownloadState({ kind, reportId });
    setError(null);
    try {
      await downloadFile(path, filename);
      setMessage(`Descarga iniciada: ${filename} (integridad verificable con el SHA-256 del contenido).`);
    } catch (err) {
      setError(`No se pudo descargar ${filename}: ${errorMessage(err, "error de descarga.")}`);
    } finally {
      downloadRef.current = false;
      setDownloadState(null);
    }
  };

  const catalogAssets = catalog?.assets || [];
  const catalogConditions = catalog?.conditions || [];

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <h2 className="text-xl font-semibold text-cyan-200">Informes técnicos</h2>
        <p className="text-xs text-slate-300">
          El informe declara alcance, filtros efectivos, unidades, procedencia, versiones,
          evidencia, incertidumbre, suficiencia muestral, señales y limitaciones.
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
        {!canWrite && (
          <p className="mt-3 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
            Su rol permite consultar y exportar informes, no generarlos.
          </p>
        )}
        <form onSubmit={generate} aria-label="Configuración del informe" className="mt-4 space-y-4" noValidate>
          <div className="grid gap-3 md:grid-cols-2">
            <Field label="Título" htmlFor="report-title" error={fieldErrors.title}>
              <input
                id="report-title"
                value={form.title}
                onChange={(event) => setForm({ ...form, title: event.target.value })}
                maxLength={200}
                disabled={generating}
                aria-invalid={Boolean(fieldErrors.title)}
                className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
              />
            </Field>
            <Field label="Autor" htmlFor="report-author" error={fieldErrors.author}>
              <input
                id="report-author"
                value={form.author}
                onChange={(event) => setForm({ ...form, author: event.target.value })}
                maxLength={120}
                disabled={generating}
                aria-invalid={Boolean(fieldErrors.author)}
                className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
              />
            </Field>
            <Field label="Desde (opcional, hora local)" htmlFor="report-from" error={fieldErrors.from}>
              <input
                id="report-from"
                type="datetime-local"
                value={form.from}
                onChange={(event) => setForm({ ...form, from: event.target.value })}
                disabled={generating}
                aria-invalid={Boolean(fieldErrors.from)}
                className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
              />
            </Field>
            <Field label="Hasta (opcional, hora local)" htmlFor="report-to" error={fieldErrors.to}>
              <input
                id="report-to"
                type="datetime-local"
                value={form.to}
                onChange={(event) => setForm({ ...form, to: event.target.value })}
                disabled={generating}
                aria-invalid={Boolean(fieldErrors.to)}
                className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
              />
            </Field>
          </div>
          {fieldErrors.range && (
            <p role="alert" className="text-xs text-rose-200">{fieldErrors.range}</p>
          )}

          <fieldset className="border-0" disabled={generating || catalogStatus !== "ready"}>
            <legend className="mb-1 text-[11px] uppercase tracking-wide text-slate-300">
              Activos {captureScope ? "(alcance de captura: un único activo)" : "(selección múltiple)"}
            </legend>
            <div className="flex flex-wrap gap-2">
              {catalogAssets.map((asset: any) => {
                const checked = form.assetIds.includes(asset.asset_id);
                return (
                  <label key={asset.asset_id} className="flex items-center gap-2 rounded-md border border-slate-600 bg-slate-950/60 px-2 py-1 text-xs text-slate-200">
                    <input
                      type={captureScope ? "radio" : "checkbox"}
                      name={captureScope ? "report-asset" : undefined}
                      checked={checked}
                      onChange={() => {
                        if (captureScope) {
                          setForm({ ...form, assetIds: [asset.asset_id] });
                        } else {
                          toggle(form.assetIds, (value) => setForm({ ...form, assetIds: value }), asset.asset_id);
                        }
                      }}
                      className="accent-cyan-500"
                    />
                    {asset.name} ({asset.asset_id})
                  </label>
                );
              })}
            </div>
            {catalogStatus === "ready" && catalogAssets.length === 0 && (
              <p className="mt-1 text-xs text-slate-300">Sin activos en el catálogo.</p>
            )}
            {fieldErrors.assetIds && (
              <p role="alert" className="mt-1 text-[11px] text-rose-200">{fieldErrors.assetIds}</p>
            )}
          </fieldset>

          <div className="grid gap-3 md:grid-cols-2">
            <fieldset className="border-0" disabled={generating || catalogStatus !== "ready"}>
              <legend className="mb-1 text-[11px] uppercase tracking-wide text-slate-300">Condiciones</legend>
              <div className="flex flex-wrap gap-2">
                {catalogConditions.map((item: any) => (
                  <label key={item.condition} className="flex items-center gap-2 rounded-md border border-slate-600 bg-slate-950/60 px-2 py-1 text-xs text-slate-200">
                    <input
                      type="checkbox"
                      checked={form.conditions.includes(item.condition)}
                      onChange={() =>
                        toggle(form.conditions, (value) => setForm({ ...form, conditions: value }), item.condition)
                      }
                      className="accent-cyan-500"
                    />
                    {item.label} ({item.condition})
                  </label>
                ))}
              </div>
              {fieldErrors.conditions && (
                <p role="alert" className="mt-1 text-[11px] text-rose-200">{fieldErrors.conditions}</p>
              )}
            </fieldset>
            <fieldset className="border-0" disabled={generating}>
              <legend className="mb-1 text-[11px] uppercase tracking-wide text-slate-300">Indicadores</legend>
              <div className="flex flex-wrap gap-2">
                {METRICS.map((item) => (
                  <label key={item.id} className="flex items-center gap-2 rounded-md border border-slate-600 bg-slate-950/60 px-2 py-1 text-xs text-slate-200">
                    <input
                      type="checkbox"
                      checked={form.metrics.includes(item.id)}
                      onChange={() =>
                        toggle(form.metrics, (value) => setForm({ ...form, metrics: value }), item.id)
                      }
                      className="accent-cyan-500"
                    />
                    {item.label} ({item.unit})
                  </label>
                ))}
              </div>
              {fieldErrors.metrics && (
                <p role="alert" className="mt-1 text-[11px] text-rose-200">{fieldErrors.metrics}</p>
              )}
            </fieldset>
          </div>

          <button
            type="submit"
            disabled={generating || !canWrite || catalogStatus !== "ready"}
            className="rounded-lg border border-cyan-500/60 bg-cyan-500/15 px-4 py-2 text-sm font-semibold text-cyan-100 hover:bg-cyan-500/25 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-50"
          >
            {generating ? "Generando…" : "Generar informe"}
          </button>
        </form>
        {error && (
          <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
            {error}
          </p>
        )}
        {message && (
          <p role="status" className="mt-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-100">
            {message}
          </p>
        )}
      </section>

      <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-lg font-semibold text-cyan-200">Informes registrados</h3>
          <button
            type="button"
            onClick={loadRecent}
            disabled={recentStatus === "loading"}
            className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
          >
            {recentStatus === "loading" ? "Consultando…" : "Actualizar lista"}
          </button>
        </div>
        {recentStatus === "error" && (
          <div role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
            <p>No se pudo consultar la lista de informes: {recentError}</p>
            <p className="mt-1 text-xs">
              Un fallo de consulta no implica que no existan informes registrados.
            </p>
            <button
              type="button"
              onClick={loadRecent}
              className="mt-2 rounded border border-rose-400/60 px-2 py-1 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-rose-300"
            >
              Reintentar consulta
            </button>
          </div>
        )}
        {recentStatus === "loading" && recent.length === 0 && (
          <p role="status" className="mt-3 text-sm text-slate-300">Consultando informes registrados…</p>
        )}
        {recentStatus === "ready" && recent.length === 0 && (
          <p className="mt-3 text-sm text-slate-300">No hay informes registrados.</p>
        )}
        {recent.length > 0 && (
          <ul className="mt-2 space-y-1 text-xs">
            {recent.map((item: any) => (
              <li key={item.report_id} className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => loadReport(item.report_id)}
                  disabled={openingId !== null}
                  className="text-cyan-200 underline-offset-2 hover:underline focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                >
                  {openingId === item.report_id ? `Abriendo ${item.report_id}…` : item.report_id}
                </button>
                <span className="text-slate-400">
                  · {formatDate(item.created_at)} · SHA-256 contenido{" "}
                  <span className="font-mono">{item.content_sha256}</span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {report && (
        <>
          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-xl font-semibold text-slate-100">{report.title}</h3>
                <p className="text-xs text-slate-300">
                  {report.report_id} · autor: {report.author} · creado:{" "}
                  {formatDate(report.created_at)}
                </p>
                <p className="text-xs text-slate-300">
                  Versiones: esquema {report.schema_version} · plataforma {report.platform_version} ·
                  datos {report.data_version} · modelo {report.model_version} · tipo{" "}
                  {report.result_type}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => handleDownload("csv")}
                  disabled={downloadState !== null}
                  className="rounded-md border border-slate-600 px-3 py-2 text-xs text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                >
                  {downloadState?.kind === "csv" && downloadState.reportId === report.report_id
                    ? "Descargando CSV…"
                    : "Descargar CSV"}
                </button>
                <button
                  type="button"
                  onClick={() => handleDownload("pdf")}
                  disabled={downloadState !== null}
                  className="rounded-md border border-slate-600 px-3 py-2 text-xs text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                >
                  {downloadState?.kind === "pdf" && downloadState.reportId === report.report_id
                    ? "Descargando PDF…"
                    : "Descargar PDF"}
                </button>
              </div>
            </div>
            <p className="mt-3 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
              {report.claim}. No es diagnóstico, pronóstico ni medición calibrada.
            </p>
          </section>

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <h3 className="text-lg font-semibold text-cyan-200">Integridad del contenido y reproducibilidad</h3>
            <dl className="mt-2 grid gap-2 text-xs text-slate-200">
              <div>
                <dt className="text-slate-400">Integridad del contenido · SHA-256 reproducible</dt>
                <dd className="break-all font-mono">
                  {report.content_sha256 || report.reproducible_sha256}
                </dd>
              </div>
              <div>
                <dt className="text-slate-400">Declaración de reproducibilidad del backend</dt>
                <dd>{report.reproducibility || "—"}</dd>
              </div>
            </dl>
            <p className="mt-2 rounded-lg border border-slate-700 bg-slate-950/40 px-3 py-2 text-[11px] text-slate-300">
              El SHA-256 verifica la integridad del contenido del informe y que el mismo alcance,
              filtros y versión de datos producen el mismo contenido. No es reproducibilidad
              experimental independiente: no repite mediciones ni sustituye validación
              instrumental.
            </p>
          </section>

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <h3 className="text-lg font-semibold text-cyan-200">Alcance y filtros efectivos</h3>
            <dl className="mt-2 grid gap-2 text-xs text-slate-200 md:grid-cols-3">
              <div>
                <dt className="text-slate-400">Activos</dt>
                <dd>
                  {(report.scope.asset_names || []).join(", ") || "—"}{" "}
                  <span className="font-mono text-slate-300">
                    ({(report.scope.asset_ids || []).join(", ")})
                  </span>
                </dd>
              </div>
              <div>
                <dt className="text-slate-400">Desde</dt>
                <dd>{report.scope.from ? formatDate(report.scope.from) : "inicio sin límite"}</dd>
              </div>
              <div>
                <dt className="text-slate-400">Hasta</dt>
                <dd>{report.scope.to ? formatDate(report.scope.to) : "fin sin límite"}</dd>
              </div>
              <div>
                <dt className="text-slate-400">Condiciones</dt>
                <dd>
                  {(report.scope.conditions || []).length
                    ? report.scope.conditions
                        .map((id: string) => {
                          const found = catalogConditions.find(
                            (item: any) => item.condition === id
                          );
                          return found ? `${found.label} (${id})` : id;
                        })
                        .join(", ")
                    : "todas"}
                </dd>
              </div>
              <div>
                <dt className="text-slate-400">Indicadores</dt>
                <dd>
                  {(report.scope.metrics || [])
                    .map((id: string) => metricMeta(id).label)
                    .join(", ") || "—"}
                </dd>
              </div>
              <div>
                <dt className="text-slate-400">Lecturas / sensores</dt>
                <dd>
                  {report.scope.readings} lecturas ·{" "}
                  {(report.scope.sensors || []).join(", ") || "sin sensores"}
                </dd>
              </div>
            </dl>
          </section>

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <h3 className="text-lg font-semibold text-cyan-200">Procedencia y unidades</h3>
            <p className="mt-1 text-xs text-slate-200">{report.provenance?.statement}</p>
            <p className="mt-1 text-xs text-slate-300">
              Conteos por procedencia:{" "}
              {Object.entries(report.provenance?.counts || {})
                .map(
                  ([key, value]) =>
                    `${PROVENANCE_LABEL[key] || key}: ${value}`
                )
                .join(" · ") || "—"}
              {report.provenance?.data_classes
                ? ` · clases de datos: ${Object.entries(report.provenance.data_classes)
                    .map(([key, value]) => `${key}: ${value}`)
                    .join(", ")}`
                : ""}
            </p>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full text-left text-xs">
                <caption className="sr-only">Unidades y descripción por indicador</caption>
                <thead className="text-slate-300">
                  <tr>
                    <th className="px-2 py-2">Indicador</th>
                    <th className="px-2 py-2">Unidad</th>
                    <th className="px-2 py-2">Descripción</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {Object.entries(report.units || {}).map(([metric, meta]: any) => (
                    <tr key={metric}>
                      <td className="px-2 py-2 text-slate-200">
                        {meta.label} <span className="text-slate-400">({metric})</span>
                      </td>
                      <td className="px-2 py-2 text-slate-300">{meta.unit}</td>
                      <td className="px-2 py-2 text-slate-300">{meta.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <h3 className="text-lg font-semibold text-cyan-200">Métricas e incertidumbre</h3>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full text-left text-xs">
                <caption className="sr-only">
                  Métricas del informe con unidad, media, desviación, error estándar e intervalo de confianza
                </caption>
                <thead className="text-slate-300">
                  <tr>
                    <th className="px-2 py-2">Activo</th>
                    <th className="px-2 py-2">Indicador</th>
                    <th className="px-2 py-2">n</th>
                    <th className="px-2 py-2">Media</th>
                    <th className="px-2 py-2">DE</th>
                    <th className="px-2 py-2">EE</th>
                    <th className="px-2 py-2">IC95</th>
                    <th className="px-2 py-2">Semiancho rel.</th>
                    <th className="px-2 py-2">Unidad</th>
                    <th className="px-2 py-2">Suficiencia</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {(report.metrics || []).map((item: any) => (
                    <tr key={`${item.asset_id}-${item.metric}`}>
                      <td className="px-2 py-2 text-slate-200">
                        {item.asset_name || item.asset_id}
                        <span className="block text-[10px] text-slate-400">{item.asset_id}</span>
                      </td>
                      <td className="px-2 py-2 text-slate-200">{item.indicator.label}</td>
                      <td className="px-2 py-2 text-slate-300">{item.n}</td>
                      <td className="px-2 py-2 text-cyan-200">{formatNumber(item.mean, 4)}</td>
                      <td className="px-2 py-2 text-slate-300">{formatNumber(item.sd, 4)}</td>
                      <td className="px-2 py-2 text-slate-300">{formatNumber(item.se, 4)}</td>
                      <td className="px-2 py-2 text-slate-300">
                        {item.ci_low === null || item.ci_high === null
                          ? "no estimable"
                          : `[${formatNumber(item.ci_low, 3)}, ${formatNumber(item.ci_high, 3)}]`}
                      </td>
                      <td className="px-2 py-2 text-slate-300">
                        {item.relative_half_width === null ||
                        item.relative_half_width === undefined
                          ? "no estimable"
                          : formatNumber(item.relative_half_width, 3)}
                      </td>
                      <td className="px-2 py-2 text-slate-300">{item.indicator.unit}</td>
                      <td className="px-2 py-2">
                        <span className={item.sample_sufficient ? "text-emerald-200" : "text-amber-200"}>
                          {item.sample_sufficient ? "suficiente" : "insuficiente"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-slate-300">
              Suficiencia global:{" "}
              {report.sample_sufficiency?.all_sufficient ? "suficiente" : "insuficiente"} · criterio:{" "}
              {report.sample_sufficiency?.criterion}
            </p>
          </section>

          {(report.comparisons || []).length > 0 && (
            <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
              <h3 className="text-lg font-semibold text-cyan-200">Comparaciones del informe</h3>
              <div className="mt-2 overflow-x-auto">
                <table className="min-w-full text-left text-xs">
                  <caption className="sr-only">
                    Comparaciones por indicador con diferencia base menos objetivo
                  </caption>
                  <thead className="text-slate-300">
                    <tr>
                      <th className="px-2 py-2">Indicador</th>
                      <th className="px-2 py-2">Base</th>
                      <th className="px-2 py-2">Objetivo</th>
                      <th className="px-2 py-2">p (Welch)</th>
                      <th className="px-2 py-2">d de Cohen</th>
                      <th className="px-2 py-2">Conclusión</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {(report.comparisons || []).map((item: any, index: number) => (
                      <tr key={`${item.metric}-${index}`}>
                        <td className="px-2 py-2 text-slate-200">
                          {item.indicator?.label || item.metric}{" "}
                          <span className="text-slate-400">({item.indicator?.unit || "—"})</span>
                        </td>
                        <td className="px-2 py-2 text-slate-200">
                          {item.baseline?.label}
                          <span className="block text-[10px] text-slate-400">
                            filtros: {JSON.stringify(item.baseline?.filters || {})}
                          </span>
                        </td>
                        <td className="px-2 py-2 text-slate-200">
                          {item.target?.label}
                          <span className="block text-[10px] text-slate-400">
                            filtros: {JSON.stringify(item.target?.filters || {})}
                          </span>
                        </td>
                        <td className="px-2 py-2 text-slate-300">
                          {formatNumber(item.comparison?.p_value, 5)}
                        </td>
                        <td className="px-2 py-2 text-slate-300">
                          {formatNumber(item.comparison?.cohen_d, 3)}
                        </td>
                        <td className="px-2 py-2 text-slate-300">
                          {item.conclusion}
                          {item.sample_sufficient === false ? " (muestra insuficiente)" : ""}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <h3 className="text-lg font-semibold text-cyan-200">Alarmas evaluadas, evidencia y señales</h3>
            <div className="mt-2 space-y-1 text-xs text-slate-200">
              <p>
                Lecturas evaluadas para alarmas: {report.alarms?.readings_evaluated ?? "—"}. Las
                alarmas indican cambio medible, no diagnóstico.
              </p>
              <p>
                Activaciones por regla:{" "}
                {Object.keys(report.alarms?.triggered_by_rule || {}).length
                  ? Object.entries(report.alarms.triggered_by_rule)
                      .map(([rule, count]) => `${rule}: ${count}`)
                      .join(" · ")
                  : "sin activaciones en el alcance"}
                .
              </p>
              <p className="break-all">
                Evidencia: {(report.evidence?.reading_ids || []).length} lecturas · digest SHA-256{" "}
                <span className="font-mono">{report.evidence?.signal_sha256_digest}</span> ·{" "}
                {(report.evidence?.signal_hashes || []).length} huellas de señal únicas.
              </p>
            </div>
            <details className="mt-2 text-xs text-slate-300">
              <summary className="cursor-pointer text-cyan-200">
                Ver lecturas y huellas de evidencia
              </summary>
              <p className="mt-2 break-all">
                <span className="text-slate-400">Lecturas:</span>{" "}
                {(report.evidence?.reading_ids || []).join(", ") || "—"}
              </p>
              <p className="mt-1 break-all">
                <span className="text-slate-400">SHA-256 de señales:</span>{" "}
                {(report.evidence?.signal_hashes || []).join(", ") || "—"}
              </p>
              {Array.isArray(report.evidence?.capture) && (
                <p className="mt-1">
                  Metadatos de captura: {report.evidence.capture.length} bloques registrados.
                </p>
              )}
            </details>

            <h4 className="mt-4 text-sm font-semibold text-slate-200">Señales representativas</h4>
            {(report.signals || []).length === 0 ? (
              <p className="mt-1 text-xs text-slate-300">Sin señales representativas en el alcance.</p>
            ) : (
              <div className="mt-2 overflow-x-auto">
                <table className="min-w-full text-left text-xs">
                  <caption className="sr-only">
                    Señales representativas por activo con unidad, pico y huella SHA-256
                  </caption>
                  <thead className="text-slate-300">
                    <tr>
                      <th className="px-2 py-2">Activo</th>
                      <th className="px-2 py-2">Lectura / sensor</th>
                      <th className="px-2 py-2">Fecha / condición</th>
                      <th className="px-2 py-2">Procedencia</th>
                      <th className="px-2 py-2">Muestreo / muestras</th>
                      <th className="px-2 py-2">Pico espectral</th>
                      <th className="px-2 py-2">Unidades</th>
                      <th className="px-2 py-2">SHA-256</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {(report.signals || []).map((item: any) => (
                      <tr key={`${item.asset_id}-${item.reading_id}`}>
                        <td className="px-2 py-2 text-slate-200">
                          {item.asset_name || item.asset_id}
                          <span className="block text-[10px] text-slate-400">{item.asset_id}</span>
                        </td>
                        <td className="px-2 py-2 text-slate-300">
                          <span className="font-mono">{item.reading_id}</span>
                          <span className="block text-[10px] text-slate-400">{item.sensor_id}</span>
                        </td>
                        <td className="px-2 py-2 text-slate-300">
                          {formatDate(item.recorded_at)}
                          <span className="block text-[10px] text-slate-400">{item.condition}</span>
                        </td>
                        <td className="px-2 py-2 text-slate-300">
                          {PROVENANCE_LABEL[item.provenance] || item.provenance}
                        </td>
                        <td className="px-2 py-2 text-slate-300">
                          {formatNumber(item.sample_rate_hz, 0)} Hz · {item.samples} muestras
                        </td>
                        <td className="px-2 py-2 text-slate-300">
                          {item.spectrum?.peak_hz === null || item.spectrum?.peak_hz === undefined
                            ? "—"
                            : `${formatNumber(item.spectrum.peak_hz, 1)} Hz`}
                          <span className="block text-[10px] text-slate-400">
                            ventana {item.spectrum?.window || "—"} ·{" "}
                            {(item.waveform?.points ?? "—")} puntos de onda
                          </span>
                        </td>
                        <td className="px-2 py-2 text-slate-300">
                          Onda: {item.waveform?.unit || "—"}
                          <span className="block">Espectro: {item.spectrum?.unit || "—"}</span>
                        </td>
                        <td className="max-w-[220px] break-all px-2 py-2 font-mono text-slate-300">
                          {item.signal_sha256}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
            <h3 className="text-lg font-semibold text-cyan-200">Limitaciones y fuentes</h3>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-200">
              {(report.limitations || []).map((item: string) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <p className="mt-3 text-xs text-slate-300">
              Fuentes científicas: {(report.scientific_sources || []).join(", ") || "—"}.
            </p>
          </section>
        </>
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
