# AS-VAL-03-Q · Custodia, integridad, trazabilidad y reproducibilidad de evidencias

| Campo | Estado |
|---|---|
| Tipo | Protocolo de custodia y reproducibilidad |
| Estado | **CONGELADO v1.0** por aprobación expresa del 2026-12-13; sin ejecución |
| Entregable | AS-VAL-03, punto 10 |
| Ejecución | Ninguna en esta fase |
| Evidencias generadas | Ninguna |

## 1. Principios

Toda evidencia debe ser íntegra, trazable, reproducible, accesible solo a quien corresponda y minimizada en datos personales o identificativos. La custodia es independiente de quien ejecuta la prueba. La integridad se demuestra con hash; la autenticidad, con control de acceso y cadena de custodia; la idempotencia, con claves y digests; la atomicidad, con transacciones. No se confunden estos conceptos.

## 2. Clases de evidencia

| Clase | Ejemplo | Tratamiento |
|---|---|---|
| Entrada cruda | PCM generado o capturado | Inmutable; hash; origen y semilla |
| PCM canónico | Formato declarado para comparación | Derivado; hash y regla de conversión |
| Salida intermedia | Vectores, espectros, máscaras | Derivado; hash y versión |
| Trazas y registros | Tiempos, contadores, errores | Agregado; sin datos identificativos |
| Instantánea SQL | Tablas, conteos, hashes | Snapshot; versión y hora UTC |
| Respuesta API | JSON, códigos, cabeceras | Captura; sin credenciales |
| Navegador | DOM, SVG, consola, tiempos | Captura; sin rutas ni usuario |
| Informes | CSV, PDF, digest | Archivo; hash y alcance |
| Manifiestos | Índices y hashes | Canónico; hash raíz |
| Aprobaciones | Versión, responsable, alcance | Registro append-only |

## 3. Identificadores y manifiesto

Identificador de evidencia: `AS03-<compuerta>-<caso>-<repetición>-<tipo>-<secuencia>`. No contiene nombres, rutas personales ni identificadores de host.

Cada evidencia se registra en un manifiesto JSON canónico, con claves ordenadas, UTF-8 y fin de línea LF:

| Campo | Contenido |
|---|---|
| `evidence_id` | Identificador anterior |
| `gate` | G0–G5 |
| `case` | CASO-01 a CASO-30 |
| `repetition` | Índice o `NA` |
| `type` | Clase de evidencia |
| `path` | Ruta relativa al paquete |
| `size_bytes` | Tamaño |
| `sha256` | Hash SHA-256 |
| `created_utc` | Fecha y hora UTC |
| `tool` | Herramienta y versión |
| `environment` | EXP-01 |
| `protocol_version` | Versión congelada |
| `parent_sha256` | Evidencia de la que deriva, si aplica |
| `classification` | Público, interno o restringido |
| `verdict` | Cumple, incumple, indeterminado o fuera de alcance |

El hash raíz del manifiesto se calcula sobre el manifiesto canónico. El paquete conserva el árbol de hashes y permite verificar cualquier hoja sin recalcular toda la cadena.

SHA-256 se calcula según NIST FIPS 180-4. Un cambio de un solo byte invalida la hoja y todas las hojas derivadas.

## 4. Cadena de custodia

Roles por código: ejecutor, custodio, revisor y aprobador. El ejecutor no es el custodio de la evidencia que produce. El custodio verifica hashes, registra transferencias y controla el acceso.

Cada transferencia registra: origen, destino, hora UTC, evidencia, hash, motivo, método y aceptación. El almacenamiento es de solo lectura o append-only. Las correcciones no sobrescriben: añaden una nueva versión y conservan la anterior.

Reglas:

- El primer caso divergente se conserva completo, aunque sea incómodo.
- Los resultados negativos no se eliminan.
- Una evidencia dudosa se pone en cuarentena y no se usa para aceptar.
- No se publica una evidencia sin revisión de privacidad.
- No se destruye evidencia dentro del periodo de retención.
- Un acceso se registra con rol, hora y motivo, sin credenciales.

## 5. Reproducibilidad

Se distinguen tres niveles:

| Nivel | Criterio |
|---|---|
| Bit a bit | Misma entrada, configuración y versión producen los mismos bytes y hash |
| Numérica | Diferencia dentro de N o de la tolerancia declarada |
| Estadística | Misma semilla, particiones y procedimiento reproducen el estimador dentro del IC declarado |

Una repetición que no alcanza el nivel declarado se registra como no reproducible. No se declara reproducibilidad bit a bit para un proceso estocástico ni estadística para un hash.

Paquete mínimo de reproducibilidad:

- Protocolo y versión congelada, con SHA-256.
- SHA de software y lockfiles de dependencias.
- Versiones de GNU Octave, SoX, FFmpeg, R, PostgreSQL 16, FastAPI, Next.js y Chromium.
- Comandos exactos, variables de entorno no secretas, semillas y configuración.
- Esquema y versión de base de datos; migraciones.
- Perfil anonimizado de EXP-01.
- Manifiesto de entradas y hashes esperados.
- Runbook de reejecución, sin red y sin descargas no autorizadas.
- Registro de desviaciones y de resultados negativos.

## 6. Privacidad y publicación

Se aplica una lista positiva desde la captura, también en evidencias intermedias. Solo se conserva lo necesario para el dictamen.

Prohibido publicar o conservar sin necesidad: fabricante, modelo, procesador, capacidades, serie, nombre de equipo, usuario, direcciones de red, rutas personales, metadatos de documentos, nombres originales de archivo, volcados crudos, cabeceras, capturas de escritorio con identificadores y texto libre identificativo.

Se agrega en origen, se evitan pares de cifras que permitan reconstruir la capacidad instalada y se revisa manualmente antes de conservar o difundir. La publicación se limita a códigos, métricas, unidades, incertidumbre, criterio y dictamen.

Las licencias de los bancos se respetan: un audio con licencia no comercial no se usa para explotación comercial ni se redistribuye sin autorización. La licencia y la atribución se registran junto al banco.

## 7. Retención, copia y destrucción

El periodo de retención se fija antes de la campaña, por requisito científico, contractual o de licencia. Se conservan copias íntegras con verificación periódica de hash. El almacenamiento se cifra cuando corresponde y se separa del entorno de producción.

La destrucción, si procede, se registra con fecha, alcance, autorización y método. No se destruye evidencia bajo cuarentena, retención o reclamación abierta.

## 8. Desviaciones, incidentes y retractaciones

Toda desviación se registra con: caso, evidencia, causa demostrada, impacto, alcance, medida adoptada y autorización. Un incidente de integridad detiene la compuerta afectada.

Una corrección solo procede después de demostrar la causa, autorizar el cambio mínimo y emitir nueva versión. No se corrigen evidencias en silencio ni se reemplaza un resultado negativo por uno favorable. Si una conclusión publicada deja de sostenerse, se emite una retractación que conserva el original y explica el cambio.

## 9. Congelación

La aprobación expresa produce un registro de congelación con: versión, SHA-256 de cada archivo de AS-VAL-03, fecha UTC, aprobador, alcance, excepciones y claves habilitadas.

Después de la congelación:

- Cambiar una tolerancia exige nueva versión y nueva aprobación.
- Añadir un caso confirmatorio después de ver el test está prohibido.
- Cambiar el SHA de software invalida la evidencia anterior.
- Una ampliación de alcance detiene la fase.

## 10. Estado

Protocolo de custodia diseñado, no ejecutado. No se generaron evidencias, no se calcularon hashes de campaña y no se emitió dictamen. No se realizó commit ni push.
