# Acta de aceptación — F06.2 (alcance de adquisición e inventario)

| Campo | Valor |
|---|---|
| Documento | Registro único de aceptación del alcance de datos de F06.2 |
| Fecha | 2026-12-07 |
| Línea base | `f1a5f8c` (`main`) |
| Evidencia | `docs/F06.2_AMPLIACION_BANCO.md`, `docs/evidence/f06_2/` |
| Decisión | **Aceptada en alcance de adquisición e inventario**; no implica aceptación de F06 ni capacidad de detección |

## 1. Alcance aceptado

Se acepta la adquisición, verificación, inventario, auditoría de independencia y diseño de particiones de MIMII DUE y MIMII DG, con almacenamiento exclusivo en ADATA y sin entrenamiento.

## 2. Evidencia verificada

| Elemento | Resultado |
|---|---|
| Archivos oficiales | 15/15 (DUE 10, DG 5), 13.814.287.641 bytes |
| Integridad | Tamaño oficial, MD5 de Zenodo y SHA-256; 15/15 con sidecar |
| Cobertura | 54.432 WAV, 45 activos, 6 familias (nuevas gearbox y bearing) |
| Independencia | 0 candidatos CRC32+tamaño; 0 solapamiento SHA de muestras con MIMII original |
| Particiones | DUE 00 fit, 01 validation, 02 reservado; DG confirmatorio externo; DUE 03–05 entrenamiento adicional reservado |
| Licencias | DUE CC BY-NC-SA 4.0; DG CC BY 4.0 según registro oficial |
| Espacio | 359,5 GiB libres al cierre |

## 3. Limitaciones

1. MIMII DUE es no comercial; no se autoriza su uso para desarrollo comercial ni se usó para entrenamiento/selección/calibración.
2. MIMII DG no se inspeccionó a nivel de audio; su SHA-256 señal a señal queda para confirmación.
3. La identidad física de secciones es una aproximación declarada; no se asume independencia física más allá de `familia/sección`.
4. La auditoría CRC32 es indicativa de igualdad exacta; no sustituye SHA-256 señal a señal.
5. No hay validación física ni calibración metrológica.

## 4. Decisión y efecto

Se declara **F06.2 aceptada únicamente en su alcance de adquisición e inventario**. Las evidencias F04–F06.1 y F06.2 se preservan. F06 sigue **no aceptada**; no se declara detección y no se inicia F07.

Cualquier uso posterior de MIMII DUE requiere autorización de licencia suficiente. Cualquier modificación de las particiones reservadas requiere autorización previa.
