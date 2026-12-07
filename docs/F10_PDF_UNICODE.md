# F10 — PDF Unicode y fidelidad visual

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Línea base | `f0fbf76` |
| Evidencia | `docs/evidence/f10/f10_pdf_fidelity.json` |
| Fuente | Noto Sans + Noto Sans Math, SIL OFL 1.1 |
| Resultado | 23/23 comprobaciones de fidelidad |

## 1. Motivación

El PDF anterior usaba Helvetica estándar y texto ASCII normalizado, por lo que perdía tildes, `ñ`, `µ`, `±`, `≤`, `Δ` y otros símbolos. F10.4 exige que el informe enlace la señal fuente y F10.5 que conserve unidades, procedencia y trazabilidad; la pérdida de caracteres rompía la fidelidad textual.

## 2. Fuente y licencia

| Recurso | Licencia | SHA-256 |
|---|---|---|
| `backend/app/industrial/fonts/NotoSans-Regular.ttf` | SIL OFL 1.1 | `b85c38ecea8a7cfb39c24e395a4007474fa5a4fc864f6ee33309eb4948d232d5` |
| `backend/app/industrial/fonts/NotoSansMath-Regular.ttf` | SIL OFL 1.1 | `80b61fd613d3519197e64fff6f7e71fdc7f3e6526440ea4115b554ef7fd59af7` |
| `backend/app/industrial/fonts/OFL.txt` | SIL OFL 1.1 | `0dab92d0544f7b233403f14b84a663bdbfa746982eda629e7f4f9ffe1b036feb` |

Las fuentes se distribuyen con su licencia; pueden embeberse en documentos PDF. No se copió código de terceros.

## 3. Implementación

- Lectura propia de tablas TrueType `cmap`, `hmtx`, `head`, `hhea` y `maxp`.
- Objetos PDF `Type0`, `CIDFontType2`, `FontDescriptor`, `FontFile2`, `ToUnicode` y `CIDToGIDMap`.
- Codificación `Identity-H`: cada carácter se codifica como su punto Unicode BMP en dos bytes; el mapa CID→GID resuelve el glifo.
- Composición por tramos: Noto Sans cubre español, `µ`, `°`, `±`, `×`, `÷`, `²`, `³`, `Δ`, `σ`; Noto Sans Math cubre `≤`, `≥`, `≈` y otros símbolos ausentes.
- Si un carácter no existe en ninguna fuente, se usa un reemplazo ASCII controlado (`<=`, `>=`, `~`), nunca se elimina silenciosamente la línea.
- Texto extraíble mediante `ToUnicode`; la función `extract_pdf_text` permite verificar la fidelidad.

## 4. Fidelidad

| Elemento | Resultado |
|---|---|
| Español | `presión`, `operación`, `Verificación`, `ñ`, `ü` presentes |
| Matemáticas | `≤`, `±`, `≈`, `Δ` presentes |
| Unidades | `µPa`, `Hz`, `dBFS` presentes |
| Gráficos | forma de onda y espectro por activo, 4 páginas |
| Trazabilidad | SHA-256 del informe, digest de evidencia y SHA-256 por señal |
| Reproducibilidad | PDF idéntico en dos exportaciones |
| Comprobaciones | **23/23** |
| PDF con matemáticas | 1.239.160 bytes, 4 páginas |
| PDF solo texto | 613.253 bytes, 4 páginas |

La verificación visual se realizó renderizando la primera página con `qlmanage`; las tildes, `≤`, `µPa`, `±`, `Δ`, `≈` y `—` se muestran correctamente.

## 5. Limitaciones

1. Se embebe la fuente completa; no se implementa subsetting. El PDF crece a ~0,6–1,2 MB.
2. Solo se soportan caracteres BMP; emoji o caracteres fuera del plano básico se reemplazan.
3. El PDF no está firmado digitalmente.
4. No se valida con un lector PDF propietario; se usan extracción textual, estructura PDF y render de macOS.
5. La fuente no cubre todos los símbolos matemáticos; para los ausentes se usa Noto Sans Math o un reemplazo ASCII declarado.
