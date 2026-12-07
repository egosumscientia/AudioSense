# Inventario industrial F09.1

Este directorio contiene el inventario de familias tecnológicas y modelos representativos para la adquisición industrial multisensor de AudioSense.

| Archivo | Uso |
|---|---|
| `inventory.json` | Fuente de verdad legible por software |
| `inventory.schema.json` | Esquema JSON 2020-12 de validación |
| `INVENTORY.md` | Resumen derivado y conteos |
| `COMPATIBILITY.md` | Matriz C0–C5 actualizada solo con evidencia demostrada |
| `F09.8_CRITERIA.md` | Criterios cuantitativos pre-registrados |
| `FIELDBUS_ROUTES.md` / `DAQ_ROUTES.md` | Rutas de integración no implementadas |

## Generación y validación

```bash
cd backend
.venv/bin/python scripts/f09x_inventory.py
.venv/bin/pytest tests/test_f09x_inventory.py -q
```

## Campos de cada ficha

- **Identificación:** `id`, `category`, `family`, `manufacturer`, `model`.
- **Magnitud:** `magnitude`, `units`, `resolution`, `sample_rate_hz`, `bandwidth_hz`.
- **Cadena de señal:** `power`, `conditioning`, `calibration`, `interface`, `protocol`.
- **Integración:** `adapter_required`, `sdk`, `license`, `restrictions`.
- **Evidencia:** `documentation`, `level`, `evidence`, `limitations`, `notes`.

`null` o `n/a` significa que el dato no aplica o no se ha verificado; no se rellena por inferencia.

## Niveles

| Nivel | Significado | Evidencia |
|---|---|---|
| C0 | Inventariado | Ficha con fabricante y modelo |
| C1 | Compatibilidad documentada | Documentación oficial de interfaz/protocolo |
| C2 | Adaptador implementado | Código y prueba focalizada |
| C3 | Simulación/emulación | Perfil simulado y evidencia |
| C4 | Hardware real | Captura con equipo físico |
| C5 | Industrial | Ensayo en planta y trazabilidad metrológica |

Un nivel C1 acredita que la interfaz o protocolo está documentado, **no** que AudioSense sea compatible con el equipo. Un adaptador genérico de protocolo no demuestra el mapa de registros ni el comportamiento eléctrico de un modelo concreto. C4/C5 no se atribuyen sin hardware real.

## Universo y exclusiones

El inventario cubre familias y modelos representativos de catálogos públicos. Excluye equipos de seguridad certificados sin documentación suficiente, protocolos propietarios sin especificación pública, instrumentación médica/aeroespacial, metrología primaria y modelos descatalogados sin documentación vigente (salvo legado declarado). Véase `universe` en `inventory.json`.

## Actualización de compatibilidad

La matriz solo se actualiza con resultados demostrados por `backend/scripts/f09x_validate.py` y las pruebas focalizadas. Las validaciones físicas, metrológicas e industriales se registran por separado como pendientes.
