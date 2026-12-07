# F12 — Aplicación iOS nativa: bloqueo de entorno

| Campo | Valor |
|---|---|
| Estado | **No aceptada — bloqueada por entorno** |
| Fecha | 2026-12-07 |
| Línea base | `7a652d740f381ae92e94e0711d10e6e07f3f44e9` |
| Evidencia | `docs/evidence/f12/f12_environment.json`, `/Volumes/ADATA-1TB/audiosense/f12/environment.txt` |

## 1. Resultado

No fue posible compilar ni ejecutar una aplicación iOS nativa. El equipo dispone únicamente de **Command Line Tools** de macOS, sin Xcode ni SDK de iPhoneSimulator:

| Comprobación | Resultado observado |
|---|---|
| `xcode-select -p` | `/Library/Developer/CommandLineTools` |
| `xcodebuild -version` | Error: requiere Xcode; el directorio activo es Command Line Tools |
| `xcrun --sdk iphonesimulator --show-sdk-path` | `SDK "iphonesimulator" cannot be located` |
| `xcrun simctl list devices available` | `simctl` no disponible |
| `/Applications/Xcode*.app` | No existe |
| `swiftc --version` | Compilador disponible solo para `arm64-apple-macosx27.2.0` |

La instalación de Xcode requiere una cuenta Apple ID y una descarga autenticada de App Store o `developer.apple.com` (varios GB). No puede completarse desde esta sesión no interactiva ni con los recursos actuales (8 GiB de RAM, 67 GiB libres en el volumen de sistema).

## 2. Decisión

- **No se escribió una implementación SwiftUI no compilable** como sustituto: no cumpliría el requisito de compilar y ejecutar, y no puede declararse aceptada.
- **No se declara paridad Android/iOS.** La matriz `docs/F11_F12_PARIDAD.md` registra F12 como bloqueada, no como equivalente.
- F11 queda aceptada de forma independiente; F12 no bloquea la línea comercial por sí sola, pero F15 requiere F11 y F12.

## 3. Acciones necesarias para reanudar

1. Instalar Xcode desde App Store o `https://developer.apple.com/xcode/` con una cuenta Apple ID.
2. Ejecutar `sudo xcode-select -s /Applications/Xcode.app/Contents/Developer` y aceptar la licencia.
3. Instalar el runtime de simulador iOS (`xcodebuild -downloadPlatform iOS`).
4. Implementar SwiftUI con los mismos contratos, compilar y verificar en simulador.
5. Repetir la matriz de paridad, la comprobación de unidades/procedencia y las pruebas de adquisición/offline.
6. Actualizar Plan Maestro, evidencia y aceptación de F12.

## 4. Limitaciones registradas

- No hay validación de compilación, ejecución, permisos ni ciclo de vida en iOS.
- No hay comparación de consumo, estabilidad ni accesibilidad iOS.
- No hay implementación de `AVAudioEngine`, permisos de micrófono ni almacenamiento iOS.
- Cualquier afirmación de paridad funcional sería no verificada y, por tanto, no admitida.
