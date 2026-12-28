export const apiBase =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const REQUEST_TIMEOUT_MS = 10_000;
export const LONG_REQUEST_TIMEOUT_MS = 120_000;

let activeProjectId: string | null = null;
let sessionContextKey = "";
let sessionEpoch = 0;

export function setActiveProjectId(projectId: string | null): void {
  activeProjectId = projectId || null;
}

export function getActiveProjectId(): string | null {
  return activeProjectId;
}

// Cada cambio de sesión incrementa la época: nunca se reutilizan respuestas
// deduplicadas de otra sesión aunque el usuario o proyecto coincidan.
export function setSessionContext(context: string | null): void {
  sessionEpoch += 1;
  sessionContextKey = context || "";
}

export type ApiErrorKind =
  | "unauthenticated"
  | "expired"
  | "forbidden"
  | "unavailable"
  | "timeout"
  | "http"
  | "cancelled";

export class ApiError extends Error {
  status: number | null;
  kind: ApiErrorKind;
  detail: string | null;

  constructor(kind: ApiErrorKind, message: string, status: number | null = null, detail: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.status = status;
    this.detail = detail;
  }
}

export type Json = Record<string, any>;

let sessionExpiredHandler: (() => void) | null = null;

export function setSessionExpiredHandler(handler: (() => void) | null): () => void {
  sessionExpiredHandler = handler;
  return () => {
    if (sessionExpiredHandler === handler) sessionExpiredHandler = null;
  };
}

function normalizeDetail(payload: any): string | null {
  if (!payload) return null;
  const detail = payload.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item: any) => (typeof item?.msg === "string" ? item.msg : null))
      .filter((item): item is string => Boolean(item));
    return parts.length ? parts.join("; ") : null;
  }
  return null;
}

function statusError(status: number, detail: string | null, path: string): ApiError {
  if (status === 401) {
    if (path === "/auth/login" || path === "/auth/me") {
      return new ApiError("unauthenticated", detail || "No autenticado.", status, detail);
    }
    if (sessionExpiredHandler) sessionExpiredHandler();
    return new ApiError(
      "expired",
      "La sesión ha expirado o fue revocada. Inicie sesión de nuevo.",
      status,
      detail
    );
  }
  if (status === 403) {
    return new ApiError("forbidden", detail || "No tiene permisos para esta operación.", status, detail);
  }
  if (status === 408) {
    return new ApiError("timeout", "Tiempo de espera agotado al contactar con el servidor.", status, detail);
  }
  if (status >= 500) {
    return new ApiError(
      "unavailable",
      detail || "Servidor no disponible. Compruebe la conexión e inténtelo de nuevo.",
      status,
      detail
    );
  }
  return new ApiError("http", detail || `Error HTTP ${status}.`, status, detail);
}

function buildQuery(params?: Record<string, any>): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.append(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

async function rawFetch(
  method: string,
  path: string,
  options: {
    params?: Record<string, any>;
    body?: Json;
    form?: FormData;
    accept?: string;
    timeoutMs?: number;
  } = {}
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(
    () => controller.abort(),
    options.timeoutMs ?? REQUEST_TIMEOUT_MS
  );
  const url = `${apiBase}${path}${options.params ? buildQuery(options.params) : ""}`;
  const headers: Record<string, string> = {};
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.accept) headers.Accept = options.accept;
  if (activeProjectId) headers["X-Project-Id"] = activeProjectId;
  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body:
        options.form !== undefined
          ? options.form
          : options.body !== undefined
          ? JSON.stringify(options.body)
          : undefined,
      credentials: "include",
      cache: method === "GET" ? "no-store" : undefined,
      signal: controller.signal,
    });
  } catch (error: any) {
    if (controller.signal.aborted || error?.name === "AbortError" || error?.name === "TimeoutError") {
      throw new ApiError("timeout", "Tiempo de espera agotado al contactar con el servidor.");
    }
    throw new ApiError(
      "unavailable",
      "Servidor no disponible. Compruebe la conexión e inténtelo de nuevo."
    );
  } finally {
    clearTimeout(timer);
  }
  if (!response.ok) {
    let detail: string | null = null;
    try {
      detail = normalizeDetail(await response.json());
    } catch (_) {
      // respuesta sin JSON
    }
    throw statusError(response.status, detail, path);
  }
  return response;
}

export function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.message;
  if (error && typeof error === "object" && typeof (error as any).message === "string") {
    return (error as any).message;
  }
  return fallback;
}

export function errorKind(error: unknown): ApiErrorKind | "unknown" {
  return error instanceof ApiError ? error.kind : "unknown";
}

async function parseJsonResponse(response: Response): Promise<any> {
  try {
    return await response.json();
  } catch (_) {
    throw new ApiError(
      "unavailable",
      "El servidor devolvió una respuesta no válida.",
      response.status
    );
  }
}

const inFlightGets = new Map<string, Promise<any>>();

export function getJson(path: string, params?: Record<string, any>): Promise<any> {
  const key = `${path}${buildQuery(params)}|project=${activeProjectId || ""}|session=${sessionEpoch}:${sessionContextKey}`;
  const existing = inFlightGets.get(key);
  if (existing) return existing;
  const promise = rawFetch("GET", path, { params })
    .then((response) => parseJsonResponse(response))
    .finally(() => {
      inFlightGets.delete(key);
    });
  inFlightGets.set(key, promise);
  return promise;
}

export function postJson(path: string, body: Json): Promise<any> {
  return rawFetch("POST", path, { body }).then((response) => parseJsonResponse(response));
}

export function patchJson(path: string, body: Json): Promise<any> {
  return rawFetch("PATCH", path, { body }).then((response) => parseJsonResponse(response));
}

export function postForm(path: string, form: FormData): Promise<any> {
  return rawFetch("POST", path, {
    form,
    timeoutMs: LONG_REQUEST_TIMEOUT_MS,
  }).then((response) => parseJsonResponse(response));
}

export function deleteJson(path: string): Promise<any> {
  return rawFetch("DELETE", path).then((response) => parseJsonResponse(response));
}

export async function downloadFile(
  path: string,
  filename: string,
  timeoutMs: number = REQUEST_TIMEOUT_MS
): Promise<void> {
  const response = await rawFetch("GET", path, { timeoutMs });
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function formatNumber(value: any, digits = 2): string {
  if (value === null || value === undefined || value === "" || typeof value === "boolean") return "—";
  if (typeof value === "number" && !Number.isFinite(value)) return "—";
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return number.toLocaleString("es-ES", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatDate(value?: string | number | null): string {
  if (value === null || value === undefined || value === "" || typeof value === "boolean") return "—";
  if (typeof value === "number" && !Number.isFinite(value)) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString("es-ES", { dateStyle: "short", timeStyle: "medium" });
}

export const STATUS_LABEL: Record<string, string> = {
  online: "En línea",
  degraded: "Degradado",
  offline: "Sin conexión",
  reconnecting: "Reconectando",
  unknown: "Desconocido",
};

export const STATUS_CLASS: Record<string, string> = {
  online: "bg-emerald-500/15 text-emerald-200 border-emerald-500/40",
  degraded: "bg-amber-500/15 text-amber-200 border-amber-500/40",
  offline: "bg-rose-500/15 text-rose-200 border-rose-500/40",
  reconnecting: "bg-sky-500/15 text-sky-200 border-sky-500/40",
  unknown: "bg-slate-500/15 text-slate-200 border-slate-500/40",
};

export const PROVENANCE_LABEL: Record<string, string> = {
  real: "Real",
  synthetic: "Sintética",
  unknown: "Desconocida",
};

export const ROLE_LABEL: Record<string, string> = {
  viewer: "Observador",
  operator: "Operador",
  admin: "Administrador",
};

export const KIND_LABEL: Record<string, string> = {
  microphone: "Micrófono",
  accelerometer: "Acelerómetro",
};

export const QUALITY_LABEL: Record<string, string> = {
  good: "Buena",
  degraded: "Degradada",
  bad: "Mala",
  unknown: "Desconocida",
};
