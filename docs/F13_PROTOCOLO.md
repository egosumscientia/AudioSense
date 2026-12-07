# F13.0 — Apertura formal y prerregistro de la validación algorítmica independiente

| Campo | Valor |
|---|---|
| Fase | F13.0 — Apertura y prerregistro |
| Estado | **Protocolo congelado; experimentos confirmatorios no ejecutados** |
| Fecha | 2026-12-07 |
| Referencia base | `9ca5471be649de49c4091450d8147406c344b7cd` (`main`, árbol limpio) |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.8.0, §§3.2, 5.6–5.8 |
| Matriz | `docs/F13_MATRIZ.csv` |
| Plan de ejecución | `docs/F13_PLAN.md` |
| Evidencia F13.0 | `docs/evidence/f13/` y `/Volumes/ADATA-1TB/audiosense/f13/` |
| Decisión | F13 habilitada para F13.1; **F13 no aceptada** |

## 1. Objetivo

Validar de forma independiente los algoritmos y estimadores que sustentan las
capacidades **comerciales** de AudioSense —procesamiento DSP, características y
firmas, sincronización multisensor, alarmas deterministas, comparación
estadística, informes, exportaciones e integridad de adquisición— sobre señales
sintéticas de referencia y un conjunto retenido de grabaciones reales.

F13 valida **software y algoritmos**. No valida detección inteligente,
diagnóstico, pronóstico, calibración metrológica ni comportamiento industrial.
F06–F06.4 y sus resultados negativos se preservan íntegramente.

## 2. Alcance y exclusiones

### 2.1 Incluido

1. Núcleo DSP: DFT/FFT, ventanas, Welch, STFT, Butterworth, envolvente, fase y
   frecuencia instantánea, unidades dBFS.
2. Características y firmas comerciales: RMS, pico, cresta, asimetría, curtosis,
   cruces por cero, centroide, rolloff, flatness, bandas relativas, envolvente y
   vector de firma de 17 dimensiones.
3. Sincronización: remuestreo, retardo, retardo de fase, deriva, discontinuidades,
   correlación con variables y alineación.
4. Alarmas deterministas: comparación exacta valor–umbral, resultado
   `measurement_change`, ausencia de diagnóstico.
5. Estadística comercial: intervalo t, Welch, d de Cohen, bootstrap, percentiles,
   similitud coseno, suficiencia muestral.
6. Informes y exportaciones: reproducibilidad SHA-256, CSV fiel, PDF válido,
   unidades y procedencia.
7. Integridad de adquisición: CRC32/SHA-256, recuperación, idempotencia,
   contabilidad de pérdida, identidad de bloque con sesión.

### 2.2 Excluido

- F06 (detección), F07 (diagnóstico), F14 (pronóstico), F15 (seguridad).
- Modelos de detección, ROC-AUC, PR-AUC, sensibilidad, especificidad, Brier/ECE.
- Entrenamiento, ajuste de hiperparámetros o selección de umbrales con F13.
- Validación física, metrológica, instrumental o industrial.
- Hardware, micrófonos calibrados, bancos de ensayo, PLC/DAQ reales.
- Aplicaciones móviles (desarrollo suspendido) y autenticación/TLS (F15).
- Nuevas fuentes bibliográficas fuera de `docs/scientific/`.

## 3. Capacidades comerciales inventariadas

| Capacidad | Implementación principal | Base científica |
|---|---|---|
| Espectro y ventanas | `core/spectral.py` | Smith (DFT), Welch, Harris |
| Densidad espectral | `core/spectral.py: welch_psd, psd_integral` | Welch, Smith |
| Filtros | `core/filters.py` | Butterworth, Smith |
| Envolvente y fase | `core/envelope.py` | Smith |
| Características temporales | `core/features_advanced.py: time_features` | NIST, Smith |
| Características espectrales | `core/features_advanced.py: spectral_features` | Tzanetakis, Johnston |
| Potencia por bandas | `core/features_advanced.py: band_features` | Smith, Welch |
| Firmas | `core/signatures.py` | Tzanetakis, Johnston, Smith |
| dBFS y unidades | `core/dsp.py`, `utils/units.py` | AES17, NIST SP 811, IEEE 754 |
| Sincronización | `acquisition/sync.py` | Smith, NIST, RFC 5905/3550 |
| Alarmas deterministas | `industrial/alarms.py`, `lab/alarms.py` | Contrato interno; Chandola para distinción |
| Estadística | `industrial/statistics.py`, `compare.py` | Student, Welch, Cohen, Efron, NIST |
| Informes/exportación | `industrial/reports.py`, `export.py` | Contrato interno; FIPS 180-4 |
| Integridad/recuperación | `edge/storage.py`, `acquisition/ingestion.py` | Peterson–Brown, FIPS 180-4, ARIES |

No se identifica ninguna capacidad comercial adicional que requiera validación
algorítmica independiente en esta fase.

## 4. Datos

### 4.1 Inventario de conjuntos

| Conjunto | Licencia | WAV | Activos | Familias | Uso previo | Elegibilidad F13 |
|---|---|---:|---:|---|---|---|
| MIMII original, Zenodo 3384388 | CC BY-SA 4.0 | 54.057 | 16 | 4 | F04/F06: 3.840 clips (train/validation/evaluation) | **Retenido a nivel de clip**; 50.217 no usados |
| MIMII DUE, Zenodo 4740355 | CC BY-NC-SA 4.0 | 36.433 | 30 | 5 | Ninguno | **Excluido**: licencia no comercial |
| MIMII DG, Zenodo 6529888 | CC BY 4.0 | 17.999 | 15 | 5 | F06.3/F06.4 confirmatorio | **Excluido**: agotado |
| F13-SYN | Generado | — | — | — | Ninguno | Señales analíticas independientes |
| F13-F10 | Fixtures sintéticos | — | — | — | F10 | Alarmas, estadística, informes |
| F13-EDGE | Generado | — | — | — | Ninguno | Bloques y segmentos sintéticos |

MIMII original: 12 recursos (4 familias × 3 SNR: −6, 0, +6 dB), 2 condiciones,
16 activos, clips de 10 s a 16 kHz y 8 canales. Política de canal: **canal 0
explícito**, igual que F05/F06/F10. Los niveles son digitales (dBFS), no SPL.

### 4.2 Conjunto retenido F13-R

Se congeló una selección de **960 clips** (2,46 GB):

- 10 clips por cada una de las 96 combinaciones `(recurso, activo, condición)`.
- 240 por familia; 240 por activo; 480 normales y 480 anómalos.
- Regla: excluir todos los `signal_id` usados por F04/F06; ordenar los miembros
  restantes por `SHA-256(nombre_de_miembro)`; tomar los 10 primeros.
- No se decodificó audio ni se inspeccionó contenido para seleccionar.
- Manifiesto completo: `/Volumes/ADATA-1TB/audiosense/f13/retained_selection.json`.
- SHA-256 del manifiesto canónico: `99b2fb76b787356d96b6ad121d136d841eea30eab299c3e00cd7921747cc8e53`.
- Resumen reproducible: `docs/evidence/f13/retained_selection_summary.json`.

Las etiquetas normal/anormal se conservan solo para verificar cobertura
estratificada. **No se usarán para ajustar algoritmos ni para calcular métricas
de detección.**

### 4.3 Procedencia, integridad y contaminación

- Procedencia: Zenodo 3384388; 12 archivos oficiales; SHA-256 registrado en F04.
- Integridad de la cadena de custodia: 12/12 archivos presentes, tamaños
  correctos y sidecars SHA-256 coincidentes con el registro F04
  (`docs/evidence/f13/dataset_integrity.json`).
- Los 960 clips seleccionados tienen **0 solapamiento por `signal_id`** con los
  3.840 clips usados por F04/F06. La verificación por contenido SHA-256 es
  obligatoria en F13.1 antes de cualquier medición.
- F06.3/F06.4 usaron MIMII original train+validation y MIMII DG; F06 usó la
  partición `evaluation`. Todos quedan excluidos.
- MIMII DUE no se usa por licencia no comercial.
- **Limitación declarada:** el conjunto retenido comparte los mismos 16 activos,
  familias y condiciones que el desarrollo F06. Es independiente a nivel de
  clip, **no a nivel de activo**. No permite afirmar generalización entre
  activos, detección ni diagnóstico.
- **Licencia:** MIMII original es CC BY-SA 4.0. Uso interno de validación; no se
  redistribuye audio en el repositorio. Las obligaciones de atribución y
  ShareAlike deben revisarse antes de publicar derivados.

### 4.4 Representatividad

La selección cubre las 4 familias, 16 activos, 3 condiciones de SNR y 2
condiciones del banco MIMII. Es representativa del dominio MIMII, no de la
maquinaria industrial en general. No hay grabaciones de campo, sensores
calibrados ni condiciones operativas reales de planta.

## 5. Hipótesis

- **H1 (DSP):** los estimadores DSP comerciales coinciden con oráculos
  independientes —DFT directa, fórmulas publicadas, soluciones analíticas— dentro
  de las tolerancias preregistradas, en señales sintéticas y en el conjunto
  retenido.
- **H2 (firmas):** la firma de 17 dimensiones es determinista, finita y coincide
  con una implementación independiente de las mismas fórmulas; no depende de
  factores irrelevantes de ejecución.
- **H3 (sincronización):** remuestreo, retardo, fase, deriva, discontinuidades y
  correlación coinciden con referencias independientes; la pérdida se contabiliza
  sin huecos no explicados.
- **H4 (alarmas):** la alarma determinista reproduce exactamente la comparación
  valor–umbral, emite `measurement_change` y no introduce diagnóstico.
- **H5 (estadística):** intervalo t, Welch, d de Cohen, bootstrap, percentiles,
  similitud coseno y suficiencia coinciden con implementaciones independientes o
  fórmulas analíticas dentro de tolerancia.
- **H6 (informes):** el mismo alcance y datos producen el mismo informe; CSV y
  PDF conservan valores, unidades y procedencia.
- **H7 (datos):** el conjunto retenido es íntegro, trazable, no contaminado y
  declarado como `real`; no se reutilizan conjuntos confirmatorios agotados.

## 6. Fuentes autorizadas

Todas las fuentes pertenecen a `docs/scientific/sources.json` y tienen ficha en
`docs/scientific/cards/`. No se incorporan fuentes nuevas.

| Clave | Autor / obra | Año | Venue / edición | DOI o URL | Secciones usadas |
|---|---|---:|---|---|---|
| `smith2007dft` | Smith, J. O., III — *Mathematics of the Discrete Fourier Transform* | 2007 | CCRMA | https://ccrma.stanford.edu/~jos/mdft/ | §2, §4–§5, §8–§11 (DFT, Parseval, analítica, ventanas) |
| `smith2011sasp` | Smith, J. O., III — *Spectral Audio Signal Processing* | 2011 | CCRMA | https://ccrma.stanford.edu/~jos/sasp/ | §6, §8, §11 (STFT, envolvente, bandas) |
| `smith2007filters` | Smith, J. O., III — *Introduction to Digital Filters* | 2007 | CCRMA | https://ccrma.stanford.edu/~jos/filters/ | §7 (Butterworth, bilineal) |
| `welch1967` | Welch, P. D. — *The use of FFT for power spectra* | 1967 | IEEE Trans. Audio Electroacoust. | 10.1109/TAU.1967.1161901 | §4–§5 |
| `harris1978` | Harris, F. J. — *On the use of windows* | 1978 | Proc. IEEE | 10.1109/PROC.1978.10837 | §3 |
| `butterworth1930` | Butterworth, S. — *On the Theory of Filter Amplifiers* | 1930 | Experimental Wireless | Sin DOI; ficha histórica | Respuesta máximamente plana |
| `tzanetakis2002` | Tzanetakis, G.; Cook, P. — *Musical Genre Classification* | 2002 | IEEE Trans. Speech Audio Process. | 10.1109/TSA.2002.800560 | §10 (centroide, rolloff, ZCR) |
| `johnston1988` | Johnston, J. D. — *Transform Coding of Audio Signals* | 1988 | IEEE JSAC | 10.1109/49.608 | §10 (flatness) |
| `aes17_2020` | AES — *AES17-2020* | 2020 | AES | https://www.aes.org/publications/standards/ | dBFS y escala completa |
| `nist_sp811e2008` | Thompson, A.; Taylor, B. N. — *Guide for the Use of the SI* | 2008 | NIST SP 811 | 10.6028/NIST.SP.811e2008 | Unidades y convenciones |
| `ieee754_2019` | IEEE — *Standard for Floating-Point Arithmetic* | 2019 | IEEE 754-2019 | 10.1109/IEEESTD.2019.8766229 | Aritmética y valores no finitos |
| `student1908` | Student (Gosset, W. S.) — *The Probable Error of a Mean* | 1908 | Biometrika | 10.2307/2331554 | Distribución t |
| `welch1947` | Welch, B. L. — *Generalization of Student's Problem* | 1947 | Biometrika | 10.2307/2332510 | Varianzas desiguales |
| `cohen1988` | Cohen, J. — *Statistical Power Analysis* | 1988 | Lawrence Erlbaum, 2.ª ed. | 10.4324/9780203771587 | d de Cohen |
| `efron1979` | Efron, B. — *Bootstrap Methods* | 1979 | Ann. Statist. | 10.1214/aos/1176344552 | Bootstrap |
| `nist_handbook151` | NIST/SEMATECH — *e-Handbook of Statistical Methods* | 2012 | NIST | 10.18434/M32189 | 1.3.5.11, ANOVA, regresión, correlación |
| `nist_sematech_percentiles` | NIST/SEMATECH — *Percentiles* | 2012 | NIST | 10.18434/M32189 | 1.3.5.6 |
| `nist_fips180_4` | NIST — *Secure Hash Standard* | 2015 | FIPS 180-4 | 10.6028/NIST.FIPS.180-4 | SHA-256 |
| `peterson1961crc` | Peterson, W. W.; Brown, D. T. — *Cyclic Codes for Error Detection* | 1961 | Proc. IRE | 10.1109/JRPROC.1961.287814 | CRC |
| `rfc5905` | Mills et al. — *NTPv4* | 2010 | IETF RFC 5905 | 10.17487/RFC5905 | §8 (offset/retardo) |
| `rfc3550` | Schulzrinne et al. — *RTP* | 2003 | IETF RFC 3550 | 10.17487/RFC3550 | §6.4.1, A.8 (jitter) |
| `chandola2009` | Chandola, V.; Banerjee, A.; Kumar, V. — *Anomaly detection: A survey* | 2009 | ACM Comput. Surv. | 10.1145/1541880.1541882 | Detección ≠ diagnóstico ≠ pronóstico |
| `mohan1992aries` | Mohan et al. — *ARIES* | 1992 | ACM TODS | 10.1145/128765.128770 | Registro previo y recuperación |
| `mimii2019` | Purohit et al. — *MIMII Dataset* | 2019 | DCASE Workshop | 10.33682/m76f-d618 | Dataset y condiciones |
| `mimii_dataset` | Purohit et al. — *MIMII Dataset* (Zenodo) | 2019 | Zenodo 3384388 | 10.5281/zenodo.3384388 | Procedencia y licencia |
| `mimiidue_dataset` | Tanabe et al. — *MIMII DUE* | 2021 | Zenodo 4740355 | 10.5281/zenodo.4740355 | Exclusión por licencia |
| `mimiidg_dataset` | Dohi et al. — *MIMII DG* | 2022 | Zenodo 6529888 | 10.5281/zenodo.6529888 | Exclusión por agotamiento |
| `ieee519_2022` | IEEE — *IEEE Std 519-2022* | 2022 | IEEE | Ficha y enlace | THD conceptual; sin conformidad |

Las fuentes de software (SciPy) se usan solo como contraste numérico
complementario, conforme a `docs/scientific/README.md`.

## 7. Métricas, incertidumbres y criterios

La matriz `docs/F13_MATRIZ.csv` contiene 44 filas con
`algoritmo → referencia → dataset → oráculo → métrica → incertidumbre →
criterio → evidencia → limitación`.

Reglas generales:

1. **Errores deterministas:** se reportan mediana, p95 y máximo; el criterio se
   aplica al máximo o al p95 según la fila. No se usa el mismo código como
   oráculo.
2. **Agregados:** cuando se reporta una distribución de errores, se añade un
   intervalo bootstrap del 95 % (1.000 remuestras, semilla 42), como
   descripción de la incertidumbre del resumen, no como inferencia industrial.
3. **Estadística:** los contrastes se comparan con SciPy y con fórmulas
   analíticas; la tolerancia es relativa 1e-12 salvo indicación.
4. **Alarmas:** exactitud del 100 %; no se calculan tasas de detección.
5. **Datos:** conteos y hashes exactos; la selección es un diseño de cobertura,
   no una muestra probabilística.
6. **Física:** no se declara incertidumbre metrológica; los niveles son dBFS.

Umbrales principales: 1e-12 para contrastes analíticos; 1e-9 (p95) y 1e-7
(máximo) para contrastes con implementaciones independientes sobre datos
reales; 0,01 muestras de retardo; 0,5 ppm de deriva; 1e-4 de RMS de
remuestreo; 0 pérdida no contabilizada; 100 % de exactitud en alarmas,
informes y exportaciones.

## 8. Matriz científica

`docs/F13_MATRIZ.csv` congela las 44 filas. Resumen por bloque:

| Bloque | Filas | Fase |
|---|---:|---|
| DSP y unidades | 11 | F13.2–F13.3 |
| Firmas | 1 | F13.3 |
| Sincronización | 6 | F13.2–F13.3 |
| Integridad y Edge | 4 | F13.2 |
| Alarmas deterministas | 3 | F13.3 |
| Estadística | 7 | F13.2–F13.3 |
| Informes y exportación | 3 | F13.3 |
| Datos y contaminación | 5 | F13.0/F13.1 |
| Reproducibilidad y recursos | 4 | F13.3–F13.4 |

## 9. Subfases y puertas

| Subfase | Objetivo | Entregable | Puerta de salida |
|---|---|---|---|
| **F13.0** | Prerregistro y congelación | Este protocolo, matriz, plan, selección retenida | Protocolo/matriz con hash; 0 experimentos |
| **F13.1** | Materialización e integridad | 960 clips extraídos, SHA-256 por archivo, manifiesto | 960/960 hashes; 0 solapamiento por contenido; 12/12 archivos |
| **F13.2** | Oráculos sintéticos | Resultados DSP/estadística/Edge sobre F13-SYN | Todos los criterios sintéticos primarios |
| **F13.3** | Medición retenida única | Resultados sobre F13-REAL con código/configuración congelados | Todos los criterios primarios; sin ajuste |
| **F13.4** | Reproducibilidad | Segunda ejecución idéntica y comparación de hashes | 100 % de hashes deterministas; seeds declaradas |
| **F13.5** | Acta de aceptación/rechazo | `docs/ACEPTACION_F13.md` | Decisión fundamentada; sin afirmaciones fuera de alcance |

Detalle, presupuesto y comandos en `docs/F13_PLAN.md`.

## 10. Condiciones de aceptación y rechazo

### 10.1 Aceptación

F13 se acepta solo si:

1. El protocolo y la matriz están congelados y hasheados antes de F13.1.
2. Los 960 clips se verifican por SHA-256 y no solapan con F04/F06.
3. Todos los criterios **primarios** de la matriz se cumplen.
4. La reproducibilidad F13.4 es satisfactoria.
5. No se usaron etiquetas para ajustar algoritmos ni se calcularon métricas de
   detección.
6. No se modificaron algoritmos después del congelamiento sin una nueva versión
   del protocolo y una ejecución completa.
7. Las limitaciones (mismos activos, dominio MIMII, dBFS, sin validación física)
   están declaradas en el acta.

### 10.2 Rechazo o bloqueo

F13 se rechaza o se detiene si:

- Falla cualquier criterio primario.
- Hay solapamiento de contenido >0 con conjuntos usados.
- No se verifica la integridad de los archivos o de los archivos oficiales.
- Se reutiliza un conjunto confirmatorio agotado o se usa MIMII DUE.
- Se requiere ampliar el alcance, adquirir datos nuevos o modificar contratos.
- Se detecta un defecto de implementación: se detiene, se documenta y se
  solicita autorización para una corrección mínima; no se corrige dentro de F13
  ni se reinterpretan los resultados.

No se permiten cambios de umbrales después de observar resultados ni
re-ejecuciones selectivas para elegir el resultado favorable.

## 11. Reproducibilidad y evidencia

- Código y configuración congelados en `9ca5471`; cualquier cambio invalida la
  ejecución y exige nueva versión del protocolo.
- Evidencia voluminosa: `/Volumes/ADATA-1TB/audiosense/f13/` con
  `retained/`, `manifests/`, `runs/`, `oracles/`, `reports/`.
- Evidencia pequeña: `docs/evidence/f13/` con manifiestos, resúmenes y hashes.
- Comandos y presupuesto en `docs/F13_PLAN.md`.
- Dos ejecuciones F13.4 con la misma configuración; se reportan ambas.

## 12. Seis pilares y §§5.6–5.8

| Pilar | Aplicación en F13 |
|---|---|
| I. Corrección técnica | Oráculos independientes, criterios numéricos, pruebas de límites, reproducibilidad |
| II. Eficiencia | Presupuesto ≤30 min, ≤4 GB RSS, ≤5 GB escritos; sin GPU; sin red externa |
| III. Arquitectura | Sin cambios de código; se reutilizan módulos aceptados; sin duplicar DSP |
| IV. Validación científica | Fuentes autorizadas, secciones/DOI, contraste independiente, límites declarados |
| V. Datos | Conjunto retenido íntegro, disjunto, trazable; SHA-256; sin conjuntos agotados |
| VI. Seguridad/resiliencia | Ejecución local offline, solo lectura, sin secretos, sin servicios externos |

§5.6: toda ecuación/estimador se vincula a una fuente registrada y a una prueba.
§5.7: los seis pilares se evalúan y se declaran limitaciones.
§5.8: R01 precedió a F13; F13 no modifica el patrimonio F06.

## 13. Riesgos, limitaciones y condiciones de parada

1. **Mismos activos:** el conjunto retenido comparte activos con F06; no hay
   independencia a nivel de activo. No se afirmará generalización.
2. **Un solo dominio:** MIMII; no representa plantas industriales reales.
3. **Sin calibración:** dBFS, no dB SPL; sin incertidumbre metrológica.
4. **Sin hardware:** no se valida adquisición física, relojes reales ni drivers.
5. **Etiquetas presentes:** se usan solo para cobertura; no para rendimiento.
6. **Datos agotados:** F06 evaluation, MIMII DG y DUE quedan excluidos; su
   reutilización es motivo de rechazo.
7. **Defecto de implementación:** se detiene la parte afectada y se solicita
   autorización; no se corrige ni se reinterpreta dentro de F13.
8. **Ampliación de alcance:** cualquier necesidad de datos nuevos, hardware o
   fuentes no autorizadas detiene F13.

## 14. Congelamiento

El hash del protocolo, la matriz, el plan, la selección retenida y los resúmenes
de datos se registran en `docs/evidence/f13/f13_0_freeze.json`.

Estado F13.0:

- Experimentos confirmatorios ejecutados: **0**.
- Audio decodificado: **0**.
- Algoritmos modificados: **0**.
- Commit base: `9ca5471`.
- F13.1 no iniciada.
