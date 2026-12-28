import test from "node:test";
import assert from "node:assert/strict";
import {
  ApiError,
  formatDate,
  formatNumber,
  getJson,
  setActiveProjectId,
  setSessionContext,
} from "../app/components/industrial/api.ts";
import {
  gridsCompatible,
  groupReadingSeries,
  numericDomain,
  parseLocalDateTime,
  spectrumPoints,
  validateComparisonForm,
  validateDateRange,
  validateHistoryFilters,
  validateReportForm,
} from "../app/components/industrial/logic.ts";
import {
  applyAssetPosition,
  beginDrag,
  clampAssetPosition,
  dragPosition,
  positionChanged,
} from "../app/components/industrial/planLogic.ts";

test("AS-ROB fechas imposibles, bisiestas y límites horarios se rechazan", () => {
  for (const value of [
    "2026-02-29T10:00",
    "2026-02-30T10:00",
    "2026-04-31T10:00",
    "2026-00-10T10:00",
    "2026-13-01T10:00",
    "2026-01-00T10:00",
    "2026-12-01T24:00",
    "2026-12-01T23:60",
    "2026-12-01T23:59:60",
  ]) {
    assert.equal(parseLocalDateTime(value).ok, false, value);
  }
  assert.equal(parseLocalDateTime("2024-02-29T23:59:59.999").ok, true);
  assert.equal(parseLocalDateTime("2026-12-31T23:59").ok, true);
  assert.equal(parseLocalDateTime("0000-01-01T00:00").ok, false);
  assert.equal(validateDateRange("2026-02-30T00:00", "2026-03-01T00:00").ok, false);
});

test("AS-ROB catálogo y borradores malformados no rompen la validación", () => {
  const malformed = { assets: { bad: true }, sensors: null, conditions: "x" };
  const history = validateHistoryFilters(
    {
      asset_id: "fan-01",
      sensor_id: "",
      condition: "nominal",
      provenance: "synthetic",
      from: "",
      to: "",
      per_page: 25,
    },
    malformed
  );
  assert.equal(history.ok, false);
  for (const perPage of [true, "", null, "abc", 0, 201, 1.5]) {
    assert.equal(
      validateHistoryFilters(
        { asset_id: "", sensor_id: "", condition: "", provenance: "", from: "", to: "", per_page: perPage },
        { assets: [null], sensors: [null], conditions: [null] }
      ).ok,
      false,
      String(perPage)
    );
  }
  assert.equal(
    validateComparisonForm(null, { assets: null, sensors: {}, conditions: "x" }).ok,
    false
  );
  assert.equal(
    validateReportForm(
      { title: "T", author: "A", assetIds: "fan-01", conditions: {}, metrics: true, from: "", to: "" },
      { assets: null, conditions: {} }
    ).ok,
    false
  );
  const report = validateReportForm(
    {
      title: "T",
      author: "A",
      assetIds: ["fan-01"],
      conditions: ["nominal"],
      metrics: ["rms_dbfs"],
      from: "",
      to: "",
    },
    { assets: [{ asset_id: "fan-01" }], conditions: [{ condition: "nominal" }] }
  );
  assert.equal(report.ok, true);
});

test("AS-ROB series, espectros y rejillas ignoran tipos no numéricos", () => {
  assert.deepEqual(spectrumPoints([0, null, "1", true, 2], [1, 2, 3, 4, 5]), [
    { freq: 0, amplitude: 1 },
    { freq: 2, amplitude: 5 },
  ]);
  assert.equal(gridsCompatible(["0", 1], [0, 1]), false);
  assert.equal(gridsCompatible([0, true], [0, 1]), false);
  assert.equal(gridsCompatible([0, 1], [0, 1]), true);
  assert.deepEqual(numericDomain([NaN, Infinity, 2, 4]), [2, 4]);
  assert.deepEqual(numericDomain([NaN]), [0, 1]);
  const series = groupReadingSeries(
    [
      null,
      { asset_id: "a", sensor_id: "s", condition: "c", provenance: "p", recorded_at: "2026-01-01T00:00:00Z", indicators: { m: true } },
      { asset_id: "a", sensor_id: "s", condition: "c", provenance: "p", recorded_at: "invalid", indicators: { m: 2 } },
      { asset_id: "a", sensor_id: "s", condition: "c", provenance: "p", recorded_at: "2026-01-01T00:00:00Z", indicators: { m: 2 } },
    ],
    "m"
  );
  assert.equal(series.length, 1);
  assert.deepEqual(series[0].points.map((p) => p.value), [2]);
  assert.equal(formatNumber(true), "—");
  assert.equal(formatNumber(NaN), "—");
  assert.equal(formatDate(true), "—");
  assert.equal(formatDate(NaN), "—");
});

test("AS-ROB plano acota NaN, infinitos y booleanos sin propagar basura", () => {
  const bounds = { width: 640, height: 420 };
  assert.deepEqual(clampAssetPosition(NaN, Infinity, { width: 96, height: 64 }, bounds), {
    x: 0,
    y: 0,
  });
  assert.deepEqual(clampAssetPosition(100, 200, { width: NaN, height: 64 }, bounds), {
    x: 100,
    y: 200,
  });
  assert.equal(positionChanged({ x: NaN, y: NaN }, { x: NaN, y: NaN }), false);
  assert.equal(positionChanged({ x: NaN, y: 1 }, { x: 2, y: 1 }), true);
  const drag = beginDrag({ asset_id: "a1", x: NaN, y: 10, width: 96, height: 64 }, 1, 0, 0);
  assert.ok(Number.isFinite(dragPosition(drag, NaN, Infinity, bounds).x));
  const layout = applyAssetPosition(
    { bounds, assets: [null, { asset_id: "a1", x: 1, y: 2, width: 96, height: 64 }], textual_alternative: null },
    "a1",
    5,
    6
  );
  assert.equal(layout.assets[1].x, 5);
  assert.deepEqual(layout.textual_alternative, []);
});

test("AS-ROB respuesta HTTP 200 con JSON malformado se normaliza como ApiError", async () => {
  const previous = globalThis.fetch;
  setActiveProjectId("PRJ-ROB");
  setSessionContext("rob");
  globalThis.fetch = async () => ({
    ok: true,
    status: 200,
    json: async () => {
      throw new SyntaxError("Unexpected token");
    },
  });
  try {
    await assert.rejects(
      () => getJson("/v3/platform/robust-malformed"),
      (error) =>
        error instanceof ApiError &&
        error.kind === "unavailable" &&
        error.status === 200 &&
        /respuesta no válida/i.test(error.message)
    );
  } finally {
    globalThis.fetch = previous;
    setActiveProjectId(null);
    setSessionContext(null);
  }
});
