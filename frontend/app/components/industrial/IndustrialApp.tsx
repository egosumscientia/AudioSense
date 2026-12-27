"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import AdminPanel from "./AdminPanel";
import ComparisonPanel from "./ComparisonPanel";
import DashboardPanel from "./DashboardPanel";
import DevicesPanel from "./DevicesPanel";
import HistoryPanel from "./HistoryPanel";
import PlanPanel from "./PlanPanel";
import ProjectsPanel from "./ProjectsPanel";
import ReportsPanel from "./ReportsPanel";
import {
  apiBase,
  errorMessage,
  formatDate,
  getJson,
  ROLE_LABEL,
  setActiveProjectId,
} from "./api";
import { can, type SessionUser } from "./logic";

type TabId =
  | "proyectos"
  | "panel"
  | "devices"
  | "history"
  | "compare"
  | "reports"
  | "plan"
  | "admin";

type Props = {
  user: SessionUser;
  onLogout: () => void | Promise<void>;
  loggingOut: boolean;
  logoutError: string | null;
};

const BASE_TABS: { id: TabId; label: string }[] = [
  { id: "proyectos", label: "Proyectos" },
  { id: "panel", label: "Panel" },
  { id: "devices", label: "Dispositivos" },
  { id: "history", label: "Históricos" },
  { id: "compare", label: "Comparación" },
  { id: "reports", label: "Informes" },
  { id: "plan", label: "Plano 2D" },
];

const PROJECT_TABS: TabId[] = ["panel", "devices", "history", "compare", "reports", "plan"];
const HEALTH_POLL_MS = 30_000;

export default function IndustrialApp({ user, onLogout, loggingOut, logoutError }: Props) {
  const [tab, setTab] = useState<TabId>("proyectos");
  const [projects, setProjects] = useState<any[]>([]);
  const [projectsStatus, setProjectsStatus] = useState<"loading" | "ready" | "error">("loading");
  const [projectsError, setProjectsError] = useState<string | null>(null);
  const [activeProject, setActiveProject] = useState<any>(null);
  const [projectsDirty, setProjectsDirty] = useState(false);
  const projectsTracker = useRef(0);

  const [selectedAsset, setSelectedAsset] = useState<string>("");
  const [health, setHealth] = useState<any>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [healthChecking, setHealthChecking] = useState(false);
  const [lastCheckedAt, setLastCheckedAt] = useState<number | null>(null);
  const [lastSuccessAt, setLastSuccessAt] = useState<number | null>(null);
  const healthToken = useRef(0);
  const healthInFlight = useRef(false);

  const canWrite = can(user, "write");
  const isAdmin = can(user, "admin");
  const tabs = isAdmin ? [...BASE_TABS, { id: "admin" as TabId, label: "Administración" }] : BASE_TABS;
  const activeProjectId = activeProject?.project_id || "";

  const reloadProjects = useCallback(async () => {
    const token = ++projectsTracker.current;
    setProjectsStatus((current) => (current === "ready" ? current : "loading"));
    setProjectsError(null);
    try {
      const payload = await getJson("/v3/projects");
      if (token !== projectsTracker.current) return;
      const items = Array.isArray(payload?.projects) ? payload.projects : [];
      const active = items.find((item: any) => item.active) || null;
      setProjects(items);
      setActiveProject(active);
      setActiveProjectId(active?.project_id || null);
      setProjectsStatus("ready");
    } catch (err) {
      if (token !== projectsTracker.current) return;
      setProjectsError(errorMessage(err, "No se pudieron cargar los proyectos."));
      setProjectsStatus("error");
    }
  }, []);

  useEffect(() => {
    reloadProjects();
    return () => {
      projectsTracker.current += 1;
    };
  }, [reloadProjects]);

  const loadHealth = useCallback(async () => {
    if (!activeProjectId) return;
    if (healthInFlight.current) return;
    healthInFlight.current = true;
    const token = ++healthToken.current;
    setHealthChecking(true);
    try {
      const payload = await getJson("/v3/platform/health");
      if (token !== healthToken.current) return;
      setHealth(payload);
      setHealthError(null);
      setLastSuccessAt(Date.now());
    } catch (err) {
      if (token !== healthToken.current) return;
      setHealthError(errorMessage(err, "API no disponible"));
    } finally {
      if (token === healthToken.current) {
        setLastCheckedAt(Date.now());
        setHealthChecking(false);
        healthInFlight.current = false;
      }
    }
  }, [activeProjectId]);

  useEffect(() => {
    healthToken.current += 1;
    healthInFlight.current = false;
    setHealth(null);
    setHealthError(null);
    setLastCheckedAt(null);
    setLastSuccessAt(null);
    if (!activeProjectId) {
      setHealthChecking(false);
      return;
    }
    setHealthChecking(true);
    loadHealth();
    const timer = setInterval(loadHealth, HEALTH_POLL_MS);
    return () => {
      clearInterval(timer);
      healthToken.current += 1;
      healthInFlight.current = false;
    };
  }, [activeProjectId, loadHealth]);

  useEffect(() => {
    if (tab === "admin" && !isAdmin) setTab("proyectos");
  }, [tab, isAdmin]);

  const openHistory = (assetId: string) => {
    setSelectedAsset(assetId);
    setTab("history");
  };

  const handleLogout = async () => {
    if (projectsDirty) {
      const confirmed = window.confirm(
        "Hay cambios pendientes sin guardar en el proyecto. ¿Desea cerrar sesión y descartarlos?"
      );
      if (!confirmed) return;
    }
    await onLogout();
  };

  const requiresProject = PROJECT_TABS.includes(tab);

  let connectionText = "";
  if (!activeProjectId) {
    connectionText =
      projectsStatus === "loading"
        ? "Cargando proyectos…"
        : projectsStatus === "error"
        ? `No se pudieron cargar proyectos: ${projectsError || "error"}`
        : "Sin proyecto activo";
  } else if (healthChecking && !lastCheckedAt) {
    connectionText = "Comprobando API del proyecto…";
  } else if (healthError) {
    connectionText = `API no disponible: ${healthError}`;
  } else if (health) {
    connectionText = `API conectada · comprobada ${formatDate(lastCheckedAt)}`;
  } else {
    connectionText = "Comprobando API del proyecto…";
  }

  const online = Boolean(activeProjectId && health && !healthError && !healthChecking);
  const degraded = Boolean(activeProjectId && health && (Boolean(healthError) || healthChecking));

  return (
    <div className="flex min-h-screen w-full flex-col bg-slate-950 text-slate-100">
      <a
        href="#contenido-principal"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-cyan-500 focus:px-3 focus:py-2 focus:text-slate-950"
      >
        Saltar al contenido principal
      </a>
      <header className="border-b border-slate-800 bg-slate-950/95">
        <div className="mx-auto flex max-w-7xl flex-wrap items-start justify-between gap-4 px-4 py-4">
          <div className="min-w-[220px]">
            <p className="text-[11px] uppercase tracking-[0.25em] text-cyan-300">
              AudioSense Industrial
            </p>
            <h1 className="text-xl font-bold tracking-tight text-slate-50 sm:text-2xl">
              Plataforma de monitorización acústica
            </h1>
            <p className="text-xs text-slate-300">
              {apiBase} ·{" "}
              {activeProject
                ? `Proyecto activo: ${activeProject.name} (${activeProject.project_id}) · entorno ${
                    activeProject.environment === "physical_acquisition"
                      ? "adquisición física"
                      : "experimental"
                  } · ${health?.repository?.assets ?? "—"} activos · ${
                    health?.repository?.readings ?? "—"
                  } lecturas`
                : "Sin proyecto activo"}
            </p>
          </div>
          <div className="flex flex-col items-start gap-2 text-xs sm:items-end">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`h-2.5 w-2.5 rounded-full ${
                  online
                    ? "bg-emerald-400"
                    : degraded
                    ? "bg-amber-400"
                    : "bg-rose-400"
                }`}
                aria-hidden="true"
              />
              <span role="status" className="text-slate-200">
                {connectionText}
              </span>
              {activeProjectId && healthError && (
                <button
                  type="button"
                  onClick={loadHealth}
                  disabled={healthChecking}
                  className="rounded border border-slate-600 px-2 py-1 text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                >
                  {healthChecking ? "Comprobando…" : "Reintentar conexión"}
                </button>
              )}
            </div>
            {activeProject && projectsDirty && (
              <p className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-amber-200">
                Cambios pendientes sin guardar en el proyecto activo
              </p>
            )}
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-800 bg-slate-900/60 px-3 py-2">
              <span>
                Sesión: <strong>{user.username}</strong> · rol{" "}
                {ROLE_LABEL[user.role] || user.role}
              </span>
              <span className="text-slate-300">
                Permisos:{" "}
                {Array.isArray(user.permissions) && user.permissions.length
                  ? user.permissions.join(", ")
                  : "ninguno"}
              </span>
              <button
                type="button"
                onClick={() => handleLogout()}
                disabled={loggingOut}
                className="rounded border border-slate-600 px-2 py-1 text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
              >
                {loggingOut ? "Cerrando sesión…" : "Cerrar sesión"}
              </button>
            </div>
            {logoutError && (
              <p role="alert" className="rounded border border-rose-700 bg-rose-950/40 px-2 py-1 text-rose-100">
                {logoutError}
              </p>
            )}
            {!canWrite && (
              <p className="text-amber-200">
                Modo solo lectura: su rol no permite escrituras.
              </p>
            )}
          </div>
        </div>
        <nav aria-label="Secciones de la plataforma" className="mx-auto max-w-7xl px-4">
          <div role="tablist" aria-label="Secciones" className="flex flex-wrap gap-2 pb-3">
            {tabs.map((item) => (
              <button
                key={item.id}
                type="button"
                role="tab"
                id={`tab-${item.id}`}
                aria-selected={tab === item.id}
                aria-controls={`panel-${item.id}`}
                tabIndex={tab === item.id ? 0 : -1}
                onClick={() => setTab(item.id)}
                onKeyDown={(event) => {
                  const index = tabs.findIndex((entry) => entry.id === item.id);
                  let nextIndex: number | null = null;
                  if (event.key === "ArrowRight") nextIndex = (index + 1) % tabs.length;
                  else if (event.key === "ArrowLeft") nextIndex = (index - 1 + tabs.length) % tabs.length;
                  else if (event.key === "Home") nextIndex = 0;
                  else if (event.key === "End") nextIndex = tabs.length - 1;
                  if (nextIndex !== null) {
                    event.preventDefault();
                    const next = tabs[nextIndex];
                    setTab(next.id);
                    document.getElementById(`tab-${next.id}`)?.focus();
                  }
                }}
                className={`rounded-lg border px-4 py-2 text-sm font-semibold transition focus:outline-none focus:ring-2 focus:ring-cyan-400 ${
                  tab === item.id
                    ? "border-cyan-400 bg-cyan-500/15 text-cyan-100"
                    : "border-slate-700 bg-slate-900/60 text-slate-200 hover:border-cyan-400/60"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </nav>
      </header>

      <main id="contenido-principal" className="mx-auto w-full max-w-7xl flex-1 px-4 py-6">
        <div
          id="panel-proyectos"
          role={tab === "proyectos" ? "tabpanel" : undefined}
          aria-labelledby={tab === "proyectos" ? "tab-proyectos" : undefined}
          tabIndex={tab === "proyectos" ? 0 : undefined}
          hidden={tab !== "proyectos"}
          className="min-w-0 focus:outline-none"
        >
          <ProjectsPanel
            user={user}
            projects={projects}
            status={projectsStatus}
            error={projectsError}
            activeProject={activeProject}
            reloadProjects={reloadProjects}
            onDirtyChange={setProjectsDirty}
          />
        </div>

        {tab !== "proyectos" && (
          <section
            role="tabpanel"
            id={`panel-${tab}`}
            aria-labelledby={`tab-${tab}`}
            tabIndex={0}
            className="min-w-0 focus:outline-none"
          >
            {requiresProject && !activeProject ? (
              <div
                role="status"
                className="rounded-2xl border border-amber-500/40 bg-amber-500/10 p-5 text-sm text-amber-100"
              >
                <p>Seleccione o cree un proyecto activo en la sección Proyectos para consultar esta sección.</p>
                <button
                  type="button"
                  onClick={() => setTab("proyectos")}
                  className="mt-3 rounded-md border border-amber-400/60 px-3 py-1 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-amber-300"
                >
                  Ir a Proyectos
                </button>
              </div>
            ) : (
              <>
                {tab === "panel" && <DashboardPanel key={activeProjectId} onSelectAsset={openHistory} />}
                {tab === "devices" && <DevicesPanel key={activeProjectId} canWrite={canWrite} />}
                {tab === "history" && (
                  <HistoryPanel key={activeProjectId} initialAsset={selectedAsset} />
                )}
                {tab === "compare" && <ComparisonPanel key={activeProjectId} />}
                {tab === "reports" && <ReportsPanel key={activeProjectId} canWrite={canWrite} />}
                {tab === "plan" && (
                  <PlanPanel
                    key={activeProjectId}
                    onOpenHistory={openHistory}
                    canWrite={canWrite}
                  />
                )}
                {tab === "admin" && isAdmin && <AdminPanel currentUser={user} />}
              </>
            )}
          </section>
        )}
      </main>

      <footer className="mx-auto w-full max-w-7xl px-4 pb-10 text-xs text-slate-400">
        <p>
          Consulte la procedencia de cada lectura. Niveles en dBFS (escala completa digital),
          no SPL calibrado. La calibración física y la validación instrumental están pendientes.
          Las alarmas indican cambios medibles, no diagnósticos. El archivo .aus es portable y
          verificable por SHA-256; su exportación no sustituye la persistencia operativa en
          PostgreSQL.
        </p>
        <p className="mt-1">
          Proyecto activo: {activeProject ? `${activeProject.name} (${activeProject.project_id})` : "ninguno"} ·
          Activo preseleccionado para histórico: {selectedAsset || "ninguno"}.
        </p>
      </footer>
    </div>
  );
}
