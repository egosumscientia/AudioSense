// Lógica pura del plano 2D: límites, coherencia gráfica/textual y arrastre.

export type PlanBounds = { width: number; height: number };

export type PlanAsset = {
  asset_id: string;
  x: number;
  y: number;
  width: number;
  height: number;
  [key: string]: any;
};

export type PlanLayout = {
  bounds: PlanBounds;
  assets: PlanAsset[];
  textual_alternative?: any[];
  [key: string]: any;
};

export type DragState = {
  assetId: string;
  pointerId: number;
  originX: number;
  originY: number;
  width: number;
  height: number;
  startX: number;
  startY: number;
};

function finiteNumber(value: any, fallback = 0): number {
  if (typeof value === "boolean" || value === null || value === undefined || value === "") {
    return fallback;
  }
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

export function clampAssetPosition(
  x: number,
  y: number,
  asset: { width: number; height: number },
  bounds: PlanBounds
): { x: number; y: number } {
  const width = Math.max(0, finiteNumber(asset?.width, 0));
  const height = Math.max(0, finiteNumber(asset?.height, 0));
  const boundWidth = Math.max(0, finiteNumber(bounds?.width, 0));
  const boundHeight = Math.max(0, finiteNumber(bounds?.height, 0));
  const maxX = Math.max(0, boundWidth - width);
  const maxY = Math.max(0, boundHeight - height);
  return {
    x: Math.min(maxX, Math.max(0, finiteNumber(x, 0))),
    y: Math.min(maxY, Math.max(0, finiteNumber(y, 0))),
  };
}

export function positionChanged(
  a: { x: number; y: number },
  b: { x: number; y: number },
  tolerance = 1e-6
): boolean {
  const ax = Number(a?.x);
  const ay = Number(a?.y);
  const bx = Number(b?.x);
  const by = Number(b?.y);
  const aFinite = Number.isFinite(ax) && Number.isFinite(ay);
  const bFinite = Number.isFinite(bx) && Number.isFinite(by);
  if (!aFinite && !bFinite) return false;
  if (aFinite !== bFinite) return true;
  return Math.abs(ax - bx) > tolerance || Math.abs(ay - by) > tolerance;
}

// Actualiza la posición en el SVG y en la alternativa textual a la vez.
export function applyAssetPosition(
  layout: PlanLayout,
  assetId: string,
  x: number,
  y: number
): PlanLayout {
  return {
    ...layout,
    assets: (Array.isArray(layout?.assets) ? layout.assets : []).map((item) =>
      item && item.asset_id === assetId ? { ...item, x, y } : item
    ),
    textual_alternative: (
      Array.isArray(layout?.textual_alternative) ? layout.textual_alternative : []
    ).map((item) =>
      item && item.asset_id === assetId
        ? { ...item, position: { x, y } }
        : item
    ),
  };
}

export function applyPendingPositions(
  layout: PlanLayout,
  pending: { assetId: string; x: number; y: number } | null
): PlanLayout {
  if (!pending) return layout;
  return applyAssetPosition(layout, pending.assetId, pending.x, pending.y);
}

export function beginDrag(
  asset: PlanAsset,
  pointerId: number,
  startX: number,
  startY: number
): DragState {
  return {
    assetId: asset.asset_id,
    pointerId,
    originX: finiteNumber(asset.x, 0),
    originY: finiteNumber(asset.y, 0),
    width: Math.max(0, finiteNumber(asset.width, 0)),
    height: Math.max(0, finiteNumber(asset.height, 0)),
    startX: finiteNumber(startX, 0),
    startY: finiteNumber(startY, 0),
  };
}

export function dragPosition(
  drag: DragState,
  pointX: number,
  pointY: number,
  bounds: PlanBounds
): { x: number; y: number } {
  return clampAssetPosition(
    finiteNumber(drag.originX, 0) + (finiteNumber(pointX, 0) - finiteNumber(drag.startX, 0)),
    finiteNumber(drag.originY, 0) + (finiteNumber(pointY, 0) - finiteNumber(drag.startY, 0)),
    drag,
    bounds
  );
}

export function cancelDragLayout(
  confirmed: PlanLayout,
  drag: DragState
): PlanLayout {
  return applyAssetPosition(confirmed, drag.assetId, drag.originX, drag.originY);
}

export function isAmbiguousPersistenceError(kind: string): boolean {
  return kind === "timeout" || kind === "unavailable";
}
