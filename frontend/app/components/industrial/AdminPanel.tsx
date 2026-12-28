"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  errorMessage,
  formatDate,
  getJson,
  patchJson,
  postJson,
  ROLE_LABEL,
} from "./api";
import { can, type SessionUser } from "./logic";

type Props = {
  currentUser: SessionUser;
};

type AdminUser = {
  id: number;
  username: string;
  role: string;
  is_active: boolean;
  failed_attempts: number;
  locked_until: string | null;
};

const ROLES = ["viewer", "operator", "admin"];
const MIN_PASSWORD = 12;

export default function AdminPanel({ currentUser }: Props) {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [usersStatus, setUsersStatus] = useState<"loading" | "ready" | "error">("loading");
  const [usersError, setUsersError] = useState<string | null>(null);
  const [audit, setAudit] = useState<any[]>([]);
  const [auditStatus, setAuditStatus] = useState<"loading" | "ready" | "error">("loading");
  const [auditError, setAuditError] = useState<string | null>(null);
  const [message, setMessage] = useState<string>("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [pendingUserId, setPendingUserId] = useState<number | null>(null);
  const pendingRef = useRef<Set<number>>(new Set());
  const [newUsername, setNewUsername] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState("viewer");
  const [creating, setCreating] = useState(false);
  const creatingRef = useRef(false);
  const [passwordUserId, setPasswordUserId] = useState<number | null>(null);
  const [passwordDraft, setPasswordDraft] = useState("");
  const [passwordPending, setPasswordPending] = useState(false);
  const passwordPendingRef = useRef(false);

  const loadUsers = useCallback(async () => {
    setUsersStatus("loading");
    setUsersError(null);
    try {
      const payload = await getJson("/auth/users");
      if (!payload || !Array.isArray(payload.users)) {
        throw new Error("Respuesta de usuarios incompleta.");
      }
      setUsers(payload.users);
      setUsersStatus("ready");
    } catch (err) {
      setUsersError(errorMessage(err, "No se pudieron consultar los usuarios."));
      setUsersStatus("error");
    }
  }, []);

  const loadAudit = useCallback(async () => {
    setAuditStatus("loading");
    setAuditError(null);
    try {
      const payload = await getJson("/auth/audit", { limit: 100 });
      if (!payload || !Array.isArray(payload.events)) {
        throw new Error("Respuesta de auditoría incompleta.");
      }
      setAudit(payload.events);
      setAuditStatus("ready");
    } catch (err) {
      setAuditError(errorMessage(err, "No se pudo consultar la auditoría."));
      setAuditStatus("error");
    }
  }, []);

  useEffect(() => {
    if (!can(currentUser, "admin")) return;
    loadUsers();
    loadAudit();
  }, [currentUser, loadUsers, loadAudit]);

  if (!can(currentUser, "admin")) {
    return (
      <p role="alert" className="rounded-xl bg-rose-500/10 px-4 py-3 text-sm text-rose-100">
        Esta sección requiere permiso de administración.
      </p>
    );
  }

  const createUser = async (event: React.FormEvent) => {
    event.preventDefault();
    if (creatingRef.current) return;
    setActionError(null);
    setMessage("");
    const username = newUsername.trim();
    if (username.length < 3) {
      setActionError("El nombre de usuario debe tener al menos 3 caracteres.");
      return;
    }
    if (newPassword.length < MIN_PASSWORD) {
      setActionError(`La contraseña debe tener al menos ${MIN_PASSWORD} caracteres.`);
      return;
    }
    creatingRef.current = true;
    setCreating(true);
    try {
      const created = await postJson("/auth/users", {
        username,
        password: newPassword,
        role: newRole,
      });
      setNewUsername("");
      setNewPassword("");
      setNewRole("viewer");
      setMessage(
        `Usuario creado y confirmado por el servidor: ${created?.username || username} (id ${created?.id ?? "—"}, rol ${created?.role || newRole}).`
      );
      await Promise.all([loadUsers(), loadAudit()]);
    } catch (err) {
      setActionError(errorMessage(err, "No se pudo crear el usuario."));
    } finally {
      creatingRef.current = false;
      setCreating(false);
    }
  };

  const updateUser = async (
    user: AdminUser,
    changes: { role?: string; is_active?: boolean },
    confirmation: string
  ) => {
    if (pendingRef.current.has(user.id)) return;
    if (typeof window !== "undefined" && !window.confirm(confirmation)) return;
    pendingRef.current.add(user.id);
    setPendingUserId(user.id);
    setActionError(null);
    setMessage("");
    try {
      const updated = await patchJson(`/auth/users/${user.id}`, changes);
      const parts: string[] = [];
      const role = updated?.role || changes.role || user.role;
      const active = updated?.is_active ?? changes.is_active ?? user.is_active;
      parts.push(`rol ${ROLE_LABEL[role] || role}`);
      parts.push(active ? "activo" : "inactivo");
      let text = `Usuario ${user.username} actualizado (confirmado por el servidor): ${parts.join(", ")}.`;
      if (changes.is_active === false) {
        text += " Sus sesiones activas fueron revocadas.";
      }
      setMessage(text);
      await Promise.all([loadUsers(), loadAudit()]);
    } catch (err) {
      setActionError(errorMessage(err, "No se pudo actualizar el usuario."));
      await loadUsers();
    } finally {
      pendingRef.current.delete(user.id);
      setPendingUserId((current) => (current === user.id ? null : current));
    }
  };

  const submitPassword = async (event: React.FormEvent, user: AdminUser) => {
    event.preventDefault();
    if (passwordPendingRef.current) return;
    setActionError(null);
    setMessage("");
    if (passwordDraft.length < MIN_PASSWORD) {
      setActionError(`La contraseña debe tener al menos ${MIN_PASSWORD} caracteres.`);
      return;
    }
    if (
      typeof window !== "undefined" &&
      !window.confirm(
        `¿Cambiar la contraseña de ${user.username}? Se revocarán todas sus sesiones activas.`
      )
    ) {
      return;
    }
    passwordPendingRef.current = true;
    setPasswordPending(true);
    try {
      const result = await postJson(`/auth/users/${user.id}/password`, {
        password: passwordDraft,
      });
      if (result?.status !== "ok") {
        setActionError("Respuesta de cambio de contraseña inválida.");
        return;
      }
      setPasswordDraft("");
      setPasswordUserId(null);
      setMessage(`Contraseña actualizada para ${user.username}; se revocaron sus sesiones activas.`);
      await loadAudit();
    } catch (err) {
      setActionError(errorMessage(err, "No se pudo cambiar la contraseña."));
    } finally {
      passwordPendingRef.current = false;
      setPasswordPending(false);
    }
  };

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <h2 className="text-xl font-semibold text-cyan-200">Administración de usuarios y auditoría</h2>
        <p className="mt-1 text-xs text-slate-300">
          Sección exclusiva de administrador. Los cambios de rol, activación y contraseña se
          confirman contra el servidor; desactivar un usuario o cambiar su contraseña revoca sus
          sesiones activas.
        </p>
        {message && (
          <p role="status" className="mt-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-100">
            {message}
          </p>
        )}
        {actionError && (
          <p role="alert" className="mt-3 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
            {actionError}
          </p>
        )}
      </section>

      <section aria-label="Crear usuario" className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
        <h3 className="text-lg font-semibold text-cyan-200">Crear usuario</h3>
        <form onSubmit={createUser} className="mt-3 grid gap-3 md:grid-cols-4" aria-label="Crear usuario">
          <div>
            <label htmlFor="admin-new-username" className="mb-1 block text-[11px] uppercase tracking-wide text-slate-300">
              Usuario
            </label>
            <input
              id="admin-new-username"
              value={newUsername}
              onChange={(event) => setNewUsername(event.target.value)}
              autoComplete="off"
              minLength={3}
              maxLength={64}
              required
              disabled={creating}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            />
          </div>
          <div>
            <label htmlFor="admin-new-password" className="mb-1 block text-[11px] uppercase tracking-wide text-slate-300">
              Contraseña (mín. {MIN_PASSWORD})
            </label>
            <input
              id="admin-new-password"
              type="password"
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
              autoComplete="new-password"
              minLength={MIN_PASSWORD}
              maxLength={256}
              required
              disabled={creating}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            />
          </div>
          <div>
            <label htmlFor="admin-new-role" className="mb-1 block text-[11px] uppercase tracking-wide text-slate-300">
              Rol
            </label>
            <select
              id="admin-new-role"
              value={newRole}
              onChange={(event) => setNewRole(event.target.value)}
              disabled={creating}
              className="w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
            >
              {ROLES.map((role) => (
                <option key={role} value={role}>
                  {ROLE_LABEL[role] || role} ({role})
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={creating}
              className="w-full rounded-lg border border-cyan-500/60 bg-cyan-500/15 px-4 py-2 text-sm font-semibold text-cyan-100 hover:bg-cyan-500/25 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-50"
            >
              {creating ? "Creando…" : "Crear usuario"}
            </button>
          </div>
        </form>
      </section>

      <section aria-label="Usuarios registrados" className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-lg font-semibold text-cyan-200">Usuarios registrados</h3>
          <button
            type="button"
            onClick={loadUsers}
            disabled={usersStatus === "loading"}
            className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
          >
            {usersStatus === "loading" ? "Cargando…" : "Actualizar usuarios"}
          </button>
        </div>
        {usersError && (
          <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
            {usersError}
          </p>
        )}
        {usersStatus === "loading" && users.length === 0 && (
          <p role="status" className="mt-3 text-sm text-slate-300">Cargando usuarios…</p>
        )}
        {usersStatus === "ready" && users.length === 0 && (
          <p className="mt-3 text-sm text-slate-300">No hay usuarios registrados.</p>
        )}
        {users.length > 0 && (
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full text-left text-xs">
              <caption className="sr-only">Usuarios, rol, estado y acciones administrativas</caption>
              <thead className="text-slate-300">
                <tr>
                  <th className="px-2 py-2">Id</th>
                  <th className="px-2 py-2">Usuario</th>
                  <th className="px-2 py-2">Rol</th>
                  <th className="px-2 py-2">Estado</th>
                  <th className="px-2 py-2">Intentos fallidos</th>
                  <th className="px-2 py-2">Bloqueado hasta</th>
                  <th className="px-2 py-2">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {users.map((item) => {
                  const pending = pendingUserId === item.id || pendingRef.current.has(item.id);
                  return (
                    <tr key={item.id}>
                      <td className="px-2 py-2 text-slate-300">{item.id}</td>
                      <td className="px-2 py-2 font-semibold text-slate-100">{item.username}</td>
                      <td className="px-2 py-2">
                        <label className="sr-only" htmlFor={`admin-role-${item.id}`}>
                          Rol de {item.username}
                        </label>
                        <select
                          id={`admin-role-${item.id}`}
                          value={item.role}
                          disabled={pending}
                          onChange={(event) => {
                            const role = event.target.value;
                            if (role === item.role) return;
                            updateUser(
                              item,
                              { role },
                              `¿Cambiar el rol de ${item.username} a ${ROLE_LABEL[role] || role} (${role})?`
                            );
                          }}
                          className="rounded border border-slate-600 bg-slate-950 px-2 py-1 text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                        >
                          {ROLES.map((role) => (
                            <option key={role} value={role}>
                              {ROLE_LABEL[role] || role} ({role})
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-2 py-2">
                        <span
                          className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                            item.is_active
                              ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                              : "border-rose-500/40 bg-rose-500/10 text-rose-200"
                          }`}
                        >
                          {item.is_active ? "Activo" : "Inactivo"}
                        </span>
                      </td>
                      <td className="px-2 py-2 text-slate-300">{item.failed_attempts}</td>
                      <td className="px-2 py-2 text-slate-300">
                        {item.locked_until ? formatDate(item.locked_until) : "No bloqueado"}
                      </td>
                      <td className="px-2 py-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            disabled={pending}
                            onClick={() =>
                              updateUser(
                                item,
                                { is_active: !item.is_active },
                                item.is_active
                                  ? `¿Desactivar a ${item.username}? Se revocarán sus sesiones activas.`
                                  : `¿Activar a ${item.username}?`
                              )
                            }
                            className="rounded border border-slate-600 px-2 py-1 text-[11px] text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                          >
                            {item.is_active ? "Desactivar" : "Activar"}
                          </button>
                          <button
                            type="button"
                            disabled={passwordPending}
                            aria-expanded={passwordUserId === item.id}
                            onClick={() => {
                              setPasswordUserId(passwordUserId === item.id ? null : item.id);
                              setPasswordDraft("");
                              setActionError(null);
                            }}
                            className="rounded border border-slate-600 px-2 py-1 text-[11px] text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                          >
                            Cambiar contraseña
                          </button>
                          {pending && <span role="status" className="text-[11px] text-cyan-200">Guardando…</span>}
                        </div>
                        {passwordUserId === item.id && (
                          <form
                            onSubmit={(event) => submitPassword(event, item)}
                            className="mt-2 flex flex-wrap items-end gap-2"
                            aria-label={`Cambiar contraseña de ${item.username}`}
                          >
                            <label className="text-[11px] text-slate-300">
                              Nueva contraseña (mín. {MIN_PASSWORD})
                              <input
                                type="password"
                                value={passwordDraft}
                                onChange={(event) => setPasswordDraft(event.target.value)}
                                autoComplete="new-password"
                                minLength={MIN_PASSWORD}
                                maxLength={256}
                                required
                                disabled={passwordPending}
                                className="mt-1 block w-48 rounded border border-slate-600 bg-slate-950 px-2 py-1 text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                              />
                            </label>
                            <button
                              type="submit"
                              disabled={passwordPending}
                              className="rounded border border-cyan-500/60 bg-cyan-500/15 px-2 py-1 text-[11px] font-semibold text-cyan-100 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                            >
                              {passwordPending ? "Guardando…" : "Confirmar cambio"}
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setPasswordUserId(null);
                                setPasswordDraft("");
                              }}
                              disabled={passwordPending}
                              className="rounded border border-slate-600 px-2 py-1 text-[11px] text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                            >
                              Cancelar
                            </button>
                          </form>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section aria-label="Auditoría de seguridad" className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-lg font-semibold text-cyan-200">Auditoría reciente</h3>
          <button
            type="button"
            onClick={loadAudit}
            disabled={auditStatus === "loading"}
            className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 hover:border-cyan-400 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
          >
            {auditStatus === "loading" ? "Cargando…" : "Actualizar auditoría"}
          </button>
        </div>
        <p className="mt-1 text-xs text-slate-300">Últimos 100 eventos registrados por el servidor.</p>
        {auditError && (
          <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
            {auditError}
          </p>
        )}
        {auditStatus === "loading" && audit.length === 0 && (
          <p role="status" className="mt-3 text-sm text-slate-300">Cargando auditoría…</p>
        )}
        {auditStatus === "ready" && audit.length === 0 && (
          <p className="mt-3 text-sm text-slate-300">Sin eventos de auditoría registrados.</p>
        )}
        {audit.length > 0 && (
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full text-left text-xs">
              <caption className="sr-only">Eventos de auditoría de seguridad</caption>
              <thead className="text-slate-300">
                <tr>
                  <th className="px-2 py-2">Id</th>
                  <th className="px-2 py-2">Fecha</th>
                  <th className="px-2 py-2">Evento</th>
                  <th className="px-2 py-2">Actor</th>
                  <th className="px-2 py-2">IP</th>
                  <th className="px-2 py-2">Detalle</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {audit.map((item: any) => (
                  <tr key={item.id}>
                    <td className="px-2 py-2 text-slate-300">{item.id}</td>
                    <td className="px-2 py-2 text-slate-300">{formatDate(item.created_at)}</td>
                    <td className="px-2 py-2 font-mono text-cyan-200">{item.event}</td>
                    <td className="px-2 py-2 text-slate-300">{item.actor_user_id ?? "—"}</td>
                    <td className="px-2 py-2 text-slate-300">{item.ip || "—"}</td>
                    <td className="max-w-[320px] break-all px-2 py-2 font-mono text-slate-300">
                      {JSON.stringify(item.detail ?? {})}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
