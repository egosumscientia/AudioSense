# F06 — Firmas acústicas y detección de anomalías

| Campo | Valor |
|---|---|
| Estado técnico | Completado técnicamente; criterios de detección no cumplidos; aceptación no declarada |
| Fecha | 2026-12-07 |
| Línea base | `2358356` (`main`) |
| Dependencia | F05 aceptada (`docs/ACEPTACION_F05.md`) |
| Biblioteca científica | `docs/scientific/`, `DETECTION_FOUNDATIONS.md` |
| Fuera de alcance | F07 (diagnóstico), pronóstico, validación física |
| Investigación posterior | `docs/F06.1_INVESTIGACION.md`: causas y alternativa tiempo-frecuencia; no cambia la no aceptación |

## 1. Alcance

F06 construye firmas acústicas reproducibles y detecta anomalías binarias (`normal`/`anormal`) con métodos no supervisados ajustados solo con señales normales. **No diagnostica causas, tipos ni severidad**, no pronostica degradación y no declara generalización industrial.

## 2. Muestra y ampliación selectiva

La muestra F04 de 192 clips resultaba insuficiente para calibrar por familia y estimar incertidumbre. Se amplió selectivamente la extracción desde los 12 archivos MIMII ya presentes en ADATA:

- 40 clips por activo y condición de cada recurso (antes 2);
- 3.840 clips totales, 8 canales, 16 kHz, 10 s;
- mismos activos y misma separación por activo que F04;
- sin nuevas descargas.

| Partición | Activos por familia | Clips por familia | Uso |
|---|---|---|---|
| `train` | 2 | ~480 | Ajuste de detectores (solo normales) |
| `validation` | 1 | ~240 | Selección, umbral y calibración |
| `evaluation` | 1 | ~240 | Medición final; no participa en ajuste |

La ampliación no altera la evidencia F04 aceptada; los manifiestos F06 se guardan por separado en `manifests/f06/`.

## 3. Firmas acústicas

Cada clip se reduce a un vector 1D con canal 0 explícito (`SIGNATURE_VERSION = 1.0.0`):

- temporales: log-RMS, cresta, curtosis, asimetría, cruces por cero;
- espectrales: frecuencia dominante, centroide, ancho, rolloff 85 %, flatness, todos normalizados por Nyquist;
- potencia relativa en cinco bandas (0–500, 500–1.000, 1.000–2.000, 2.000–4.000, 4.000–8.000 Hz);
- envolvente: media logarítmica y coeficiente de variación.

Se generan firmas agregadas por familia/activo/condición/SNR y por familia/condición/SNR con media, desviación y mediana.

## 4. Métodos

| Método | Fundamento | Supuestos |
|---|---|---|
| Mahalanobis con covarianza Ledoit-Wolf | Distancia multivariada regularizada [mahalanobis1936], [ledoit2004] | normalidad aproximada, covarianza estable |
| Isolation Forest | Aislamiento aleatorio [liu2008] | anomalías escasas y aislables |

Se comparan por familia; la selección usa **PR-AUC de validación** (primario), ROC-AUC (desempate) y Mahalanobis (desempate final). El umbral se fija en el cuantil 90 % de las puntuaciones normales de validación (especificidad objetivo 0,90). La calibración Platt se ajusta solo en validación.

El flujo F06 **no usa** `heuristics.heuristic_reasons`: las decisiones heurísticas permanecen solo por compatibilidad del contrato anterior y siguen marcadas como no validadas. La salida nueva es `model_estimate` / `anomaly_detection`, no un diagnóstico.

## 5. Protocolo sin fuga

1. Normalización robusta y detectores: solo `train` normal.
2. Selección de método, umbral y calibración: `validation`.
3. `evaluation`: una única medición final; no se usa para ajustar ni elegir.
4. Agrupación por activo: ningún activo aparece en dos particiones.
5. Semilla 42; bootstrap 1.000 remuestras para intervalos del 95 %.

## 6. Criterios pre-registrados

Definidos antes de medir evaluación:

| Criterio | Umbral |
|---|---|
| ROC-AUC por familia | ≥ 0,75 |
| PR-AUC por familia | ≥ 0,65 |
| Sensibilidad en el punto operativo | ≥ 0,60 |
| Especificidad en el punto operativo | ≥ 0,80 |
| Brier (secundario) | ≤ 0,25 |
| ECE (secundario) | ≤ 0,10 |

Si una familia no cumple los cuatro criterios de detección, no se declara detección validada para ella.

## 7. Resultados

### 7.1 Muestra y particiones

| Elemento | Valor |
|---|---|
| Señales extraídas/importadas | 3.840 (3.840 SHA-256 y `signal_id` únicos) |
| Duración | 38.400 s (10,67 h) |
| Activos | 16 (4 por familia) |
| Condiciones | 1.920 normal / 1.920 anormal |
| SNR | 1.280 clips por cada −6, 0 y +6 dB |
| Train / validation / evaluation | 1.920 / 960 / 960 |
| Grupos por partición | 8 / 4 / 4 |
| Validación de importación | `valid: true` con `--verify-files --verify-audio` |
| Extracción de firmas | 3.840 señales en 116,0 s (canal 0); recálculo con caché 32,9 s |

### 7.2 Selección en validación

| Familia | Método seleccionado | ROC-AUC val | PR-AUC val | Umbral | Sens. val | Espec. val |
|---|---|---|---|---|---|---|
| fan | Isolation Forest | 0,376 | 0,491 | 0,538 | 0,108 | 0,908 |
| pump | Mahalanobis | 0,769 | 0,745 | 6,632 | 0,617 | 0,908 |
| slider | Mahalanobis | 0,372 | 0,420 | 5,567 | 0,042 | 0,908 |
| valve | Mahalanobis | 0,718 | 0,676 | 6,729 | 0,167 | 0,908 |

La selección usó solo validación. En fan y slider el propio conjunto de validación ya mostraba AUC inferior a 0,5, señal de que la dirección de la puntuación no se mantiene entre activos.

### 7.3 Evaluación retenida

| Familia | Método | ROC-AUC (IC 95 %) | PR-AUC (IC 95 %) | Sens. | Espec. | TP/FP/TN/FN | Brier | ECE | Detección |
|---|---|---|---|---|---|---|---|---|---|
| fan | IF | 0,318 [0,250–0,389] | 0,435 [0,389–0,489] | 0,058 | 0,975 | 7/3/117/113 | 0,240 | 0,088 | No |
| pump | Mahalanobis | 0,339 [0,271–0,412] | 0,411 [0,378–0,460] | 0,175 | 0,575 | 21/51/69/99 | 0,384 | 0,318 | No |
| slider | Mahalanobis | 0,603 [0,535–0,676] | 0,658 [0,600–0,723] | 0,200 | 0,967 | 24/4/116/96 | 0,324 | 0,186 | No |
| valve | Mahalanobis | 0,296 [0,235–0,364] | 0,378 [0,359–0,413] | 0,175 | 0,592 | 21/49/71/99 | 0,392 | 0,326 | No |

**Criterios:** 0/4 familias cumplen detección (ROC-AUC ≥ 0,75, PR-AUC ≥ 0,65, sensibilidad ≥ 0,60, especificidad ≥ 0,80). Solo fan cumple calibración secundaria (Brier ≤ 0,25 y ECE ≤ 0,10). No se declara detección validada para ninguna familia.

### 7.4 Desglose por familia y SNR

| Familia | SNR | ROC-AUC | PR-AUC | Sens. | Espec. | TP/FP/TN/FN |
|---|---|---|---|---|---|---|
| fan | −6 dB | 0,531 | 0,584 | 0,075 | 0,975 | 3/1/39/37 |
| fan | 0 dB | 0,281 | 0,460 | 0,100 | 0,975 | 4/1/39/36 |
| fan | +6 dB | 0,063 | 0,322 | 0,000 | 0,975 | 0/1/39/40 |
| pump | −6 dB | 0,430 | 0,522 | 0,100 | 1,000 | 4/0/40/36 |
| pump | 0 dB | 0,134 | 0,335 | 0,025 | 0,650 | 1/14/26/39 |
| pump | +6 dB | 0,128 | 0,338 | 0,400 | 0,075 | 16/37/3/24 |
| slider | −6 dB | 0,517 | 0,521 | 0,050 | 0,925 | 2/3/37/38 |
| slider | 0 dB | 0,657 | 0,667 | 0,100 | 0,975 | 4/1/39/36 |
| slider | +6 dB | 0,767 | 0,822 | 0,450 | 1,000 | 18/0/40/22 |
| valve | −6 dB | 0,294 | 0,412 | 0,050 | 0,950 | 2/2/38/38 |
| valve | 0 dB | 0,217 | 0,373 | 0,075 | 0,675 | 3/13/27/37 |
| valve | +6 dB | 0,138 | 0,335 | 0,400 | 0,150 | 16/34/6/24 |

No hay una combinación familia/SNR que alcance simultáneamente los cuatro criterios; el mejor punto aislado es slider +6 dB (ROC-AUC 0,767, PR-AUC 0,822), pero su sensibilidad 0,45 queda por debajo de 0,60.

### 7.5 Validación sintética

| Elemento | Valor |
|---|---|
| Señales | 300 train normal; 300 validation; 300 evaluation |
| Generadores anómalos | impulsos, resonancia amortiguada, AM, ruido de banda ancha |
| Método seleccionado | Isolation Forest |
| ROC-AUC | 0,998 [0,994–1,000] |
| PR-AUC | 0,998 |
| Sensibilidad / especificidad | 1,000 / 0,907 |
| Brier / ECE | 0,0083 / 0,0084 |

La validación sintética confirma que el pipeline, las métricas y la calibración funcionan con verdad conocida. No demuestra comportamiento en MIMII ni generalización industrial.

### 7.6 Interpretación

La caída entre validación y evaluación, y los AUC inferiores a 0,5 en varias familias, indican **desplazamiento entre activos**: el activo retenido tiene una distribución de firma distinta de los activos de ajuste. Las características globales de 10 s no son invariantes al activo. El método, el umbral y la calibración se fijaron antes de medir evaluación; no se reajustaron con sus etiquetas ni se probaron variantes sobre ella. El resultado efectivo es que **la detección cross-asset no queda validada con este banco, estas firmas y estos métodos**.

La ampliación a 3.840 clips permitió estimar intervalos bootstrap estrechos, pero no resolvió el desplazamiento de dominio: más clips del mismo activo no sustituyen activos de evaluación independientes. Esta es una limitación científica, no un defecto de ejecución.

**Pruebas:** 21 pruebas F06 aprobadas; 24 focalizadas aprobadas (F06 + independencia del núcleo).

F06.1 confirmó el desplazamiento entre activos y evaluó una alternativa tiempo-frecuencia con referencia normal del activo: 3/4 familias superan 0,75 de AUC intra-activo, pero la generalización entre activos sigue fallando y no hay activos no vistos para confirmación. La no aceptación se mantiene.

## 8. Limitaciones

- Un activo de evaluación por familia limita la generalización entre activos.
- Etiquetas binarias de carpeta; sin causa, tipo ni severidad.
- Prevalencia industrial real desconocida.
- Solo canal 0; no se usa el arreglo de 8 micrófonos.
- Sin validación física, dB SPL ni ensayos de planta.
- La calibración de probabilidades puede degradarse fuera de la muestra.
- **Resultado efectivo:** 0/4 familias cumplen detección; no se declara detección validada.
- No se declara detección general, diagnóstico ni pronóstico.

## 9. Reproducción

```bash
cd backend
export AUDIOSENSE_DATA_ROOT="<raiz-externa>"
.venv/bin/python scripts/f06_train_eval.py
```

Evidencias versionadas:

- `docs/evidence/f06/f06_dataset_summary.json`: muestra, particiones, criterios y tiempo de extracción.
- `docs/evidence/f06/f06_import_summary.json`: validación de los 3.840 clips y 12 recursos.
- `docs/evidence/f06/f06_signatures.json`: firmas agregadas por familia/activo/condición/SNR.
- `docs/evidence/f06/f06_model_selection.json`: comparación y elección en validación.
- `docs/evidence/f06/f06_evaluation_metrics.json`: métricas, intervalos y desglose por SNR.
- `docs/evidence/f06/f06_partitions.json`: asignaciones reproducibles por activo.
- `docs/evidence/f06/f06_synthetic_validation.json`: verdad conocida.
- `docs/evidence/f06/f06_run_metadata.json`: tiempos y versiones de la reejecución con caché.
- `docs/scientific/DETECTION_FOUNDATIONS.md`: ecuaciones y supuestos.

El manifiesto completo de 3.840 señales y la caché de firmas permanecen en ADATA (`manifests/f06/`, `experiments/`) y se regeneran con el script; no se incorporan al repositorio.
