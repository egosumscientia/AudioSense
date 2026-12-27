"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import IndustrialApp from "./industrial/IndustrialApp";
import {
  ApiError,
  errorMessage,
  getJson,
  postJson,
  setSessionContext,
  setSessionExpiredHandler,
} from "./industrial/api";
import type { SessionUser } from "./industrial/logic";

export default function AuthGate() {
  const [user, setUser] = useState<SessionUser | null>(null);
  const [checking, setChecking] = useState(true);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const submittingRef = useRef(false);
  const loggingOutRef = useRef(false);

  const checkSession = useCallback(async () => {
    setChecking(true);
    setCheckError(null);
    try {
      const body = await getJson("/auth/me");
      const nextUser = body?.user || null;
      setSessionContext(
        nextUser
          ? `${nextUser.user_id ?? ""}|${nextUser.username ?? ""}|${nextUser.session_id ?? ""}`
          : null
      );
      setUser(nextUser);
    } catch (err) {
      setSessionContext(null);
      if (err instanceof ApiError && err.kind === "unauthenticated") {
        setUser(null);
      } else {
        setUser(null);
        setCheckError(errorMessage(err, "No se pudo comprobar la sesión."));
      }
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    checkSession();
  }, [checkSession]);

  useEffect(() => {
    return setSessionExpiredHandler(() => {
      setSessionContext(null);
      setUser(null);
      setLogoutError(null);
      setError("La sesión ha expirado o fue revocada. Inicie sesión de nuevo.");
    });
  }, []);

  const login = async (event: React.FormEvent) => {
    event.preventDefault();
    if (submittingRef.current) return;
    if (!username.trim() || !password) {
      setError("Introduzca usuario y contraseña.");
      return;
    }
    submittingRef.current = true;
    setSubmitting(true);
    setError(null);
    try {
      const body = await postJson("/auth/login", {
        username: username.trim(),
        password,
      });
      if (!body?.user) {
        setError("Respuesta de inicio de sesión inválida.");
        return;
      }
      setSessionContext(
        `${body.user.user_id ?? ""}|${body.user.username ?? ""}|${body.user.session_id ?? ""}`
      );
      setUser(body.user);
      setPassword("");
    } catch (err) {
      if (err instanceof ApiError && err.kind === "unauthenticated") {
        setError("Credenciales inválidas o cuenta bloqueada.");
      } else {
        setError(errorMessage(err, "No se pudo iniciar sesión."));
      }
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  };

  const logout = async () => {
    if (loggingOutRef.current) return;
    loggingOutRef.current = true;
    setLoggingOut(true);
    setLogoutError(null);
    try {
      await postJson("/auth/logout", {});
      setSessionContext(null);
      setUser(null);
      setError(null);
    } catch (err) {
      if (err instanceof ApiError && (err.kind === "expired" || err.kind === "unauthenticated")) {
        // El servidor ya considera la sesión inválida; no se simula un cierre correcto.
        setSessionContext(null);
        setUser(null);
        setError("La sesión ya no era válida en el servidor.");
      } else {
        setLogoutError(errorMessage(err, "No se pudo cerrar la sesión. La sesión sigue activa."));
      }
    } finally {
      loggingOutRef.current = false;
      setLoggingOut(false);
    }
  };

  if (checking) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-950 px-4 text-slate-100">
        <p role="status" className="text-sm text-slate-200">
          Comprobando sesión…
        </p>
      </main>
    );
  }

  if (!user) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-950 px-4 py-10 text-slate-100">
        <form
          onSubmit={login}
          className="w-full max-w-sm rounded-2xl border border-slate-700 bg-slate-900/70 p-6 shadow-lg"
          aria-label="Inicio de sesión"
        >
          <p className="text-[11px] uppercase tracking-[0.25em] text-cyan-300">
            AudioSense Industrial
          </p>
          <h1 className="mt-2 text-xl font-semibold text-slate-50">Iniciar sesión</h1>
          {checkError && (
            <div
              role="alert"
              className="mt-4 rounded-md border border-rose-700 bg-rose-950/40 p-3 text-sm text-rose-100"
            >
              <p>{checkError}</p>
              <button
                type="button"
                onClick={checkSession}
                className="mt-2 rounded border border-rose-400/60 px-2 py-1 text-xs font-semibold text-rose-100 focus:outline-none focus:ring-2 focus:ring-rose-300"
              >
                Reintentar comprobación
              </button>
            </div>
          )}
          <label className="mt-4 block text-sm text-slate-200" htmlFor="login-username">
            Usuario
            <input
              id="login-username"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              required
              disabled={submitting}
              className="mt-1 w-full rounded-md border border-slate-600 bg-slate-950 px-3 py-2 text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            />
          </label>
          <label className="mt-3 block text-sm text-slate-200" htmlFor="login-password">
            Contraseña
            <input
              id="login-password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
              disabled={submitting}
              className="mt-1 w-full rounded-md border border-slate-600 bg-slate-950 px-3 py-2 text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            />
          </label>
          {error && (
            <p
              role="alert"
              className="mt-3 rounded-md border border-rose-700 bg-rose-950/40 p-2 text-sm text-rose-100"
            >
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={submitting}
            className="mt-4 w-full rounded-md bg-cyan-500 px-3 py-2 font-semibold text-slate-950 hover:bg-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-200 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Iniciando sesión…" : "Entrar"}
          </button>
        </form>
      </main>
    );
  }

  return (
    <IndustrialApp
      user={user}
      onLogout={logout}
      loggingOut={loggingOut}
      logoutError={logoutError}
    />
  );
}
