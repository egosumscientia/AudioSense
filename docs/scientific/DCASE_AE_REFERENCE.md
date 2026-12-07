# Referencia DCASE 2022 — autoencoder denso log-mel

Implementación de referencia para F06.4. La arquitectura y el preprocesamiento se toman del baseline oficial DCASE 2022; no se diseña una arquitectura propia.

## 1. Fuente y alcance

- Baseline oficial: `dcase2022_task2_baseline_ae` [dcase2022_baseline_ae].
- Descripción de tarea y resultados: [dcase2022_task2].
- Datos de evaluación comparativa: MIMII original (F04), solo `train`+`validation`. La evaluación previa, MIMII DG y MIMII DUE no se usan.

## 2. Preprocesamiento log-mel

Con `n_fft=1024`, `hop_length=512`, `n_mels=128`, `power=2.0`:

```text
M = melspectrogram(x, sr, n_fft, hop_length, n_mels, power)
L = (20/power) * log10(max(M, ε))          # ε = eps de coma flotante
```

Se concatenan `n_frames=5` columnas consecutivas de `L` en un vector de `128×5 = 640` dimensiones; `n_hop_frames=1` (todas las ventanas). En AudioSense se usa el canal 0 explícito, no una mezcla multicanal.

## 3. Arquitectura

```text
Input(640)
→ [Dense(128) → BatchNorm → ReLU] ×4
→ Dense(8) → BatchNorm → ReLU
→ [Dense(128) → BatchNorm → ReLU] ×4
→ Dense(640) lineal
```

Entrenamiento: Adam `lr=1e-3`, pérdida MSE, `batch_size=512`, `shuffle=True`, `validation_split=0.1`, máximo 100 épocas. F06.4 añade parada temprana (`patience=5`, restaura mejores pesos) y un presupuesto de 30 minutos, sin búsqueda de hiperparámetros.

## 4. Puntuación y umbral

Para un archivo con vectores `V`:

```text
score = mean((V - AE(V))²)
```

El baseline ajusta una distribución gamma a las puntuaciones por archivo de los normales de entrenamiento:

```text
(shape, loc, scale) = gamma.fit(scores_normales)
threshold = gamma.ppf(q=0.90, shape, loc=loc, scale=scale)
```

`score > threshold` indica anomalía. Si el ajuste gamma falla, F06.4 usa el cuantil empírico 0,90 y lo declara.

## 5. Desviaciones declaradas

1. **Canal 0 explícito** en lugar de una carga multicanal/mono implícita, para comparar con F06.3.
2. **Modelo por familia** (tipo de máquina), como el baseline; F06.3 es personalizado por activo. La comparación es de la misma partición de test, no del mismo supuesto de modelado.
3. **Parada temprana y presupuesto de 30 min** exigidos por F06.4; el baseline original usa 100 épocas sin parada temprana.
4. No se copia código del repositorio oficial; se implementa la arquitectura descrita, cuya licencia no se verificó.

## 6. Límites

La comparación no demuestra superioridad general del AE ni validación física. Un resultado favorable o desfavorable se limita a esta partición, semilla y presupuesto. No se declarará detección validada sin cumplir los criterios originales.
