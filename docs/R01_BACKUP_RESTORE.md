# R01 — Respaldo y restauración verificados (Pilar V)

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Base de datos | PostgreSQL local `aiaudiosense` |
| Herramientas | `pg_dump`, `createdb`, `pg_restore`, `psql` |
| Evidencia voluminosa | `/Volumes/ADATA-1TB/audiosense/f09_expanded/r01/backup/` |
| Resultado | **RESTORE_COUNTS_MATCH**; base temporal eliminada |

## 1. Procedimiento ejecutado

```bash
SRC="postgresql://audiouser:audiopwd@localhost:5432/aiaudiosense"
pg_dump --format=custom --file="$BK/aiaudiosense_<fecha>.dump" "$SRC"
shasum -a 256 "$DUMP" > "$DUMP.sha256"
createdb -O audiouser aiaudiosense_r01_restore
pg_restore --no-owner --exit-on-error \
  --dbname="postgresql://audiouser:audiopwd@localhost:5432/aiaudiosense_r01_restore" "$DUMP"
# Comparación de conteos origen/destino
dropdb aiaudiosense_r01_restore
```

## 2. Resultado

| Tabla | Origen | Restaurada |
|---|---|---|
| `f10_assets` | 4 | 4 |
| `f10_readings` | 144 | 144 |
| `f10_reports` | 6 | 6 |
| `measurements` | 0 | 0 |

- SHA-256 del volcado registrado junto al archivo `.dump`.
- `f10_reports` con `content_sha256` inválido: 0.
- La base temporal se eliminó tras verificar; no se alteró la base de origen.

## 3. Política de retención y borrado

- Los datos F10 actuales son sintéticos y de demostración; no contienen información de
  planta ni datos personales.
- No existe purga automática. El borrado requiere operación explícita y, en laboratorio,
  `ALLOW_LAB_OPERATIONS=1`; las rutas de laboratorio solo eliminan `source='synthetic'`.
- Las señales voluminosas residen fuera del repositorio; el repositorio conserva
  manifiestos, huellas y referencias.
- Todo borrado de datos reales o desconocidos queda prohibido por el contrato de
  laboratorio y requiere procedimiento formal en F15.

## 4. Reproducción

El volcado y su hash están en el directorio de evidencia indicado. Para restaurar en una
base temporal deben usarse credenciales locales y `pg_restore --no-owner`; no se debe
restaurar sobre la base de origen sin respaldo previo.
