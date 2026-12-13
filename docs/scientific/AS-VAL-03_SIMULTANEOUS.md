# AS-VAL-03-X · Comparación simultánea en tiempo real

| Campo | Estado |
|---|---|
| Tipo | Protocolo de comparación simultánea |
| Estado | **CONGELADO v1.0** por aprobación expresa del 2026-12-13; sin ejecución |
| Entregable | AS-VAL-03, punto 7 |
| Ejecución | Ninguna en esta fase |
| Alegación | Identidad de entrada lógica y equivalencia de resultados; **no** simultaneidad física ni calibración |

## 1. Objetivo y frontera de la alegación

El objetivo es verificar que AudioSense y un analizador externo reciben **los mismos bytes en el mismo instante lógico** y producen resultados equivalentes, sin compartir rutinas, resultados ni recursos de cómputo del sistema medido.

La comparación demuestra identidad digital y equivalencia de cálculo. No demuestra simultaneidad metrológica, sincronización trazable, calibración del frente analógico ni exactitud física. Para sensores físicos, la división es digital después de un único ADC; la calibración del frente analógico se trata por separado.

## 2. Contrato del emisor

El emisor externo no importa AudioSense. Cada bloque declara:

| Campo | Contenido |
|---|---|
| Sesión | Código experimental único |
| Bloque | Identificador y contador monotónico |
| Secuencia | Orden creciente sin huecos |
| Canal | Índice y mapa declarado |
| Frecuencia | fs exacta |
| Formato | Codificación, profundidad, endianness |
| Índice inicial | Muestra inicial del bloque |
| Longitud | Número exacto de muestras |
| SHA-256 | Hash del bloque antes de cualquier mezcla o remuestreo |
| Tiempo | UTC y reloj monotónico del emisor |
| Semilla | Semilla del generador, si aplica |

Los bytes se duplican sin recodificar. El hash se calcula antes de mezclar, remuestrear, cuantizar o aplicar ganancia. Una diferencia de hash detiene la comparación; no se “corrige” alineando las señales.

## 3. Topologías

| Topología | Procedimiento | Límite |
|---|---|---|
| Archivo | Bifurcar el WAV completo y entregar la misma copia a ambas rutas | No mide tiempo real |
| Flujo | El emisor entrega bloques idénticos a AudioSense y al analizador por colas separadas | Requiere control de orden y pérdida |
| Sensor físico | Un único ADC; división digital después de la conversión | La calibración analógica se declara aparte |
| Sensor físico con dos ADC | **No admite** la comparación principal | Introduce dos frentes y dos relojes |

En flujo se registra la política de contrapresión. Para comparación de resultados, el emisor puede esperar; para rendimiento, emite en abierto y registra pérdidas. No se confunden ambas campañas.

Se registra el tiempo de emisión y de recepción por bloque. La comparación se invalida si el orden difiere, si hay pérdida o duplicado no declarado, o si el desfase de entrega supera un periodo de bloque (64 ms en el escenario base). Se publican p50/p95/p99 del jitter y los descartes. La cota de un periodo es una propuesta de ingeniería derivada de la definición del bloque, no un límite metrológico.

## 4. Relojes y alineación

- Se mide el desfase de relojes al inicio y al final de la sesión.
- Se corrige la deriva linealmente y se declara la incertidumbre.
- Se conserva la hora UTC para procedencia y el reloj monotónico para intervalos.
- La fuente de sincronización se declara; no se atribuye trazabilidad metrológica.
- Se invalida la comparación si el desfase excede **1 muestra** para alineación o **1 ms** entre relojes.
- No se alinea la referencia por el resultado que se pretende verificar.
- Una invalidación de reloj no es un fallo de AudioSense; se registra como comparación inválida.

## 5. Análisis congelado

Antes de emitir se congelan, para ambas rutas: rejilla, ventana, fase, normalización, filtros, tratamiento de extremos, selección de canal y redondeo. Las dos implementaciones usan los mismos parámetros declarados, pero no comparten código.

No se cambia un parámetro después de ver la salida. Si un parámetro no estaba definido, la comparación se detiene y se documenta la brecha.

## 6. Controles

La suite incluye, como mínimo:

- Silencio, DC, impulso, Nyquist.
- Tonos coherentes y desplazados.
- Chirp y AM.
- Ruido con semilla registrada.
- Captura industrial independiente con carga y estado de máquina documentados mediante códigos.
- Controles negativos: canal incorrecto, bloque omitido, bloque duplicado y hash alterado.

Los controles negativos deben fallar de forma observable. Un control negativo que “pasa” invalida el procedimiento.

## 7. Criterios de aceptación

| Elemento | Criterio |
|---|---|
| Bytes, canales, IDs, conteos y máscaras | X: coincidencia exacta; cero discrepancias |
| Decisiones deterministas | X: misma decisión |
| Números float64 | N: `≤10⁻⁹ + 10⁻⁶·\|referencia\|` |
| P21 con el mismo oráculo | `≤10⁻⁸` absoluto |
| Pico espectral | `≤fs/(2N_fft)` para tono aislado noiseless con argmax |
| Niveles | `≤0,05 dB` solo en RMS temporal noiseless con `\|δ\|≤0,0114` |
| Desfase entero | `≤1 muestra` |
| Deriva programada | `≤1 ppm` |
| Remuestreo | Pico `<10 Hz`; RMS relativo `<0,02` |
| Correlación con proceso | `\|r\|>0,98`; error de retardo `<0,02 s` |
| Claves de campos publicados | 100 % de claves, unidades, procedencia y clasificaciones conciliadas |
| Entrega en flujo | Orden conservado; cero pérdidas o duplicados no declarados; jitter ≤ un periodo de bloque |
| Presentación | V: media unidad de la última cifra publicada |

D05 y D09 se informan con sesgo, dispersión y falsos avisos por condición; no se acepta utilidad industrial sin margen y coste de error. Los casos digitales no se extrapolan a metrología.

## 8. Procedimiento

1. Congelar SHA, versiones, parámetros, semillas y tolerancias.
2. Generar la entrada y calcular SHA por bloque.
3. Verificar que ambas rutas reciben bytes idénticos antes de procesar.
4. Medir desfase de relojes al inicio.
5. Emitir con barrera de inicio y secuencia monotónica.
6. Recoger salidas y verificar orden, conteos, huecos y duplicados.
7. Comparar primero lo discreto y después lo numérico.
8. Medir desfase de relojes al final y corregir deriva.
9. Detenerse en la primera divergencia y conservarla.
10. Registrar exclusión, fallo o invalidación.

## 9. Evidencia

Se conservan: contrato del emisor, hashes por bloque, relojes, comandos, versiones, salidas de ambas rutas, manifiesto, desfase inicial y final, invalidaciones y dictamen. La custodia se rige por [`AS-VAL-03_CUSTODY.md`](AS-VAL-03_CUSTODY.md).

## 10. Estado

Protocolo simultáneo diseñado, no ejecutado. No se emitió audio, no se midieron relojes y no se emitió dictamen.
