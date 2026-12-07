# Acta de aceptación F13 — Validación algorítmica independiente (alcance limitado)

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Fase | F13 (F13.0–F13.4) |
| Referencia remota | `5e30ad9` |
| Commit local de cierre | `b5613a1` (más este acto y matriz final) |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.8.0 |
| Protocolo | `docs/F13_PROTOCOLO.md` |
| Matriz preregistrada | `docs/F13_MATRIZ.csv` |
| Matriz final | `docs/F13_MATRIZ_FINAL.csv` |
| Decisión | **ACEPTADA CON ALCANCE LIMITADO Y EXCEPCIÓN METODOLÓGICA DOCUMENTADA** |

## 1. Alcance aceptado

Se acepta F13 en alcance **software y validación algorítmica**, sobre datos
previamente utilizados, con 26/26 criterios de la revalidación F13.3 y 20/20
criterios deterministas reproducidos exactamente. La aceptación **no** declara
cumplimiento científico integral, independencia confirmatoria nueva, validación
física, metrológica ni industrial.

Quedan expresamente fuera:

- detección, diagnóstico o pronóstico validados;
- F06–F06.4, cuya línea y resultados negativos se preservan;
- validación física o de campo;
- F13.5 y F14;
- cualquier afirmación de calibración metrológica.

## 2. Resultados consolidados

| Elemento | Resultado |
|---|---|
| F13.1 materialización e integridad | 960/960 hashes, 0 solapamiento por contenido, 12/12 archivos oficiales |
| F13.2 oráculos sintéticos | 27/27 primarios y 6/6 prechecks |
| F13.3 revalidación integral | **26/26 criterios**, 960 clips, REP-01..03 reales |
| Reproducibilidad determinista | **20/20 criterios exactos**; digest canónico `81829bab…` idéntico |
| F13.4 | Parcial; excepción metodológica autorizada (ver §3) |
| Matriz final | 44 filas: **43 pass, 1 partial de excepción** |
| Recursos de revalidación | 130,1 s, 254 MB RSS, 1,48 MB escritos; sin GPU/red/contenedores |

## 3. Excepción metodológica autorizada

La comprobación independiente del constructor de informes corregido no se
ejecutó porque las 960 lecturas/indicadores se calcularon en memoria y no se
persistieron; el payload conserva agregados, 960 identificadores y 16 señales,
pero no los indicadores por lectura. Reconstruirlos exigiría reprocesar los 960
clips o fabricar datos, ambos prohibidos.

Se acepta la excepción con estas condiciones:

1. Se acreditan documentalmente el contenido canónico (`a6f8262e…`), CSV
   (`5fdb9170…`) y PDF (`e81f102c…`) del informe real.
2. Se acredita la igualdad de dos construcciones dentro de la revalidación,
   **no** una segunda ejecución independiente del mismo alcance.
3. La ausencia del snapshot de lecturas queda registrada como **limitación
   experimental pendiente**; no se presenta como reproducibilidad independiente
   demostrada.
4. No se atribuye a F13 independencia confirmatoria nueva.

## 4. Limitaciones

- Datos previamente utilizados; sin nueva independencia confirmatoria.
- Mismos 16 activos/familias de F06; sin generalización entre activos.
- Grabaciones reales de referencia MIMII; no mediciones físicas de campo.
- Niveles dBFS; sin calibración metrológica ni SPL.
- SYNC-02 directo en 96 clips; retardo inyectado completo 0,195 muestras por
  borde/padding.
- F13.4 parcial por falta de snapshot de lecturas.
- Sin validación industrial, física ni de seguridad operativa.

## 5. Evidencias y hashes

| Evidencia | SHA-256 |
|---|---|
| `docs/F13_PROTOCOLO.md` | `9d47288637ab…` |
| `docs/F13_MATRIZ.csv` | `7b0dee21462e…` |
| `docs/F13_MATRIZ_FINAL.csv` | `f00f39195987…` |
| `docs/evidence/f13/f13_1_gate.json` | `4fe3089b9b4a…` |
| `docs/evidence/f13/f13_2_gate.json` | `fc5682d6ae09…` |
| `docs/evidence/f13/f13_3_revalidation_gate.json` | `fc755cf13b17…` |
| `docs/evidence/f13/f13_4_repro.json` | `785b7e018cc7…` |
| `docs/F13.3_ADENDA.md` | `93f303f7f836…` |
| `docs/F13.3_CORRECCION_REP.md` | `4c021ab6dd24…` |
| `docs/F13.3_REVALIDACION.md` | `3cd433f1f4b8…` |
| `docs/F13.4_CIERRE_ADENDA.md` | `f2ed86b0beff…` |

El protocolo, la matriz preregistrada, las adendas y todas las evidencias
históricas se preservan sin edición.

## 6. Patrimonio científico

F06–F06.4 conservan sus documentos, criterios, evidencias y resultados
negativos. F13 no reutiliza conjuntos confirmatorios agotados como nueva
independencia y no convierte monitorización o alarmas deterministas en
diagnóstico.

## 7. Decisión y autorización de avance

**F13 ACEPTADA CON ALCANCE LIMITADO Y EXCEPCIÓN METODOLÓGICA DOCUMENTADA.**
La aceptación habilita formalmente el avance a **F15 — Seguridad y preparación
comercial del software**, sin iniciar F13.5 ni F14 y sin afirmar validación
física o científica integral.

La ejecución de F15 queda sujeta a sus propios prerrequisitos. En particular, la
biblioteca autorizada solo contiene `rfc9110` y `rfc8446` para los temas de
seguridad; no contiene fuentes sobre autenticación, gestión de sesiones,
almacenamiento de credenciales, autorización o endurecimiento. Esa insuficiencia
se documenta en `docs/F15_BLOQUEO_REFERENCIAS.md` y requiere autorización antes
de implementar autenticación real.
