# F13 — Plan de ejecución de la validación algorítmica independiente

| Campo | Valor |
|---|---|
| Fase | F13 — Validación algorítmica independiente (línea comercial) |
| Estado | F13.0 prerregistrado; **F13.1 no iniciada** |
| Fecha | 2026-12-07 |
| Referencia base | `9ca5471be649de49c4091450d8147406c344b7cd` |
| Protocolo | `docs/F13_PROTOCOLO.md` |
| Matriz | `docs/F13_MATRIZ.csv` |
| Datos retenidos | `/Volumes/ADATA-1TB/audiosense/f13/retained_selection.json` |
| Evidencia | `/Volumes/ADATA-1TB/audiosense/f13/` y `docs/evidence/f13/` |

## 1. Principios de ejecución

1. No se modifican algoritmos, contratos ni umbrales durante F13.
2. No se usan etiquetas para ajustar nada ni se calculan métricas de detección.
3. La medición sobre el conjunto retenido es única; F13.4 repite para
   reproducibilidad, no para elegir resultados.
4. Cualquier defecto de implementación detiene la parte afectada y requiere
   autorización; no se corrige dentro de F13.
5. Todo se ejecuta en local, sin Docker, sin red externa y sin servicios
   externos; el aislamiento local de F15 no se altera.
6. La evidencia voluminosa queda fuera del repositorio y se referencia por hash.

## 2. Subfases

### F13.1 — Materialización e integridad

**Entrada:** manifiesto retenido `99b2fb76…`, 12 archivos MIMII original.

**Pasos:**

1. Extraer solo los 960 miembros del manifiesto a
   `/Volumes/ADATA-1TB/audiosense/f13/retained/` (sin re-codificar audio).
2. Calcular SHA-256 por archivo y tamaño; escribir
   `manifests/retained_files.json`.
3. Verificar que los 960 hashes no coinciden con los hashes de los 3.840 clips
   usados por F04/F06 (manifiestos F04/F06).
4. Verificar 12/12 archivos oficiales y sus sidecars.
5. Congelar `manifests/retained_manifest.json` con los 960 registros y su hash
   canónico.

**Puerta:** 960/960 hashes; 0 solapamiento por contenido; 12/12 archivos;
manifiesto congelado. Si falla, F13 se detiene.

### F13.2 — Oráculos sintéticos

**Entrada:** señales analíticas generadas por fórmulas independientes en el
arnés F13 (no `app.core.synthetic`), bloques y segmentos sintéticos.

**Pasos:**

1. Ejecutar los oráculos DSP, sincronización, Edge, estadística y
   alarmas/informes sobre datos sintéticos.
2. Registrar errores, umbrales y resultados por fila de la matriz.
3. No usar datos retenidos ni etiquetas.

**Puerta:** todos los criterios primarios de fase F13.2. Si falla un oráculo,
se corrige el arnés (no el algoritmo) y se repite; si el fallo es del
algoritmo, se detiene y se solicita autorización.

### F13.3 — Medición retenida única

**Entrada:** 960 clips verificados, código y configuración congelados en
`9ca5471`, reglas y parámetros por defecto de producción.

**Pasos:**

1. Extraer la firma de 17 features por clip (canal 0, 16 kHz, 10 s).
2. Ejecutar DSP, sincronización, alarmas, estadística, informes y exportaciones
   según la matriz.
3. Registrar métricas, errores, hashes y tiempos; no usar etiquetas para
   rendimiento.
4. Ejecutar una sola vez; no ajustar nada después.

**Puerta:** todos los criterios primarios de F13.3; presupuesto ≤30 min,
≤4 GB RSS, ≤5 GB escritos.

### F13.4 — Reproducibilidad

**Pasos:**

1. Repetir F13.3 con la misma configuración y semilla.
2. Comparar hashes de salidas deterministas y métricas; reportar ambas
   ejecuciones.
3. Verificar `git diff` de los módulos de algoritmo: 0 cambios.

**Puerta:** 100 % de igualdad en salidas deterministas; semillas declaradas;
0 cambios de código.

### F13.5 — Acta

**Pasos:**

1. Completar la matriz con resultados, evidencia y clasificación.
2. Emitir `docs/ACEPTACION_F13.md` con decisión ACEPTADA o RECHAZADA.
3. Declarar limitaciones, riesgos residuales y lo no validado.
4. No afirmar detección, diagnóstico, pronóstico ni validación física.

**Puerta:** decisión fundamentada; si falla un criterio primario, F13 no se
acepta.

## 3. Presupuesto y recursos

| Recurso | Límite |
|---|---|
| Tiempo de pared F13.3 | ≤30 min |
| Memoria pico | ≤4 GB RSS |
| Escritura en disco | ≤5 GB |
| GPU | No |
| Red externa | No |
| Contenedores | No |
| Plataforma | macOS ARM64 nativo |

Si se excede el presupuesto, se registra y se detiene; no se amplía el alcance
sin autorización.

## 4. Evidencia y trazabilidad

| Evidencia | Ruta |
|---|---|
| Selección retenida | `docs/evidence/f13/retained_selection_summary.json`; manifiesto en ADATA |
| Integridad de archivos | `docs/evidence/f13/dataset_integrity.json` |
| Congelamiento F13.0 | `docs/evidence/f13/f13_0_freeze.json` |
| F13.1 | `docs/evidence/f13/f13_1_selection.json`; `manifests/retained_files.json` |
| F13.2 | `docs/evidence/f13/f13_2_*.json` |
| F13.3 | `docs/evidence/f13/f13_3_*.json` |
| F13.4 | `docs/evidence/f13/f13_4_repro.json` |
| F13.5 | `docs/ACEPTACION_F13.md` |

Cada resultado declara: commit, configuración, dataset, comando, hash de salida,
métrica, criterio y resultado.

## 5. Condiciones de parada

- Solapamiento de contenido >0 o hash no verificado.
- Uso de MIMII DUE, MIMII DG o partición `evaluation` de F06.
- Cambio de código o de umbral tras el congelamiento.
- Falta de fuente autorizada o necesidad de literatura nueva.
- Necesidad de hardware, datos nuevos o ampliación de alcance.
- Defecto de implementación que requiera corrección.

En todos los casos se detiene, se documenta y se solicita autorización; no se
reinterpretan resultados ni se declara cumplimiento sin evidencia.

## 6. Criterio de cierre de F13.0

F13.0 se considera completo cuando el protocolo, la matriz y este plan están
congelados, el conjunto retenido está seleccionado y verificado en su cadena de
custodia, y no se ha ejecutado ningún experimento confirmatorio. El hash de
congelamiento se registra en `docs/evidence/f13/f13_0_freeze.json`.
