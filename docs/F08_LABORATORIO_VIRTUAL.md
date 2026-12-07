# F08 — Laboratorio virtual y adquisición

| Campo | Valor |
|---|---|
| Estado | Completado técnicamente; aceptación formal pendiente |
| Fecha | 2026-12-07 |
| Línea base | `493079a` (`main`) |
| Dependencia | F05 aceptada; núcleo DSP reutilizado |
| Alcance | Sensores simulados, fuentes, escenarios, adquisición y alarmas deterministas |
| Fuera de alcance | F09, hardware real, calibración metrológica |

## 1. Arquitectura

| Módulo | Responsabilidad |
|---|---|
| `app/lab/sensors.py` | Ganancia, ancho de banda causal, ruido gaussiano, cuantización y saturación por canal |
| `app/lab/sources.py` | Tono, armónicos, AM, impulsos, resonancia amortiguada, ruido y perturbaciones |
| `app/lab/scenarios.py` | Escenario reproducible con semilla, unidades, verdad numérica y manifiesto |
| `app/lab/acquisition.py` | Protocolo `AcquisitionSource` y fuente simulada por bloques |
| `app/lab/alarms.py` | Umbrales deterministas rotulados `measurement_change`, no diagnóstico |

No se modifica el núcleo DSP. Los módulos del laboratorio no importan FastAPI, SQLAlchemy ni `app.lab.safety`.

## 2. Modelos y ecuaciones

### 2.1 Sensor

Para cada canal, con ganancia `g`, ancho de banda `B`, ruido `σ` y cuantización de `b` bits:

```text
y = g·x
y = lowpass_causal(y; B)
y = y + n,     n ~ N(0, σ²)
Δ = 2·FS / 2^b
y = clip(round(y/Δ)·Δ, -FS, FS)
```

El filtro reutiliza `core.filters` en modo causal. La sensibilidad, el ancho de banda y el ruido son parámetros sintéticos; la calibración física se declara **pendiente** [iso16063_1]. Los metadatos del sensor y la trazabilidad siguen el concepto de identificación/TEDS [ieee21451_4]. Unidades y análisis dimensional se apoyan en [nist_sp811e2008].

### 2.2 Fuente

Modelo aditivo con verdad conocida:

```text
x(t) = A·sin(2πf_eff t + φ)
     + Σ_k A_k·sin(2πk f_eff t)
     + modulación AM (1 + m·cos(2πf_m t))
     + impulsos + resonancia amortiguada + ruido
```

`f_eff = f0 + Δf`. Las perturbaciones son parámetros explícitos del escenario; no representan un fallo físico. La base teórica de espectros, AM y ventanas está en [smith2011sasp], [smith2007dft], [harris1978].

### 2.3 Alarmas deterministas

```text
alarma = (valor > umbral) o (valor < umbral)
```

La salida es `measurement_change`, `is_diagnosis=False`; no identifica causa, fallo ni gravedad. No sustituye F06/F07/F14.

## 3. Escenarios generados

Datos y resultados en `/Volumes/ADATA-1TB/audiosense/f08/`; no se versionan WAVs.

| Escenario | SR / canales | Verdad |
|---|---|---|
| `acoustic_nominal` | 16 kHz / 1 | 1.000 Hz, armónicos 2.º/3.º, ruido |
| `acoustic_harmonic` | 16 kHz / 1 | 500 Hz, armónicos 0,2/0,1 |
| `acoustic_modulated` | 16 kHz / 1 | AM 50 Hz, profundidad 0,5 |
| `acoustic_transient` | 16 kHz / 1 | impulsos 20 Hz + resonancia 1.200 Hz |
| `vibration_2ch` | 25,6 kHz / 2 | 120 Hz, acelerómetro sintético |

## 4. Validación

Tolerancias declaradas: frecuencia dominante dentro de 2 bins (`2·sr/N`); armónicos dentro del 10 % de amplitud; modulación dentro de 1 Hz; ruido del sensor dentro del 10 %; repetibilidad exacta por SHA-256; reconstrucción de adquisición exacta.

| Escenario | Frecuencia esperada/observada | Error | RMS dBFS | Alarmas |
|---|---|---|---|---|
| acoustic_nominal | 1.000 / 1.000 Hz | 0 Hz | -10,65 | Cambio medible |
| acoustic_harmonic | 500 / 500 Hz | 0 Hz | -11,55 | Cambio medible |
| acoustic_modulated | 2.000 / 2.000 Hz | 0 Hz | -12,99 | Cambio medible |
| acoustic_transient | 300 / 300 Hz | 0 Hz | -16,81 | Cambio medible |
| vibration_2ch | 120 / 120 Hz | 0 Hz | -16,02 | Cambio medible |

- Repetibilidad con misma semilla: **5/5**; semilla distinta altera la señal: **5/5**.
- Reconstrucción por bloques de adquisición: **5/5** exacta.
- Armónicos: todos dentro del 10 %; modulación: 0 Hz de error.
- Ruido del sensor: 0,01004 observado vs 0,01 esperado (error relativo 0,43 %); paso de cuantización 3,05e-5.
- Todas las alarmas son `measurement_change`; ninguna es diagnóstico.
- Pruebas focalizadas: 10/10 aprobadas.

## 5. Aislamiento, procedencia y trazabilidad

- Todo escenario declara `provenance: synthetic`, `not_a_fault_diagnosis: true`, semilla, unidades y sensor.
- El laboratorio no escribe en producción ni usa la base de datos; los WAVs y manifiestos viven en ADATA.
- No hay hardware obligatorio, Docker, Colima, descargas nuevas ni dependencias entre repositorios.
- La calibración física y la validación instrumental siguen pendientes; los sensores son modelos, no instrumentos calibrados.

## 6. Evidencias

- `docs/evidence/f08/f08_validation.json`: validación, métricas y alarmas.
- `docs/evidence/f08/f08_manifest.json`: manifiesto de escenarios, hashes, unidades y verdad.
- `docs/scientific/`: fuentes, fichas y trazabilidad.
- `backend/scripts/f08_generate.py`: reproducción.

```bash
cd backend
.venv/bin/python scripts/f08_generate.py <raiz-adata>/audiosense/f08
```

No se inicia F09.
