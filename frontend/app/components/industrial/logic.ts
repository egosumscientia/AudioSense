// Utilidades puras de validación, series, rejillas y concurrencia.
// Sin dependencias de React ni del DOM para poder probarlas de forma focalizada.

export type Permission = "read" | "write" | "admin";

export type SessionUser = {
  user_id?: number;
  username: string;
  role: string;
  permissions: string[];
};

export function can(user: SessionUser | null | undefined, permission: Permission): boolean {
  if (!user || !Array.isArray(user.permissions)) return false;
  return user.permissions.includes(permission);
}

export class RequestTracker {
  private sequence = 0;

  next(): number {
    this.sequence += 1;
    return this.sequence;
  }

  isCurrent(token: number): boolean {
    return token === this.sequence;
  }

  cancel(): void {
    this.sequence += 1;
  }
}

export const METRICS: { id: string; label: string; unit: string }[] = [
  { id: "rms_dbfs", label: "Nivel RMS", unit: "dBFS" },
  { id: "crest_factor", label: "Factor de cresta", unit: "adimensional" },
  { id: "dominant_hz", label: "Frecuencia dominante", unit: "Hz" },
  { id: "centroid_hz", label: "Centroide espectral", unit: "Hz" },
  { id: "flatness", label: "Planitud espectral", unit: "adimensional" },
  { id: "envelope_cv", label: "Variación de envolvente", unit: "adimensional" },
];

export function metricMeta(id: string): { id: string; label: string; unit: string } {
  return METRICS.find((item) => item.id === id) || { id, label: id, unit: "" };
}

export type DateParse = { ok: true; iso: string | undefined } | { ok: false; error: string };

const LOCAL_DATETIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,3})?)?$/;

export function parseLocalDateTime(value: string | null | undefined): DateParse {
  if (value === null || value === undefined || String(value).trim() === "") {
    return { ok: true, iso: undefined };
  }
  const text = String(value).trim();
  if (!LOCAL_DATETIME.test(text)) {
    return { ok: false, error: "Fecha y hora no válida (use AAAA-MM-DDTHH:MM)." };
  }
  const date = new Date(text);
  if (Number.isNaN(date.getTime())) {
    return { ok: false, error: "Fecha y hora no válida." };
  }
  return { ok: true, iso: date.toISOString() };
}

export type DateRange = {
  ok: boolean;
  fromIso?: string;
  toIso?: string;
  errors: { from?: string; to?: string; range?: string };
};

export function validateDateRange(
  from: string | null | undefined,
  to: string | null | undefined
): DateRange {
  const parsedFrom = parseLocalDateTime(from);
  const parsedTo = parseLocalDateTime(to);
  const errors: DateRange["errors"] = {};
  if (!parsedFrom.ok) errors.from = parsedFrom.error;
  if (!parsedTo.ok) errors.to = parsedTo.error;
  if (parsedFrom.ok && parsedTo.ok && parsedFrom.iso && parsedTo.iso) {
    if (Date.parse(parsedFrom.iso) > Date.parse(parsedTo.iso)) {
      errors.range = "La fecha inicial no puede ser posterior a la fecha final.";
    }
  }
  const ok = Object.keys(errors).length === 0;
  return {
    ok,
    fromIso: parsedFrom.ok ? parsedFrom.iso : undefined,
    toIso: parsedTo.ok ? parsedTo.iso : undefined,
    errors,
  };
}

export type Catalog = {
  assets?: any[];
  sensors?: any[];
  conditions?: any[];
};

export type ValidationResult<T> = {
  ok: boolean;
  errors: Record<string, string>;
  normalized?: T;
};

export type HistoryDraft = {
  asset_id: string;
  sensor_id: string;
  condition: string;
  provenance: string;
  from: string;
  to: string;
  per_page: number;
};

const PROVENANCES = ["real", "synthetic", "unknown"];

export function validateHistoryFilters(
  draft: HistoryDraft,
  catalog: Catalog | null | undefined
): ValidationResult<{
  asset_id?: string;
  sensor_id?: string;
  condition?: string;
  provenance?: string;
  from?: string;
  to?: string;
  per_page: number;
}> {
  const errors: Record<string, string> = {};
  const assets = catalog?.assets || [];
  const sensors = catalog?.sensors || [];
  const conditions = catalog?.conditions || [];
  if (draft.asset_id && !assets.some((item: any) => item.asset_id === draft.asset_id)) {
    errors.asset_id = "El activo seleccionado no existe en el catálogo.";
  }
  const sensor = draft.sensor_id
    ? sensors.find((item: any) => item.sensor_id === draft.sensor_id)
    : null;
  if (draft.sensor_id && !sensor) {
    errors.sensor_id = "El sensor seleccionado no existe en el catálogo.";
  } else if (sensor && draft.asset_id && sensor.asset_id !== draft.asset_id) {
    errors.sensor_id = "El sensor no pertenece al activo seleccionado.";
  }
  if (
    draft.condition &&
    !conditions.some((item: any) => item.condition === draft.condition)
  ) {
    errors.condition = "La condición seleccionada no existe en el catálogo.";
  }
  if (draft.provenance && !PROVENANCES.includes(draft.provenance)) {
    errors.provenance = "Procedencia no válida.";
  }
  const range = validateDateRange(draft.from, draft.to);
  if (range.errors.from) errors.from = range.errors.from;
  if (range.errors.to) errors.to = range.errors.to;
  if (range.errors.range) errors.range = range.errors.range;
  const perPage = Number(draft.per_page);
  if (!Number.isInteger(perPage) || perPage < 1 || perPage > 200) {
    errors.per_page = "Filas por página fuera de rango (1-200).";
  }
  const ok = Object.keys(errors).length === 0;
  return {
    ok,
    errors,
    normalized: ok
      ? {
          asset_id: draft.asset_id || undefined,
          sensor_id: draft.sensor_id || undefined,
          condition: draft.condition || undefined,
          provenance: draft.provenance || undefined,
          from: range.fromIso,
          to: range.toIso,
          per_page: perPage,
        }
      : undefined,
  };
}

export function historyQueryKey(
  normalized: Record<string, any>,
  page: number
): string {
  return JSON.stringify({
    asset_id: normalized.asset_id || "",
    sensor_id: normalized.sensor_id || "",
    condition: normalized.condition || "",
    provenance: normalized.provenance || "",
    from: normalized.from || "",
    to: normalized.to || "",
    per_page: Number(normalized.per_page),
    page: Number(page),
  });
}

export type ReadingSeries = {
  key: string;
  asset_id: string;
  sensor_id: string;
  condition: string;
  condition_label: string;
  provenance: string;
  points: { ts: number; value: number }[];
};

// Separa lecturas de activos, sensores, condiciones o procedencias distintas.
// Nunca une puntos heterogéneos en una misma serie.
export function groupReadingSeries(items: any[], metric: string): ReadingSeries[] {
  const groups = new Map<string, ReadingSeries>();
  for (const item of items || []) {
    const key = [item.asset_id, item.sensor_id, item.condition, item.provenance].join("|");
    if (!groups.has(key)) {
      groups.set(key, {
        key,
        asset_id: item.asset_id,
        sensor_id: item.sensor_id,
        condition: item.condition,
        condition_label: item.condition_label || item.condition,
        provenance: item.provenance,
        points: [],
      });
    }
    const raw = item?.indicators?.[metric];
    if (raw === null || raw === undefined || raw === "") continue;
    const value = Number(raw);
    const ts = Date.parse(item.recorded_at);
    if (!Number.isFinite(value) || !Number.isFinite(ts)) continue;
    groups.get(key)!.points.push({ ts, value });
  }
  const series = Array.from(groups.values());
  for (const group of series) {
    group.points.sort((a, b) => a.ts - b.ts);
  }
  return series.filter((group) => group.points.length > 0);
}

export function numericDomain(timestamps: number[]): [number, number] {
  if (timestamps.length === 0) return [0, 1];
  const min = Math.min(...timestamps);
  const max = Math.max(...timestamps);
  if (min === max) {
    const pad = Math.abs(min) > 0 ? Math.abs(min) * 0.01 : 1;
    return [min - pad, max + pad];
  }
  return [min, max];
}

export function spectrumPoints(
  freqs: number[] | undefined,
  amplitudes: number[] | undefined
): { freq: number; amplitude: number }[] {
  if (!Array.isArray(freqs) || !Array.isArray(amplitudes)) return [];
  const count = Math.min(freqs.length, amplitudes.length);
  const points: { freq: number; amplitude: number }[] = [];
  for (let index = 0; index < count; index += 1) {
    const freq = Number(freqs[index]);
    const amplitude = Number(amplitudes[index]);
    if (!Number.isFinite(freq) || !Number.isFinite(amplitude)) continue;
    points.push({ freq, amplitude });
  }
  return points;
}

export function gridsCompatible(first: number[], second: number[]): boolean {
  if (!Array.isArray(first) || !Array.isArray(second)) return false;
  if (first.length === 0 || first.length !== second.length) return false;
  for (let index = 0; index < first.length; index += 1) {
    const a = Number(first[index]);
    const b = Number(second[index]);
    if (!Number.isFinite(a) || !Number.isFinite(b)) return false;
    const tolerance = 1e-6 * Math.max(1, Math.abs(a), Math.abs(b));
    if (Math.abs(a - b) > tolerance) return false;
  }
  return true;
}

export type ComparisonDraft = {
  baselineAsset: string;
  targetAsset: string;
  baselineSensor: string;
  targetSensor: string;
  baselineCondition: string;
  targetCondition: string;
  metric: string;
  from: string;
  to: string;
};

export function validateComparisonForm(
  draft: ComparisonDraft,
  catalog: Catalog | null | undefined
): ValidationResult<{
  baselineAsset: string;
  targetAsset: string;
  baselineSensor: string;
  targetSensor: string;
  baselineCondition: string;
  targetCondition: string;
  metric: string;
  from?: string;
  to?: string;
}> {
  const errors: Record<string, string> = {};
  const assets = catalog?.assets || [];
  const sensors = catalog?.sensors || [];
  const conditions = catalog?.conditions || [];
  if (!draft.baselineAsset || !assets.some((a: any) => a.asset_id === draft.baselineAsset)) {
    errors.baselineAsset = "Seleccione un activo base del catálogo.";
  }
  if (!draft.targetAsset || !assets.some((a: any) => a.asset_id === draft.targetAsset)) {
    errors.targetAsset = "Seleccione un activo objetivo del catálogo.";
  }
  const baseSensor = sensors.find((s: any) => s.sensor_id === draft.baselineSensor);
  if (!draft.baselineSensor || !baseSensor) {
    errors.baselineSensor = "Seleccione un sensor base del catálogo.";
  } else if (draft.baselineAsset && baseSensor.asset_id !== draft.baselineAsset) {
    errors.baselineSensor = "El sensor base no pertenece al activo base.";
  }
  const targetSensor = sensors.find((s: any) => s.sensor_id === draft.targetSensor);
  if (!draft.targetSensor || !targetSensor) {
    errors.targetSensor = "Seleccione un sensor objetivo del catálogo.";
  } else if (draft.targetAsset && targetSensor.asset_id !== draft.targetAsset) {
    errors.targetSensor = "El sensor objetivo no pertenece al activo objetivo.";
  }
  if (
    !draft.baselineCondition ||
    !conditions.some((c: any) => c.condition === draft.baselineCondition)
  ) {
    errors.baselineCondition = "Seleccione una condición base del catálogo.";
  }
  if (
    !draft.targetCondition ||
    !conditions.some((c: any) => c.condition === draft.targetCondition)
  ) {
    errors.targetCondition = "Seleccione una condición objetivo del catálogo.";
  }
  if (!METRICS.some((m) => m.id === draft.metric)) {
    errors.metric = "Indicador no declarado.";
  }
  const range = validateDateRange(draft.from, draft.to);
  if (range.errors.from) errors.from = range.errors.from;
  if (range.errors.to) errors.to = range.errors.to;
  if (range.errors.range) errors.range = range.errors.range;
  const ok = Object.keys(errors).length === 0;
  return {
    ok,
    errors,
    normalized: ok
      ? {
          baselineAsset: draft.baselineAsset,
          targetAsset: draft.targetAsset,
          baselineSensor: draft.baselineSensor,
          targetSensor: draft.targetSensor,
          baselineCondition: draft.baselineCondition,
          targetCondition: draft.targetCondition,
          metric: draft.metric,
          from: range.fromIso,
          to: range.toIso,
        }
      : undefined,
  };
}

export type ReportDraft = {
  title: string;
  author: string;
  assetIds: string[];
  conditions: string[];
  metrics: string[];
  from: string;
  to: string;
};

export function validateReportForm(
  draft: ReportDraft,
  catalog: Catalog | null | undefined
): ValidationResult<{
  title: string;
  author: string;
  assetIds: string[];
  conditions: string[] | undefined;
  metrics: string[];
  from_ts: string | undefined;
  to_ts: string | undefined;
}> {
  const errors: Record<string, string> = {};
  const title = String(draft.title || "").trim();
  const author = String(draft.author || "").trim();
  if (!title) errors.title = "El título es obligatorio.";
  if (!author) errors.author = "El autor es obligatorio.";
  const assets = catalog?.assets || [];
  const conditions = catalog?.conditions || [];
  const assetIds = Array.from(new Set(draft.assetIds || []));
  const validAssetIds = assetIds.filter((id) =>
    assets.some((a: any) => a.asset_id === id)
  );
  if (assetIds.length === 0) {
    errors.assetIds = "Seleccione al menos un activo.";
  } else if (validAssetIds.length !== assetIds.length) {
    errors.assetIds = "Hay activos seleccionados que no existen en el catálogo.";
  }
  const selectedConditions = Array.from(new Set(draft.conditions || []));
  const validConditions = selectedConditions.filter((id) =>
    conditions.some((c: any) => c.condition === id)
  );
  if (selectedConditions.length === 0) {
    errors.conditions = "Seleccione al menos una condición del catálogo.";
  } else if (validConditions.length !== selectedConditions.length) {
    errors.conditions = "Hay condiciones seleccionadas que no existen en el catálogo.";
  }
  const selectedMetrics = Array.from(new Set(draft.metrics || []));
  if (selectedMetrics.length === 0) {
    errors.metrics = "Seleccione al menos un indicador.";
  } else if (selectedMetrics.some((id) => !METRICS.some((m) => m.id === id))) {
    errors.metrics = "Hay indicadores no declarados.";
  }
  const range = validateDateRange(draft.from, draft.to);
  if (range.errors.from) errors.from = range.errors.from;
  if (range.errors.to) errors.to = range.errors.to;
  if (range.errors.range) errors.range = range.errors.range;
  const isCapture = validConditions.includes("capture");
  if (isCapture && validAssetIds.length > 1) {
    errors.assetIds = "El alcance de captura admite un único activo.";
  }
  const ok = Object.keys(errors).length === 0;
  return {
    ok,
    errors,
    normalized: ok
      ? {
          title,
          author,
          assetIds: validAssetIds,
          conditions: validConditions.length ? validConditions : undefined,
          metrics: selectedMetrics,
          from_ts: range.fromIso,
          to_ts: range.toIso,
        }
      : undefined,
  };
}

// Representacion estable del borrador de proyecto sin interpretar JSON libre.
export function serializeProjectDraft(editor: Record<string, any>): string {
  return JSON.stringify({
    mode: editor.mode ?? "",
    project_id: editor.project_id ?? "",
    name: editor.name ?? "",
    company: editor.company ?? "",
    plant: editor.plant ?? "",
    description: editor.description ?? "",
    environment: editor.environment ?? "",
    captureScopeText: editor.captureScopeText ?? "",
    assets: editor.assets ?? [],
    sensors: editor.sensors ?? [],
  });
}
