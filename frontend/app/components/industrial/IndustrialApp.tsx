"use client";

import { useEffect, useState } from "react";
import ComparisonPanel from "./ComparisonPanel";
import DevicesPanel from "./DevicesPanel";
import DashboardPanel from "./DashboardPanel";
import HistoryPanel from "./HistoryPanel";
import PlanPanel from "./PlanPanel";
import ReportsPanel from "./ReportsPanel";
import { apiBase, getJson } from "./api";

type TabId = "panel" | "devices" | "history" | "compare" | "reports" | "plan";

const TABS: { id: TabId; label: string }[] = [
  { id: "panel", label: "Panel" },
  { id: "devices", label: "Dispositivos" },
  { id: "history", label: "Históricos" },
  { id: "compare", label: "Comparación" },
  { id: "reports", label: "Informes" },
  { id: "plan", label: "Plano 2D" },
];

export default function IndustrialApp() {
  const [tab, setTab] = useState<TabId>("panel");
  const [selectedAsset, setSelectedAsset] = useState<string>("");
  const [health, setHealth] = useState<any>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    getJson("/v3/platform/health")
      .then(setHealth)
      .catch((err) => setHealthError(err?.message || "API no disponible"));
  }, []);

  const openHistory = (assetId: string) => {
    setSelectedAsset(assetId);
    setTab("history");
  };

  return (
    <div className="min-h-screen w-full bg-slate-950 text-slate-100">
      <a
        href="#contenido-principal"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-cyan-500 focus:px-3 focus:py-2 focus:text-slate-950"
      >
        Saltar al contenido principal
      </a>
      <header className="border-b border-slate-800 bg-slate-950/95">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4">
          <div>
            <p className="text-[11px] uppercase tracking-[0.25em] text-cyan-400">
              AudioSense Industrial
            </p>
            <h1 className="text-2xl font-bold tracking-tight text-slate-50">
              Plataforma de monitorización acústica
            </h1>
            <p className="text-xs text-slate-400">
              {apiBase} · {health?.repository?.assets ?? "—"} activos ·{" "}
              {health?.repository?.readings ?? "—"} lecturas
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <span
              className={`h-2.5 w-2.5 rounded-full ${
                health && !healthError ? "bg-emerald-400" : "bg-rose-400"
              }`}
              aria-hidden="true"
            />
            <span role="status">
              {healthError
                ? `API no disponible: ${healthError}`
                : health
                ? "API conectada"
                : "Comprobando API…"}
            </span>
          </div>
        </div>
        <nav aria-label="Secciones de la plataforma" className="mx-auto max-w-7xl px-4">
          <div role="tablist" aria-label="Secciones" className="flex flex-wrap gap-2 pb-3">
            {TABS.map((item) => (
              <button
                key={item.id}
                role="tab"
                id={`tab-${item.id}`}
                aria-selected={tab === item.id}
                aria-controls={`panel-${item.id}`}
                tabIndex={tab === item.id ? 0 : -1}
                onClick={() => setTab(item.id)}
                onKeyDown={(event) => {
                  const index = TABS.findIndex((entry) => entry.id === item.id);
                  if (event.key === "ArrowRight") {
                    event.preventDefault();
                    const next = TABS[(index + 1) % TABS.length];
                    setTab(next.id);
                    document.getElementById(`tab-${next.id}`)?.focus();
                  } else if (event.key === "ArrowLeft") {
                    event.preventDefault();
                    const next = TABS[(index - 1 + TABS.length) % TABS.length];
                    setTab(next.id);
                    document.getElementById(`tab-${next.id}`)?.focus();
                  }
                }}
                className={`rounded-lg border px-4 py-2 text-sm font-semibold transition focus:outline-none focus:ring-2 focus:ring-cyan-400 ${
                  tab === item.id
                    ? "border-cyan-400 bg-cyan-500/15 text-cyan-100"
                    : "border-slate-700 bg-slate-900/60 text-slate-300 hover:border-cyan-500/50"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </nav>
      </header>

      <main id="contenido-principal" className="mx-auto w-full max-w-7xl px-4 py-6">
        <section
          role="tabpanel"
          id={`panel-${tab}`}
          aria-labelledby={`tab-${tab}`}
          tabIndex={0}
          className="focus:outline-none"
        >
          {tab === "panel" && <DashboardPanel onSelectAsset={openHistory} />}
          {tab === "devices" && <DevicesPanel />}
          {tab === "history" && <HistoryPanel initialAsset={selectedAsset} />}
          {tab === "compare" && <ComparisonPanel />}
          {tab === "reports" && <ReportsPanel />}
          {tab === "plan" && <PlanPanel onOpenHistory={openHistory} />}
        </section>
      </main>

      <footer className="mx-auto max-w-7xl px-4 pb-10 text-xs text-slate-500">
        <p>
          Consulte la procedencia de cada lectura. Niveles en dBFS, no SPL. La calibración
          física y la validación instrumental están pendientes. Las alarmas indican
          cambios medibles, no diagnósticos.
        </p>
        <p className="mt-1">
          Activo preseleccionado: {selectedAsset || "ninguno"} · F10.1 aceptada.
        </p>
      </footer>
    </div>
  );
}

function ComingSoon({ code, title }: { code: string; title: string }) {
  return (
    <div className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-8 text-center">
      <p className="text-xs uppercase tracking-widest text-cyan-400">{code}</p>
      <h2 className="mt-2 text-xl font-semibold text-slate-100">{title}</h2>
      <p className="mt-2 text-sm text-slate-400">
        Esta sección se habilita en la siguiente oleada de F10.
      </p>
    </div>
  );
}
