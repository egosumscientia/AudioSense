# AS-VAL-03-F · Registro de congelación

| Campo | Registro |
|---|---|
| Versión | 1.0 |
| Fecha UTC | 2026-12-13 |
| Aprobador | Responsable del proyecto, por aprobación expresa registrada en la Oleada I |
| Alcance | AS-VAL-03, AS-VAL-03.1, AS-VAL-03.2, protocolos, cobertura, catálogo, tolerancias y presupuestos EXP-01 |
| Ejecución experimental | No iniciada |
| Cambios de código funcional | Ninguno |
| Commit/push | Autorizados expresamente en la misma aprobación |

## 1. Efecto de la congelación

Quedan congelados la jerarquía de tolerancias, las claves X/N/V/F/L/B, la excepción P21, los criterios de frecuencia `fs/(2N_fft)` y nivel `0,05 dB`, las reglas L/H, los presupuestos EXP-01, el mapa G0–G5 → AS-VAL-04–15, la cobertura de 103 registros y los 30 casos.

Toda modificación posterior exige nueva versión, justificación documentada, nueva aprobación y registro de hashes. No se cambia una tolerancia, un caso confirmatorio ni un presupuesto después de observar resultados.

## 2. Condiciones que permanecen abiertas

La congelación **no** admite ningún banco acústico, **no** confirma la disponibilidad del hardware ni de la cadena PostgreSQL/FastAPI/Next.js/Chromium, **no** valida Android, **no** confirma fuentes de datos de E17/E20 y **no** convierte EXP-01 en una capacidad medida.

- F06: ASD3DP-DG seleccionado, no admitido; sin descarga. F06 sin aceptación científica.
- G3/G4: pendientes de disponibilidad real y de ejecución autorizada.
- H02/H07: presupuesto congelado; si el entorno no lo satisface, el escalón es indeterminado.
- Dictamen por capacidad: pendiente de las campañas correspondientes.

## 3. Hashes SHA-256

Calculados con `shasum -a 256` sobre el contenido UTF-8 congelado. El registro de congelación no se incluye a sí mismo.

| Archivo | SHA-256 |
|---|---|
| `AS-VAL-03.md` | `cf2c8eebaef9121b07746e5f44caf2de7d4c114c775e551b69333f10b0db8862` |
| `AS-VAL-03.1.md` | `0ef8f32ccd820b87b8595fe9dfa26c8eced67e33df2784b4467cdeef746f9243` |
| `AS-VAL-03.2.md` | `b55de187f8165357ffe4613dbb9c9a773b65f9e7dae239cc1c35100cbb315c97` |
| `AS-VAL-03_COVERAGE.csv` | `5667767f194f4de4774d75c10ae30dc689f11267d65d88277d8ec5348bc82bf2` |
| `AS-VAL-03_CASES.csv` | `46a82d85559cc146dcc116c82d87d3e4dbe8982b19de2990968a8544b923970e` |
| `AS-VAL-03_STATIC.md` | `4f31ff6bcd02aaaaf6e65fa1918d405a1b0f9d0ba0307c191fa4b8df7d2ad8af` |
| `AS-VAL-03_DYNAMIC.md` | `619772fdd8b60ceedfdfd5512ad42463503a372757a42ac72497eaf829072e77` |
| `AS-VAL-03_CORPORA.md` | `c88e5570ef6b0d6396532fc476f6d3d300a298e90358e47931744de92a4c119d` |
| `AS-VAL-03_STATISTICS.md` | `c30a3c6eee893f9953998685b2a39c757efd19fb64dfebb1db7e103c58fee407` |
| `AS-VAL-03_SIMULTANEOUS.md` | `b77aa1f874070e8744341f1a514b1dea698d808acd6e2201c387cd6a7fbcf1bc` |
| `AS-VAL-03_INTEGRAL.md` | `7c94395d5aff447a4879c0c098812c5145d38c02fda718a6ea693d9e8e875f75` |
| `AS-VAL-03_PERFORMANCE.md` | `f66657b33cc3b2ff23eb5f076b394517eb6d85702b00fa4edfe1f4e8ff599e48` |
| `AS-VAL-03_CUSTODY.md` | `618f9fa974301dccf90b6732cdf6a1e66b8db3d2ce4e088ad93094c5a5aacad3` |
| `README.md` | `9fc6eb3e5af3ff18eda3c8bfacc99cfe8412805a370ba1928fa05ffd4e886d0a` |

## 4. Claves habilitadas

X, N, V, F, L, B y la excepción P21 `≤10⁻⁸`. La clave N es `≤10⁻⁹ + 10⁻⁶·|referencia|`. La frecuencia usa `fs/(2N_fft)` solo para tono aislado noiseless con argmax y ventana declarada; el nivel `0,05 dB` solo para RMS temporal noiseless con `|δ|≤0,0114`. Fuera de dominio: inaplicable, sin dictamen.

## 5. Verificación

Cualquier verificación posterior compara el SHA-256 del archivo con esta tabla. Una discrepancia invalida la evidencia derivada y detiene la compuerta afectada. Las correcciones no sobrescriben: emiten versión nueva y conservan esta.
