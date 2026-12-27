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

export function clampAssetPosition(
  x: number,
  y: number,
  asset: { width: number; height: number },
  bounds: PlanBounds
): { x: number; y: number } {
  const maxX = Math.max(0, bounds.width - asset.width);
  const maxY = Math.max(0, bounds.height - asset.height);
  return {
    x: Math.min(maxX, Math.max(0, x)),
    y: Math.min(maxY, Math.max(0, y)),
  };
}

export function positionChanged(
  a: { x: number; y: number },
  b: { x: number; y: number },
  tolerance = 1e-6
): boolean {
  return (
    Math.abs(Number(a.x) - Number(b.x)) > tolerance ||
    Math.abs(Number(a.y) - Number(b.y)) > tolerance
  );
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
    assets: (layout.assets || []).map((item) =>
      item.asset_id === assetId ? { ...item, x, y } : item
    ),
    textual_alternative: (layout.textual_alternative || []).map((item) =>
      item.asset_id === assetId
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
    originX: Number(asset.x),
    originY: Number(asset.y),
    width: Number(asset.width),
    height: Number(asset.height),
    startX,
    startY,
  };
}

export function dragPosition(
  drag: DragState,
  pointX: number,
  pointY: number,
  bounds: PlanBounds
): { x: number; y: number } {
  return clampAssetPosition(
    drag.originX + (pointX - drag.startX),
    drag.originY + (pointY - drag.startY),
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
