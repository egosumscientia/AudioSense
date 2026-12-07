export const apiBase =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const REQUEST_TIMEOUT_MS = 10_000;

export type Json = Record<string, any>;

function requestSignal(): AbortSignal | undefined {
  return typeof AbortSignal !== "undefined" && "timeout" in AbortSignal
    ? AbortSignal.timeout(REQUEST_TIMEOUT_MS)
    : undefined;
}

export async function getJson(path: string, params?: Record<string, any>): Promise<any> {
  const query = params
    ? "?" +
      new URLSearchParams(
        Object.entries(params)
          .filter(([, value]) => value !== undefined && value !== null && value !== "")
          .map(([key, value]) => [key, String(value)])
      ).toString()
    : "";
  const response = await fetch(`${apiBase}${path}${query}`, {
    cache: "no-store",
    credentials: "include",
    signal: requestSignal(),
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      detail = body?.detail || detail;
    } catch (_) {
      // respuesta sin JSON
    }
    throw new Error(detail);
  }
  return response.json();
}

export async function postJson(path: string, body: Json): Promise<any> {
  const response = await fetch(`${apiBase}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    credentials: "include",
    signal: requestSignal(),
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = await response.json();
      detail = payload?.detail || detail;
    } catch (_) {
      // respuesta sin JSON
    }
    throw new Error(detail);
  }
  return response.json();
}

export async function patchJson(path: string, body: Json): Promise<any> {
  const response = await fetch(`${apiBase}${path}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    credentials: "include",
    signal: requestSignal(),
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = await response.json();
      detail = payload?.detail || detail;
    } catch (_) {
      // respuesta sin JSON
    }
    throw new Error(detail);
  }
  return response.json();
}

export async function downloadFile(path: string, filename: string): Promise<void> {
  const response = await fetch(`${apiBase}${path}`, { credentials: "include", signal: requestSignal() });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function formatNumber(value: any, digits = 2): string {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return number.toLocaleString("es-ES", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatDate(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("es-ES", { dateStyle: "short", timeStyle: "short" });
}

export const STATUS_LABEL: Record<string, string> = {
  online: "En línea",
  degraded: "Degradado",
  offline: "Sin conexión",
  reconnecting: "Reconectando",
  unknown: "Desconocido",
};

export const STATUS_CLASS: Record<string, string> = {
  online: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  degraded: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  offline: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  reconnecting: "bg-sky-500/15 text-sky-300 border-sky-500/40",
  unknown: "bg-slate-500/15 text-slate-300 border-slate-500/40",
};
