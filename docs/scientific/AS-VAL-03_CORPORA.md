# AS-VAL-03-C · Selección documental de bancos acústicos industriales inéditos

| Campo | Estado |
|---|---|
| Tipo | Protocolo de selección documental |
| Estado | **CONGELADO v1.0** por aprobación expresa del 2026-12-13; sin descargas |
| Entregable | AS-VAL-03, punto 5 |
| Descargas | **Ninguna** en esta fase |
| Bancos admitidos | **Ninguno**; banco primario seleccionado, admisión condicionada |

## 1. Alcance

Este documento define cómo seleccionar, verificar y admitir un banco acústico industrial que no haya participado en el desarrollo de AudioSense. La selección es **documental**: identifica candidatos, criterios, exclusiones y verificación previa. No descarga audio, no calcula hashes de datos no descargados y no declara elegibilidad por apariencia.

Ningún banco se considera admitido hasta que un custodio independiente verifique licencia, procedencia, inventario, integridad, solapamiento y particiones, y lo apruebe expresamente. La ausencia de uso documentado no demuestra elegibilidad.

## 2. Exclusión obligatoria

Quedan excluidos de cualquier campaña confirmatoria:

- **MIMII original**, usado en F04 y F06.4.
- **MIMII DG** y **MIMII DUE**, usados en F06.2 y F06.3.
- **DCASE 2020–2022**: datos, líneas base y derivados empleados en la línea F06.
- **Repositorio acústico externo** indicado por el responsable, sin publicar su ruta.
- Todo material F04–F06, particiones, selecciones, calibraciones, ajustes, cachés, modelos, muestras y derivados.
- Cualquier banco usado para entrenamiento, selección, calibración, ajuste o evaluación previa, aunque no aparezca en la documentación.
- **DCASE 2023–2024 Task 2** y ediciones posteriores con el mismo linaje MIMII/ToyADMOS mientras el custodio no demuestre ausencia de solapamiento de activos, sesiones y audio.

Estos datos quedan reservados exclusivamente para retrospectiva o regresión focalizada, nunca para confirmación prospectiva.

## 3. Criterios de elegibilidad

Un banco es candidato solo si cumple todos los criterios siguientes:

1. Dominio industrial: máquina, componente o proceso con condición operativa documentada.
2. Canal acústico aéreo: al menos un micrófono, con fs, profundidad, formato y posición declarados.
3. Formato: PCM sin pérdida o pérdida declarada y justificada; el dominio con pérdida no admite identidad de PCM.
4. Licencia: permite investigación y conservación de evidencias; se registran atribución, redistribución y restricciones comerciales.
5. Procedencia: registro oficial, versión, fecha y responsable identificables.
6. Metadatos: activo, sesión, condición, carga, velocidad, entorno y etiquetas suficientes para separar activo, sesión, dominio y tiempo.
7. Verdad: etiquetas normales/anómalas o fallo documentado; no se aceptan etiquetas inferidas sin registro.
8. Independencia: sin solapamiento de activos, audio, particiones ni derivados con los bancos excluidos.
9. Tamaño: activos y sesiones suficientes para el análisis de potencia; un solo activo no permite inferencia entre activos.
10. Custodia: posibilidad de revisión ciega, manifiesto, hashes y aislamiento antes de abrir la evaluación.

## 4. Candidatos documentales y selección primaria

La siguiente lista es una **criba documental**, no una admisión. Los campos se verificaron en el registro oficial el 2026-12-13.

| Candidato | Dominio | Registro verificado | Decisión |
|---|---|---|---|
| ASD3DP-DG | Impresión 3D (fabricación aditiva); tres builds A/B/C | Zenodo 23068430; CC BY 4.0; 78 sesiones; 40,05 h; 47 444 clips; etiquetas de sesión/clip | **Seleccionado primario; admisión condicionada; sin descarga** |
| Sounds of valves in heating systems | Válvulas de calefacción de distrito | Mendeley `y6fkrybb32/2`; CC BY 4.0; 427 clips de 3 s; 4 clases; MP3; sin metadatos de activo/sesión | Reserva secundaria; no admitido para inferencia entre activos |
| MAFAULDA | Maquinaria rotativa; 8 canales con micrófono | UFRJ; 1 951 registros de 5 s; 50 kHz; seis estados; sin licencia explícita visible | Rechazado hasta obtener términos escritos |
| ToyADMOS / ToyADMOS2 | Máquinas de juguete; línea DCASE | Dominio no industrial y posible linaje DCASE | Rechazado salvo dictamen de independencia y dominio |
| DCASE 2023–2024 Task 2 y posteriores del mismo linaje | Detección de anomalías en máquinas | Derivado de MIMII/ToyADMOS | Excluido por linaje |
| MIMII, MIMII DG, MIMII DUE | Fan, pump, slider, valve, gearbox, bearing | Usados en F04–F06 | Excluidos |
| CWRU, Paderborn, SEU, IMS/NASA, MFPT, Ottawa | Rodamientos, engranajes y maquinaria | Vibración o corriente, sin canal acústico aéreo documentado | Excluidos para este fin; no se extrapola vibración a presión aérea |
| ESC-50, UrbanSound8K, AudioSet, SONYC | Sonido ambiental o urbano | No industrial; licencia y procedencia heterogéneas | Excluidos por dominio |

No se inventan DOI, URL, licencia, número de activos ni canales. Cualquier dato que no pueda contrastarse en el registro oficial queda como **no verificado**.

### 4.1 Registro del banco primario seleccionado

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

Diseño F06 admisible: builds A/B/C como dominios/activos; transferencia entre builds y adaptación intra-build con sesiones separadas. Es una prueba de **domain shift** en fabricación aditiva, no una confirmación universal para maquinaria rotativa.

Limitaciones: dominio de impresión 3D; clips mono; frecuencia de muestreo no declarada en la ficha; formato 7z; etiquetas por auditar. La admisión queda condicionada a inventario, hashes, anotaciones y particiones verificadas por custodio independiente. Hasta entonces, el banco está **seleccionado, no admitido**, y F06 sigue indeterminado. Si la aprobación exige representatividad de maquinaria rotativa, este banco no basta: se requiere un banco adicional con licencia escrita; no se usará MAFAULDA sin términos.

### 4.2 Reserva secundaria: válvulas

El conjunto “Sounds of valves in heating systems for classification and condition monitoring” (Potočnik, Vodopivec y Susič; Universidad de Liubliana; Mendeley `y6fkrybb32/2`; DOI `10.17632/y6fkrybb32.2`; CC BY 4.0; 427 sonidos de 3 s; clases FlowNoise, Rattling, Whistling y Cavitation) sirve solo como validez externa específica de válvulas. No es el banco primario: MP3 con pérdida, sin metadatos de activo/sesión y sin frecuencia de muestreo declarada. No permite inferencia entre activos ni identidad de PCM.

### 4.3 MAFAULDA: no admitido

MAFAULDA (UFRJ) tiene 1 951 registros de 5 s, 50 kHz, ocho columnas con micrófono y seis estados. Es técnicamente relevante, pero la página oficial no muestra licencia ni términos de uso. Se rechaza hasta obtener términos escritos; no se descarga. Su presencia no autoriza su uso.

### 4.4 Fuentes de verificación

- [Zenodo 23068430](https://zenodo.org/records/23068430) · [DOI](https://doi.org/10.5281/zenodo.23068430)
- [Mendeley `y6fkrybb32/2`](https://data.mendeley.com/datasets/y6fkrybb32/2) · [DOI](https://doi.org/10.17632/y6fkrybb32.2)
- [Artículo de válvulas](https://doi.org/10.1016/j.apacoust.2020.107736)
- [MAFAULDA, UFRJ](https://www02.smt.ufrj.br/~offshore/mfs/page_01.html)
- [Documentación ASD3DP](https://github.com/LUDO-Lab-Research/ASD3DP) · [Paper DCASE 2026](https://dcase.community/documents/workshop2026/proceedings/DCASE2026Workshop_Kim_5.pdf)

## 5. Fuentes y búsqueda

Fuentes admisibles: Zenodo, Mendeley Data, IEEE DataPort, Dryad, repositorios institucionales, institutos nacionales de metrología, sociedades de PHM/DCASE y bancos de ensayo universitarios con registro estable.

Cadenas de búsqueda de referencia, en inglés: `industrial machine sound dataset anomaly detection`, `pump acoustic dataset`, `valve acoustic dataset`, `fan acoustic dataset`, `gearbox acoustic dataset`, `compressor sound dataset`, `motor acoustic dataset`, `bearing acoustic emission dataset`. Se registran fecha, fuente, consulta, resultados y motivo de descarte.

Cribado:

1. Título y resumen: dominio, canal y condición.
2. Registro oficial: versión, licencia, procedencia y tamaño.
3. Canales: micrófono, fs, profundidad, formato y posición.
4. Metadatos: activo, sesión, carga, velocidad, entorno y etiquetas.
5. Solapamiento: activos, audio, particiones y derivados con la lista de exclusión.
6. Idoneidad estadística: número de activos y sesiones para el plan de potencia.
7. Custodia: posibilidad de revisión ciega y aislamiento.

## 6. Verificación antes de admitir

La verificación se ejecuta solo después de autorización y sin mezclar el banco con el entorno de desarrollo:

- Contrastar licencia y condiciones de uso en el registro oficial.
- Inventariar archivos, tamaños, formatos, fs y canales.
- Calcular SHA-256 y CRC32 de los archivos recibidos, si se autoriza la descarga en una fase posterior.
- Comprobar PCM canónico, duración y metadatos.
- Auditar duplicados y similitud con los bancos excluidos, sin confiar en una sola huella.
- Separar activo, sesión, dominio, condición y tiempo antes de ajustar.
- Revisar etiquetas y verdad de mantenimiento.
- Sellar el banco en cuarentena y entregar etiquetas ciegas al evaluador.
- Registrar cualquier exclusión, fallo o incertidumbre.

## 7. Registro documental mínimo

| Campo | Contenido |
|---|---|
| ID del candidato | Código interno, sin ruta personal |
| Título | Nombre oficial |
| Institución | Organismo o grupo responsable |
| Registro | DOI, URL oficial o identificador estable |
| Versión y fecha | Versión declarada y fecha de consulta |
| Licencia | Texto, atribución, redistribución y uso comercial |
| Canales | Micrófonos, fs, profundidad, formato y posición |
| Activos y sesiones | Conteos verificados o “no verificado” |
| Condiciones | Carga, velocidad, entorno y régimen |
| Etiquetas | Normal/anómalo, fallo y verdad documentada |
| Volumen | Tamaño y número de archivos |
| Procedencia | Origen, cadena de custodia y transformaciones |
| Exclusión | Comprobación contra MIMII/DCASE/F04–F06 y repositorio externo |
| Integridad | SHA-256, CRC32 o “pendiente de descarga autorizada” |
| Decisión | Admitido, rechazado, cuarentena o indeterminado |
| Revisor y fecha | Rol y fecha UTC |

## 8. Regla de decisión

- **Admitido**: cumple todos los criterios y la custodia independiente lo autoriza.
- **Rechazado**: incumple dominio, licencia, canal, independencia o tamaño.
- **Cuarentena**: procedencia, integridad o solapamiento no resueltos.
- **Indeterminado**: falta información que no puede suplirse sin ampliar alcance.

Un banco en cuarentena no se usa para ajuste, calibración ni evaluación. No se sustituye por otro banco “parecido” para completar una campaña.

## 9. Estado

Selección documental diseñada y banco primario **ASD3DP-DG seleccionado para admisión condicionada**. **Cero bancos admitidos, cero descargas, cero hashes de audio calculados.** No se afirma la existencia, licencia ni idoneidad de ningún candidato más allá de lo verificado en su registro oficial. La admisión y F06 quedan pendientes.
