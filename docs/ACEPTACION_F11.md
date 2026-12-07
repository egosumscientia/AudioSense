# Aceptación F11 — Aplicación Android nativa

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `7a652d740f381ae92e94e0711d10e6e07f3f44e9` |
| Documento técnico | `docs/F11_ANDROID.md` |
| Evidencia | `docs/evidence/f11/f11_build.json`, `docs/evidence/f11/f11_emulator.json` |
| Resultado | **F11 aceptada en alcance software** |

## 1. Criterios

| Criterio | Verificación | Resultado |
|---|---|---|
| Aplicación verdaderamente nativa | Kotlin + Compose; sin WebView ni wrapper | Cumple |
| Dashboard, activos, sensores y salud | Panel con 4 activos, 8 sensores, 11 alarmas, salud y procedencia | Cumple |
| Señales, espectros, DSP e históricos | 500 puntos de onda, 251 bins, 16 indicadores del backend y 144 lecturas paginadas | Cumple |
| Comparación y alarmas deterministas | Welch/Student/Cohen en backend; alarmas `measurement_change` | Cumple |
| Adquisición simulada y micrófono desacoplado | 42 bloques simulados; 19 bloques de micrófono; `AudioRecord` | Cumple en software |
| Permisos, ciclo de vida y almacenamiento | `RECORD_AUDIO`, parada en `ON_STOP`, `filesDir`, respaldo deshabilitado | Cumple |
| Operación offline | Panel, señal e histórico desde caché; error de red explícito | Cumple |
| Sincronización y recuperación F09 | Formato `ASB1`, CRC32/SHA-256, truncado de cola, deduplicación, 61 bloques tras `force-stop` | Cumple; ingesta servidor no definida por F09/F10 |
| Configuración de conexión | Prueba real: esquema `f10.1`, PostgreSQL | Cumple |
| Compilación y ejecución en emulador | Android 15 API 35; APK 11.032.704 bytes; 6/6 flujos | Cumple |
| Estabilidad y recursos | 0 errores `AndroidRuntime`; PSS 87 MB; CPU 0 % en reposo | Cumple |
| Accesibilidad | Rotación, escala 130 %, etiquetas y descripciones de gráficos | Cumple con limitación visual menor |
| Unidades y procedencia | `dBFS ≠ SPL`; `synthetic/real`; `heuristic_estimate`; no diagnóstico | Cumple |
| F06/F07/F14 intactas | Sin cambios ni uso | Cumple |
| F13/F15 no iniciadas | Sin implementación | Cumple |
| Sin Docker, Colima, hardware ni datasets nuevos | Solo SDK/emulador local y backend existente | Cumple |

## 2. Pruebas

- **16/16** pruebas unitarias: vectores SHA-256/CRC32/IEEE 754, WAV, formato F09, corrupción/truncado, duplicados, orden, segmentos, buffer y gaps.
- **6/6** flujos en emulador: panel, señal, histórico, comparación, adquisición/análisis y offline.
- **0** errores de lint; **4** avisos informativos de versiones disponibles.
- **0** errores de ejecución Android.
- Evidencias: capturas, volcados de UI, lint, pruebas y APK en `/Volumes/ADATA-1TB/audiosense/f11/verification/`.

## 3. Limitaciones residuales

1. Sin dispositivo físico ni validación instrumental; micrófono del emulador sin señal acústica real.
2. Sin endpoint de ingesta F09/F10: la sincronización de adquisición es local; no se sube audio.
3. Un solo emulador Android 15 arm64; no hay matriz de dispositivos.
4. `/analyze` es heurístico no validado; no es diagnóstico ni alarma F10.
5. Etiquetas de la barra inferior se parten a escala de fuente 130 %.
6. Sin informes, PDF ni plano en móvil; el alcance F11 es operación y consulta.

## 4. Ratificación

La aplicación compila, se instala, se ejecuta y completa los flujos requeridos contra el backend PostgreSQL, conservando contratos, unidades, procedencia e integridad F09. No se introducen estimadores científicos ni se presentan resultados heurísticos como diagnóstico. Se **acepta F11 en alcance software**.

**F12 no se acepta**: el entorno carece de Xcode y del SDK de simulador iOS; no se declara paridad Android/iOS. Detalle en `docs/F12_IOS.md`.
