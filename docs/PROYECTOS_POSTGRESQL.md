# Proyectos, RLS y migración PostgreSQL (AS-UX-02 / AS-UX-02-R)

| Campo | Valor |
|---|---|
| Motor operativo | PostgreSQL (almacenamiento operativo de proyectos) |
| Última revisión Alembic | `0004_as_ux_02_r` (sobre `0003_projects`, `0002_seed_security`, `0001_security`) |
| Fundamento | `docs/scientific/cards/pg16.md`, `iso25012.md`, `nist_fips180_4.md` |
| Credenciales | Ninguna por defecto en el repositorio; las define el operador |

## 1. Migración efectiva de la base industrial

La base industrial local `aiaudiosense` (144 lecturas, 4 activos, 8 sensores y
6 informes previos, sin `alembic_version`) se respaldó con `pg_dump` antes de
migrar y se actualizó de forma no destructiva:

```bash
cd backend
pg_dump aiaudiosense > /tmp/aiaudiosense_pre_as_ux_02_r.sql
DATABASE_URL='postgresql+psycopg:///aiaudiosense' .venv/bin/python -m alembic -c alembic.ini upgrade head
```

Resultado verificado tras la migración:

- Versión: `0004_as_ux_02_r`; 17 políticas RLS en tablas `f10_*`.
- Proyecto heredado `legacy-f10` creado para los datos previos; los datos,
  identificadores, hashes, procedencia, indicadores y metadatos quedan
  intactos mediante `UPDATE ... SET project_id='legacy-f10'` (sin reescribir
  contenidos).
- Huella de lecturas antes y después:
  `553f1be1f28965ee5b83c2d2feaee20f` (144 lecturas en ambos casos).
- Conteos preservados: 4 activos, 8 sensores, 144 lecturas, 6 informes.
- Si existía alcance de captura heredado (`f10_capture_scope`), se copia a
  `f10_projects.capture_scope` del proyecto heredado sin borrar la tabla
  legada, y su entorno pasa a `physical_acquisition` (migración 0004).
- Los datos existentes no se conceden de forma indiscriminada: el proyecto
  heredado solo se recupera mediante asignación administrativa explícita.

### Recuperación autorizada del proyecto heredado

Solo un usuario con permiso global `admin` puede realizar la asignación, que
afecta únicamente a `legacy-f10` y registra el evento encadenado
`LEGACY_PROJECT_ASSIGNED` en `auth_audit` dentro de la misma transacción
(fallo de auditoría revierte la asignación).

- API: `POST /v3/projects/legacy/assign` con `{"user_id": <id>, "role":
  "viewer|operator|admin"}`.
- Interfaz: sección Proyectos, bloque «Recuperación autorizada del proyecto
  heredado F10» visible solo para administradores globales.
- PostgreSQL: función `SECURITY DEFINER f10_assign_legacy_project`, restringida
  a `legacy-f10`, con `EXECUTE` para el rol de runtime.

## 2. Roles de base de datos y configuración segura

RLS se aplica a roles **no propietarios** y sin `BYPASSRLS`. El propietario de
las tablas (rol de migración) ejecuta Alembic; la aplicación usa un rol
distinto de runtime. Ejemplo con credenciales definidas por el operador:

```sql
-- Ejecutado por el propietario/migrador de la base
CREATE ROLE audiosense_app LOGIN PASSWORD :'password_generada_por_el_operador';
GRANT CONNECT ON DATABASE aiaudiosense TO audiosense_app;
GRANT USAGE ON SCHEMA public TO audiosense_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO audiosense_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO audiosense_app;
```

Notas:

- Usar usuario/contraseña/base propios; no reutilizar credenciales por defecto.
- El backend obtiene `DATABASE_URL` del entorno y fija por conexión
  `app.user_id` (identificador de sesión autenticada) antes de consultar.
- Las funciones `f10_current_user_id`, `f10_project_role`, `f10_is_member`,
  `f10_is_project_admin`, `f10_register_project_owner` y
  `f10_assign_legacy_project` son `SECURITY DEFINER` con `search_path=public`;
  el rol de runtime necesita `EXECUTE` (concedido en migraciones) y acceso a
  `auth_audit`/`auth_audit_head` únicamente para la auditoría de asignación
  heredada que realiza `SecurityService`.
- Las migraciones se ejecutan con el rol propietario:
  `alembic -c alembic.ini upgrade head` es idempotente hasta `0004_as_ux_02_r`.

## 3. Matriz de permisos alineada (servicio, interfaz y RLS)

| Operación | Permiso global | Rol en el proyecto | Política RLS |
|---|---|---|---|
| Listar/consultar proyecto y datos | `read` | `viewer`+ | `f10_*_select` / `f10_projects_select`: miembro |
| Crear/importar proyecto | `write` | creador pasa a `admin` | `f10_projects_insert`: propietario actual; alta inicial vía `f10_register_project_owner` |
| Editar config/activos/sensores | `write` | `operator` o `admin` | `f10_projects_update` y `f10_*_write`: `operator`/`admin` |
| Mover activos del plano (con revisión) | `write` | `operator` o `admin` | `f10_assets_write`: `operator`/`admin` |
| Informes (crear) | `write` | `operator` o `admin` | `f10_reports_write`: `operator`/`admin` |
| Gestionar miembros | `write` | `admin` del proyecto | `f10_project_members_write`: `admin` |
| Eliminar proyecto | `write` | `admin` del proyecto | `f10_projects_delete`: `admin` |
| Proyecto activo | `read` | miembro | `f10_active_projects_own`: propio miembro o `admin` (revocación) |
| Asignar proyecto heredado | `admin` | — | función restringida a `legacy-f10` + auditoría |

La interfaz muestra/deshabilita controles con los mismos permisos efectivos
(`permissions` globales y `role` del proyecto) y el servidor vuelve a validar
cada operación.

## 4. Revisiones y concurrencia

- Cada proyecto tiene una `revision` entera. Toda edición de configuración
  (`PATCH /v3/projects/{id}`) y todo movimiento del plano
  (`PATCH /v3/platform/plan/assets/{asset_id}`) exigen la `revision` esperada,
  bloquean la fila del proyecto (`FOR UPDATE` en PostgreSQL), incrementan la
  revisión y rechazan revisiones obsoletas con HTTP 409. Configuración y plano
  comparten así el mismo contador.
- La reasignación de un sensor a otro activo se rechaza si el sensor tiene
  lecturas históricas existentes.
- La captura se vincula a un proyecto explícito de entorno
  `physical_acquisition` con alcance de captura y usuario miembro con rol
  `operator` o `admin`:

```bash
export AUDIOSENSE_CAPTURE_PROJECT_ID='PRJ-...'
export AUDIOSENSE_CAPTURE_USER_ID='<id_usuario_miembro>'
export DATABASE_URL='postgresql+psycopg://USUARIO_APP:CONTRASENA@127.0.0.1:5432/BASEDEDATOS'
python -m app.industrial.capture
```

Sin esas variables la captura se rechaza explícitamente; no existe ámbito
global mutable de captura para proyectos.

## 5. Verificación focalizada

Pruebas ejecutadas contra PostgreSQL real con un rol no propietario creado
temporalmente (`SET ROLE`): administración, edición por operador, cambio de rol
a viewer, revocación de miembro/proyecto activo y borrado; además RLS directa,
concurrencia de revisiones, migración no destructiva de esquema heredado,
asignación heredada auditada y recuperación `.aus` tras reinicio.
