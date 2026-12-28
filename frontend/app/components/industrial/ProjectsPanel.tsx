"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError,
  deleteJson,
  downloadFile,
  errorMessage,
  formatDate,
  getJson,
  LONG_REQUEST_TIMEOUT_MS,
  patchJson,
  postForm,
  postJson,
  ROLE_LABEL,
  setActiveProjectId,
} from "./api";
import {
  can,
  serializeProjectDraft,
  type SessionUser,
} from "./logic";

type ProjectSummary = {
  project_id: string;
  name: string;
  company: string;
  plant: string;
  description: string;
  environment: string;
  capture_scope?: any;
  created_at: string;
  updated_at: string;
  revision: number;
  counts?: Record<string, number>;
  active?: boolean;
  role?: string;
};

type AssetDraft = {
  asset_id: string;
  name: string;
  family: string;
  zone: string;
  x: number | string;
  y: number | string;
  width: number | string;
  height: number | string;
  description: string;
};

type SensorDraft = {
  sensor_id: string;
  asset_id: string;
  kind: string;
  sample_rate_hz: number | string;
  channels: number | string;
  bandwidth_hz: number | string;
  calibration_status: string;
  provenance: string;
};

type EditorState = {
  mode: "create" | "edit";
  project_id?: string;
  role?: string;
  revision?: number;
  created_at?: string;
  updated_at?: string;
  counts?: Record<string, number>;
  name: string;
  company: string;
  plant: string;
  description: string;
  environment: string;
  captureScopeText: string;
  assets: AssetDraft[];
  sensors: SensorDraft[];
};

type Props = {
  user: SessionUser;
  projects: ProjectSummary[];
  status: "loading" | "ready" | "error";
  error: string | null;
  activeProject: ProjectSummary | null;
  reloadProjects: () => Promise<void>;
  onDirtyChange: (dirty: boolean) => void;
};

const ENVIRONMENTS = [
  {
    id: "experimental",
    label: "Experimental",
    description:
      "Datos sintéticos o de laboratorio. No representa adquisición física de planta.",
  },
  {
    id: "physical_acquisition",
    label: "Adquisición física",
    description:
      "Captura autorizada de dispositivos asignados al proyecto. Requiere alcance de captura explícito para capturar.",
  },
];

const EMPTY_EDITOR: EditorState = {
  mode: "create",
  name: "",
  company: "",
  plant: "",
  description: "",
  environment: "experimental",
  captureScopeText: "",
  assets: [],
  sensors: [],
};

function emptyAsset(): AssetDraft {
  return {
    asset_id: "",
    name: "",
    family: "custom",
    zone: "",
    x: 0,
    y: 0,
    width: 96,
    height: 64,
    description: "",
  };
}

function emptySensor(assetId = ""): SensorDraft {
  return {
    sensor_id: "",
    asset_id: assetId,
    kind: "microphone",
    sample_rate_hz: 16000,
    channels: 1,
    bandwidth_hz: 8000,
    calibration_status: "uncalibrated",
    provenance: "unknown",
  };
}

function editorFromDetail(detail: any): EditorState {
  if (!detail || typeof detail !== "object" || !detail.project_id) {
    throw new Error("Respuesta de proyecto incompleta.");
  }
  const detailAssets = Array.isArray(detail.assets) ? detail.assets : [];
  const detailSensors = Array.isArray(detail.sensors) ? detail.sensors : [];
  return {
    mode: "edit",
    project_id: detail.project_id,
    role: detail.role,
    revision: detail.revision,
    created_at: detail.created_at,
    updated_at: detail.updated_at,
    counts: detail.counts || {},
    name: detail.name || "",
    company: detail.company || "",
    plant: detail.plant || "",
    description: detail.description || "",
    environment: detail.environment || "experimental",
    captureScopeText:
      detail.capture_scope && Object.keys(detail.capture_scope).length
        ? JSON.stringify(detail.capture_scope, null, 2)
        : "",
    assets: detailAssets.map((item: any) => ({
      asset_id: item.asset_id || "",
      name: item.name || "",
      family: item.family || "custom",
      zone: item.zone || "",
      x: item.x ?? 0,
      y: item.y ?? 0,
      width: item.width ?? 96,
      height: item.height ?? 64,
      description: item.description || "",
    })),
    sensors: detailSensors.map((item: any) => ({
      sensor_id: item.sensor_id || "",
      asset_id: item.asset_id || "",
      kind: item.kind || "microphone",
      sample_rate_hz: item.sample_rate_hz ?? 16000,
      channels: item.channels ?? 1,
      bandwidth_hz: item.bandwidth_hz ?? 8000,
      calibration_status: item.calibration_status || "uncalibrated",
      provenance: item.provenance || "unknown",
    })),
  };
}

function editorPayload(editor: EditorState): any {
  let captureScope: any = null;
  if (editor.environment === "physical_acquisition" && editor.captureScopeText.trim()) {
    captureScope = JSON.parse(editor.captureScopeText);
  }
  return {
    name: editor.name.trim(),
    company: editor.company.trim(),
    plant: editor.plant.trim(),
    description: editor.description.trim(),
    environment: editor.environment,
    capture_scope: captureScope,
    assets: editor.assets.map((item) => ({
      asset_id: String(item.asset_id).trim(),
      name: String(item.name).trim(),
      family: String(item.family || "custom").trim() || "custom",
      zone: String(item.zone || "").trim(),
      x: Number(item.x),
      y: Number(item.y),
      width: Number(item.width),
      height: Number(item.height),
      description: String(item.description || "").trim(),
    })),
    sensors: editor.sensors.map((item) => ({
      sensor_id: String(item.sensor_id).trim(),
      asset_id: String(item.asset_id).trim(),
      kind: String(item.kind).trim(),
      sample_rate_hz: Number(item.sample_rate_hz),
      channels: Number(item.channels),
      bandwidth_hz: Number(item.bandwidth_hz),
      calibration_status: String(item.calibration_status || "uncalibrated").trim() || "uncalibrated",
      provenance: String(item.provenance || "unknown"),
    })),
  };
}

function validateEditor(editor: EditorState): string[] {
  const errors: string[] = [];
  if (!editor.name.trim()) errors.push("El nombre del proyecto es obligatorio.");
  if (editor.name.trim().length > 200) errors.push("El nombre no puede superar 200 caracteres.");
  const idPattern = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
  const sensorIdPattern = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$/;
  const assetIds = new Set<string>();
  editor.assets.forEach((item, index) => {
    const id = String(item.asset_id).trim();
    if (!idPattern.test(id)) errors.push(`Activo ${index + 1}: identificador inválido (letras, números, _ o -).`);
    if (assetIds.has(id)) errors.push(`Activo ${index + 1}: identificador duplicado (${id}).`);
    assetIds.add(id);
    if (!String(item.name).trim()) errors.push(`Activo ${index + 1}: nombre obligatorio.`);
    const nums = [item.x, item.y, item.width, item.height].map(Number);
    if (nums.some((value) => !Number.isFinite(value))) {
      errors.push(`Activo ${index + 1}: coordenadas y dimensiones deben ser numéricas.`);
    } else {
      const [x, y, width, height] = nums;
      if (width <= 0 || height <= 0) errors.push(`Activo ${index + 1}: dimensiones inválidas.`);
      if (x < 0 || y < 0 || x + width > 640 || y + height > 420) {
        errors.push(`Activo ${index + 1}: fuera de los límites del plano 640×420.`);
      }
    }
  });
  const sensorIds = new Set<string>();
  editor.sensors.forEach((item, index) => {
    const id = String(item.sensor_id).trim();
    if (!sensorIdPattern.test(id)) errors.push(`Sensor ${index + 1}: identificador inválido.`);
    if (sensorIds.has(id)) errors.push(`Sensor ${index + 1}: identificador duplicado (${id}).`);
    sensorIds.add(id);
    if (!assetIds.has(String(item.asset_id).trim())) {
      errors.push(`Sensor ${index + 1}: debe pertenecer a un activo definido en el proyecto.`);
    }
    if (!String(item.kind).trim()) errors.push(`Sensor ${index + 1}: tipo obligatorio.`);
    const rate = Number(item.sample_rate_hz);
    const bandwidth = Number(item.bandwidth_hz);
    if (!Number.isFinite(rate) || rate <= 0) errors.push(`Sensor ${index + 1}: frecuencia de muestreo inválida.`);
    if (!Number.isFinite(bandwidth) || bandwidth <= 0) errors.push(`Sensor ${index + 1}: ancho de banda inválido.`);
    if (
      Number.isFinite(rate) &&
      rate > 0 &&
      Number.isFinite(bandwidth) &&
      bandwidth > 0 &&
      bandwidth > rate / 2
    ) {
      errors.push(`Sensor ${index + 1}: el ancho de banda supera Nyquist (frecuencia/2).`);
    }
    const channels = Number(item.channels);
    if (!Number.isInteger(channels) || channels < 1 || channels > 1024) {
      errors.push(`Sensor ${index + 1}: canales inválidos.`);
    }
  });
  if (editor.environment === "physical_acquisition" && editor.captureScopeText.trim()) {
    try {
      const parsed = JSON.parse(editor.captureScopeText);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        errors.push("Alcance de captura: debe ser un objeto JSON.");
      }
    } catch (_) {
      errors.push("Alcance de captura: JSON inválido.");
    }
  }
  if (editor.environment !== "physical_acquisition" && editor.captureScopeText.trim()) {
    errors.push("El alcance de captura solo se admite en entorno de adquisición física.");
  }
  return errors;
}

function environmentLabel(id: string): string {
  return ENVIRONMENTS.find((item) => item.id === id)?.label || id;
}

export default function ProjectsPanel({
  user,
  projects,
  status,
  error,
  activeProject,
  reloadProjects,
  onDirtyChange,
}: Props) {
  const canWriteGlobal = can(user, "write");
  const [editor, setEditor] = useState<EditorState | null>(null);
  const [baseline, setBaseline] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const busyRef = useRef(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [conflict, setConflict] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [importInputKey, setImportInputKey] = useState(0);
  const [legacyUserId, setLegacyUserId] = useState("");
  const [legacyRole, setLegacyRole] = useState("operator");

  const serialized = editor ? serializeProjectDraft(editor) : "";
  const isDirty = Boolean(editor) && serialized !== baseline;

  useEffect(() => {
    onDirtyChange(isDirty);
    return () => onDirtyChange(false);
  }, [isDirty, onDirtyChange]);

  useEffect(() => {
    if (!isDirty) return;
    const handler = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [isDirty]);

  const confirmDiscard = (): boolean => {
    if (!isDirty) return true;
    return window.confirm(
      "Hay cambios pendientes sin guardar. ¿Desea descartarlos y continuar?"
    );
  };

  const withBusy = async (label: string, action: () => Promise<void>) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(label);
    setActionError(null);
    try {
      await action();
    } finally {
      busyRef.current = false;
      setBusy(null);
    }
  };

  const applyEditor = (next: EditorState) => {
    setEditor(next);
    setBaseline(serializeProjectDraft(next));
    setConflict(false);
  };

  const openEditorFor = async (projectId: string) => {
    if (!confirmDiscard()) return;
    await withBusy(`loading:${projectId}`, async () => {
      try {
        const detail = await getJson(`/v3/projects/${encodeURIComponent(projectId)}`);
        applyEditor(editorFromDetail(detail));
        setMessage("");
      } catch (err) {
        setActionError(errorMessage(err, "No se pudo cargar el proyecto."));
      }
    });
  };

  const activateProject = async (project: ProjectSummary) => {
    if (!confirmDiscard()) return;
    await withBusy(`activating:${project.project_id}`, async () => {
      try {
        await postJson(`/v3/projects/${encodeURIComponent(project.project_id)}/activate`, {});
        setActiveProjectId(project.project_id);
        if (editor && editor.project_id !== project.project_id) {
          setEditor(null);
          setBaseline("");
          setConflict(false);
        }
        await reloadProjects();
        setMessage(`Proyecto activo: ${project.name} (${project.project_id}).`);
      } catch (err) {
        setActionError(errorMessage(err, "No se pudo activar el proyecto."));
      }
    });
  };

  const deactivate = async () => {
    if (!activeProject) return;
    if (!confirmDiscard()) return;
    if (!window.confirm("¿Cerrar el proyecto activo? Podrá volver a abrirlo cuando lo necesite.")) {
      return;
    }
    await withBusy("closing", async () => {
      try {
        await postJson("/v3/projects/deactivate", {});
        setActiveProjectId(null);
        if (editor?.project_id === activeProject.project_id) {
          setEditor(null);
          setBaseline("");
        }
        await reloadProjects();
        setMessage("Proyecto cerrado. No hay proyecto activo.");
      } catch (err) {
        setActionError(errorMessage(err, "No se pudo cerrar el proyecto."));
      }
    });
  };

  const duplicateProject = async (project: ProjectSummary) => {
    if (!canWriteGlobal) return;
    if (isDirty) {
      if (
        !window.confirm(
          "Los cambios pendientes sin guardar no se incluyen en la copia. ¿Duplicar la última versión guardada del proyecto?"
        )
      ) {
        return;
      }
    }
    await withBusy(`duplicating:${project.project_id}`, async () => {
      try {
        const copy = await postJson(
          `/v3/projects/${encodeURIComponent(project.project_id)}/duplicate`,
          {}
        );
        await reloadProjects();
        setMessage(
          `Proyecto duplicado y confirmado por el servidor: ${copy.name} (${copy.project_id}).`
        );
      } catch (err) {
        setActionError(errorMessage(err, "No se pudo duplicar el proyecto."));
      }
    });
  };

  const deleteProject = async (project: ProjectSummary) => {
    if (!canWriteGlobal) return;
    if (
      !window.confirm(
        `¿Eliminar definitivamente el proyecto «${project.name}» (${project.project_id})? ` +
          "Se borrarán sus activos, sensores, lecturas, capturas e informes. Esta acción no se puede deshacer."
      )
    ) {
      return;
    }
    await withBusy(`deleting:${project.project_id}`, async () => {
      try {
        await deleteJson(`/v3/projects/${encodeURIComponent(project.project_id)}?confirm=true`);
        if (editor?.project_id === project.project_id) {
          setEditor(null);
          setBaseline("");
        }
        if (activeProject?.project_id === project.project_id) {
          setActiveProjectId(null);
        }
        await reloadProjects();
        setMessage(`Proyecto eliminado: ${project.project_id}.`);
      } catch (err) {
        setActionError(errorMessage(err, "No se pudo eliminar el proyecto."));
      }
    });
  };

  const exportProject = async (project: ProjectSummary) => {
    await withBusy(`exporting:${project.project_id}`, async () => {
      try {
        await downloadFile(
          `/v3/projects/${encodeURIComponent(project.project_id)}/export.aus`,
          `${project.project_id}.aus`,
          LONG_REQUEST_TIMEOUT_MS
        );
        setMessage(
          `Exportación .aus: descarga iniciada para ${project.project_id}.aus. ` +
            "La descarga iniciada no se considera una escritura local verificada; " +
            "importe el archivo en una instancia independiente o verifique su SHA-256 para confirmar la recuperación."
        );
      } catch (err) {
        setActionError(errorMessage(err, "No se pudo exportar el proyecto .aus."));
      }
    });
  };

  const assignLegacyProject = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!can(user, "admin")) return;
    const target = Number(legacyUserId);
    if (!Number.isInteger(target) || target < 1) {
      setActionError("Indique un id de usuario numérico válido para la asignación administrativa.");
      return;
    }
    if (
      !window.confirm(
        `¿Asignar explícitamente el proyecto heredado F10 al usuario ${target} con rol ${legacyRole}? ` +
          "Se registrará el evento LEGACY_PROJECT_ASSIGNED en la auditoría."
      )
    ) {
      return;
    }
    await withBusy("legacy", async () => {
      try {
        const result = await postJson("/v3/projects/legacy/assign", {
          user_id: target,
          role: legacyRole,
        });
        setLegacyUserId("");
        await reloadProjects();
        setMessage(
          `Proyecto heredado ${result.project_id} asignado explícitamente al usuario ${result.user_id} ` +
            `con rol ${result.role}; evento ${result.audit_event} registrado en auditoría.`
        );
      } catch (err) {
        setActionError(errorMessage(err, "No se pudo asignar el proyecto heredado."));
      }
    });
  };

  const importProject = async () => {
    if (!canWriteGlobal) return;
    if (!selectedFile) {
      setActionError("Seleccione un archivo .aus para importar.");
      return;
    }
    if (!selectedFile.name.toLowerCase().endsWith(".aus")) {
      setActionError("El archivo seleccionado no tiene extensión .aus.");
      return;
    }
    if (!confirmDiscard()) return;
    await withBusy("importing", async () => {
      const form = new FormData();
      form.append("file", selectedFile, selectedFile.name);
      let imported: any;
      try {
        imported = await postForm("/v3/projects/import", form);
      } catch (err) {
        setActionError(errorMessage(err, "No se pudo importar el archivo .aus."));
        await reloadProjects();
        return;
      }
      // La importación ya está persistida de forma atómica: no se repite si falla la activación.
      applyEditor(editorFromDetail(imported));
      setSelectedFile(null);
      setImportInputKey((value) => value + 1);
      await reloadProjects();
      setMessage(
        `Importación .aus validada, importada y persistida en PostgreSQL: ${imported.name} (${imported.project_id}), ` +
          `${imported.counts?.readings ?? 0} lecturas.`
      );
      try {
        await postJson(`/v3/projects/${encodeURIComponent(imported.project_id)}/activate`, {});
        setActiveProjectId(imported.project_id);
        await reloadProjects();
        setMessage(
          `Importación .aus validada, persistida y activada: ${imported.name} (${imported.project_id}), ` +
            `${imported.counts?.readings ?? 0} lecturas.`
        );
      } catch (err) {
        setActionError(
          `Proyecto importado y persistido (${imported.project_id}), pero la activación falló: ` +
            `${errorMessage(err, "error de activación")}. Ábralo desde la lista; no es necesario importar de nuevo el .aus.`
        );
        await reloadProjects();
      }
    });
  };

  const newProject = () => {
    if (!canWriteGlobal) return;
    if (!confirmDiscard()) return;
    setActionError(null);
    setMessage("");
    setConflict(false);
    const empty = { ...EMPTY_EDITOR, assets: [], sensors: [] };
    setEditor(empty);
    setBaseline(serializeProjectDraft(empty));
  };

  const saveEditor = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!editor || !canWriteGlobal) return;
    setActionError(null);
    setMessage("");
    const errors = validateEditor(editor);
    if (errors.length > 0) {
      setActionError(errors.join(" "));
      return;
    }
    let payload: any;
    try {
      payload = editorPayload(editor);
    } catch (err) {
      setActionError(errorMessage(err, "Datos del proyecto inválidos."));
      return;
    }
    await withBusy("saving", async () => {
      if (editor.mode === "create") {
        let created: any;
        try {
          created = await postJson("/v3/projects", payload);
        } catch (err) {
          setActionError(errorMessage(err, "No se pudo crear el proyecto. El borrador se conserva."));
          return;
        }
        // Ya está persistido: pasamos a modo edición para impedir una creación duplicada.
        applyEditor(editorFromDetail(created));
        await reloadProjects();
        setMessage(
          `Proyecto creado y persistido (confirmado por el servidor): ${created.name} (${created.project_id}), ` +
            `revisión ${created.revision} · ${formatDate(created.updated_at)}.`
        );
        try {
          await postJson(`/v3/projects/${encodeURIComponent(created.project_id)}/activate`, {});
          setActiveProjectId(created.project_id);
          await reloadProjects();
          setMessage(
            `Proyecto creado, persistido y activado: ${created.name} (${created.project_id}), ` +
              `revisión ${created.revision} · ${formatDate(created.updated_at)}.`
          );
        } catch (err) {
          setActionError(
            `Proyecto creado y persistido (${created.project_id}), pero la activación falló: ` +
              `${errorMessage(err, "error de activación")}. Ábralo desde la lista; no es necesario crearlo de nuevo.`
          );
          await reloadProjects();
        }
      } else {
        try {
          const updated = await patchJson(
            `/v3/projects/${encodeURIComponent(editor.project_id || "")}`,
            { ...payload, revision: editor.revision }
          );
          applyEditor(editorFromDetail(updated));
          await reloadProjects();
          setMessage(
            `Guardado confirmado por el servidor: revisión ${updated.revision} · ` +
              `modificado ${formatDate(updated.updated_at)}.`
          );
        } catch (err) {
          if (err instanceof ApiError && err.status === 409) {
            setConflict(true);
            setActionError(
              `${errorMessage(err, "Conflicto de edición concurrente.")} Recargue el proyecto antes de guardar de nuevo; sus cambios locales no se han sobrescrito.`
            );
          } else {
            setActionError(errorMessage(err, "No se pudo guardar el proyecto. El borrador se conserva."));
          }
        }
      }
    });
  };

  const reloadEditorFromServer = async () => {
    if (!editor?.project_id) return;
    if (!confirmDiscard()) return;
    await withBusy("reloading", async () => {
      try {
        const detail = await getJson(`/v3/projects/${encodeURIComponent(editor.project_id!)}`);
        applyEditor(editorFromDetail(detail));
        setMessage("Proyecto recargado desde el servidor.");
      } catch (err) {
        setActionError(errorMessage(err, "No se pudo recargar el proyecto."));
      }
    });
  };

  const grouped = useMemo(
    () =>
      ENVIRONMENTS.map((env) => ({
        ...env,
        items: projects.filter((project) => project.environment === env.id),
      })),
    [projects]
  );

  const editorCanWrite = Boolean(
    canWriteGlobal && editor && (editor.role === "operator" || editor.role === "admin" || editor.mode === "create")
  );

  const updateAsset = (index: number, patch: Partial<AssetDraft>) => {
    if (!editor) return;
    setEditor({
      ...editor,
      assets: editor.assets.map((item, idx) => (idx === index ? { ...item, ...patch } : item)),
    });
  };

  const updateSensor = (index: number, patch: Partial<SensorDraft>) => {
    if (!editor) return;
    setEditor({
      ...editor,
      sensors: editor.sensors.map((item, idx) => (idx === index ? { ...item, ...patch } : item)),
    });
  };

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-700/70 bg-slate-900/60 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-cyan-200">Proyectos AudioSense</h2>
            <p className="text-xs text-slate-300">
              Gestión integral de proyectos independientes con autorización por proyecto,
              aislamiento en PostgreSQL y archivo nativo portable .aus.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {canWriteGlobal ? (
              <>
                <button
                  type="button"
                  onClick={newProject}
                  disabled={busy !== null}
                  className="rounded-lg border border-cyan-500/60 bg-cyan-500/15 px-3 py-2 text-sm font-semibold text-cyan-100 hover:bg-cyan-500/25 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                >
                  Nuevo proyecto
                </button>
                <button
                  type="button"
                  onClick={importProject}
                  disabled={busy !== null || !selectedFile}
                  className="rounded-lg border border-slate-600 px-3 py-2 text-sm text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                >
                  {busy === "importing" ? "Importando .aus…" : "Importar .aus seleccionado"}
                </button>
                <input
                  key={importInputKey}
                  ref={fileInputRef}
                  type="file"
                  accept=".aus,application/vnd.audiosense.aus+zip"
                  aria-label="Seleccionar archivo nativo .aus"
                  disabled={busy !== null}
                  onChange={(event) => {
                    const file = event.target.files?.[0] || null;
                    setSelectedFile(file);
                    setActionError(null);
                  }}
                  className="max-w-[220px] text-xs text-slate-300 file:mr-2 file:rounded file:border file:border-slate-600 file:bg-slate-950 file:px-2 file:py-1 file:text-slate-200"
                />
              </>
            ) : (
              <p className="text-xs text-amber-200">
                Solo lectura: su rol no permite crear, importar, editar ni eliminar proyectos.
              </p>
            )}
          </div>
        </div>

        <div className="mt-4 rounded-xl border border-slate-700 bg-slate-950/50 px-4 py-3 text-xs text-slate-200">
          {activeProject ? (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p>
                  <span className="font-semibold text-cyan-200">Proyecto activo:</span>{" "}
                  <strong>{activeProject.name}</strong> ({activeProject.project_id}) · entorno{" "}
                  {environmentLabel(activeProject.environment)} · rol{" "}
                  {ROLE_LABEL[activeProject.role || ""] || activeProject.role || "—"}
                </p>
                <p className="mt-1 text-slate-300">
                  Empresa {activeProject.company || "—"} · planta {activeProject.plant || "—"} ·
                  modificado {formatDate(activeProject.updated_at)}
                </p>
                {activeProject.environment === "physical_acquisition" && (
                  <p className="mt-1 text-amber-200">
                    Entorno de adquisición física: separado de los proyectos experimentales; la
                    captura requiere alcance autorizado.
                  </p>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {isDirty && (
                  <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 font-semibold text-amber-200">
                    Cambios pendientes sin guardar
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => openEditorFor(activeProject.project_id)}
                  disabled={busy !== null}
                  className="rounded-md border border-slate-600 px-3 py-1 text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                >
                  Editar proyecto activo
                </button>
                <button
                  type="button"
                  onClick={deactivate}
                  disabled={busy !== null}
                  className="rounded-md border border-slate-600 px-3 py-1 text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                >
                  {busy === "closing" ? "Cerrando…" : "Cerrar proyecto"}
                </button>
              </div>
            </div>
          ) : (
            <p className="text-slate-300">
              Sin proyecto activo. Cree, importe o active un proyecto para operar el resto de
              secciones.
            </p>
          )}
        </div>

        {can(user, "admin") && (
          <form
            onSubmit={assignLegacyProject}
            aria-label="Asignación administrativa del proyecto heredado"
            className="mt-4 rounded-xl border border-slate-700 bg-slate-950/40 p-4 text-xs text-slate-200"
          >
            <h3 className="text-sm font-semibold text-cyan-200">
              Recuperación autorizada del proyecto heredado F10
            </h3>
            <p className="mt-1 text-slate-300">
              Asignación administrativa explícita y auditada (LEGACY_PROJECT_ASSIGNED). Solo un
              administrador global puede asignar miembros al proyecto heredado; no se concede
              acceso a otros proyectos ni a todos los usuarios.
            </p>
            <div className="mt-3 flex flex-wrap items-end gap-2">
              <label htmlFor="legacy-user-id" className="text-[11px] uppercase tracking-wide text-slate-300">
                Id de usuario
                <input
                  id="legacy-user-id"
                  type="number"
                  min={1}
                  value={legacyUserId}
                  onChange={(event) => setLegacyUserId(event.target.value)}
                  disabled={busy !== null}
                  className="mt-1 block w-28 rounded border border-slate-600 bg-slate-950 px-2 py-1 text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                />
              </label>
              <label htmlFor="legacy-project-role" className="text-[11px] uppercase tracking-wide text-slate-300">
                Rol en el proyecto heredado
                <select
                  id="legacy-project-role"
                  value={legacyRole}
                  onChange={(event) => setLegacyRole(event.target.value)}
                  disabled={busy !== null}
                  className="mt-1 block rounded border border-slate-600 bg-slate-950 px-2 py-1 text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                >
                  <option value="viewer">Observador (viewer)</option>
                  <option value="operator">Operador (operator)</option>
                  <option value="admin">Administrador (admin)</option>
                </select>
              </label>
              <button
                type="submit"
                disabled={busy !== null}
                className="rounded-md border border-cyan-500/60 bg-cyan-500/10 px-3 py-2 text-xs font-semibold text-cyan-100 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
              >
                {busy === "legacy" ? "Asignando…" : "Asignar proyecto heredado"}
              </button>
            </div>
          </form>
        )}

        {error && (
          <div role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
            <p>{error}</p>
            <button
              type="button"
              onClick={reloadProjects}
              disabled={busy !== null}
              className="mt-2 rounded border border-rose-400/60 px-2 py-1 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-rose-300 disabled:opacity-60"
            >
              Reintentar carga de proyectos
            </button>
          </div>
        )}
        {actionError && (
          <div role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
            <p>{actionError}</p>
            {conflict && editor?.project_id && (
              <button
                type="button"
                onClick={reloadEditorFromServer}
                disabled={busy !== null}
                className="mt-2 rounded border border-rose-400/60 px-2 py-1 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-rose-300 disabled:opacity-60"
              >
                Recargar proyecto desde el servidor
              </button>
            )}
          </div>
        )}
        {message && (
          <p role="status" className="mt-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-100">
            {message}
          </p>
        )}
      </section>

      {editor && (
        <section
          aria-label={editor.mode === "create" ? "Nuevo proyecto" : `Editar proyecto ${editor.name}`}
          className="rounded-2xl border border-cyan-500/40 bg-slate-900/60 p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-lg font-semibold text-cyan-200">
                {editor.mode === "create" ? "Nuevo proyecto" : `Editar proyecto · ${editor.project_id}`}
              </h3>
              {editor.mode === "create" ? (
                <p className="text-xs text-slate-300">
                  El proyecto nuevo se crea vacío: sin activos ficticios ni lecturas inventadas.
                  Defina explícitamente sus activos y sensores.
                </p>
              ) : (
                <p className="text-xs text-slate-300">
                  Revisión {editor.revision} · creado {formatDate(editor.created_at)} · modificado{" "}
                  {formatDate(editor.updated_at)} · rol de proyecto{" "}
                  {ROLE_LABEL[editor.role || ""] || editor.role || "—"}
                  {isDirty && (
                    <span className="ml-2 rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-semibold text-amber-200">
                      Cambios pendientes sin guardar
                    </span>
                  )}
                </p>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              {editor.mode === "edit" && (
                <button
                  type="button"
                  onClick={reloadEditorFromServer}
                  disabled={busy !== null}
                  className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                >
                  Recargar del servidor
                </button>
              )}
              <button
                type="button"
                onClick={() => {
                  if (!confirmDiscard()) return;
                  setEditor(null);
                  setBaseline("");
                  setConflict(false);
                }}
                disabled={busy !== null}
                className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
              >
                Cancelar edición
              </button>
            </div>
          </div>

          <form onSubmit={saveEditor} className="mt-4 space-y-5" noValidate>
            <fieldset className="border-0" disabled={!editorCanWrite || busy !== null}>
              <legend className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-300">
                Metadatos del proyecto
              </legend>
              <div className="grid gap-3 md:grid-cols-2">
                <label className="text-xs text-slate-200" htmlFor="project-name">
                  Nombre
                  <input
                    id="project-name"
                    value={editor.name}
                    onChange={(event) => setEditor({ ...editor, name: event.target.value })}
                    maxLength={200}
                    required
                    className="mt-1 w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
                  />
                </label>
                <label className="text-xs text-slate-200" htmlFor="project-environment">
                  Entorno
                  <select
                    id="project-environment"
                    value={editor.environment}
                    disabled={
                      (editor.counts?.readings || 0) > 0 || (editor.counts?.captures || 0) > 0
                    }
                    onChange={(event) => {
                      const environment = event.target.value;
                      setEditor({
                        ...editor,
                        environment,
                        captureScopeText:
                          environment === "physical_acquisition" ? editor.captureScopeText : "",
                      });
                    }}
                    className="mt-1 w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                  >
                    {ENVIRONMENTS.map((env) => (
                      <option key={env.id} value={env.id}>
                        {env.label} ({env.id})
                      </option>
                    ))}
                  </select>
                  <span className="mt-1 block text-[11px] text-slate-300">
                    {ENVIRONMENTS.find((env) => env.id === editor.environment)?.description}
                    {(editor.counts?.readings || 0) > 0 || (editor.counts?.captures || 0) > 0
                      ? " El entorno no se puede cambiar con lecturas o capturas existentes."
                      : ""}
                  </span>
                </label>
                <label className="text-xs text-slate-200" htmlFor="project-company">
                  Empresa
                  <input
                    id="project-company"
                    value={editor.company}
                    onChange={(event) => setEditor({ ...editor, company: event.target.value })}
                    maxLength={200}
                    className="mt-1 w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
                  />
                </label>
                <label className="text-xs text-slate-200" htmlFor="project-plant">
                  Planta
                  <input
                    id="project-plant"
                    value={editor.plant}
                    onChange={(event) => setEditor({ ...editor, plant: event.target.value })}
                    maxLength={200}
                    className="mt-1 w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
                  />
                </label>
                <label className="text-xs text-slate-200 md:col-span-2" htmlFor="project-description">
                  Descripción
                  <textarea
                    id="project-description"
                    value={editor.description}
                    onChange={(event) => setEditor({ ...editor, description: event.target.value })}
                    maxLength={4000}
                    rows={3}
                    className="mt-1 w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-400"
                  />
                </label>
                {editor.environment === "physical_acquisition" && (
                  <label className="text-xs text-slate-200 md:col-span-2" htmlFor="project-capture-scope">
                    Alcance de captura autorizado (JSON opcional)
                    <textarea
                      id="project-capture-scope"
                      value={editor.captureScopeText}
                      onChange={(event) =>
                        setEditor({ ...editor, captureScopeText: event.target.value })
                      }
                      rows={4}
                      placeholder='{"company":"EMPRESA","provenance":"synthetic","devices":{"dev1":"asset1"}}'
                      className="mt-1 w-full rounded-md border border-slate-600 bg-slate-950 px-2 py-2 font-mono text-xs focus:outline-none focus:ring-2 focus:ring-cyan-400"
                    />
                    <span className="mt-1 block text-[11px] text-slate-300">
                      Formato: company, provenance (real|synthetic) y devices (dispositivo→activo).
                      No se modificable cuando el proyecto ya tiene lecturas o capturas.
                    </span>
                  </label>
                )}
              </div>
            </fieldset>

            <fieldset className="border-0" disabled={!editorCanWrite || busy !== null}>
              <legend className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-300">
                Activos ({editor.assets.length})
              </legend>
              {editor.assets.length === 0 ? (
                <p className="text-xs text-slate-300">
                  Sin activos definidos. El proyecto permanece vacío hasta que los defina.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-left text-xs">
                    <caption className="sr-only">Activos del proyecto</caption>
                    <thead className="text-slate-300">
                      <tr>
                        <th className="px-1 py-1">Id</th>
                        <th className="px-1 py-1">Nombre</th>
                        <th className="px-1 py-1">Familia</th>
                        <th className="px-1 py-1">Zona</th>
                        <th className="px-1 py-1">X</th>
                        <th className="px-1 py-1">Y</th>
                        <th className="px-1 py-1">Ancho</th>
                        <th className="px-1 py-1">Alto</th>
                        <th className="px-1 py-1">Descripción</th>
                        <th className="px-1 py-1">Acción</th>
                      </tr>
                    </thead>
                    <tbody>
                      {editor.assets.map((asset, index) => (
                        <tr key={`asset-row-${index}`} className="border-t border-slate-800">
                          <td className="px-1 py-1">
                            <input
                              aria-label={`Identificador del activo ${index + 1}`}
                              value={asset.asset_id}
                              onChange={(event) => updateAsset(index, { asset_id: event.target.value })}
                              className="w-28 rounded border border-slate-600 bg-slate-950 px-1 py-1 font-mono focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            />
                          </td>
                          <td className="px-1 py-1">
                            <input
                              aria-label={`Nombre del activo ${index + 1}`}
                              value={asset.name}
                              onChange={(event) => updateAsset(index, { name: event.target.value })}
                              className="w-36 rounded border border-slate-600 bg-slate-950 px-1 py-1 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            />
                          </td>
                          <td className="px-1 py-1">
                            <input
                              aria-label={`Familia del activo ${index + 1}`}
                              value={asset.family}
                              onChange={(event) => updateAsset(index, { family: event.target.value })}
                              className="w-24 rounded border border-slate-600 bg-slate-950 px-1 py-1 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            />
                          </td>
                          <td className="px-1 py-1">
                            <input
                              aria-label={`Zona del activo ${index + 1}`}
                              value={asset.zone}
                              onChange={(event) => updateAsset(index, { zone: event.target.value })}
                              className="w-24 rounded border border-slate-600 bg-slate-950 px-1 py-1 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            />
                          </td>
                          {(["x", "y", "width", "height"] as const).map((field) => (
                            <td key={field} className="px-1 py-1">
                              <input
                                type="number"
                                aria-label={`${field} del activo ${index + 1}`}
                                value={asset[field]}
                                onChange={(event) =>
                                  updateAsset(index, { [field]: event.target.value } as Partial<AssetDraft>)
                                }
                                className="w-16 rounded border border-slate-600 bg-slate-950 px-1 py-1 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                              />
                            </td>
                          ))}
                          <td className="px-1 py-1">
                            <input
                              aria-label={`Descripción del activo ${index + 1}`}
                              value={asset.description}
                              onChange={(event) => updateAsset(index, { description: event.target.value })}
                              className="w-32 rounded border border-slate-600 bg-slate-950 px-1 py-1 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            />
                          </td>
                          <td className="px-1 py-1">
                            <button
                              type="button"
                              onClick={() =>
                                setEditor({
                                  ...editor,
                                  assets: editor.assets.filter((_, idx) => idx !== index),
                                })
                              }
                              className="rounded border border-slate-600 px-2 py-1 text-[11px] text-rose-200 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            >
                              Quitar
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <button
                type="button"
                onClick={() => setEditor({ ...editor, assets: [...editor.assets, emptyAsset()] })}
                className="mt-2 rounded border border-slate-600 px-2 py-1 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400"
              >
                Añadir activo
              </button>
            </fieldset>

            <fieldset className="border-0" disabled={!editorCanWrite || busy !== null}>
              <legend className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-300">
                Sensores ({editor.sensors.length})
              </legend>
              {editor.sensors.length === 0 ? (
                <p className="text-xs text-slate-300">Sin sensores definidos.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-left text-xs">
                    <caption className="sr-only">Sensores del proyecto</caption>
                    <thead className="text-slate-300">
                      <tr>
                        <th className="px-1 py-1">Id</th>
                        <th className="px-1 py-1">Activo</th>
                        <th className="px-1 py-1">Tipo</th>
                        <th className="px-1 py-1">Muestreo (Hz)</th>
                        <th className="px-1 py-1">Canales</th>
                        <th className="px-1 py-1">Ancho banda (Hz)</th>
                        <th className="px-1 py-1">Calibración</th>
                        <th className="px-1 py-1">Procedencia</th>
                        <th className="px-1 py-1">Acción</th>
                      </tr>
                    </thead>
                    <tbody>
                      {editor.sensors.map((sensor, index) => (
                        <tr key={`sensor-row-${index}`} className="border-t border-slate-800">
                          <td className="px-1 py-1">
                            <input
                              aria-label={`Identificador del sensor ${index + 1}`}
                              value={sensor.sensor_id}
                              onChange={(event) => updateSensor(index, { sensor_id: event.target.value })}
                              className="w-32 rounded border border-slate-600 bg-slate-950 px-1 py-1 font-mono focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            />
                          </td>
                          <td className="px-1 py-1">
                            <select
                              aria-label={`Activo del sensor ${index + 1}`}
                              value={sensor.asset_id}
                              onChange={(event) => updateSensor(index, { asset_id: event.target.value })}
                              className="w-28 rounded border border-slate-600 bg-slate-950 px-1 py-1 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            >
                              <option value="">Seleccione activo</option>
                              {editor.assets.map((asset) => (
                                <option key={asset.asset_id} value={asset.asset_id}>
                                  {asset.asset_id || "(sin id)"}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td className="px-1 py-1">
                            <select
                              aria-label={`Tipo del sensor ${index + 1}`}
                              value={sensor.kind}
                              onChange={(event) => updateSensor(index, { kind: event.target.value })}
                              className="w-28 rounded border border-slate-600 bg-slate-950 px-1 py-1 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            >
                              <option value="microphone">Micrófono</option>
                              <option value="accelerometer">Acelerómetro</option>
                              <option value="other">Otro</option>
                            </select>
                          </td>
                          {(["sample_rate_hz", "channels", "bandwidth_hz"] as const).map((field) => (
                            <td key={field} className="px-1 py-1">
                              <input
                                type="number"
                                aria-label={`${field} del sensor ${index + 1}`}
                                value={sensor[field]}
                                onChange={(event) =>
                                  updateSensor(index, { [field]: event.target.value } as Partial<SensorDraft>)
                                }
                                className="w-20 rounded border border-slate-600 bg-slate-950 px-1 py-1 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                              />
                            </td>
                          ))}
                          <td className="px-1 py-1">
                            <input
                              aria-label={`Calibración del sensor ${index + 1}`}
                              value={sensor.calibration_status}
                              onChange={(event) =>
                                updateSensor(index, { calibration_status: event.target.value })
                              }
                              className="w-32 rounded border border-slate-600 bg-slate-950 px-1 py-1 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            />
                          </td>
                          <td className="px-1 py-1">
                            <select
                              aria-label={`Procedencia del sensor ${index + 1}`}
                              value={sensor.provenance}
                              onChange={(event) => updateSensor(index, { provenance: event.target.value })}
                              className="rounded border border-slate-600 bg-slate-950 px-1 py-1 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            >
                              <option value="unknown">Desconocida</option>
                              <option value="synthetic">Sintética</option>
                              <option value="real">Real</option>
                            </select>
                          </td>
                          <td className="px-1 py-1">
                            <button
                              type="button"
                              onClick={() =>
                                setEditor({
                                  ...editor,
                                  sensors: editor.sensors.filter((_, idx) => idx !== index),
                                })
                              }
                              className="rounded border border-slate-600 px-2 py-1 text-[11px] text-rose-200 focus:outline-none focus:ring-2 focus:ring-cyan-400"
                            >
                              Quitar
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <button
                type="button"
                onClick={() =>
                  setEditor({
                    ...editor,
                    sensors: [
                      ...editor.sensors,
                      emptySensor(String(editor.assets[0]?.asset_id || "")),
                    ],
                  })
                }
                disabled={editor.assets.length === 0}
                className="mt-2 rounded border border-slate-600 px-2 py-1 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-50"
              >
                Añadir sensor
              </button>
              {editor.assets.length === 0 && (
                <span className="ml-2 text-[11px] text-slate-300">
                  Añada un activo antes de definir sensores.
                </span>
              )}
            </fieldset>

            {editorCanWrite ? (
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="submit"
                  disabled={busy !== null}
                  className="rounded-lg border border-cyan-500/60 bg-cyan-500/15 px-4 py-2 text-sm font-semibold text-cyan-100 hover:bg-cyan-500/25 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                >
                  {busy === "saving"
                    ? editor.mode === "create"
                      ? "Creando y guardando…"
                      : "Guardando…"
                    : editor.mode === "create"
                    ? "Crear proyecto"
                    : "Guardar cambios"}
                </button>
                <span className="text-xs text-slate-300">
                  {isDirty
                    ? "Cambios pendientes sin guardar."
                    : "Sin cambios pendientes."}{" "}
                  El guardado solo se confirma cuando responde el servidor.
                </span>
              </div>
            ) : (
              <p className="text-xs text-amber-200">
                Solo lectura: su rol o su pertenencia al proyecto no permiten guardar cambios.
              </p>
            )}
          </form>
        </section>
      )}

      <section aria-label="Lista de proyectos" className="space-y-4">
        {status === "loading" && projects.length === 0 && (
          <p role="status" className="text-sm text-slate-300">Cargando proyectos…</p>
        )}
        {status === "ready" && projects.length === 0 && (
          <p className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5 text-sm text-slate-300">
            No hay proyectos registrados para su usuario. Cree un proyecto nuevo vacío o importe
            un archivo .aus.
          </p>
        )}
        {grouped.map((group) => (
          <div
            key={group.id}
            className="rounded-2xl border border-slate-700/60 bg-slate-900/50 p-5"
          >
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="text-lg font-semibold text-cyan-200">{group.label}</h3>
              <p className="text-xs text-slate-300">{group.description}</p>
            </div>
            {group.items.length === 0 ? (
              <p className="mt-2 text-xs text-slate-300">
                Sin proyectos en este entorno.
              </p>
            ) : (
              <ul className="mt-3 space-y-3">
                {group.items.map((project) => {
                  const itemCanEdit = Boolean(
                    canWriteGlobal && (project.role === "operator" || project.role === "admin")
                  );
                  const itemCanDelete = Boolean(itemCanEdit && project.role === "admin");
                  return (
                    <li
                      key={project.project_id}
                      className={`rounded-xl border p-4 ${
                        project.active
                          ? "border-cyan-400/70 bg-slate-950/70"
                          : "border-slate-700 bg-slate-950/40"
                      }`}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="font-semibold text-slate-100">
                            {project.name}{" "}
                            {project.active && (
                              <span className="ml-1 rounded border border-cyan-400/60 bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-100">
                                Activo
                              </span>
                            )}
                          </p>
                          <p className="text-xs text-slate-300">
                            {project.project_id} · empresa {project.company || "—"} · planta{" "}
                            {project.plant || "—"} · rol{" "}
                            {ROLE_LABEL[project.role || ""] || project.role || "—"}
                          </p>
                          {project.description && (
                            <p className="mt-1 max-w-2xl text-xs text-slate-300">
                              {project.description}
                            </p>
                          )}
                          <p className="mt-1 text-[11px] text-slate-300">
                            Modificado {formatDate(project.updated_at)} · creado{" "}
                            {formatDate(project.created_at)} · revisión {project.revision} ·{" "}
                            {project.counts?.assets ?? 0} activos ·{" "}
                            {project.counts?.sensors ?? 0} sensores ·{" "}
                            {project.counts?.readings ?? 0} lecturas ·{" "}
                            {project.counts?.reports ?? 0} informes
                          </p>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          {!project.active && (
                            <button
                              type="button"
                              onClick={() => activateProject(project)}
                              disabled={busy !== null}
                              className="rounded-md border border-cyan-500/60 px-3 py-1 text-xs font-semibold text-cyan-100 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                            >
                              {busy === `activating:${project.project_id}` ? "Activando…" : "Abrir"}
                            </button>
                          )}
                          {itemCanEdit && (
                            <button
                              type="button"
                              onClick={() => openEditorFor(project.project_id)}
                              disabled={busy !== null}
                              className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                            >
                              {busy === `loading:${project.project_id}` ? "Cargando…" : "Editar"}
                            </button>
                          )}
                          {canWriteGlobal && (
                            <button
                              type="button"
                              onClick={() => duplicateProject(project)}
                              disabled={busy !== null}
                              className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                            >
                              {busy === `duplicating:${project.project_id}` ? "Duplicando…" : "Duplicar"}
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => exportProject(project)}
                            disabled={busy !== null}
                            className="rounded-md border border-slate-600 px-3 py-1 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-cyan-400 disabled:opacity-60"
                          >
                            {busy === `exporting:${project.project_id}`
                              ? "Exportando…"
                              : "Exportar .aus"}
                          </button>
                          {itemCanDelete && (
                            <button
                              type="button"
                              onClick={() => deleteProject(project)}
                              disabled={busy !== null}
                              className="rounded-md border border-rose-500/50 px-3 py-1 text-xs text-rose-200 focus:outline-none focus:ring-2 focus:ring-rose-300 disabled:opacity-60"
                            >
                              {busy === `deleting:${project.project_id}` ? "Eliminando…" : "Eliminar"}
                            </button>
                          )}
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        ))}
      </section>
    </div>
  );
}
