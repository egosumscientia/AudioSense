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
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,3}))?)?$/.exec(text);
  if (!match) {
    return { ok: false, error: "Fecha y hora no válida." };
  }
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const hour = Number(match[4]);
  const minute = Number(match[5]);
  const second = match[6] === undefined ? 0 : Number(match[6]);
  const millis = match[7] === undefined ? 0 : Number(match[7].padEnd(3, "0"));
  const leap = (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
  const daysInMonth = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  if (
    year < 1 ||
    month < 1 ||
    month > 12 ||
    day < 1 ||
    day > daysInMonth[month - 1] ||
    hour > 23 ||
    minute > 59 ||
    second > 59
  ) {
    return { ok: false, error: "Fecha y hora no válida." };
  }
  const date = new Date(year, month - 1, day, hour, minute, second, millis);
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
  const source = (draft || {}) as HistoryDraft;
  const assets = Array.isArray(catalog?.assets) ? catalog!.assets : [];
  const sensors = Array.isArray(catalog?.sensors) ? catalog!.sensors : [];
  const conditions = Array.isArray(catalog?.conditions) ? catalog!.conditions : [];
  if (source.asset_id && !assets.some((item: any) => item && item.asset_id === source.asset_id)) {
    errors.asset_id = "El activo seleccionado no existe en el catálogo.";
  }
  const sensor = source.sensor_id
    ? sensors.find((item: any) => item && item.sensor_id === source.sensor_id)
    : null;
  if (source.sensor_id && !sensor) {
    errors.sensor_id = "El sensor seleccionado no existe en el catálogo.";
  } else if (sensor && source.asset_id && sensor.asset_id !== source.asset_id) {
    errors.sensor_id = "El sensor no pertenece al activo seleccionado.";
  }
  if (
    source.condition &&
    !conditions.some((item: any) => item && item.condition === source.condition)
  ) {
    errors.condition = "La condición seleccionada no existe en el catálogo.";
  }
  if (source.provenance && !PROVENANCES.includes(source.provenance)) {
    errors.provenance = "Procedencia no válida.";
  }
  const range = validateDateRange(source.from, source.to);
  if (range.errors.from) errors.from = range.errors.from;
  if (range.errors.to) errors.to = range.errors.to;
  if (range.errors.range) errors.range = range.errors.range;
  const rawPerPage: any = source.per_page;
  const perPage =
    typeof rawPerPage === "boolean" || rawPerPage === null || rawPerPage === undefined ||
    (typeof rawPerPage === "string" && rawPerPage.trim() === "")
      ? NaN
      : Number(rawPerPage);
  if (!Number.isInteger(perPage) || perPage < 1 || perPage > 200) {
    errors.per_page = "Filas por página fuera de rango (1-200).";
  }
  const ok = Object.keys(errors).length === 0;
  return {
    ok,
    errors,
    normalized: ok
      ? {
          asset_id: source.asset_id || undefined,
          sensor_id: source.sensor_id || undefined,
          condition: source.condition || undefined,
          provenance: source.provenance || undefined,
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
  for (const item of Array.isArray(items) ? items : []) {
    if (!item || typeof item !== "object") continue;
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
    if (typeof raw !== "number" || !Number.isFinite(raw)) continue;
    const ts = typeof item.recorded_at === "string" ? Date.parse(item.recorded_at) : NaN;
    if (!Number.isFinite(ts)) continue;
    groups.get(key)!.points.push({ ts, value: raw });
  }
  const series = Array.from(groups.values());
  for (const group of series) {
    group.points.sort((a, b) => a.ts - b.ts);
  }
  return series.filter((group) => group.points.length > 0);
}

export function numericDomain(timestamps: number[]): [number, number] {
  const valid = (Array.isArray(timestamps) ? timestamps : []).filter(
    (value) => typeof value === "number" && Number.isFinite(value)
  );
  if (valid.length === 0) return [0, 1];
  const min = Math.min(...valid);
  const max = Math.max(...valid);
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
    const freq = freqs[index];
    const amplitude = amplitudes[index];
    if (
      typeof freq !== "number" ||
      typeof amplitude !== "number" ||
      !Number.isFinite(freq) ||
      !Number.isFinite(amplitude)
    ) {
      continue;
    }
    points.push({ freq, amplitude });
  }
  return points;
}

export function gridsCompatible(first: number[], second: number[]): boolean {
  if (!Array.isArray(first) || !Array.isArray(second)) return false;
  if (first.length === 0 || first.length !== second.length) return false;
  for (let index = 0; index < first.length; index += 1) {
    const a = first[index];
    const b = second[index];
    if (
      typeof a !== "number" ||
      typeof b !== "number" ||
      !Number.isFinite(a) ||
      !Number.isFinite(b)
    ) {
      return false;
    }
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
  const source = (draft || {}) as ComparisonDraft;
  const assets = Array.isArray(catalog?.assets) ? catalog!.assets : [];
  const sensors = Array.isArray(catalog?.sensors) ? catalog!.sensors : [];
  const conditions = Array.isArray(catalog?.conditions) ? catalog!.conditions : [];
  if (!source.baselineAsset || !assets.some((a: any) => a && a.asset_id === source.baselineAsset)) {
    errors.baselineAsset = "Seleccione un activo base del catálogo.";
  }
  if (!source.targetAsset || !assets.some((a: any) => a && a.asset_id === source.targetAsset)) {
    errors.targetAsset = "Seleccione un activo objetivo del catálogo.";
  }
  const baseSensor = sensors.find((s: any) => s && s.sensor_id === source.baselineSensor);
  if (!source.baselineSensor || !baseSensor) {
    errors.baselineSensor = "Seleccione un sensor base del catálogo.";
  } else if (source.baselineAsset && baseSensor.asset_id !== source.baselineAsset) {
    errors.baselineSensor = "El sensor base no pertenece al activo base.";
  }
  const targetSensor = sensors.find((s: any) => s && s.sensor_id === source.targetSensor);
  if (!source.targetSensor || !targetSensor) {
    errors.targetSensor = "Seleccione un sensor objetivo del catálogo.";
  } else if (source.targetAsset && targetSensor.asset_id !== source.targetAsset) {
    errors.targetSensor = "El sensor objetivo no pertenece al activo objetivo.";
  }
  if (
    !source.baselineCondition ||
    !conditions.some((c: any) => c && c.condition === source.baselineCondition)
  ) {
    errors.baselineCondition = "Seleccione una condición base del catálogo.";
  }
  if (
    !source.targetCondition ||
    !conditions.some((c: any) => c && c.condition === source.targetCondition)
  ) {
    errors.targetCondition = "Seleccione una condición objetivo del catálogo.";
  }
  if (!METRICS.some((m) => m.id === source.metric)) {
    errors.metric = "Indicador no declarado.";
  }
  const range = validateDateRange(source.from, source.to);
  if (range.errors.from) errors.from = range.errors.from;
  if (range.errors.to) errors.to = range.errors.to;
  if (range.errors.range) errors.range = range.errors.range;
  const ok = Object.keys(errors).length === 0;
  return {
    ok,
    errors,
    normalized: ok
      ? {
          baselineAsset: source.baselineAsset,
          targetAsset: source.targetAsset,
          baselineSensor: source.baselineSensor,
          targetSensor: source.targetSensor,
          baselineCondition: source.baselineCondition,
          targetCondition: source.targetCondition,
          metric: source.metric,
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
  const source = (draft || {}) as ReportDraft;
  const title = typeof source.title === "string" ? source.title.trim() : "";
  const author = typeof source.author === "string" ? source.author.trim() : "";
  if (!title) errors.title = "El título es obligatorio.";
  if (!author) errors.author = "El autor es obligatorio.";
  const assets = Array.isArray(catalog?.assets) ? catalog!.assets : [];
  const conditions = Array.isArray(catalog?.conditions) ? catalog!.conditions : [];
  const rawAssetIds = Array.isArray(source.assetIds) ? source.assetIds : [];
  const assetIds = Array.from(new Set(rawAssetIds.filter((id) => typeof id === "string")));
  const validAssetIds = assetIds.filter((id) =>
    assets.some((a: any) => a && a.asset_id === id)
  );
  if (assetIds.length === 0) {
    errors.assetIds = "Seleccione al menos un activo.";
  } else if (validAssetIds.length !== assetIds.length) {
    errors.assetIds = "Hay activos seleccionados que no existen en el catálogo.";
  }
  const rawConditions = Array.isArray(source.conditions) ? source.conditions : [];
  const selectedConditions = Array.from(
    new Set(rawConditions.filter((id) => typeof id === "string"))
  );
  const validConditions = selectedConditions.filter((id) =>
    conditions.some((c: any) => c && c.condition === id)
  );
  if (selectedConditions.length === 0) {
    errors.conditions = "Seleccione al menos una condición del catálogo.";
  } else if (validConditions.length !== selectedConditions.length) {
    errors.conditions = "Hay condiciones seleccionadas que no existen en el catálogo.";
  }
  const rawMetrics = Array.isArray(source.metrics) ? source.metrics : [];
  const selectedMetrics = Array.from(
    new Set(rawMetrics.filter((id) => typeof id === "string"))
  );
  if (selectedMetrics.length === 0) {
    errors.metrics = "Seleccione al menos un indicador.";
  } else if (selectedMetrics.some((id) => !METRICS.some((m) => m.id === id))) {
    errors.metrics = "Hay indicadores no declarados.";
  }
  const range = validateDateRange(source.from, source.to);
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
