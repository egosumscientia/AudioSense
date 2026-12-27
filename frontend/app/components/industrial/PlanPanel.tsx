"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  errorKind,
  errorMessage,
  getJson,
  patchJson,
  STATUS_LABEL,
} from "./api";
import { RequestTracker } from "./logic";
import {
  applyAssetPosition,
  beginDrag,
  dragPosition,
  isAmbiguousPersistenceError,
  positionChanged,
  type DragState,
  type PlanLayout,
} from "./planLogic";

type Props = {
  onOpenHistory?: (assetId: string) => void;
  canWrite: boolean;
};

type PendingMove = { assetId: string; x: number; y: number };

const STATUS_FILL: Record<string, string> = {
  online: "#065f46",
  degraded: "#92400e",
  offline: "#9f1239",
  unknown: "#334155",
};

const STATUS_STROKE: Record<string, string> = {
  online: "#34d399",
  degraded: "#fbbf24",
  offline: "#fb7185",
  unknown: "#94a3b8",
};

function coherentLayout(raw: PlanLayout): PlanLayout {
  let result: PlanLayout = {
    ...raw,
    assets: raw.assets || [],
    textual_alternative: raw.textual_alternative || [],
  };
  for (const asset of result.assets) {
    result = applyAssetPosition(result, asset.asset_id, Number(asset.x), Number(asset.y));
  }
  return result;
}

function validLayout(payload: any): payload is PlanLayout {
  return Boolean(
    payload &&
      payload.bounds &&
      Number.isFinite(Number(payload.bounds.width)) &&
      Number.isFinite(Number(payload.bounds.height)) &&
      Array.isArray(payload.assets) &&
      Array.isArray(payload.textual_alternative)
  );
}

export default function PlanPanel({ onOpenHistory, canWrite }: Props) {
  const [layout, setLayout] = useState<PlanLayout | null>(null);
  const [loadStatus, setLoadStatus] = useState<"loading" | "ready" | "error">("loading");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string>("");
  const [message, setMessage] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [uncertainty, setUncertainty] = useState(false);
  const [dragging, setDragging] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const dragRef = useRef<DragState | null>(null);
  const layoutRef = useRef<PlanLayout | null>(null);
  const confirmedRef = useRef<PlanLayout | null>(null);
  const pendingRef = useRef<Map<string, PendingMove>>(new Map());
  const inFlightRef = useRef(false);
  const loadTracker = useRef(new RequestTracker());

  const applyLayout = useCallback((next: PlanLayout) => {
    layoutRef.current = next;
    setLayout(next);
  }, []);

  const load = useCallback(async () => {
    const token = loadTracker.current.next();
    setLoadStatus("loading");
    setLoadError(null);
    try {
      const payload = await getJson("/v3/platform/plan");
      if (!loadTracker.current.isCurrent(token)) return;
      if (!validLayout(payload)) {
        throw new Error("Respuesta del plano incompleta.");
      }
      const next = coherentLayout(payload);
      confirmedRef.current = next;
      applyLayout(next);
      setSelected((current) =>
        next.assets.some((item) => item.asset_id === current) ? current : ""
      );
      setUncertainty(false);
      setError(null);
      setLoadStatus("ready");
    } catch (err) {
      if (!loadTracker.current.isCurrent(token)) return;
      setLoadError(errorMessage(err, "No se pudo cargar el plano."));
      setLoadStatus("error");
    }
  }, [applyLayout]);

  useEffect(() => {
    load();
    return () => {
      loadTracker.current.cancel();
    };
  }, [load]);

  useEffect(() => {
    if (!dragging) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      const drag = dragRef.current;
      if (!drag) return;
      event.preventDefault();
      try {
        svgRef.current?.releasePointerCapture(drag.pointerId);
      } catch (_) {
        // puntero ya liberado
      }
      dragRef.current = null;
      setDragging("");
      const confirmed = confirmedRef.current;
      if (confirmed) {
        applyLayout(applyAssetPosition(confirmed, drag.assetId, drag.originX, drag.originY));
      } else if (layoutRef.current) {
        applyLayout(applyAssetPosition(layoutRef.current, drag.assetId, drag.originX, drag.originY));
      }
      setMessage("Arrastre cancelado con Escape; la posición no se ha persistido.");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [dragging, applyLayout]);

  const withPending = useCallback((base: PlanLayout) => {
    let displayed = base;
    for (const pending of pendingRef.current.values()) {
      displayed = applyAssetPosition(displayed, pending.assetId, pending.x, pending.y);
    }
    return displayed;
  }, []);

  const runPersistLoop = useCallback(async () => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    setSaving(true);
    try {
      while (pendingRef.current.size > 0) {
        const first = pendingRef.current.entries().next().value;
        if (!first) break;
        const [pendingAssetId, target] = first;
        pendingRef.current.delete(pendingAssetId);
        const confirmed = confirmedRef.current;
        if (!confirmed) break;
        const confirmedAsset = confirmed.assets.find(
          (item) => item.asset_id === target.assetId
        );
        if (
          confirmedAsset &&
          !positionChanged(confirmedAsset, { x: target.x, y: target.y })
        ) {
          applyLayout(withPending(confirmed));
          continue;
        }
        try {
          const expectedRevision = confirmedRef.current?.revision;
          if (typeof expectedRevision !== "number") {
            throw new Error("Revisión del plano no disponible; recargue el plano.");
          }
          const updated = await patchJson(
            `/v3/platform/plan/assets/${encodeURIComponent(target.assetId)}`,
            { x: target.x, y: target.y, revision: expectedRevision }
          );
          if (!validLayout(updated)) {
            throw new Error("Respuesta del plano incompleta.");
          }
          const nextConfirmed = coherentLayout(updated);
          confirmedRef.current = nextConfirmed;
          const hasPending = pendingRef.current.size > 0;
          applyLayout(withPending(nextConfirmed));
          setUncertainty(false);
          setError(null);
          if (!hasPending) {
            const moved = nextConfirmed.assets.find((item) => item.asset_id === target.assetId);
            setMessage(
              moved
                ? `Posición confirmada por el servidor: ${target.assetId} en (${Math.round(moved.x)}, ${Math.round(moved.y)}).`
                : "Posición confirmada por el servidor."
            );
          }
        } catch (err) {
          pendingRef.current.clear();
          const confirmedNow = confirmedRef.current;
          if (confirmedNow) applyLayout(confirmedNow);
          const ambiguous = isAmbiguousPersistenceError(errorKind(err));
          const conflict = err instanceof ApiError && err.status === 409;
          setUncertainty(ambiguous);
          setError(
            ambiguous
              ? `${errorMessage(err, "No se pudo confirmar el movimiento.")} No es posible confirmar si el servidor aplicó el último movimiento; se restaura la última posición confirmada. Recargue el plano para verificar.`
              : conflict
              ? `${errorMessage(err, "Conflicto de revisión.")} Se restaura la última posición confirmada; recargue el plano para obtener la revisión actual antes de volver a mover.`
              : `${errorMessage(err, "Movimiento rechazado.")} Se restaura la posición confirmada anterior.`
          );
          setMessage("");
          break;
        }
      }
    } finally {
      inFlightRef.current = false;
      setSaving(false);
    }
  }, [applyLayout, withPending]);

  const requestPersist = useCallback(
    (assetId: string, x: number, y: number) => {
      if (!canWrite) return;
      const confirmed = confirmedRef.current;
      if (!confirmed) return;
      const confirmedAsset = confirmed.assets.find((item) => item.asset_id === assetId);
      const busy = inFlightRef.current || pendingRef.current.size > 0;
      if (
        !busy &&
        confirmedAsset &&
        !positionChanged(confirmedAsset, { x, y })
      ) {
        setMessage("Sin cambios de posición; no se envió escritura.");
        return;
      }
      pendingRef.current.set(assetId, { assetId, x, y });
      setMessage("");
      void runPersistLoop();
    },
    [canWrite, runPersistLoop]
  );

  const clamp = (value: number, min: number, max: number) =>
    Math.min(max, Math.max(min, value));

  const svgPoint = (event: React.PointerEvent) => {
    const current = layoutRef.current;
    const svg = svgRef.current;
    if (!svg || !current) return { x: 0, y: 0 };
    const rect = svg.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return { x: 0, y: 0 };
    return {
      x: ((event.clientX - rect.left) / rect.width) * current.bounds.width,
      y: ((event.clientY - rect.top) / rect.height) * current.bounds.height,
    };
  };

  const onPointerDown = (event: React.PointerEvent, assetId: string) => {
    const current = layoutRef.current;
    if (!current) return;
    if (!canWrite) {
      setSelected(assetId);
      setMessage("Solo lectura: su rol no permite mover activos.");
      return;
    }
    if (dragRef.current) return;
    if (event.pointerType === "mouse" && event.button !== 0) return;
    const asset = current.assets.find((item) => item.asset_id === assetId);
    if (!asset) return;
    event.preventDefault();
    const point = svgPoint(event);
    dragRef.current = beginDrag(asset, event.pointerId, point.x, point.y);
    setDragging(asset.asset_id);
    setSelected(asset.asset_id);
    setError(null);
    setMessage("");
    try {
      svgRef.current?.setPointerCapture(event.pointerId);
    } catch (_) {
      // captura no disponible
    }
  };

  const onPointerMove = (event: React.PointerEvent) => {
    const drag = dragRef.current;
    const current = layoutRef.current;
    if (!drag || !current) return;
    if (event.pointerId !== drag.pointerId) return;
    const point = svgPoint(event);
    const position = dragPosition(drag, point.x, point.y, current.bounds);
    applyLayout(applyAssetPosition(current, drag.assetId, position.x, position.y));
  };

  const finishPointer = (event: React.PointerEvent, cancelled: boolean) => {
    const drag = dragRef.current;
    if (!drag || event.pointerId !== drag.pointerId) return;
    dragRef.current = null;
    setDragging("");
    try {
      svgRef.current?.releasePointerCapture(event.pointerId);
    } catch (_) {
      // puntero ya liberado
    }
    if (cancelled) {
      const confirmed = confirmedRef.current;
      if (confirmed) {
        applyLayout(applyAssetPosition(confirmed, drag.assetId, drag.originX, drag.originY));
      } else if (layoutRef.current) {
        applyLayout(applyAssetPosition(layoutRef.current, drag.assetId, drag.originX, drag.originY));
      }
      setMessage("Arrastre cancelado; la posición no se ha persistido.");
      return;
    }
    const current = layoutRef.current;
    const asset = current?.assets.find((item) => item.asset_id === drag.assetId);
    if (!asset || !current) return;
    if (!positionChanged({ x: drag.originX, y: drag.originY }, asset)) {
      setMessage("Sin cambios de posición; no se envió escritura.");
      return;
    }
    requestPersist(drag.assetId, asset.x, asset.y);
  };

  const onKeyDown = (event: React.KeyboardEvent, assetId: string) => {
    const current = layoutRef.current;
    if (!current) return;
    const asset = current.assets.find((item) => item.asset_id === assetId);
    if (!asset) return;
    if (event.key === "Escape") {
      if (dragRef.current) return;
      setSelected("");
      setMessage("Selección cancelada");
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      setSelected(asset.asset_id);
      setMessage(`Activo seleccionado: ${asset.name}`);
      return;
    }
    const step = Number(current.interaction?.step_px) || 10;
    const moves: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0],
      ArrowRight: [step, 0],
      ArrowUp: [0, -step],
      ArrowDown: [0, step],
    };
    const move = moves[event.key];
    if (!move) return;
    event.preventDefault();
    if (!canWrite) {
      setSelected(asset.asset_id);
      setMessage("Solo lectura: su rol no permite mover activos.");
      return;
    }
    const x = clamp(asset.x + move[0], 0, current.bounds.width - asset.width);
    const y = clamp(asset.y + move[1], 0, current.bounds.height - asset.height);
    if (!positionChanged(asset, { x, y })) {
      setSelected(asset.asset_id);
      setMessage("Límite del plano alcanzado; sin cambios.");
      return;
    }
    applyLayout(applyAssetPosition(current, asset.asset_id, x, y));
    setSelected(asset.asset_id);
    requestPersist(asset.asset_id, x, y);
  };

  if (loadStatus === "loading" && !layout) {
    return (
      <p role="status" className="text-sm text-slate-300">
        Cargando plano…
      </p>
    );
  }

  if (!layout) {
    return (
      <div role="alert" className="rounded-xl bg-rose-500/10 px-4 py-3 text-sm text-rose-100">
        <p>{loadError || "No se pudo cargar el plano."}</p>
        <button
          type="button"
          onClick={load}
          className="mt-2 rounded border border-rose-400/60 px-2 py-1 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-rose-300"
        >
          Reintentar carga
        </button>
      </div>
    );
  }

  const selectedAsset = layout.assets.find((item) => item.asset_id === selected);

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-xl font-semibold text-cyan-200">Plano industrial 2D</h2>
            <p className="text-xs text-slate-300">
              Implementación propia en SVG, sin motor CAD. Arrastre con el puntero o use las
              flechas; Enter selecciona y Escape cancela. El arrastre cancelado no se persiste.
            </p>
          </div>
          <span className="rounded-full border border-slate-600 px-3 py-1 text-xs text-slate-200">
            {layout.bounds.width} × {layout.bounds.height} px
          </span>
        </div>
        {!canWrite && (
          <p className="mt-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
            Solo lectura: su rol no permite mover activos. Puede seleccionarlos y consultar su
            histórico.
          </p>
        )}
        {error && (
          <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
            {error}
            <button
              type="button"
              onClick={load}
              disabled={loadStatus === "loading"}
              className="ml-2 rounded border border-rose-400/60 px-2 py-0.5 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-rose-300 disabled:opacity-60"
            >
              {loadStatus === "loading" ? "Recargando…" : "Recargar plano desde el servidor"}
            </button>
          </p>
        )}
        {uncertainty && (
          <p role="alert" className="mt-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
            Incertidumbre de persistencia: el servidor no confirmó el último movimiento. La
            gráfica y la tabla muestran la última posición confirmada; use «Recargar plano» para
            verificar el estado real.
          </p>
        )}
        {loadError && layout && (
          <p role="alert" className="mt-2 text-xs text-rose-200">
            No se pudo recargar el plano: {loadError}
          </p>
        )}
        <p aria-live="polite" className="mt-2 min-h-[1.25rem] text-xs text-cyan-200">
          {dragging
            ? "Arrastrando activo; Escape o cancelación del puntero descartan el movimiento."
            : saving
            ? "Guardando y verificando movimiento con el servidor…"
            : message}
        </p>

        <div className="mt-3 overflow-x-auto rounded-xl bg-slate-950/60 p-2">
          <svg
            ref={svgRef}
            viewBox={`0 0 ${layout.bounds.width} ${layout.bounds.height}`}
            role="group"
            aria-labelledby="plan-title plan-desc"
            className={`h-auto w-full min-w-[560px] touch-none select-none ${
              canWrite ? "" : "cursor-default"
            }`}
            onPointerMove={onPointerMove}
            onPointerUp={(event) => finishPointer(event, false)}
            onPointerCancel={(event) => finishPointer(event, true)}
            onLostPointerCapture={(event) => {
              if (dragRef.current && dragRef.current.pointerId === event.pointerId) {
                finishPointer(event as unknown as React.PointerEvent, true);
              }
            }}
          >
            <title id="plan-title">Plano 2D de activos industriales</title>
            <desc id="plan-desc">
              {layout.assets.length} activos distribuidos en {layout.zones?.length || 0} zonas.
              Cada activo se puede seleccionar y, si su rol tiene permiso de escritura, mover con
              el puntero o el teclado. La tabla inferior ofrece la misma información en texto.
            </desc>
            <rect
              x={0}
              y={0}
              width={layout.bounds.width}
              height={layout.bounds.height}
              fill="#020617"
              stroke="#334155"
            />
            {(layout.zones || []).map((zone: any) => (
              <g key={zone.zone_id}>
                <rect
                  x={zone.x}
                  y={zone.y}
                  width={zone.width}
                  height={zone.height}
                  fill="#0f172a"
                  stroke="#334155"
                  strokeDasharray="4 4"
                  rx={8}
                />
                <text x={zone.x + 10} y={zone.y + 18} fill="#cbd5e1" fontSize={12}>
                  {zone.label}
                </text>
              </g>
            ))}
            {layout.assets.map((asset) => {
              const active = selected === asset.asset_id;
              const isDragging = dragging === asset.asset_id;
              return (
                <g
                  key={asset.asset_id}
                  role="button"
                  tabIndex={0}
                  aria-label={asset.aria_label}
                  aria-pressed={active}
                  transform={`translate(${asset.x}, ${asset.y})`}
                  onPointerDown={(event) => onPointerDown(event, asset.asset_id)}
                  onKeyDown={(event) => onKeyDown(event, asset.asset_id)}
                  onClick={() => setSelected(asset.asset_id)}
                  className={`${
                    canWrite ? "cursor-move" : "cursor-pointer"
                  } focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300`}
                  style={{ opacity: isDragging ? 0.85 : 1 }}
                >
                  <rect
                    width={asset.width}
                    height={asset.height}
                    rx={8}
                    fill={STATUS_FILL[asset.status] || STATUS_FILL.unknown}
                    stroke={active ? "#22d3ee" : STATUS_STROKE[asset.status] || "#94a3b8"}
                    strokeWidth={active ? 3 : 1.5}
                  />
                  <text x={10} y={24} fill="#f8fafc" fontSize={13} fontWeight={700}>
                    {asset.name.split(" ")[0]}
                  </text>
                  <text x={10} y={43} fill="#e2e8f0" fontSize={10}>
                    {asset.asset_id}
                  </text>
                  <text x={10} y={58} fill="#f1f5f9" fontSize={10}>
                    {STATUS_LABEL[asset.status] || asset.status}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </section>

      {selectedAsset && (
        <section className="rounded-2xl border border-cyan-500/40 bg-slate-900/60 p-5">
          <h3 className="text-lg font-semibold text-cyan-200">{selectedAsset.name}</h3>
          <dl className="mt-2 grid gap-2 text-xs text-slate-200 md:grid-cols-4">
            <div>
              <dt className="text-slate-400">Activo</dt>
              <dd>{selectedAsset.asset_id}</dd>
            </div>
            <div>
              <dt className="text-slate-400">Zona</dt>
              <dd>{selectedAsset.zone}</dd>
            </div>
            <div>
              <dt className="text-slate-400">Posición</dt>
              <dd>
                ({Math.round(selectedAsset.x)}, {Math.round(selectedAsset.y)})
                {saving || dragging ? " (sin confirmar)" : " (confirmada)"}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Estado</dt>
              <dd>{STATUS_LABEL[selectedAsset.status] || selectedAsset.status}</dd>
            </div>
          </dl>
          {onOpenHistory && (
            <button
              type="button"
              onClick={() => onOpenHistory(selectedAsset.asset_id)}
              className="mt-3 rounded-md border border-cyan-500/50 px-3 py-2 text-xs text-cyan-100 hover:bg-cyan-500/10 focus:outline-none focus:ring-2 focus:ring-cyan-400"
            >
              Ver histórico del activo
            </button>
          )}
        </section>
      )}

      <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
        <h3 className="text-lg font-semibold text-cyan-200">Alternativa textual</h3>
        <p className="text-xs text-slate-300">
          La misma información del plano en tabla, navegable por teclado y lectores de pantalla;
          se actualiza junto con la representación gráfica.
        </p>
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-full text-left text-xs">
            <caption className="sr-only">Activos, zona, posición y estado</caption>
            <thead className="text-slate-300">
              <tr>
                <th className="px-2 py-2">Activo</th>
                <th className="px-2 py-2">Zona</th>
                <th className="px-2 py-2">X (px)</th>
                <th className="px-2 py-2">Y (px)</th>
                <th className="px-2 py-2">Estado</th>
                <th className="px-2 py-2">Histórico</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {(layout.textual_alternative || []).map((item: any) => (
                <tr key={item.asset_id}>
                  <td className="px-2 py-2 text-slate-200">{item.name}</td>
                  <td className="px-2 py-2 text-slate-300">{item.zone}</td>
                  <td className="px-2 py-2 text-slate-300">{Math.round(item.position.x)}</td>
                  <td className="px-2 py-2 text-slate-300">{Math.round(item.position.y)}</td>
                  <td className="px-2 py-2 text-slate-300">
                    {STATUS_LABEL[item.status] || item.status}
                  </td>
                  <td className="px-2 py-2">
                    {onOpenHistory && (
                      <button
                        type="button"
                        onClick={() => onOpenHistory(item.asset_id)}
                        className="rounded border border-slate-600 px-2 py-1 text-[11px] text-cyan-200 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                      >
                        Abrir
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
