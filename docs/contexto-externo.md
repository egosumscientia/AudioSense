# Contexto externo opcional v3

Arrancar con TLS, autenticación activa, AUDIOSENSE_CONTEXT_DIR (directorio absoluto privado 0700, con cuota y retención del operador) y AUDIOSENSE_CONTEXT_SOURCES (objeto JSON de cuenta operadora dedicada a URI ma:// de origen). Omitir ambas variables y reiniciar para desactivar. No reutilizar cuentas entre orígenes.

POST /v3/platform/context recibe asset_id, observation_id único por cuenta y origen, source, observed_at ISO con zona, kind y value. state requiere texto sin unidad, speed usa rpm, active_power usa W y rms_dbfs usa dBFS digital sin interpretación SPL. El origen es una atribución del servicio autorizado. No se modifica el análisis acústico. Misma identidad y contenido devuelve el mismo acuse SHA-256. Cambio de contenido devuelve 409. GET /v3/platform/context/{observation_id} recupera el registro tras reinicio con el mismo directorio. Las respuestas privadas no deben almacenarse en cachés compartidas.
