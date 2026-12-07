# Acta de aceptación formal — F08

| Campo | Valor |
|---|---|
| Documento | Registro único de aceptación de F08 |
| Fecha | 2026-12-07 |
| Línea base verificada | `45fff26` (`main`) |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.2.1 |
| Evidencia principal | `docs/F08_LABORATORIO_VIRTUAL.md`, `docs/evidence/f08/`, `/Volumes/ADATA-1TB/audiosense/f08/` |
| Decisión | **Aceptada técnica y científicamente en alcance software** |
| Modalidad | Validación exclusivamente software; sin hardware ni calibración física |

## 1. Alcance aceptado

Se acepta F08 — Laboratorio virtual e interfaces de adquisición: modelos de sensor (ganancia, ancho de banda causal, ruido, cuantización y saturación), fuentes sintéticas (tono, armónicos, AM, impulsos, resonancia), escenarios reproducibles con semilla, contrato `AcquisitionSource`, adquisición por bloques y alarmas deterministas rotuladas `measurement_change`.

## 2. Verificación realizada

| Elemento | Resultado |
|---|---|
| Pruebas focalizadas F08 | **10/10 aprobadas** |
| Evidencia de validación | `docs/evidence/f08/f08_validation.json` presente y coherente |
| Reproducción independiente | 5/5 escenarios regenerados con SHA-256 idéntico al evidencia |
| Resumen de validación regenerado | idéntico al registrado |
| Repetibilidad | 5/5 escenarios con misma semilla |
| Sensibilidad a semilla | 5/5 escenarios alterados con semilla distinta |
| Reconstrucción de adquisición | 5/5 exacta |
| Frecuencia dominante | error 0 Hz en los cinco escenarios (tolerancia 2 bins) |
| Armónicos y modulación | dentro de tolerancia declarada (<10 %; <1 Hz) |
| Ruido del sensor | 0,01004 observado vs 0,01 esperado (0,43 % relativo) |
| Alarmas | todas `measurement_change`; `is_diagnosis=False` |
| Aislamiento | el paquete `app/lab` no importa FastAPI, SQLAlchemy ni `app.lab.safety` |
| Datos | WAVs, manifiestos y resultados en `/Volumes/ADATA-1TB/audiosense/f08/`; no versionados |

La reproducción se ejecutó en `/Volumes/ADATA-1TB/audiosense/f08/acceptance_rerun/` con el mismo script y comparación exacta de hashes. El registro está en `docs/evidence/f08/f08_acceptance_verification.json`.

## 3. Contratos y trazabilidad

- `AcquisitionSource` permite sustituir la fuente simulada por un adaptador futuro sin hardware obligatorio.
- Cada escenario declara `provenance: synthetic`, unidades, sensor, semilla y `not_a_fault_diagnosis: true`.
- La matriz científica registra NIST SP 811, ISO 16063-1, ISO/IEC/IEEE 21451-4, Smith, Harris y Welch.
- No se modifica el núcleo DSP ni se introducen dependencias externas.

## 4. Limitaciones declaradas

1. Los sensores son modelos matemáticos no calibrados; no son instrumentos.
2. La validación es numérica y de contratos, no instrumental.
3. Los escenarios sintéticos no sustituyen grabaciones de campo ni ensayos industriales.
4. Las alarmas indican cambio medible configurable, no diagnóstico ni gravedad.
5. No se inicia F09 en este acto; su implementación se registra por separado.

## 5. Riesgos residuales

| Riesgo | Estado | Mitigación |
|---|---|---|
| Confundir simulación con medición física | Vigente | Procedencia y calibración declaradas en cada manifiesto |
| Deriva de parámetros de sensor | Vigente | Parámetros explícitos y versionados en el escenario |
| Uso de alarmas como diagnóstico | Vigente | Salida `measurement_change` e `is_diagnosis=False` |

## 6. Decisión

F08 cumple los criterios de cierre de la sección 5.2 del Plan Maestro para alcance software: escenarios cubiertos, repetibilidad demostrada, contratos documentados, interfaces extensibles y trazabilidad científica. Se declara **aceptada** y habilita F09.
