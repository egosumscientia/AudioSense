# Fundamentos de detección de anomalías (F06)

Este documento fija los métodos, ecuaciones y supuestos de F06. Las fuentes remiten a `sources.json` y `cards/`. La detección no es diagnóstico ni pronóstico [chandola2009].

## 1. Protocolo sin fuga

| Partición | Uso permitido |
|---|---|
| `train` | Ajuste de normalización y detectores, solo con condición `normal` |
| `validation` | Selección de método, umbral y calibración; usa etiquetas de validación |
| `evaluation` | Medición final; no participa en ajuste, selección ni umbral |

La agrupación es por `dataset_id + machine_family + asset_id`: todos los clips de un activo caen en una sola partición. La evaluación usa activos no vistos en ajuste.

## 2. Firmas acústicas

Cada señal se reduce a un vector 1D de características F05: RMS logarítmico, cresta, curtosis, asimetría, cruces por cero, descriptores espectrales normalizados, potencia relativa en cinco bandas y estadísticos de envolvente. Se usa un canal explícito (canal 0). Las firmas por familia/activo/condición se resumen con media, desviación y mediana.

## 3. Línea base estadística: Mahalanobis

Para una firma normalizada `x`, media `μ` y covarianza `Σ`:

```text
D²(x) = (x-μ)^T Σ^{-1} (x-μ)
score(x) = sqrt(D²(x))
```

Se estima `Σ` con contracción de Ledoit-Wolf para que sea invertible y bien condicionada cuando la dimensión es comparable al número de muestras [ledoit2004]. El concepto de distancia es de [mahalanobis1936]. Supuestos: distribución normal aproximadamente unimodal y covarianza estable; son supuestos fuertes que se declaran y no se asumen válidos en todas las familias.

## 4. Isolation Forest

Isolation Forest aísla observaciones con particiones aleatorias; las anomalías requieren menos cortes [liu2008]. Con longitud de camino `h(x)`, promedio `E[h]` y normalización `c(n)`:

```text
s(x,n) = 2^{-E[h(x)]/c(n)}
```

Mayor `s` = más anómalo. Se ajusta solo con normales de entrenamiento. No impone una forma paramétrica, pero su rendimiento depende de la muestra, la dimensión y la proporción de anomalías.

## 5. Normalización y puntuación

Cada característica se estandariza con mediana y rango intercuartílico del entrenamiento normal:

```text
z = (x - mediana) / IQR
```

Si `IQR≤1e-12` se usa la desviación estándar si supera 1e-12 y en otro caso escala 1. Ambos detectores de `core/detection.py` devuelven `score` con dirección **mayor = más anómalo**. La salida es `model_estimate`, nunca una medición ni un diagnóstico.

## 6. Umbral calibrado

El umbral se fija solo en validación, en el cuantil empírico superior (método `higher`) de los scores de ejemplos normales correspondiente a la especificidad objetivo:

```text
τ = Q_{0.90}(scores normales de validación)
anómalo si score > τ
```

Se reporta la especificidad y sensibilidad alcanzadas en validación. No se usa `evaluation` para elegir τ. La especificidad objetivo es una decisión operativa, no una garantía industrial.

## 7. Selección de método

Se comparan Mahalanobis y Isolation Forest en validación:

1. PR-AUC como criterio primario, por su comportamiento con desbalance [saito2015].
2. ROC-AUC como desempate [fawcett2006].
3. Mahalanobis como desempate final por simplicidad.

La selección se hace por familia. La evaluación se mide una vez, después de fijar método, umbral y calibración.

## 8. Métricas

Con etiqueta 1 = anómalo:

```text
sensibilidad = TP/(TP+FN)
especificidad = TN/(TN+FP)
FPR = FP/(FP+TN)
FNR = FN/(FN+TP)
precisión = TP/(TP+FP)
F1 = 2·precisión·sensibilidad/(precisión+sensibilidad)
```

- **ROC-AUC:** probabilidad de ordenar un positivo por encima de un negativo más la mitad de la probabilidad de empate [fawcett2006].
- **PR-AUC:** etiqueta histórica de la precisión media AP en `core/evaluation.py` y `core/detection.py`. Se calcula como `Σ (Rᵢ−Rᵢ₋₁)·Pᵢ` en orden de recall creciente. Difiere del área trapezoidal. [saito2015] motiva el análisis con desbalance. La [definición de software](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html) identifica la convención implementada.
- **Brier:** error cuadrático medio de probabilidades [niculescu2005].
- **ECE:** error de calibración esperado por bins de probabilidad.
- **Incertidumbre:** bootstrap percentil 95 %, remuestreando por clase [efron1979].

## 9. Calibración de probabilidades

Se ajusta una regresión logística (Platt) sobre las puntuaciones de validación:

```text
P(anómalo | s) = 1 / (1 + exp(-(a·s + b)))
```

La calibración se mide en evaluación con Brier y ECE [niculescu2005]. Una puntuación alta no es una probabilidad hasta que se calibra, y la calibración puede degradarse fuera de la muestra. La especificación de la regresión logística sigue [hosmer2013].

## 10. Criterios pre-registrados

Antes de medir evaluación se fijaron:

| Criterio | Umbral |
|---|---|
| ROC-AUC por familia | ≥ 0,75 |
| PR-AUC por familia | ≥ 0,65 |
| Sensibilidad en punto operativo | ≥ 0,60 |
| Especificidad en punto operativo | ≥ 0,80 |
| Brier (secundario) | ≤ 0,25 |
| ECE (secundario) | ≤ 0,10 |
| Especificidad objetivo de validación | 0,90 |
| Bootstrap | 1.000 remuestras, semilla 42 |

Si una familia no cumple, no se declara detección validada para esa familia. Los intervalos de confianza se reportan aunque el punto estimado cumpla.

## 11. Detección intra-activo y generalización entre activos

La literatura MIMII/DCASE distingue dos problemas:

- **Intra-activo:** se dispone de una referencia normal del propio activo y se detectan desviaciones en ese activo. Es el ajuste habitual de MIMII, donde cada máquina/activo aporta sonidos normales [mimii2019], [dcase2020_task2].
- **Generalización entre activos:** se ajusta con activos distintos y se evalúa en un activo no visto, sin referencia normal objetivo. Es un problema de desplazamiento de dominio [dcase2021_task2], [mimiidue2021].

Un resultado intra-activo **no** demuestra generalización entre activos, ni al contrario. Las métricas deben declarar cuál de los dos protocolos se usó. F06 midió generalización entre activos y falló los criterios; F06.1 investiga las causas y evalúa una referencia normal por activo, sin declarar validación confirmatoria.

## 12. Supuestos y límites

- Una muestra por activo de evaluación limita la generalización entre activos.
- Las etiquetas MIMII son binarias de carpeta; no hay tipo, causa ni severidad.
- El desbalance y la prevalencia industrial real no se conocen.
- Los detectores se ajustan solo con normales; no se usan etiquetas anómalas de entrenamiento.
- No se declara diagnóstico, pronóstico, generalización industrial ni validación física.
