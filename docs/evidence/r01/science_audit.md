# R01 — Evidencia de auditoría científica y de trazabilidad (Pilar IV)

Fecha: 2026-12-07. Referencia auditada: `3e3ae8e`; correcciones R01.2 sobre `main`.
Biblioteca autorizada: `docs/scientific/`. No se incorporó literatura nueva ni se
alteraron criterios, resultados negativos o evidencias F06–F06.4.

## 1. Cobertura de trazabilidad (C-19)

Se extrajeron todos los símbolos públicos de `backend/app/core/` y se contrastaron con
`docs/scientific/TRACEABILITY.md`. Resultado inicial: 48 símbolos sin mención. Resultado
tras R01.2: **0 símbolos sin fila o declaración explícita**, mediante una tabla de
cobertura que distingue:

- métodos con fuente externa y contraste numérico;
- composiciones de métodos ya fundamentados, sin estimador nuevo;
- contratos, tipos de datos e interfaces;
- generadores sintéticos de prueba;
- heurísticas internas marcadas **No validado**.

La biblioteca contiene 55 fuentes y 55 fichas; no hay fuentes sin ficha ni fichas huérfanas.
Los tres PDF locales verifican su SHA-256 (`shasum -a 256 -c` → OK).

## 2. Independencia numérica (C-20)

`backend/tests/test_dsp_scientific_reference.py` construía los valores esperados de Welch y
STFT con `spectral.get_window_values`, función del módulo evaluado. Corrección: ambas
pruebas usan ahora la fórmula Hann publicada, inline. La función sigue verificándose por
separado contra la misma fórmula. Las 9 pruebas científicas pasan.

Contrastes independientes conservados: DFT directa, Parseval, Welch directo, Butterworth
analítico prewarped, envolvente AM, asimetría/curtosis ajustadas y THD.

## 3. Correcciones documentales con evidencia

| Hallazgo | Corrección | Verificación |
|---|---|---|
| Welch documentado como t=-0,774597, p=0,496055; evidencia y SciPy dan t=-1,897367, p=0,107531 | Valores corregidos en `TRACEABILITY.md` y `VALIDATION_REPORT.md` | `scipy.stats.ttest_ind`, `docs/evidence/f10/f10_3_analysis.json` |
| Ruta F05 inexistente `mimii_dsp_validation.json` | Corregida a `f05_dsp_validation.json` | archivo existente |
| F10 integral documentado como 37 pruebas (36+1) | Corregido a 38 (37+1) | `docs/ACEPTACION_F10.md` |
| NIST Handbook 151 registrado solo para curtosis, citado para ANOVA/regresión/correlación/percentiles | Alcance y URL ampliados al handbook | filas de `TRACEABILITY.md` |
| Faltaban fichas de IEEE 754, RIFF/WAVE e IEC 61131-9 | Fichas añadidas | `cards/` completo |
| Dataset MIMII de F04 no registrado | Fuente y ficha `mimii_dataset` (Zenodo 3384388, CC BY-SA 4.0) | `sources.json`, `cards/mimii_dataset.md` |
| Preprint arXiv 2105.02702 citado fuera de la biblioteca | Vinculado a `mimiidue2021` | ficha actualizada |
| DOI IEEE 1241 roto en inventario F09.1 | Sustituido por enlace oficial IEEE sin DOI inventado | esquema de inventario válido |
| Butterworth 1930, Mahalanobis 1936 e ISO 16063-1 sin localizador | Estado documentado; Mahalanobis enlazado a DOI de reimpresión | fichas y `sources.json` |
| USB-IF UAC2 con URL 404 | Estado 404 y edición/año no verificados declarados | ficha y `sources.json` |

## 4. Resultados negativos y patrimonio

`git diff 3e3ae8e -- docs/F06* docs/ACEPTACION_F06.2.md docs/evidence/f06` → **0 líneas**.
F06–F06.4 conservan 0/4 y 0/5 familias, sus criterios y sus evidencias. No se reinterpretan
como detección validada.

## 5. Limitaciones declaradas (no corregidas en R01)

1. Política no unificada de bins de potencia cero en `spectral_flatness`
   (`features_advanced` excluye nulos; `dsp` usa piso épsilon). Se conserva para no alterar
   evidencias F06; requiere protocolo de revalidación.
2. `log_band_spectrogram` y el log-mel del autoencoder DCASE tienen pruebas de forma,
   finitud y banda dominante, pero no contraste numérico independiente exhaustivo.
3. Enlace USB-IF 404; edición/año sin verificar.
4. Sin validación física, metrológica ni instrumental; los niveles son digitales (dBFS),
   no dB SPL calibrados.

## 6. Conclusión

C-19 y C-20 quedan satisfechos para el núcleo auditado. Las limitaciones restantes se
declaran y no se presentan como validación. No se modificó ningún resultado experimental.
