# Formato nativo AudioSense `.aus` (versión 1)

| Campo | Valor |
|---|---|
| Identificador | `audiosense-aus` |
| Versión de formato | `1` |
| Tipo de archivo | Contenedor ZIP portable (`.aus`) |
| Implementación | `backend/app/projects/aus.py` |
| Fundamento autorizado | `pg16.md` (instantánea transaccional), `iso25012.md` (integridad y consistencia), `nist_fips180_4.md` (SHA-256) |

## 1. Alcance y límites

El archivo `.aus` es el archivo nativo portable de un proyecto; PostgreSQL sigue
siendo el almacenamiento operativo. El contenedor permite recuperar de forma
autónoma el alcance guardado (metadatos, configuración, activos, sensores,
lecturas, capturas internas autorizadas, informes y evidencias) en otra
instancia de AudioSense sin depender del servidor original.

SHA-256 verifica la integridad del contenido frente a corrupción o
modificación; **no autentica el origen** (no es una firma digital) ni demuestra
validez física o metrológica de las mediciones. No redistribuye corpus
científicos ni grabaciones externas: las lecturas que apuntan a rutas externas
(`signal_path`, p. ej. grabaciones de referencia) se exportan sin señal y se
declaran excluidas.

## 2. Estructura del contenedor

Archivo ZIP sin cifrado con entradas exactamente declaradas en el manifiesto:

| Ruta | Tipo (`kind`) | Contenido |
|---|---|---|
| `project.json` | `project_metadata` | Metadatos, entorno, alcance de captura y configuración de activos y sensores |
| `readings.jsonl` | `readings` | Una lectura JSON por línea |
| `reports.jsonl` | `reports` | Un informe JSON por línea, con su `content_sha256` |
| `captures.jsonl` | `captures` | Metadatos de captura y referencia a su PCM |
| `signals/{reading_id}.pcm` | `capture_signal` | PCM float64 little-endian de capturas internas del proyecto |
| `manifest.json` | — | Manifiesto canónico con inventario y SHA-256 de cada entrada |
| `manifest.sha256` | — | SHA-256 del manifiesto (hex + salto de línea) |

No se admiten otras rutas, entradas duplicadas, directorios, enlaces
simbólicos, cifrado, rutas absolutas ni `..`.

### 2.1 `project.json`

Claves permitidas y obligatorias: `format_version` (1), `name`, `company`,
`plant`, `description`, `environment` (`experimental` o
`physical_acquisition`), `capture_scope` y `assets`, `sensors`. `capture_scope`
solo se admite en `physical_acquisition`. No contiene identificadores de
usuario, sesiones, tokens ni credenciales.

### 2.2 `readings.jsonl`

Claves exactas: `reading_id`, `asset_id`, `sensor_id`, `recorded_at`,
`condition`, `provenance`, `signal_seed`, `signal_sha256`, `indicators`,
`acquisition_health`, `metadata`, `signal_mode`. Se preservan identificadores, hashes,
indicadores, salud de adquisición y procedencia. `metadata` se sanea: se
eliminan `signal_path` y claves sensibles; se rechazan al importar claves de
credenciales, secretos o sesiones.

### 2.3 Señales disponibles y autorizadas

Cada lectura declara `signal_mode` y se agrega en `manifest.signals`:

- `capture_pcm`: captura interna del proyecto; su PCM se incluye en
  `signals/{reading_id}.pcm` y su SHA-256 debe ser igual a `signal_sha256` de la
  lectura, al del manifiesto y al declarado en `captures.jsonl`.
- `synthetic_reconstructible`: lectura sintética reproducible por semilla y
  `scenario_id` en la instancia AudioSense (sin copiar arrays derivados).
- `excluded_external`: procede de una ruta externa (`signal_path`) y no se
  reditribuye.
- `excluded_unavailable`: señal no disponible; se conserva la lectura y sus
  hashes.

Los conteos de `manifest.signals` deben sumar el total de lecturas y su
clasificación se valida al importar.

### 2.4 `reports.jsonl`

Contiene el informe completo devuelto por el backend. Al exportar y al
importar se recalcula el SHA-256 canónico del contenido (excluyendo
`report_id`, `created_at`, `content_sha256`, `reproducible_sha256`,
`reproducibility` y `created_now`) y debe coincidir exactamente con
`content_sha256`. Se verifican referencias de alcance, sensores y evidencias.

### 2.5 `captures.jsonl`

Claves exactas: `reading_id`, `session_key`, `sequence`, `header`, `pcm_path`,
`pcm_sha256`, `pcm_size`, `pending`. `pcm_path` es
`signals/{reading_id}.pcm`; no se permiten señales huérfanas ni referencias a
lecturas inexistentes.

## 3. Manifiesto e integridad

`manifest.json` incluye `format_id`, `format_version`, `created_at`,
versiones declaradas, `source_project_id` (informativo; la importación genera
una identidad nueva única), `counts`, `files` (`path`, `kind`, `sha256`,
`size`), `signals`, `excluded`, `integrity` y `not_a_signature`.

Validación obligatoria al importar:

1. Tamaño del archivo y contenido descomprimido dentro de límites
   (`AUS_MAX_BYTES` = 64 MiB, `AUS_MAX_UNCOMPRESSED_BYTES` = 256 MiB,
   `AUS_MAX_SIGNAL_BYTES` = 32 MiB, `AUS_MAX_RECORDS` = 200 000 por defecto).
2. `manifest.sha256` coincide con el SHA-256 de los bytes de `manifest.json`.
3. El conjunto de entradas ZIP coincide exactamente con las declaradas; cada
   tamaño y SHA-256 se comprueba por streaming.
4. Validación estructural estricta (claves permitidas, versiones
   `format_id`/`format_version`, JSON sin `NaN`/`Infinity`, UTF-8, líneas
   acotadas, identificadores con formato seguro).
5. Integridad referencial: sensor→activo, lectura→activo/sensor con
   pertenencia coherente, captura→lectura y señal, informe→activos, sensores,
   lecturas de evidencia; unicidad de identificadores y hashes de informe.
6. Conteos y clasificación de señales coinciden con el contenido.

Cualquier archivo incompleto, corrupto, cifrado, incompatible o con datos no
permitidos se rechaza de forma explícita con error HTTP 400 sin crear proyecto.

## 4. Exportación, importación y transacciones

- **Exportación:** instantánea consistente en una transacción PostgreSQL con
  aislamiento `REPEATABLE READ` (ficha `pg16.md`); se genera en un archivo
  temporal en disco y se transmite por bloques, con memoria acotada. Antes de
  entregarlo se aplica exactamente la misma validación estructural, de
  integridad, referencias, límites y aceptación que la importación; si el
  archivo no sería aceptado, la exportación se rechaza explícitamente y no se
  entrega.
- **Importación:** doble pasada: validación completa previa y escritura dentro
  de una única transacción (proyecto, miembro administrador, activos, sensores,
  lecturas por lotes, capturas y PCM, informes). Cualquier fallo revierte todo
  atómicamente. La respuesta HTTP 201 confirma el proyecto persistido en
  PostgreSQL.
- **Exportación descargada:** una descarga iniciada en el navegador no se
  declara como escritura local verificada; la confirmación de recuperación se
  obtiene importando el `.aus` en una instancia independiente.
- **Autorización por proyecto:** las operaciones sobre el proyecto exigen
  pertenencia y permisos efectivos; las escrituras requieren rol operador o
  administrador del proyecto. RLS en PostgreSQL refuerza el aislamiento
  mediante `app.user_id` y las políticas `f10_*_select`/`f10_*_write`.
  El rol de base de datos de runtime debe ser distinto del propietario de las
  tablas para que RLS aplique plenamente.

## 5. Recuperación autónoma

Un `.aus` válido importado en una base independiente reconstruye el proyecto:
activos y plano 2D, sensores, históricos, comparaciones y alarmas sobre sus
lecturas, informes con sus hashes, evidencia y capturas internas con PCM
verificado. Las señales sintéticas se reconstruyen de forma determinista y las
de captura se sirven desde el PCM incluido; las señales externas excluidas se
informan como no disponibles sin inventarse datos.
