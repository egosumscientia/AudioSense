# Acta de aceptación formal — F04

| Campo | Valor |
|---|---|
| Documento | Registro único de aceptación de F04 |
| Fecha | 2026-12-07 |
| Línea base verificada | `1571b9b` (`main`) |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.1.1 |
| Evidencia principal | `docs/F04_BANCO_SENALES.md`, `docs/evidence/f04/` |
| Decisión | **Aceptada** |
| Modalidad | Validación exclusivamente software |

## 1. Alcance aceptado

Se acepta F04 — Banco experimental de señales industriales: catálogo versionado, adquisición selectiva verificable, importación local, manifiestos, validación, particiones sin fuga, métricas de cobertura e integración desacoplada con AudioSense Core.

## 2. Evidencia verificada

| Elemento | Resultado |
|---|---|
| Recursos MIMII | 12/12 oficiales (4 familias × SNR −6/0/+6 dB) |
| Volumen adquirido | 100.243.834.344 bytes (~100,24 GB) |
| Integridad | Tamaño exacto + MD5 oficial; SHA-256 por recurso |
| Señales importadas | 192 reales (16 por recurso), 1.920 s |
| Cobertura | 4 familias, 2 condiciones, 3 SNR; 96 normales / 96 anómalas |
| Procedencia y licencia | `real` y CC BY-SA 4.0 en 192/192 |
| Integridad de manifiesto | 1,0; 192 SHA-256 y 192 `signal_id` únicos |
| Calidad de etiquetas | 1,0; 16/16 activos con ambas condiciones |
| Particiones | Estratificadas por familia, sin fuga; 8/4/4 grupos |
| Pruebas focalizadas | 40/40 aprobadas |
| Evidencias versionadas | `docs/evidence/f04/` (manifiesto, particiones, métricas, DSP, resumen) |

No se repiten validaciones ni se crean procedimientos independientes de aceptación.

## 3. Defectos críticos conocidos

No se registran defectos críticos abiertos. La corrección de metadatos de MIMII a 8 canales quedó incorporada y validada antes de la importación final.

## 4. Limitaciones residuales

1. La importación es una muestra estratificada de 192 clips; los 12 archivos completos se conservan sin importar todos sus clips.
2. Solo se analiza el canal 0 de los 8 canales de MIMII; no hay procesamiento de arreglo ni mezcla multicanal.
3. Etiquetas binarias de carpeta, sin tipo, causa ni severidad de fallo.
4. Particiones efectivas 8/4/4 grupos (50/25/25 de las señales), no 70/15/15, por el tamaño muestral.
5. Los estados `Normal`/`Anomalo` del núcleo son heurísticos, no detección validada.
6. Condiciones de ruido definidas por MIMII; no son dB SPL calibrados.
7. Sin validación física instrumental; licencia CC BY-SA 4.0 condiciona la redistribución.

Estas limitaciones no bloquean la aceptación software y se mantienen declaradas en fases posteriores.

## 5. Decisión y efecto

Se declara **F04 aceptada**. Queda habilitada F05 conforme al Plan Maestro. La aceptación no autoriza afirmaciones diagnósticas, predictivas ni de validación física.
