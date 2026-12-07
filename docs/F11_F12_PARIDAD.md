# Matriz de paridad F11 / F12

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `7a652d740f381ae92e94e0711d10e6e07f3f44e9` |
| Android | **F11 aceptada en alcance software** |
| iOS | **F12 bloqueada por entorno; no aceptada** |
| Evidencia | `docs/evidence/f11/`, `docs/evidence/f12/` |

La paridad funcional **no puede declararse**: iOS no fue compilado ni ejecutado. La columna iOS registra el estado real, no una equivalencia supuesta.

| Capacidad | Android F11 | iOS F12 | Evidencia Android |
|---|---|---|---|
| Panel, activos, sensores y salud | Implementado y verificado | No verificado | 4 activos, 8 sensores, 11 alarmas |
| Señal, espectro e indicadores DSP | Implementado y verificado | No verificado | 500 puntos; 251 bins; 16 indicadores |
| Histórico y paginación | Implementado y verificado | No verificado | 144 lecturas; 6 páginas |
| Comparación estadística | Implementado y verificado | No verificado | Welch t=0,0300; p=0,976241; d=0,01 |
| Alarmas deterministas | Implementado y verificado | No verificado | `measurement_change`; `is_diagnosis=false` |
| Adquisición simulada | Implementado y verificado | No verificado | 42 bloques; 2 gaps |
| Micrófono desacoplado | Implementado; sin señal física | No verificado | 19 bloques; permiso concedido |
| Permisos y ciclo de vida | Implementado y verificado | No verificado | `ON_STOP` detiene y libera |
| Almacenamiento y recuperación F09 | Implementado y verificado | No verificado | 61 bloques; 0 duplicados; 0 corruptos |
| Operación offline | Implementado y verificado | No verificado | Panel/señal/histórico en caché |
| Configuración de conexión | Implementado y verificado | No verificado | `f10.1`, PostgreSQL |
| Accesibilidad | Verificada parcialmente | No verificado | Rotación; fuente 130 %; descripciones |
| Unidades y procedencia | Verificadas | No verificado | `dBFS ≠ SPL`; `synthetic/real` |
| Estabilidad y recursos | Verificados | No verificado | 0 errores; PSS 87 MB; CPU 0 % |

## Conclusión

- **Android:** seis flujos aprobados contra el backend real; paridad interna entre pantallas y contratos F10.
- **iOS:** bloqueo objetivo por ausencia de Xcode/iOS SDK; no hay build, ejecución, pruebas ni métricas.
- **Paridad Android/iOS:** **no establecida**. No se usa la palabra "equivalente" para iOS.
- **Sincronización:** F09/F10 no definen ingesta de audio; Android implementa persistencia/recuperación local y consulta al servidor. No hay sincronización de audio entre plataformas.
- **Reanudación:** completar las acciones de `docs/F12_IOS.md` y repetir esta matriz.

## Limitaciones comunes

1. Sin calibración ni validación instrumental; dBFS no es SPL.
2. Análisis `/analyze` heurístico no validado; no es diagnóstico.
3. Sin pérdida silenciosa demostrada en Android: gaps explícitos y recuperación idempotente; no se probó transporte de audio porque no existe contrato.
