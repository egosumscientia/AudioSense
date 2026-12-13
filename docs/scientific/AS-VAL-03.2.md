# AS-VAL-03.2 · Resolución definitiva de criterios experimentales

| Campo | Estado |
|---|---|
| Tipo | Resolución de criterios y dictamen de cierre |
| Estado | **CONGELADO v1.0** por aprobación expresa del 2026-12-13; sin ejecución experimental |
| Línea base | `98e2b0f6dd004b23da1b13841fc07b43832c7a15` |
| Cierra | Pendientes C1–C8 de AS-VAL-03.1 |
| Ejecución experimental | Ninguna |
| Descargas de bancos | Ninguna |
| Cambios de código funcional | Ninguno |
| Commit, push o AS-VAL-04 | No autorizados |

## 1. Objeto y método

Esta fase resuelve exclusivamente los pendientes de AS-VAL-03.1 y deja los protocolos preparados para aprobación y congelamiento. No ejecuta campañas, no descarga bancos y no modifica código. Las correcciones se limitan a los documentos existentes y a este dictamen de cierre.

Las decisiones se apoyan en AS-VAL-01, AS-VAL-02, AS-VAL-01.3, F09.8 y en metadatos oficiales verificados el 2026-12-13. No se declaran resultados experimentales ni capacidades del host.

## 2. Resolución de las tolerancias de frecuencia y nivel

### 2.1 Frecuencia: de “0,5 bin” a la cota `fs/(2N_fft)`

Sea `N_fft` la longitud efectiva de la FFT, `Δf = fs/N_fft` y `k* = argmax_k |X[k]|` el estimador de bin dominante, con regla de empate declarada (se elige el bin inferior). Para una sinusoide aislada, sin ruido, con ventana simétrica de lóbulo principal no truncado:

`|f_hat − f0| ≤ Δf/2 = fs/(2N_fft)`.

Condiciones de aplicación:

- Una sola componente dentro del lóbulo principal.
- `f0` separada de DC y Nyquist al menos por la semianchura del lóbulo, medida en bins de `N_fft`: 1 bin con ventana rectangular y 2 bins con Hann cuando `N_fft=N`; con zero-padding se escala por `N_fft/N`.
- Estimador `argmax` sin interpolación sub-bin. Si se interpola, la cota cambia y exige un análisis de sesgo propio.
- Si hay zero-padding, `N_fft` es la longitud de la FFT; no se invoca “0,5 bin” con una `N` distinta.
- Señal determinista y sin ruido. Con ruido, la posición del pico es aleatoria y se reporta sesgo, dispersión e IC; no se usa esta cota como confianza.

La cota es de cuantización de rejilla, no de exactitud metrológica. El error numérico float64 es `O(ε·N)`, del orden de `10⁻¹²` para `N≤4096`, muy inferior a `Δf/2`. Por tanto, “0,5 bin” se conserva solo como abreviatura cuando `N_fft = N`; el criterio demostrable y congelable es `fs/(2N_fft)`. Fuera de las condiciones anteriores, el criterio se declara **inaplicable** y se reporta la diferencia sin dictamen.

### 2.2 Nivel: alcance demostrado de `0,05 dB`

Para `x[n]=A·sen(2πf0n/fs+φ)`, el RMS temporal sobre `N` muestras cumple:

`RMS² = (A²/2)·(1+δ)`,

`δ = −(1/N)·Σ cos(2(2πf0n/fs+φ))`,

`|δ| = |sen(2Nω)/(N·sen(2ω))|`, con `ω = 2πf0/fs`.

El sesgo de nivel cumple `|ΔL| ≤ 10·log10(1/(1−|δ|))`, cota conservadora que cubre ambos signos. Para `|ΔL| ≤ 0,05 dB` se exige `|δ| ≤ 0,0114`. Ejemplos con `N=1024`, `fs=16 kHz`:

- `f0=1000,5 Hz`: `|δ|≈5,40×10⁻⁴`, `|ΔL|≤0,0023 dB`.
- `f0=100 Hz`: `|δ|≈0,0118`, `|ΔL|≤0,051 dB`; **no cumple**.

El valor `0,05 dB` equivale a ~0,58 % de amplitud; es un requisito de proyecto verificable con float64 y compatible con una presentación de 0,1 dB. No es una constante física ni una tolerancia normativa.

Condiciones de aplicación:

- RMS temporal crudo, sin ventana espectral, de una sinusoide noiseless que cumpla `|δ|≤0,0114`.
- Pico y cresta solo si el muestreo es coherente y contiene el máximo, o si se interpola con sesgo validado. El pico muestreado puede subestimar hasta `1−cos(πf0/fs)`; a 2000 Hz y 16 kHz es ~7,6 %, muy por encima de 0,05 dB.
- Nivel espectral solo en bin coherente o con interpolación validada. Sin interpolación, la pérdida por scalloping es ~3,92 dB (rectangular) y ~1,42 dB (Hann) en el peor caso; `0,05 dB` es **inaplicable** a un pico espectral off-bin crudo.
- Señal con ruido: la incertidumbre estadística del RMS es del orden de `1/√(2N_eff)`, muy superior a 0,05 dB para N=1024; se reporta IC y no se usa 0,05 dB como aceptación.

Por tanto, `0,05 dB` se acepta **solo** en el dominio anterior. Fuera de él se sustituye por la clave N sobre la magnitud lineal o por un intervalo de incertidumbre reportado. No se oculta la inaplicabilidad con un promedio.

### 2.3 Matriz de tolerancias resueltas

| Familia | Criterio definitivo | Unidad | Aplicación | Estado |
|---|---|---|---|---|
| Frecuencia de pico | `\|f_hat−f0\| ≤ fs/(2N_fft)` | Hz | Tono aislado, noiseless, `argmax`, ventana declarada | Congelable con condiciones |
| Nivel RMS temporal | `≤0,05 dB` si `\|δ\|≤0,0114` | dB | Sinusoide noiseless, RMS crudo | Congelable con condiciones |
| Pico/cresta | `≤0,05 dB` solo con muestreo coherente o interpolación validada | dB | Sinusoide noiseless | Condicionado |
| Nivel espectral off-bin | Sin 0,05 dB; reportar scalloping e IC | dB | Espectro crudo | Inaplicable como aceptación |
| N numérico | `≤10⁻⁹+10⁻⁶·\|ref\|` | unidad de salida | float64 | Congelable |
| P21 | `≤10⁻⁸` absoluto | unidad de salida | Mismo oráculo AS-VAL-01.3 | Congelable |
| Retardo/deriva | `≤1 muestra`; `≤1 ppm` | muestra; ppm | E18–E19 | Congelable |
| F09.8 | `<0,1` y `<0,5` muestra; `0,5 ppm`; `<10 Hz`; `<0,02`; `>0,98` | varias | Sincronización/remuestreo | Congelable en su alcance |
| F | AUC ≥0,75; PR ≥0,65; sens ≥0,60; spec ≥0,80 | 1 | F06 por familia | Congelable; sin origen normativo |
| L / H | Secciones 3 y 4 | ms; %; RTF | EXP-01 | Congelable con presupuesto |
| Jitter de flujo | `≤1 periodo de bloque` | ms | Comparación simultánea | Congelable con condiciones |
| Carga | 64 MiB | bytes | A01 | Congelable |
| PDF | Seis cifras significativas | cifras | P15 | Congelable como contraste |
| Brier/ECE | 0,25 / 0,10 | 1 | Secundario | Congelable como secundario |
| Retención/E-S/estabilidad | 110 %; 50 ms; 1 %/h; 99 %; 2 %; 1000 obs | varias | EXP-01 | Congelable con presupuesto |

No queda una tolerancia arbitraria sin dominio. Las que no pueden demostrarse se declaran inaplicables; no se sustituyen por cifras convenientes.

## 3. Criterios L/H definitivos

### 3.1 Latencias L

| Ruta | p50 / p95 / p99 | Unidad | Condición y frontera temporal |
|---|---|---|---|
| Flujo 100 ms | 40 / 80 / 100 | ms | 1600 muestras/100 ms; cierre de bloque a confirmación persistente |
| Flujo 64 ms | 25,6 / 51,2 / 64 | ms | 1024 muestras/64 ms; RTF 0,4/0,8/1,0 equivalente |
| Archivo | 250 / 800 / 1000 | ms | WAV 1 s por cliente; envío a JSON completo de `/analyze` |
| Modelo | 100 / 250 / 500 | ms | Una consulta/s por cliente; envío a respuesta |
| Interfaz | 250 / 750 / 1500 | ms | Acción a pintura de datos; requisito de proyecto, no normativo |
| Informe | 1000 / 3000 / 5000 | ms | Creación y cada descarga medidas por separado; cadencia 30 s |

Las rutas de flujo y archivo derivan sus percentiles del periodo: 40/80/100 % del bloque de 100 ms; 25/80/100 % del archivo de 1 s. Modelo usa 10/25/50 % de la consulta de 1 s; informe usa 3,3/10/16,7 % de la cadencia de 30 s. La interfaz fija 250 ms para respuesta percibida como inmediata y 1,5 s como límite de atención; es un requisito de proyecto, no una norma.

Reglas inequívocas:

- Percentil de rango cercano `ceil(p·n)`, con `n` declarado. No se interpola silenciosamente.
- `p99` con menos de 1000 observaciones es exploratorio y no recibe dictamen.
- Tres repeticiones por escalón. Cada repetición debe cumplir los tres percentiles; no se promedian repeticiones.
- La frontera temporal se declara antes de medir. No se suman percentiles entre componentes ni se promedian rutas.
- Si una ruta no existe o no puede ejecutarse en la cadena real, queda pendiente; no se sustituye por un simulador.

### 3.2 Criterios H

| ID | Criterio definitivo |
|---|---|
| H01 | CPU p95 ≤80 % del presupuesto `B_CPU`; ninguna media de 60 s >90 % |
| H02 | RAM pico ≤80 % de `B_RAM`; sin agotamiento ni swap sostenido durante 60 s |
| H03 | Latencias L de la tabla 3.1, por ruta y repetición |
| H04 | 100 % de la oferta nominal en régimen; drenaje ≤2 s en flujo; sin crecimiento continuo de cola |
| H05 | RTF p95 ≤0,8 y p99 ≤1,0 por flujo; se informa también el tiempo total con cola |
| H06 | Cada cliente cumple H03–H05; cero errores inesperados, hambre o vencimientos |
| H07 | Crecimiento ≤110 % del presupuesto previsto por esquema; sin truncado; proyección de 24 h dentro de 40 GiB |
| H08 | p99 de escritura de flujo ≤50 ms por lote nominal; cero fallos de E/S; sostenido ≤4 MB/s y pico ≤8 MB/s |
| H09 | 8 h sin reinicios; RAM ≤1 % de la inicial/h; último p95 ≤110 % del primero; caudal ≥99 % del inicial |
| H10 | Cero pérdidas, duplicados persistidos, corrupción o huecos no declarados; fallo inducido 1/1000 conciliado al 100 % |

H02 y H07 quedan **indeterminados** si no se congelan `B_RAM` y la cuota de almacenamiento. No se sustituyen por valores observados después.

## 4. Presupuestos cuantitativos EXP-01

Los valores siguientes son **presupuestos experimentales**, no capacidades medidas del host ni garantías universales. El host debe satisfacerlos o el escalón correspondiente queda indeterminado. La capacidad real se registra de forma anonimizada y no se infiere de estos números.

| Recurso | Presupuesto | Derivación operativa | Condición |
|---|---|---|---|
| CPU app | 1,0 core-equivalente por flujo; 8,0 a 8 flujos | RTF p95 ≤0,8 deja 20 % de holgura; un núcleo por flujo | H01 p95 ≤0,8 core/flujo; si el host no dispone, escalón indeterminado |
| RAM app | 4 GiB | API, DSP, captura y exportador con 8 flujos, modelo y buffers | H02 pico ≤3,2 GiB; sin swap |
| RAM PostgreSQL | 4 GiB | shared_buffers, work_mem y conexiones para 8 clientes | Contabilidad separada; memoria compartida contada una vez |
| RAM sistema/observador | 2 GiB | SO, navegador y observador externo | Fuera de H02 de la app |
| Almacenamiento | 40 GiB | 8 flujos PCM16 16k = 22,1 GB/día; +20 % BD/índices; +10 % JSONL/export; +2 GB informes ≈30,7 GB; 110 % ≈33,8 GB | H07 dentro de 40 GiB; proyección 24 h |
| E/S sostenida | 4 MB/s | 8 flujos × 32 kB/s = 256 kB/s crudos; ×4 por WAL/índices/segmentos ≈1 MB/s; holgura ×4 | H08; sin fallos de E/S |
| E/S pico | 8 MB/s | Ráfagas de lote/WAL | Sin crecimiento sostenido de cola |
| Latencias | L de §3.1: 40/80/100; 25,6/51,2/64; 250/800/1000; 100/250/500; 250/750/1500; 1000/3000/5000 ms | Frontera temporal declarada por ruta | H03 |
| RTF | p95 ≤0,8; p99 ≤1,0 | 20 % de holgura en p95; plazo en p99 | H05 |
| Concurrencia | 1, 2, 4 y 8 flujos/clientes | 8 flujos × 1 core = 8 core-equivalentes; máximo evaluado, sin extrapolar | H06 |
| Capacidad | 128 000 muestras/s; 125 bloques/s a 1024; 80 bloques/s a 1600/100 ms; 8 archivos/s; 8 consultas/s | 8 flujos × 16 kHz; bloques/s = muestras/s ÷ tamaño de bloque | H04 |
| Estabilidad | 8 h; RAM ≤1 %/h; p95 ≤110 % inicial; caudal ≥99 % | Un turno industrial; 24 h solo proyección | H09 |
| Pérdida | 0; fallo inducido 1/1000 conciliado al 100 % | Requisito de integridad | H10 |

La capacidad de 8 flujos no se extrapola a 16 o más. Si el host supera el presupuesto, no se declara una capacidad mayor sin una campaña autorizada. Los presupuestos se congelan antes de medir: si un componente los excede, el resultado es incumplimiento o indeterminado, nunca un presupuesto reajustado después de ver los datos.

## 5. Banco acústico independiente para F06

### 5.1 Selección primaria: ASD3DP-DG

| Campo | Registro verificado |
|---|---|
| Título | ASD3DP-DG: A Controlled Multi-Printer Dataset for Anomalous Sound Detection under Domain Shift |
| Autores | JeongSik Kim, JongWoo Sung, HyeonJun Bae, BoRyeon Kim, JiAn Lee |
| Institución | LUDO Lab |
| Registro | Zenodo 23068430; DOI `10.5281/zenodo.23068430` |
| Versión | v1; consultado 2026-12-13 |
| Licencia | Creative Commons Attribution 4.0 International (CC BY 4.0) |
| Escala | 78 sesiones; 40,05 h; 11 861 intervalos de 10 s; 47 444 clips mono |
| Canales | Fuente de cuatro canales; clips distribuidos mono |
| Activos | Tres builds de impresora 3D, A/B/C |
| Etiquetas | Cintas de baja tensión, condiciones de extrusor y ventilador, colisiones controladas del cabezal |
| Formato | Archivos 7-Zip; audio y anotaciones |
| Dominio | Fabricación aditiva (impresión 3D) con domain shift explícito |

Verificación:

| Requisito | Resultado |
|---|---|
| Procedencia científica | Zenodo, LUDO Lab, autores y documentación DCASE 2026; registro estable |
| Licencia | CC BY 4.0 verificada en la página oficial; permite uso comercial con atribución |
| Representatividad | Impresora 3D, tres builds y 78 sesiones; **no** representa bombas, válvulas ni engranajes |
| Etiquetas | Anotaciones de sesión y clip; el custodio debe auditar el mapeo exacto |
| Uso previo | Búsqueda focalizada del 2026-12-13: cero coincidencias de `ASD3DP`, `23068430` o `LUDO` en el repositorio; no es MIMII, DCASE 2020–2024, MAFAULDA ni F04–F06 |
| Descarga | Ninguna; solo metadatos y enlaces oficiales |

Diseño F06 admisible: usar los builds A/B/C como dominios/activos; transferencia entre builds y adaptación intra-build con sesiones separadas. Es una prueba de **domain shift** en fabricación aditiva, no una confirmación universal para maquinaria rotativa. No se extrapola a bombas, válvulas o engranajes.

Limitaciones: el dominio es impresión 3D; los clips distribuidos son mono; la frecuencia de muestreo no se declara en la ficha; el formato 7z exige custodia; las etiquetas deben auditarse. La admisión queda condicionada a inventario, hashes, anotaciones y particiones verificadas por custodio independiente. Hasta entonces, el banco está **seleccionado, no admitido**, y F06 sigue indeterminado. Si la aprobación exige representatividad de maquinaria rotativa, este banco no basta: se requiere un banco adicional con licencia escrita; no se usará MAFAULDA sin términos.

### 5.2 Reserva secundaria: sonidos de válvulas

| Campo | Registro verificado |
|---|---|
| Título | Sounds of valves in heating systems for classification and condition monitoring |
| Autores | Primož Potočnik, Lučka Vodopivec, Egon Susič |
| Institución | Universidad de Liubliana, Facultad de Ingeniería Mecánica |
| Registro | Mendeley Data `y6fkrybb32/2`; DOI `10.17632/y6fkrybb32.2` |
| Licencia | CC BY 4.0 |
| Escala | 427 sonidos de 3 s; 4 clases: FlowNoise normal, Rattling, Whistling, Cavitation |
| Formato | MP3, MAT, XLSX; 65 rasgos acústicos |
| Artículo relacionado | DOI `10.1016/j.apacoust.2020.107736` |

Es una reserva para validez externa específica de válvulas, no el banco primario: MP3 con pérdida, sin metadatos de activo/sesión y sin frecuencia de muestreo declarada. No permite inferencia entre activos ni identidad de PCM.

### 5.3 MAFAULDA: no admitido

MAFAULDA (UFRJ) tiene 1 951 registros de 5 s, 50 kHz, ocho columnas con micrófono y seis estados. Es un candidato técnico relevante, pero la página oficial no muestra licencia ni términos de uso. Se rechaza hasta obtener términos escritos; no se descarga. Su presencia no autoriza su uso.

### 5.4 Fuentes de verificación

- [Zenodo 23068430](https://zenodo.org/records/23068430) · [DOI](https://doi.org/10.5281/zenodo.23068430)
- [Mendeley `y6fkrybb32/2`](https://data.mendeley.com/datasets/y6fkrybb32/2) · [DOI](https://doi.org/10.17632/y6fkrybb32.2)
- [Artículo de válvulas](https://doi.org/10.1016/j.apacoust.2020.107736)
- [MAFAULDA, UFRJ](https://www02.smt.ufrj.br/~offshore/mfs/page_01.html)
- [Documentación ASD3DP](https://github.com/LUDO-Lab-Research/ASD3DP) · [Paper DCASE 2026](https://dcase.community/documents/workshop2026/proceedings/DCASE2026Workshop_Kim_5.pdf)

## 6. Aserciones individuales por ID

Se incorporan en la columna `aserciones_por_id` de [`AS-VAL-03_CASES.csv`](AS-VAL-03_CASES.csv). Las cinco filas heterogéneas quedan así:

| Caso | Aserciones individuales |
|---|---|
| CASO-07 | E11: bandera de saturación exacta y cero recortes no declarados. E12: desfase/deriva dentro de `≤1 muestra`/`≤1 ppm` y estado de vigilancia declarado. E13: estado de salud coincide con el evento inducido. E14: recuperación sin huérfanos ni duplicados. |
| CASO-11 | D01: RMS/pico/cresta de seno dentro de N; nivel bajo el alcance de 0,05 dB. D02: convención de nivel declarada y no mezclada. D03: frecuencia dentro de `fs/(2N_fft)` para tono aislado noiseless. D04: piso de ruido con mediana/percentil declarado, separado de tonos y sin SPL. |
| CASO-13 | D07: latencia y falsos avisos/tiempo declarados. D08: banda de máquina aislada; fuga fuera de banda reportada. D09: sensibilidad y falsos avisos por régimen, sin umbral de utilidad. D10: fuga espectral identificada y comparada con el control. |
| CASO-16 | D19: conteo, amplitud y tiempos de impacto sin doble conteo. D20: forma espectral bajo N; pico bajo `fs/(2N_fft)` solo para tono aislado. D21: mismas bandas y Δf. D22: armónicos/intermodulación declarados, sin IEEE 519. D23: laterales de AM bajo N. D26: rejilla, ventana, salto y fase congelados, sin duplicación unilateral. |
| CASO-21 | P01: IDs, unidades, procedencia y valores conciliados. P02: incidentes conciliados con eventos. P03: demo aislada y reproducible. P04: paginación estable y detalle exacto. P05: agregados conciliados con SQL y n declarado. P06: onda/SVG vinculados a muestras y unidades. P07: alertas sin diagnóstico implícito. P08: media, n e IC; ventanas solapadas no son réplicas. |

Ninguna conformidad agregada puede ocultar un incumplimiento individual. La aceptación del caso exige que **todas** las aserciones de sus IDs cumplan; un fallo individual se conserva y se reporta.

## 7. Mapa definitivo G0–G5 → AS-VAL-04–15

Correspondencia de compuertas: G0 → AS-VAL-04–05; G1 → AS-VAL-06–07; G2 → AS-VAL-08–09; G3 → AS-VAL-10–12; G4 → AS-VAL-13; G5 → AS-VAL-14–15. Es una propuesta para aprobación; ninguna fase está autorizada.

| Fase | Compuerta | Alcance | Depende de | Entregable | Aceptación |
|---|---|---|---|---|---|
| AS-VAL-04 | G0 | Estática matemática, dimensional y algorítmica | Aprobación de AS-VAL-03.2 | Informe por ID | Cero bloqueantes; SHA congelado |
| AS-VAL-05 | G0 | Estática física, normativa y código | AS-VAL-04 | Informe físico/normativo/código | Sin alegación metrológica; cero bloqueantes |
| AS-VAL-06 | G1 | Dinámica DSP núcleo con Octave | AS-VAL-05 | Informe de equivalencia | N; `fs/(2N_fft)`; 0,05 dB en su dominio |
| AS-VAL-07 | G1 | Formatos, tasas y E/S con SoX/FFmpeg | AS-VAL-06 | Informe de formatos y tasas | X/N; F09.8; sin comparación muestra a muestra con pérdida |
| AS-VAL-08 | G2 | Comparación simultánea | AS-VAL-07 | Informe de identidad y relojes | Bytes, orden, jitter y controles negativos |
| AS-VAL-09 | G2/G3 | Custodia y admisión del banco F06 | Autorización expresa | Expediente de admisión | Licencia, hashes, etiquetas, particiones e independencia |
| AS-VAL-10 | G3 | Integral adquisición y persistencia | AS-VAL-08 | Informe PostgreSQL/FastAPI | P21 exacto; cero pérdidas/duplicados |
| AS-VAL-11 | G3 | Integral navegador, informes y exportaciones | AS-VAL-10 | Informe Next.js/Chromium/CSV/PDF | DOM/SVG, CSV y PDF conciliados |
| AS-VAL-12 | G3 | Estadística y confirmación F06 | AS-VAL-09 y modelo congelado | Informe F06 | F sin relajación; potencia; sin fuga; negativos conservados |
| AS-VAL-13 | G4 | Rendimiento EXP-01 | AS-VAL-10 y AS-VAL-11 | Informe H01–H10 | Presupuestos congelados; tres repeticiones; 8 h |
| AS-VAL-14 | G5 | Auditoría de custodia y reproducibilidad | Fases ejecutadas | Informe de integridad | Manifiesto, hashes y privacidad |
| AS-VAL-15 | G5 | Dictamen final y publicación | AS-VAL-14 | Dictamen y paquete | Cero bloqueantes abiertos |

Secuencia: `04 → 05 → 06 → 07 → 08 → 10 → 11 → 13 → 14 → 15`; `09 → 12 → 15`. AS-VAL-09 puede correr en paralelo con 10/11; AS-VAL-12 no cierra sin banco admitido. Una compuerta posterior no sustituye a una anterior.

## 8. Trazabilidad de 103 registros, 30 casos y exclusiones

- 103 IDs en `AS-VAL-03_COVERAGE.csv`; 76 con diseño completo, 24 condicionados y 3 fuera de alcance.
- 30 casos en `AS-VAL-03_CASES.csv`; 27 activos y 3 fuera. Cada ID aparece exactamente una vez.
- Los 24 condicionados se descomponen en 9 hardware/protocolo, 1 modelo virtual, 2 datos, 2 Android y 10 rendimiento.
- D27 (presión absoluta/SPL), M13 (diagnóstico/pronóstico) y P20 (iOS) siguen fuera de alcance. No se reduce la cobertura: se documenta la exclusión y se prohíbe alegar esas capacidades.
- Los cinco casos heterogéneos tienen aserción individual; ninguna conformidad agregada oculta un fallo.

## 9. Dictamen de cierre de AS-VAL-03.1

| Condición | Cierre | Estado |
|---|---|---|
| C1 · Aserciones por ID | Columna `aserciones_por_id` para CASO-07, 11, 13, 16 y 21 | **Cerrada** |
| C2 · H0/H1 y regla de decisión | Reglas añadidas en [`AS-VAL-03_STATISTICS.md`](AS-VAL-03_STATISTICS.md) §3.1, con H0/H1 y decisión por caso | **Cerrada** |
| C3 · Tolerancias | `0,5 bin` sustituido por `fs/(2N_fft)`; `0,05 dB` acotado a RMS noiseless; L/H definidos | **Cerrada y congelada v1.0** |
| C4 · Banco F06 | ASD3DP-DG seleccionado; admisión condicionada a custodia | **Cerrada en selección; abierta en admisión** |
| C5 · Presupuestos EXP-01 | CPU, RAM, E/S, latencias, RTF, concurrencia, capacidad, estabilidad y pérdida definidos | **Cerrada y congelada v1.0 como requisito experimental** |
| C6 · Sin alegaciones excluidas | Confirmado: sin SPL, diagnóstico, pronóstico ni paridad iOS | **Cerrada** |
| C7 · Mapa G0–G5 | Mapa definitivo AS-VAL-04–15 con dependencias y aceptación | **Cerrada y congelada v1.0** |
| C8 · Independencia de decodificación | Oráculo PCM con biblioteca estándar; `librosa`/`soundfile`/SciPy fuera de verdad única | **Cerrada** |

**Dictamen:** documentación **conforme, aprobada y congelada v1.0 el 2026-12-13**, con las condiciones de admisión experimental pendientes. No hay deficiencia funcional demostrada. F06 sigue sin aceptación científica hasta que exista banco admitido y evaluación confirmatoria.

## 10. Estado de salida

Protocolos definitivos **congelados v1.0**. Sin campañas, descargas ni cambios de código funcional durante el diseño. El registro de hashes y excepciones está en [`AS-VAL-03_FREEZE.md`](AS-VAL-03_FREEZE.md).
