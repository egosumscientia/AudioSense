# F09 ampliada — Infraestructura abierta de adquisición industrial multisensor

| Campo | Valor |
|---|---|
| Estado | **Aceptada en alcance software**; F09.1–F09.8 aceptadas; R01 pendiente |
| Fecha | 2026-12-07 |
| Línea base | `09351e9` (`main`) |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.8.0, secciones 3.5, 5.7 y 5.8 |
| Línea base preservada | F09.0 (`docs/ACEPTACION_F09.0.md`) |
| Calidad | Seis pilares (`docs/PILARES_CALIDAD.md`); R01 obligatoria antes de F13 |
| Datos voluminosos | `/Volumes/ADATA-1TB/audiosense/f09_expanded/` |

## 1. Objetivo

Convertir AudioSense Edge en infraestructura abierta, extensible y verificable de adquisición industrial multisensor, independiente de fabricantes: registro y descubrimiento de dispositivos y canales, contratos diferenciados de señales, variables y eventos, adaptadores de comunicaciones e instrumentación, firmware de referencia, sincronización y validación integral con integración focalizada en F10.

## 2. Principios

1. **Evidencia antes que afirmación.** Ningún nivel C2–C5 se atribuye sin implementación o validación demostrada.
2. **Independencia de fabricante.** El registro de adaptadores es extensible; no hay ramas por marca.
3. **Solo lectura.** Modbus y OPC UA no implementan escrituras ni comandos de actuación.
4. **No duplicación.** Se reutilizan `BlockEnvelope`, `AcquisitionSource`, buffer, segmentos y recuperación de F09.0; el motor DSP no se toca.
5. **Pérdida explícita.** Toda pérdida se contabiliza; no hay descarte silencioso.
6. **Separación de validaciones.** Compatibilidad software, eléctrica, metrológica e industrial se declaran por separado.
7. **Fundamento científico externo.** Cada método nuevo se contrasta numéricamente con una referencia independiente y se registra en `docs/scientific/`.

## 3. Estructura de entrega

| Componente | Ubicación |
|---|---|
| Inventario industrial legible por software | `docs/industrial/inventory.json`, `inventory.schema.json`, `README.md` |
| Dominio y registro multisensor | `backend/app/acquisition/` |
| Adaptadores | `backend/app/acquisition/adapters/` |
| Firmware de referencia ESP32 | `firmware/esp32/` |
| Sincronización | `backend/app/acquisition/sync.py` |
| Integración F10 | `backend/app/routers/f09x.py`, panel «Dispositivos» |
| Evidencias | `docs/evidence/f09_expanded/`, `/Volumes/ADATA-1TB/audiosense/f09_expanded/` |

## 4. Niveles de compatibilidad

| Nivel | Significado | Evidencia exigida |
|---|---|---|
| C0 | Inventariado | Ficha con fabricante y modelo |
| C1 | Compatibilidad documentada | Documentación oficial de interfaz/protocolo |
| C2 | Adaptador implementado | Código del adaptador y prueba focalizada |
| C3 | Validación por simulación/emulación | Perfil simulado del protocolo o dispositivo y evidencia |
| C4 | Validación con hardware real | Captura y protocolo con equipo físico |
| C5 | Validación industrial | Ensayo en planta con trazabilidad metrológica |

Un nivel C3 no demuestra compatibilidad eléctrica, metrológica ni industrial. Un adaptador genérico de protocolo no demuestra el mapa de registros de un modelo concreto.

## 5. Condiciones de aceptación

Cada oleada exige pruebas focalizadas, evidencia versionada, documentación, aceptación explícita y commit independiente con push a `main`. La aceptación final exige demostrar las capacidades software y registrar por separado las validaciones físicas, metrológicas e industriales pendientes.

Los seis pilares de calidad de `docs/PILARES_CALIDAD.md` son obligatorios durante todas las oleadas. Tras la aceptación de F09 ampliada se ejecutará **R01 — Revisión integral de pilares** (`docs/REVISION_INTEGRAL_R01.md`), obligatoria antes de F13. R01 no se ejecuta durante las oleadas ni en la formalización de los pilares.
