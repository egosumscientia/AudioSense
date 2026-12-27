import test from "node:test";
import assert from "node:assert/strict";
import {
  can,
  gridsCompatible,
  groupReadingSeries,
  historyQueryKey,
  numericDomain,
  parseLocalDateTime,
  RequestTracker,
  serializeProjectDraft,
  spectrumPoints,
  validateComparisonForm,
  validateDateRange,
  validateHistoryFilters,
  validateReportForm,
} from "../app/components/industrial/logic.ts";

const catalog = {
  assets: [
    { asset_id: "fan-01", name: "Ventilador" },
    { asset_id: "pump-01", name: "Bomba" },
  ],
  sensors: [
    { sensor_id: "fan-01-mic", asset_id: "fan-01", kind: "microphone" },
    { sensor_id: "fan-01-acc", asset_id: "fan-01", kind: "accelerometer" },
    { sensor_id: "pump-01-mic", asset_id: "pump-01", kind: "microphone" },
  ],
  conditions: [
    { condition: "nominal", label: "Carga nominal" },
    { condition: "carga_alta", label: "Carga alta" },
  ],
};

test("permisos efectivos del servidor controlan escritura y administración", () => {
  const viewer = { username: "v", role: "viewer", permissions: ["read"] };
  const operator = { username: "o", role: "operator", permissions: ["read", "write"] };
  const admin = { username: "a", role: "admin", permissions: ["read", "write", "admin"] };
  assert.equal(can(viewer, "read"), true);
  assert.equal(can(viewer, "write"), false);
  assert.equal(can(viewer, "admin"), false);
  assert.equal(can(operator, "write"), true);
  assert.equal(can(operator, "admin"), false);
  assert.equal(can(admin, "write"), true);
  assert.equal(can(admin, "admin"), true);
  assert.equal(can({ username: "x", role: "admin", permissions: [] }, "admin"), false);
  assert.equal(can(null, "read"), false);
});

test("RequestTracker descarta respuestas obsoletas y permite cancelar", () => {
  const tracker = new RequestTracker();
  const first = tracker.next();
  const second = tracker.next();
  assert.equal(tracker.isCurrent(first), false);
  assert.equal(tracker.isCurrent(second), true);
  tracker.cancel();
  assert.equal(tracker.isCurrent(second), false);
});

test("fechas: vacío permitido, formato inválido rechazado y rango invertido denunciado", () => {
  assert.deepEqual(parseLocalDateTime(""), { ok: true, iso: undefined });
  assert.equal(parseLocalDateTime("2026-12-01").ok, false);
  assert.equal(parseLocalDateTime("no-es-fecha").ok, false);
  const valid = parseLocalDateTime("2026-12-01T10:00");
  assert.equal(valid.ok, true);
  assert.equal(new Date(valid.iso).getUTCMinutes() === 0, true);
  const inverted = validateDateRange("2026-12-01T10:00", "2026-12-01T09:00");
  assert.equal(inverted.ok, false);
  assert.ok(inverted.errors.range);
  const range = validateDateRange("2026-12-01T09:00", "2026-12-01T10:00");
  assert.equal(range.ok, true);
});

test("validación de filtros de histórico vincula sensor, condición y fechas", () => {
  const good = validateHistoryFilters(
    {
      asset_id: "fan-01",
      sensor_id: "fan-01-mic",
      condition: "nominal",
      provenance: "synthetic",
      from: "2026-12-01T00:00",
      to: "2026-12-01T04:00",
      per_page: 25,
    },
    catalog
  );
  assert.equal(good.ok, true);
  assert.equal(good.normalized.asset_id, "fan-01");
  assert.equal(good.normalized.sensor_id, "fan-01-mic");

  const mismatch = validateHistoryFilters(
    {
      asset_id: "fan-01",
      sensor_id: "pump-01-mic",
      condition: "nominal",
      provenance: "synthetic",
      from: "",
      to: "",
      per_page: 25,
    },
    catalog
  );
  assert.equal(mismatch.ok, false);
  assert.ok(mismatch.errors.sensor_id);

  const badCondition = validateHistoryFilters(
    {
      asset_id: "",
      sensor_id: "",
      condition: "inexistente",
      provenance: "synthetic",
      from: "2026-12-02T00:00",
      to: "2026-12-01T00:00",
      per_page: 25,
    },
    catalog
  );
  assert.equal(badCondition.ok, false);
  assert.ok(badCondition.errors.condition);
  assert.ok(badCondition.errors.range);

  const badProv = validateHistoryFilters(
    {
      asset_id: "",
      sensor_id: "",
      condition: "",
      provenance: "inventada",
      from: "",
      to: "",
      per_page: 25,
    },
    catalog
  );
  assert.equal(badProv.ok, false);
  assert.ok(badProv.errors.provenance);
});

test("clave de consulta histórica cambia con filtros, fecha o página", () => {
  const base = {
    asset_id: "fan-01",
    per_page: 25,
    from: "2026-12-01T00:00:00.000Z",
  };
  assert.notEqual(
    historyQueryKey(base, 1),
    historyQueryKey({ ...base, sensor_id: "fan-01-mic" }, 1)
  );
  assert.notEqual(historyQueryKey(base, 1), historyQueryKey(base, 2));
});

test("tendencias separan lecturas heterogéneas y usan tiempos numéricos ordenados", () => {
  const items = [
    {
      asset_id: "fan-01",
      sensor_id: "fan-01-mic",
      condition: "nominal",
      condition_label: "Carga nominal",
      provenance: "synthetic",
      recorded_at: "2026-12-01T00:00:02+00:00",
      indicators: { rms_dbfs: -20 },
    },
    {
      asset_id: "fan-01",
      sensor_id: "fan-01-mic",
      condition: "nominal",
      condition_label: "Carga nominal",
      provenance: "synthetic",
      recorded_at: "2026-12-01T00:00:01+00:00",
      indicators: { rms_dbfs: -10 },
    },
    {
      asset_id: "fan-01",
      sensor_id: "fan-01-acc",
      condition: "nominal",
      condition_label: "Carga nominal",
      provenance: "synthetic",
      recorded_at: "2026-12-01T00:00:01+00:00",
      indicators: { rms_dbfs: -30 },
    },
    {
      asset_id: "fan-01",
      sensor_id: "fan-01-mic",
      condition: "carga_alta",
      condition_label: "Carga alta",
      provenance: "synthetic",
      recorded_at: "2026-12-01T00:00:03+00:00",
      indicators: { rms_dbfs: -5 },
    },
    {
      asset_id: "fan-01",
      sensor_id: "fan-01-mic",
      condition: "nominal",
      condition_label: "Carga nominal",
      provenance: "synthetic",
      recorded_at: "2026-12-01T00:00:04+00:00",
      indicators: { rms_dbfs: null },
    },
  ];
  const series = groupReadingSeries(items, "rms_dbfs");
  assert.equal(series.length, 3);
  const micNominal = series.find(
    (item) => item.sensor_id === "fan-01-mic" && item.condition === "nominal"
  );
  assert.equal(micNominal.points.length, 2);
  assert.ok(micNominal.points[0].ts < micNominal.points[1].ts);
  assert.equal(micNominal.points[0].value, -10);
  for (const item of series) {
    assert.ok(item.points.every((point) => typeof point.ts === "number" && Number.isFinite(point.value)));
  }
});

test("dominio numérico y puntos espectrales no interpolan ni inventan datos", () => {
  assert.deepEqual(numericDomain([10, 20, 30]), [10, 30]);
  const single = numericDomain([5]);
  assert.ok(single[0] < 5 && single[1] > 5);
  const points = spectrumPoints([0, 100, 200], [1, 2]);
  assert.deepEqual(points, [
    { freq: 0, amplitude: 1 },
    { freq: 100, amplitude: 2 },
  ]);
  assert.deepEqual(spectrumPoints([0, NaN], [1, 2]), [{ freq: 0, amplitude: 1 }]);
});

test("compatibilidad de rejillas de frecuencia rechaza longitudes y valores distintos", () => {
  assert.equal(gridsCompatible([0, 100, 200], [0, 100, 200]), true);
  assert.equal(gridsCompatible([0, 100, 200], [0, 100, 201]), false);
  assert.equal(gridsCompatible([0, 100], [0, 100, 200]), false);
  assert.equal(gridsCompatible([], []), false);
  assert.equal(gridsCompatible([0, NaN], [0, NaN]), false);
});

test("comparaciones usan sensores y condiciones del catálogo con condiciones independientes", () => {
  const valid = validateComparisonForm(
    {
      baselineAsset: "fan-01",
      targetAsset: "pump-01",
      baselineSensor: "fan-01-mic",
      targetSensor: "pump-01-mic",
      baselineCondition: "nominal",
      targetCondition: "carga_alta",
      metric: "rms_dbfs",
      from: "",
      to: "",
    },
    catalog
  );
  assert.equal(valid.ok, true);
  assert.equal(valid.normalized.baselineCondition, "nominal");
  assert.equal(valid.normalized.targetCondition, "carga_alta");

  const wrongSensor = validateComparisonForm(
    {
      baselineAsset: "fan-01",
      targetAsset: "pump-01",
      baselineSensor: "pump-01-mic",
      targetSensor: "pump-01-mic",
      baselineCondition: "nominal",
      targetCondition: "nominal",
      metric: "rms_dbfs",
      from: "",
      to: "",
    },
    catalog
  );
  assert.equal(wrongSensor.ok, false);
  assert.ok(wrongSensor.errors.baselineSensor);

  const badDate = validateComparisonForm(
    {
      baselineAsset: "fan-01",
      targetAsset: "pump-01",
      baselineSensor: "fan-01-mic",
      targetSensor: "pump-01-mic",
      baselineCondition: "nominal",
      targetCondition: "nominal",
      metric: "rms_dbfs",
      from: "2026-12-02T00:00",
      to: "2026-12-01T00:00",
    },
    catalog
  );
  assert.equal(badDate.ok, false);
  assert.ok(badDate.errors.range);
});

test("informes impiden selecciones ambiguas y fechas inválidas", () => {
  const valid = validateReportForm(
    {
      title: " Informe ",
      author: " Operación ",
      assetIds: ["fan-01"],
      conditions: ["nominal"],
      metrics: ["rms_dbfs"],
      from: "",
      to: "",
    },
    catalog
  );
  assert.equal(valid.ok, true);
  assert.equal(valid.normalized.title, "Informe");

  const emptyCondition = validateReportForm(
    {
      title: "T",
      author: "A",
      assetIds: ["fan-01"],
      conditions: [],
      metrics: ["rms_dbfs"],
      from: "",
      to: "",
    },
    catalog
  );
  assert.equal(emptyCondition.ok, false);
  assert.ok(emptyCondition.errors.conditions);

  const unknownAsset = validateReportForm(
    {
      title: "T",
      author: "A",
      assetIds: ["inexistente"],
      conditions: ["nominal"],
      metrics: ["rms_dbfs"],
      from: "2026-12-01T10:00",
      to: "2026-12-01T09:00",
    },
    catalog
  );
  assert.equal(unknownAsset.ok, false);
  assert.ok(unknownAsset.errors.assetIds);
  assert.ok(unknownAsset.errors.range);

  const captureCatalog = {
    ...catalog,
    conditions: [{ condition: "capture", label: "Captura" }],
  };
  const captureMulti = validateReportForm(
    {
      title: "T",
      author: "A",
      assetIds: ["fan-01", "pump-01"],
      conditions: ["capture"],
      metrics: ["rms_dbfs"],
      from: "",
      to: "",
    },
    captureCatalog
  );
  assert.equal(captureMulti.ok, false);
  assert.ok(captureMulti.errors.assetIds);
});


test("borrador de proyecto con alcance JSON invalido se serializa sin lanzar errores", () => {
  const draft = {
    mode: "edit",
    project_id: "PRJ-1",
    name: "Proyecto",
    company: "ACME",
    plant: "P1",
    description: "",
    environment: "physical_acquisition",
    captureScopeText: "{ json invalido",
    assets: [{ asset_id: "a1" }],
    sensors: [],
    revision: 7,
  };
  const first = serializeProjectDraft(draft);
  assert.equal(typeof first, "string");
  assert.ok(first.includes("json invalido"));
  const second = serializeProjectDraft({ ...draft, captureScopeText: "{ otro invalido" });
  assert.notEqual(first, second);
  assert.ok(!first.includes("revision"));
});
