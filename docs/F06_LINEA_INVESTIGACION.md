# F06 — Línea permanente de investigación científica

| Campo | Valor |
|---|---|
| Línea | I+D permanente de makeAutomatic |
| Estado | **F06 no aceptada**; evidencia y resultados negativos conservados |
| Alcance | Detección inteligente (F06), diagnóstico (F07) y pronóstico (F14) |
| Relación comercial | No bloquea F08–F13 ni F15 |
| Documento rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.2.0 |
| Política científica | Sección 5.6 del Plan Maestro |

## 1. Pregunta científica central

¿Cómo distinguir anomalías mecánicas de las variaciones acústicas normales de maquinaria industrial bajo diferentes condiciones operativas y ambientales?

La pregunta exige separar: (a) variación normal por activo, carga, velocidad y ambiente; (b) cambio medible de una magnitud; (c) anomalía acústica; (d) diagnóstico de causa o severidad; y (e) pronóstico. F06 aborda solo (c), sin declarar (d) ni (e).

## 2. Estado del conocimiento y antecedentes

- MIMII estableció un banco de sonidos normales/anómalos por familia y activo [mimii2019].
- DCASE 2020/2021/2022 formalizaron detección no supervisada, desplazamiento de dominio y generalización entre dominios [dcase2020_task2], [dcase2021_task2], [dcase2022_task2].
- MIMII DUE y MIMII DG aportan condiciones operativas y dominios distintos [mimiidue2021], [mimiidg2022].
- Los autoencoders log-mel son el baseline oficial, pero no garantizan generalización entre activos/dominios [dcase2022_baseline_ae].
- La detección personalizada requiere referencias normales del propio activo; la generalización entre activos o dominios es un problema distinto [chandola2009], [mimiidue2021].

## 3. Hipótesis y problemas abiertos

1. **Personalización por máquina:** una referencia normal del mismo activo reduce el desplazamiento, pero no garantiza detectar cambios nuevos.
2. **Autoencoders personalizados:** un AE ajustado por activo puede capturar la distribución normal local; falta confirmación independiente.
3. **Condicionamiento por carga/velocidad:** modelar la condición operativa como variable explícita podría separar variación normal de anomalía.
4. **Fundamentos físicos:** incorporar cinemática, armónicos, resonancias y bandas laterales puede mejorar la interpretabilidad, pero requiere calibración.
5. **Aprendizaje autosupervisado:** aprender representaciones sin etiquetas de anomalía podría mejorar la transferencia entre activos.
6. **Adaptación de dominio:** usar pocas referencias del dominio objetivo puede reducir la brecha, pero no sustituye una validación independiente.
7. **Instrumentación propia:** sensores calibrados y protocolos de campo son necesarios para validación física; no existen todavía.

## 4. Resultados completos F06–F06.4 (incluidos negativos)

| Fase | Resultado | Evidencia |
|---|---|---|
| F06 | 0/4 familias cumplen criterios de detección cross-asset; AUC 0,296–0,603 | `docs/F06_DETECCION_ANOMALIAS.md`, `docs/evidence/f06/` |
| F06.1 | Causa demostrada: desplazamiento entre activos (varianza 0,394 vs condición 0,005; dominio AUC 0,825); alternativa T-F intra-activo prometedora pero sin confirmación | `docs/F06.1_INVESTIGACION.md`, `docs/evidence/f06_1/` |
| F06.2 | Banco independiente MIMII DUE/DG: 54.432 WAV, 45 activos, 0 duplicados CRC/SHA; aceptado solo en alcance de datos | `docs/F06.2_AMPLIACION_BANCO.md`, `docs/ACEPTACION_F06.2.md` |
| F06.3 | Detector personalizado congelado; confirmación única DG: 0/5 familias; sensibilidad baja y especificidad < 0,80 en varias familias | `docs/F06.3_DETECCION_PERSONALIZADA.md`, `docs/evidence/f06_3/` |
| F06.4 | Autoencoder oficial DCASE 2022: 0/4 familias; no supera F06.3; 326 s de cómputo | `docs/F06.4_EVALUACION_AUTOENCODER_DCASE.md`, `docs/evidence/f06_4/` |

### Causas demostradas y limitaciones

- El activo/dominio explica más varianza que la condición normal/anómala.
- Las particiones tienen pocos activos de evaluación; no sustituyen instrumentación física.
- El canal 0 y las secciones no garantizan independencia física.
- Los modelos lineales y el AE no capturan toda la variabilidad operativa.
- Las referencias target few-shot son escasas.
- Los resultados negativos se conservan; no se reentrena ni se relajan criterios.

## 5. Hipótesis de investigación futura

1. Aprendizaje personalizado por máquina con referencias normales extensas y validación agrupada.
2. Autoencoders personalizados o modelos condicionados por activo, carga y velocidad.
3. Modelos generativos/autosupervisados con adaptación de dominio.
4. Firmas físicas interpretables (armónicos, bandas laterales, resonancias) con calibración.
5. Protocolos de validación prospectiva con activos y dominios no vistos.
6. Instrumentación propia: micrófonos/acelerómetros calibrados, cadena de medida y banco de ensayo.

## 6. Protocolo y criterios futuros

- Criterios cuantitativos originales sin flexibilizar: ROC-AUC ≥ 0,75; PR-AUC ≥ 0,65; sensibilidad ≥ 0,60; especificidad ≥ 0,80; incertidumbre bootstrap.
- Particiones por activo físico y dominio; evaluación confirmatoria intacta.
- Congelar modelo, parámetros y umbrales antes de una única evaluación.
- Diferenciar personalizado, entre activos y entre dominios.
- Toda nueva fase requiere fuente externa registrada, trazabilidad y validación numérica independiente (sección 5.6).

## 7. Patrimonio científico y trazabilidad

- `docs/scientific/`: bibliografía, fichas, fundamentos, trazabilidad y documentos redistribuibles con SHA-256.
- `docs/evidence/f06/`, `f06_1/`, `f06_2/`, `f06_3/`, `f06_4/`: evidencias completas, incluidas negativas.
- Datasets originales y modelos voluminosos permanecen en ADATA (`f04`, `f06_2`, `f06_3`, `f06_4`); no se duplican en Git.
- F06 no bloquea la línea comercial; su aceptación científica sigue condicionada a evidencia suficiente.

## 8. Carácter documental

Este documento no inicia experimentos, entrenamientos, descargas ni cambios algorítmicos. Registra la línea permanente de investigación y su relación con el Plan Maestro.
