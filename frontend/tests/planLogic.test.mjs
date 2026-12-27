import test from "node:test";
import assert from "node:assert/strict";
import {
  applyAssetPosition,
  applyPendingPositions,
  beginDrag,
  cancelDragLayout,
  clampAssetPosition,
  dragPosition,
  isAmbiguousPersistenceError,
  positionChanged,
} from "../app/components/industrial/planLogic.ts";

const bounds = { width: 640, height: 420 };

const baseLayout = {
  bounds,
  assets: [
    { asset_id: "fan-01", name: "Fan", x: 100, y: 50, width: 96, height: 64 },
    { asset_id: "pump-01", name: "Pump", x: 300, y: 60, width: 120, height: 72 },
  ],
  textual_alternative: [
    { asset_id: "fan-01", name: "Fan", position: { x: 100, y: 50 } },
    { asset_id: "pump-01", name: "Pump", position: { x: 300, y: 60 } },
  ],
};

test("gráfica y alternativa textual se actualizan de forma coherente", () => {
  const moved = applyAssetPosition(baseLayout, "fan-01", 210, 180);
  const asset = moved.assets.find((item) => item.asset_id === "fan-01");
  const row = moved.textual_alternative.find((item) => item.asset_id === "fan-01");
  assert.equal(asset.x, 210);
  assert.equal(asset.y, 180);
  assert.deepEqual(row.position, { x: 210, y: 180 });
  const other = moved.textual_alternative.find((item) => item.asset_id === "pump-01");
  assert.deepEqual(other.position, { x: 300, y: 60 });
  assert.deepEqual(baseLayout.assets[0].x, 100);
});

test("límites del plano acotan el movimiento del puntero y del teclado", () => {
  assert.deepEqual(clampAssetPosition(-50, -10, { width: 96, height: 64 }, bounds), {
    x: 0,
    y: 0,
  });
  assert.deepEqual(clampAssetPosition(9999, 9999, { width: 96, height: 64 }, bounds), {
    x: 544,
    y: 356,
  });
});

test("arrastre cancelado restaura el origen sin cambios persistibles", () => {
  const asset = baseLayout.assets[0];
  const drag = beginDrag(asset, 7, 100, 50);
  const moved = dragPosition(drag, 250, 230, bounds);
  assert.equal(moved.x, 250);
  assert.equal(moved.y, 230);
  const optimistic = applyAssetPosition(baseLayout, drag.assetId, moved.x, moved.y);
  assert.equal(optimistic.assets[0].x, 250);
  const restored = cancelDragLayout(baseLayout, drag);
  assert.equal(restored.assets[0].x, drag.originX);
  assert.equal(restored.assets[0].y, drag.originY);
  assert.deepEqual(restored.textual_alternative[0].position, {
    x: drag.originX,
    y: drag.originY,
  });
  assert.equal(
    positionChanged({ x: drag.originX, y: drag.originY }, restored.assets[0]),
    false
  );
});

test("no se persisten movimientos sin cambio real", () => {
  assert.equal(positionChanged({ x: 10, y: 20 }, { x: 10, y: 20 }), false);
  assert.equal(positionChanged({ x: 10, y: 20 }, { x: 10, y: 20.0000001 }), false);
  assert.equal(positionChanged({ x: 10, y: 20 }, { x: 10.001, y: 20 }), true);
});

test("posición confirmada y pendiente reconciliadas tras respuesta del servidor", () => {
  const confirmed = applyAssetPosition(baseLayout, "fan-01", 210, 180);
  const pending = { assetId: "fan-01", x: 250, y: 200 };
  const displayed = applyPendingPositions(confirmed, pending);
  assert.equal(displayed.assets[0].x, 250);
  assert.deepEqual(displayed.textual_alternative[0].position, { x: 250, y: 200 });
  const settled = applyPendingPositions(confirmed, null);
  assert.equal(settled.assets[0].x, 210);
  assert.deepEqual(settled.textual_alternative[0].position, { x: 210, y: 180 });
});

test("errores ambiguos de persistencia se distinguen de rechazos", () => {
  assert.equal(isAmbiguousPersistenceError("timeout"), true);
  assert.equal(isAmbiguousPersistenceError("unavailable"), true);
  assert.equal(isAmbiguousPersistenceError("forbidden"), false);
  assert.equal(isAmbiguousPersistenceError("http"), false);
  assert.equal(isAmbiguousPersistenceError("expired"), false);
});
