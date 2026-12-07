# Aceptación de alcance — F09.7 Sincronización multisensor

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `8c4c7e1` (`main`) |
| Plan rector | v0.7.0, secciones 3.5 y 5.7 |
| Evidencia | `docs/evidence/f09_expanded/f09_7_sync.json`; `/Volumes/ADATA-1TB/audiosense/f09_expanded/evidence/` |
| Pruebas | `tests/test_f09x_sync.py`: **8/8**; suite focalizada F09: **68/68** |
| Decisión | **F09.7 aceptada en alcance software y validación numérica** |

## 1. Alcance entregado

- Remuestreo polifásico con filtro antialias para frecuencias distintas.
- Alineación de segmentos en una rejilla temporal común, con máscara de validez y unidades por canal.
- Retardo por correlación cruzada normalizada y pico parabólico, con incertidumbre empírica por segmentos.
- Estimador independiente por pendiente de fase DFT para contraste numérico.
- Deriva de reloj por regresión lineal con error estándar.
- Detección de discontinuidades, huecos y solapamientos temporales.
- Correlación de Pearson con variables operativas y valor p de Student.
- Referencias analíticas independientes: chirp, tono, tiempos con deriva conocida y variable filtrada.

## 2. Resultados

| Elemento | Resultado |
|---|---|
| Remuestreo 48→16 kHz | Pico 1000,0 Hz (error 0); RMS 0,353562 vs 0,353553 (2,45e-5) |
| Retardo por correlación | 12,3681 vs 12,37 muestras; error 0,0019 |
| Retardo por fase DFT | 12,3700 muestras; error 1,1e-10 |
| Incertidumbre por segmentos | 1,56 muestras (empírica, no CRLB) |
| Deriva | 25,000 ppm; residual 3,6e-6 ns |
| Discontinuidad | 3 muestras perdidas detectadas |
| Alineación 48/16 kHz | 6.400 muestras, 2 canales, 0 inválidas |
| Correlación con variable | r=0,9988; retardo 0,200 s; p≈0 |
| Pruebas focalizadas | 8/8; suite F09 68/68 |

## 3. Fundamento y límites

La base externa es `[smith2011sasp]`, `[smith2007filters]`, `[smith2007dft]`, `[nist_handbook151]`, `[efron1979]`, `[student1908]`, `[cohen1988]` y `[rfc5905]`, registrada en `docs/scientific/TRACEABILITY.md`. No se introducen fuentes nuevas.

Limitaciones:

1. Referencias sintéticas; no hay relojes, sensores ni redes reales.
2. El retardo de una señal periódica es ambiguo módulo su periodo; se valida con chirp y con un tono para el estimador de fase.
3. La incertidumbre es empírica por segmentos; no es una cota de Cramér-Rao.
4. No se implementan PTP, compensación de deriva en tiempo real ni fusión avanzada.
5. No se emiten diagnósticos ni detección inteligente.
6. No se atribuyen niveles C4/C5.

## 4. Decisión

F09.7 cumple sincronización, alineación, remuestreo, deriva, pérdida y correlación con variables operativas, con contraste numérico independiente y límites declarados. Se acepta y habilita F09.8.
