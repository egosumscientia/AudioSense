"use client";

import { useEffect, useRef, useState } from "react";
import { getJson, patchJson, STATUS_LABEL } from "./api";

type Props = {
  onOpenHistory?: (assetId: string) => void;
};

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

type Drag = {
  assetId: string;
  pointerId: number;
  startX: number;
  startY: number;
  originX: number;
  originY: number;
};

export default function PlanPanel({ onOpenHistory }: Props) {
  const [layout, setLayout] = useState<any>(null);
  const [selected, setSelected] = useState<string>("");
  const [message, setMessage] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState<string>("");
  const svgRef = useRef<SVGSVGElement | null>(null);
  const dragRef = useRef<Drag | null>(null);

  const load = async () => {
    try {
      setLayout(await getJson("/v3/platform/plan"));
    } catch (err: any) {
      setError(err?.message || "No se pudo cargar el plano");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const selectedAsset = layout?.assets?.find((item: any) => item.asset_id === selected);

  const updateLocal = (assetId: string, x: number, y: number) => {
    setLayout((current: any) => ({
      ...current,
      assets: current.assets.map((item: any) =>
        item.asset_id === assetId ? { ...item, x, y } : item
      ),
    }));
  };

  const persist = async (assetId: string, x: number, y: number, label?: string) => {
    try {
      const updated = await patchJson(`/v3/platform/plan/assets/${assetId}`, { x, y });
      setLayout(updated);
      setMessage(label || `${assetId} movido a (${Math.round(x)}, ${Math.round(y)})`);
      setError(null);
    } catch (err: any) {
      setError(err?.message || "No se pudo mover el activo");
      await load();
    }
  };

  const clamp = (value: number, min: number, max: number) =>
    Math.min(max, Math.max(min, value));

  const svgPoint = (event: React.PointerEvent) => {
    const svg = svgRef.current;
    if (!svg) return { x: 0, y: 0 };
    const rect = svg.getBoundingClientRect();
    return {
      x: ((event.clientX - rect.left) / rect.width) * layout.bounds.width,
      y: ((event.clientY - rect.top) / rect.height) * layout.bounds.height,
    };
  };

  const onPointerDown = (event: React.PointerEvent, asset: any) => {
    event.preventDefault();
    const point = svgPoint(event);
    dragRef.current = {
      assetId: asset.asset_id,
      pointerId: event.pointerId,
      startX: point.x,
      startY: point.y,
      originX: asset.x,
      originY: asset.y,
    };
    setDragging(asset.asset_id);
    setSelected(asset.asset_id);
    svgRef.current?.setPointerCapture(event.pointerId);
  };

  const onPointerMove = (event: React.PointerEvent) => {
    const drag = dragRef.current;
    if (!drag || !layout) return;
    const asset = layout.assets.find((item: any) => item.asset_id === drag.assetId);
    if (!asset) return;
    const point = svgPoint(event);
    const x = clamp(
      drag.originX + (point.x - drag.startX), 0, layout.bounds.width - asset.width
    );
    const y = clamp(
      drag.originY + (point.y - drag.startY), 0, layout.bounds.height - asset.height
    );
    updateLocal(drag.assetId, x, y);
  };

  const onPointerUp = (event: React.PointerEvent) => {
    const drag = dragRef.current;
    if (!drag) return;
    dragRef.current = null;
    setDragging("");
    try {
      svgRef.current?.releasePointerCapture(event.pointerId);
    } catch (_) {
      // el puntero ya no está capturado
    }
    const asset = layout?.assets?.find((item: any) => item.asset_id === drag.assetId);
    if (asset) persist(drag.assetId, asset.x, asset.y);
  };

  const onKeyDown = (event: React.KeyboardEvent, asset: any) => {
    const step = layout?.interaction?.step_px || 10;
    const moves: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0],
      ArrowRight: [step, 0],
      ArrowUp: [0, -step],
      ArrowDown: [0, step],
    };
    if (moves[event.key]) {
      event.preventDefault();
      const [dx, dy] = moves[event.key];
      const x = clamp(asset.x + dx, 0, layout.bounds.width - asset.width);
      const y = clamp(asset.y + dy, 0, layout.bounds.height - asset.height);
      updateLocal(asset.asset_id, x, y);
      setSelected(asset.asset_id);
      persist(asset.asset_id, x, y);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      setSelected(asset.asset_id);
      setMessage(`Activo seleccionado: ${asset.name}`);
    } else if (event.key === "Escape") {
      setSelected("");
      setMessage("Selección cancelada");
    }
  };

  if (error && !layout) {
    return (
      <p role="alert" className="rounded-xl bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
        {error}
      </p>
    );
  }

  if (!layout) {
    return <p role="status" className="text-sm text-slate-400">Cargando plano…</p>;
  }

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-xl font-semibold text-cyan-200">Plano industrial 2D</h2>
            <p className="text-xs text-slate-400">
              Implementación propia en SVG, sin motor CAD. Arrastre con el puntero o use
              las flechas; Enter selecciona y Escape cancela.
            </p>
          </div>
          <span className="rounded-full border border-slate-600 px-3 py-1 text-xs text-slate-300">
            {layout.bounds.width} × {layout.bounds.height} px
          </span>
        </div>
        {error && (
          <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
            {error}
          </p>
        )}
        <p aria-live="polite" className="mt-2 min-h-[1.25rem] text-xs text-cyan-200">
          {message}
        </p>

        <div className="mt-3 overflow-x-auto rounded-xl bg-slate-950/60 p-2">
          <svg
            ref={svgRef}
            viewBox={`0 0 ${layout.bounds.width} ${layout.bounds.height}`}
            role="group"
            aria-labelledby="plan-title plan-desc"
            className="h-auto w-full min-w-[560px] touch-none select-none"
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onPointerCancel={onPointerUp}
          >
            <title id="plan-title">Plano 2D de activos industriales</title>
            <desc id="plan-desc">
              Cuatro activos distribuidos en dos zonas. Cada activo se puede seleccionar
              y mover con el puntero o el teclado. La tabla inferior ofrece la misma
              información en texto.
            </desc>
            <rect
              x={0} y={0} width={layout.bounds.width} height={layout.bounds.height}
              fill="#020617" stroke="#334155"
            />
            {layout.zones.map((zone: any) => (
              <g key={zone.zone_id}>
                <rect
                  x={zone.x} y={zone.y} width={zone.width} height={zone.height}
                  fill="#0f172a" stroke="#334155" strokeDasharray="4 4" rx={8}
                />
                <text x={zone.x + 10} y={zone.y + 18} fill="#94a3b8" fontSize={12}>
                  {zone.label}
                </text>
              </g>
            ))}
            {layout.assets.map((asset: any) => {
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
                  onPointerDown={(event) => onPointerDown(event, asset)}
                  onKeyDown={(event) => onKeyDown(event, asset)}
                  onClick={() => setSelected(asset.asset_id)}
                  className="cursor-move focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
                  style={{ opacity: isDragging ? 0.85 : 1 }}
                >
                  <rect
                    width={asset.width} height={asset.height} rx={8}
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
          <dl className="mt-2 grid gap-2 text-xs text-slate-300 md:grid-cols-4">
            <div><dt className="text-slate-500">Activo</dt><dd>{selectedAsset.asset_id}</dd></div>
            <div><dt className="text-slate-500">Zona</dt><dd>{selectedAsset.zone}</dd></div>
            <div><dt className="text-slate-500">Posición</dt><dd>({Math.round(selectedAsset.x)}, {Math.round(selectedAsset.y)})</dd></div>
            <div><dt className="text-slate-500">Estado</dt><dd>{STATUS_LABEL[selectedAsset.status] || selectedAsset.status}</dd></div>
          </dl>
          {onOpenHistory && (
            <button
              type="button"
              onClick={() => onOpenHistory(selectedAsset.asset_id)}
              className="mt-3 rounded-md border border-cyan-500/50 px-3 py-2 text-xs text-cyan-200 hover:bg-cyan-500/10"
            >
              Ver histórico del activo
            </button>
          )}
        </section>
      )}

      <section className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
        <h3 className="text-lg font-semibold text-cyan-200">Alternativa textual</h3>
        <p className="text-xs text-slate-400">
          La misma información del plano en tabla, navegable por teclado y lectores de pantalla.
        </p>
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-full text-left text-xs">
            <caption className="sr-only">Activos, zona, posición y estado</caption>
            <thead className="text-slate-400">
              <tr>
                <th className="px-2 py-2">Activo</th>
                <th className="px-2 py-2">Zona</th>
                <th className="px-2 py-2">X</th>
                <th className="px-2 py-2">Y</th>
                <th className="px-2 py-2">Estado</th>
                <th className="px-2 py-2">Histórico</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {layout.textual_alternative.map((item: any) => (
                <tr key={item.asset_id}>
                  <td className="px-2 py-2 text-slate-200">{item.name}</td>
                  <td className="px-2 py-2 text-slate-300">{item.zone}</td>
                  <td className="px-2 py-2 text-slate-300">{Math.round(item.position.x)}</td>
                  <td className="px-2 py-2 text-slate-300">{Math.round(item.position.y)}</td>
                  <td className="px-2 py-2 text-slate-300">{STATUS_LABEL[item.status] || item.status}</td>
                  <td className="px-2 py-2">
                    {onOpenHistory && (
                      <button
                        type="button"
                        onClick={() => onOpenHistory(item.asset_id)}
                        className="rounded border border-slate-600 px-2 py-1 text-[11px] text-cyan-200"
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
