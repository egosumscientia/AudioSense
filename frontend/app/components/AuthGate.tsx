"use client";

import { useEffect, useState } from "react";
import IndustrialApp from "./industrial/IndustrialApp";
import { apiBase } from "./industrial/api";

type User = { username: string; role: string; permissions: string[] };

export default function AuthGate() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  useEffect(() => {
    fetch(`${apiBase}/auth/me`, { credentials: "include", cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error("No autenticado");
        const body = await response.json();
        setUser(body.user);
      })
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  const login = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    const response = await fetch(`${apiBase}/auth/login`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      setError(body?.detail || "No se pudo iniciar sesión");
      return;
    }
    const body = await response.json();
    setUser(body.user);
    setPassword("");
  };

  const logout = async () => {
    await fetch(`${apiBase}/auth/logout`, { method: "POST", credentials: "include" });
    setUser(null);
  };

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-950 text-slate-200">
        <p role="status">Comprobando sesión…</p>
      </main>
    );
  }

  if (!user) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-950 px-4 text-slate-100">
        <form
          onSubmit={login}
          className="w-full max-w-sm rounded-2xl border border-slate-700 bg-slate-900/70 p-6"
          aria-label="Inicio de sesión"
        >
          <p className="text-[11px] uppercase tracking-[0.25em] text-cyan-400">
            AudioSense Industrial
          </p>
          <h1 className="mt-2 text-xl font-semibold">Iniciar sesión</h1>
          <label className="mt-4 block text-sm">
            Usuario
            <input
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              required
              className="mt-1 w-full rounded-md border border-slate-600 bg-slate-950 px-3 py-2"
            />
          </label>
          <label className="mt-3 block text-sm">
            Contraseña
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
              className="mt-1 w-full rounded-md border border-slate-600 bg-slate-950 px-3 py-2"
            />
          </label>
          {error && (
            <p role="alert" className="mt-3 rounded-md border border-rose-700 bg-rose-950/40 p-2 text-sm text-rose-200">
              {error}
            </p>
          )}
          <button
            type="submit"
            className="mt-4 w-full rounded-md bg-cyan-500 px-3 py-2 font-semibold text-slate-950 hover:bg-cyan-400"
          >
            Entrar
          </button>
        </form>
      </main>
    );
  }

  return (
    <>
      <div className="flex items-center justify-between border-b border-slate-800 bg-slate-950 px-4 py-2 text-xs text-slate-300">
        <span>
          Sesión: <strong>{user.username}</strong> · rol {user.role}
        </span>
        <button
          type="button"
          onClick={logout}
          className="rounded border border-slate-600 px-2 py-1 hover:border-cyan-500/60"
        >
          Cerrar sesión
        </button>
      </div>
      <IndustrialApp />
    </>
  );
}
