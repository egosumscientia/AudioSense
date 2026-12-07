# F04 — Banco experimental de señales industriales

| Campo | Valor |
|---|---|
| Fase | F04 |
| Estado técnico | Completado; validación experimental con MIMII completo; aceptación formal registrada (`docs/ACEPTACION_F04.md`) |
| Fecha | 2026-12-07 |
| Dependencia | C01–C03 aceptadas (`docs/ACEPTACION_C01_C03.md`) |
| Alcance | Adquisición, manifiestos, validación, particiones, métricas e integración DSP |
| Fuera de alcance | F05, diagnóstico, predicción y cualquier validación física |

## 1. Arquitectura

```text
Catalogo versionado (JSON)
        |
        v
Adquisicion selectiva + SHA-256 / MD5 oficial
        |
        v
Importacion local -> manifiesto (JSON) + reporte de rechazos
        |
        v
Validacion / particiones / metricas
        |
        v
ManifestSignalBank (adaptador) --> app.core.ports.SignalSource
        |
        v
app.core.audio.analyze_signal (nucleo DSP, sin framework)
```

- `backend/app/datasets/` contiene el banco y sus adaptadores.
- `backend/app/core/` no importa `app.datasets`, `app.lab`, FastAPI ni SQLAlchemy.
- El audio nunca se copia ni modifica durante la importación: solo se lee.
- Las señales se almacenan fuera de Git; se versionan catálogo, manifiestos, código y documentación.

## 2. Catálogo versionado

Catálogo vigente: `backend/app/datasets/catalogs/mimii_v1.json` (versión `1.0.0`).

Dataset incorporado: **MIMII** (Zenodo, registro 3384388, DOI `10.5281/zenodo.3384388`).

| Campo | Valor |
|---|---|
| Procedencia | `real` |
| Licencia | CC BY-SA 4.0 |
| Familias | `fan`, `pump`, `slider`, `valve` |
| Condiciones | `normal`, `abnormal` |
| Muestreo | 16 kHz, 8 canales, clips de 10 s |
| Recursos | 12 archivos ZIP (4 familias × ruido −6/0/+6 dB) |
| Tamaño por archivo | ~6,9–10,9 GB |
| Integridad oficial | MD5 publicado por Zenodo; SHA-256 se fija en la primera adquisición verificada |

No se incorporan otros conjuntos: MIMII cubre las familias industriales previstas y su licencia es compatible. Cualquier incorporación futura exige ampliar el catálogo con fuente oficial, licencia y huellas, sin ampliar el alcance de F04.

## 3. Procedimiento de adquisición

Requisitos: conexión a la fuente oficial, espacio libre suficiente y hash oficial. Cada recurso se adquiere de forma explícita; no se descargan datasets ajenos al catálogo ni se habilitan descargas implícitas en pruebas o CI. La validación de F04 adquirió los 12 recursos oficiales de MIMII de forma selectiva y verificada.

```bash
export AUDIOSENSE_DATA_ROOT="<raiz-externa>"
cd backend

# 1. Consultar el catálogo y elegir un unico recurso.
python -m app.datasets.cli catalog

# 2. Adquirir de forma selectiva. Verifica el MD5 oficial de Zenodo.
python -m app.datasets.cli download \
  --resource mimii-fan-0db \
  --dest "$AUDIOSENSE_DATA_ROOT/mimii/archives"

# 3. Fijar y reutilizar SHA-256 en adquisiciones posteriores.
python -m app.datasets.cli download \
  --resource mimii-fan-0db \
  --dest "$AUDIOSENSE_DATA_ROOT/mimii/archives" \
  --sha256 "$(cut -d' ' -f1 "$AUDIOSENSE_DATA_ROOT/mimii/archives/0_dB_fan.zip.sha256")"

# 4. Para reanudar una descarga interrumpida sin repetir bytes:
curl -L --fail --retry 8 -C - -o "$AUDIOSENSE_DATA_ROOT/mimii/archives/<archivo>.part" "<url-oficial>"
```

- El archivo se escribe en un temporal y solo se promueve si la huella coincide.
- Un desajuste elimina el temporal y **nunca sobrescribe** un archivo existente.
- `--max-bytes` impone un límite explícito cuando se requiera.
- El CLI escribe un sidecar `<archivo>.sha256`, reutilizado automáticamente.
- Los ZIP son datos no confiables: se extraen en un directorio nuevo y aislado; el banco no ejecuta su contenido.

## 4. Importación local y manifiesto

Estructura esperada tras extraer un ZIP de MIMII:

```text
<raiz>/<familia>/<activo>/<condicion>/<clip>.wav
ejemplo: fan/id_00/normal/00000000.wav
```

```bash
python -m app.datasets.cli import \
  --resource mimii-fan-0db \
  --root "$AUDIOSENSE_DATA_ROOT/mimii/extracted/mimii-fan-0db" \
  --manifest "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii-fan-0db.json" \
  --report "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii-fan-0db.rejected.json"
```

El manifiesto incluye, por señal: `signal_id`, `dataset_id`, `resource_id`, `source`, `license`, `provenance`, `machine_family`, `asset_id`, `condition`, `labels`, `sample_rate_hz`, `channels`, `duration_s`, `sha256` y `relative_path`. La raíz absoluta no se almacena: el manifiesto es portable junto con la raíz declarada al usarlo.

Se rechazan sin alterar originales:

- archivos ilegibles, corruptos, vacíos o con NaN/Inf;
- frecuencia o canales distintos de los catalogados;
- rutas fuera de la raíz o enlaces simbólicos;
- estructura distinta de `<familia>/<activo>/<condicion>/<archivo>.wav`;
- duplicados exactos por SHA-256;
- familias o condiciones no catalogadas.

Validación posterior:

```bash
python -m app.datasets.cli validate \
  --manifest "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii-fan-0db.json" \
  --root "$AUDIOSENSE_DATA_ROOT/mimii/extracted/mimii-fan-0db" \
  --verify-files --verify-audio
```

## 5. Particiones sin fuga

```bash
python -m app.datasets.cli partition \
  --manifest "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii_all_12.json" \
  --out "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii_all_12.partitions.json" \
  --seed 42 --stratify-by machine_family
```

- Particiones objetivo: `train` 70 %, `validation` 15 %, `evaluation` 15 % (configurables y normalizadas).
- Agrupación por defecto: `dataset_id + machine_family + asset_id`.
- `--stratify-by machine_family` reparte grupos dentro de cada familia para cubrir todos los dominios en cada partición.
- Todos los clips de un activo caen en una sola partición; también se verifica que un SHA-256 no aparezca en dos particiones.
- La asignación depende de `seed` y de hashes estables de los grupos, no del orden de entrada.
- `verify_no_leakage` rechaza cobertura incompleta, grupos o contenidos compartidos entre particiones.
- Con pocos grupos, la regla de mínimo un grupo por partición puede apartar la proporción efectiva de la objetivo; los conteos efectivos se registran y declaran.
- Si hay menos grupos que particiones, la partición vacía se advierte explícitamente; no se inventan datos.

## 6. Métricas del banco

```bash
python -m app.datasets.cli metrics \
  --manifest "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii_all_12.json" \
  --partitions "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii_all_12.partitions.json" \
  --out "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii_all_12.metrics.json"
```

Métricas calculadas por `bank_metrics`:

| Grupo | Contenido |
|---|---|
| Cobertura | conteo por familia, condición y relación señal-ruido; brechas `normal`/`abnormal` por familia |
| Integridad | proporción de señales con metadatos y SHA-256 válidos; duplicados de identificador y contenido |
| Procedencia | conteo `real`/`synthetic`/`unknown` y licencias |
| Calidad de etiquetas | condición admitida, coherencia etiqueta/condición, activos con ambas condiciones |
| Reproducibilidad | SHA-256 del manifiesto, de las particiones, semilla, fracciones y huella combinada |
| Particiones | conteos, grupos, cobertura por partición y verificación de fuga |

## 7. Integración con el núcleo

El puerto `app.core.ports.SignalSource` define `fetch_signals()`. El adaptador `app.datasets.source.ManifestSignalBank`:

- implementa el puerto y entrega entradas con procedencia y huella;
- carga audio verificando SHA-256, frecuencia y canales; en archivos multicanal exige un canal explícito (MIMII usa el canal 0 en esta validación);
- delega el análisis en `app.core.audio.analyze_signal`, sin duplicar DSP;
- rechaza rutas fuera de la raíz y archivos alterados.

Las pruebas demuestran que importar el núcleo no carga el banco ni el laboratorio, y que el banco no importa FastAPI, SQLAlchemy ni `app.lab`.

## 8. Almacenamiento, licencias y redistribución

- Señales y archivos comprimidos: fuera del repositorio, bajo `AUDIOSENSE_DATA_ROOT` (configurable; el valor por defecto es `data/`, ignorado por Git).
- Versionados: catálogo, manifiestos, particiones, métricas, código, documentación y las evidencias compactas de `docs/evidence/f04/`.
- MIMII se distribuye bajo **CC BY-SA 4.0**: se debe atribuir a los autores, conservar el aviso de licencia y compartir adaptaciones bajo la misma licencia.
- No se redistribuye el audio dentro de AudioSense; se referencia la fuente oficial y se conservan las huellas.
- Las huellas SHA-256 permiten detectar alteraciones, pero no sustituyen la licencia ni la cita de la fuente.

## 9. Limitaciones científicas

1. MIMII contiene cuatro familias y fallos inyectados; no representa toda la maquinaria industrial.
2. Las etiquetas son binarias (`normal`/`abnormal`); F04 no aporta diagnóstico ni gravedad.
3. La agrupación por activo evita fuga entre clips del mismo activo, pero no garantiza independencia entre sesiones de grabación no declaradas.
4. Las condiciones de ruido son las del conjunto original; no se extrapolan a otras plantas.
5. No existe validación física instrumental ni calibración metrológica. Toda capacidad posterior deberá declarar el nivel de validación alcanzado.
6. La primera adquisición se apoya en el MD5 oficial de Zenodo; el SHA-256 queda fijado y versionado en el sidecar/manifiesto para uso reproducible.
7. El banco no descarga datos automáticamente en pruebas ni en CI; las pruebas usan fixtures locales pequeños.
8. MIMII contiene 8 canales; AudioSense Core analiza un único canal explícito (canal 0), sin procesamiento de arreglo, beamforming ni mezcla silenciosa.
9. La validación experimental importa una muestra estratificada, no todos los clips de los archivos originales; los 12 archivos completos se conservan.
10. Los estados `Normal`/`Anomalo` del núcleo son estimaciones heurísticas, no un detector validado; no se calculan métricas de F06.

## 10. Incorporación, actualización y control de cambios

Para incorporar o actualizar un dataset:

1. Verificar fuente oficial, DOI, licencia compatible y procedencia (`real`/`synthetic`/`unknown`).
2. Añadir el dataset o recurso al catálogo y **elevar `catalog_version`**; no modificar recursos ya referenciados por manifiestos existentes.
3. Registrar tamaño y MD5 oficial; fijar SHA-256 tras la primera adquisición verificada.
4. Importar en un directorio nuevo, revisar rechazos y validar con `--verify-files --verify-audio`.
5. Regenerar particiones y métricas; comparar cobertura, integridad y fuga con la versión anterior.
6. Versionar catálogo, manifiestos, particiones, métricas y documentación; mantener el audio fuera de Git.
7. Si cambia la licencia o la fuente, detener la incorporación y escalar la decisión: no se aceptan recursos con licencia incompatible o procedencia no declarada.

La actualización no debe reutilizar hashes ni manifiestos de una versión anterior sin revalidarlos. Cualquier cambio de alcance (nuevas familias, etiquetas o dominios) requiere decisión formal y no se introduce por conveniencia de F04.

## 11. Evidencia de validación F04

Pruebas focalizadas de F04 (40): catálogo y rutas externas, adquisición e integridad, manifiestos y rechazos, combinación de recursos, particiones sin fuga y estratificadas, métricas, integración DSP y audio multicanal. Resultado: **40/40 pruebas F04 aprobadas**; el conjunto total recopila 94 pruebas (54 previas aceptadas de C01–C03 + 40 de F04). No se ejecutaron regresiones generales adicionales ni se incorporaron capacidades de F05.

## 12. Validación experimental con MIMII completo (2026-12-07)

### 12.1 Entorno y almacenamiento

- Volumen externo **ADATA-1TB**, montado por el sistema; capacidad 931 GiB.
- Raíz configurada mediante `AUDIOSENSE_DATA_ROOT`; el código no contiene rutas absolutas.
- Organización: `<raíz>/mimii/{archives,extracted,manifests,experiments}`.
- Ocupación al cierre: archivos originales 93 GiB, muestras extraídas 470 MiB, manifiestos 304 KiB; **381 GiB libres**.
- Ningún audio ni archivo comprimido se incorporó a Git. La descarga parcial inicial de válvulas se trasladó al ADATA y se reanudó sin repetir bytes.

### 12.2 Adquisición e integridad

| Resultado | Valor |
|---|---|
| Recursos oficiales adquiridos | **12/12** (4 familias × ruido −6/0/+6 dB) |
| Volumen total | **100.243.834.344 bytes** (~100,24 GB) |
| Verificación | Tamaño exacto contra catálogo + MD5 oficial de Zenodo |
| Huella adicional | Sidecar SHA-256 por cada archivo; 12/12 presentes |
| Duplicados | 0; archivos finales verificados se omiten |
| Errores de descarga | 0 |

La adquisición usó las URLs oficiales de Zenodo y reanudación con `.part`; cada archivo se promovió solo tras verificar su MD5, y se fijó su SHA-256. El detalle por recurso (bytes, SHA-256 y grupos) está en `docs/evidence/f04/import_summary.json`.

### 12.3 Importación y cobertura

Se extrajo una muestra estratificada de **2 clips por activo y condición de cada recurso**, conservando todos los originales.

| Métrica | Valor |
|---|---|
| Señales importadas | **192** (16 por recurso) |
| Duración total | **1.920 s** |
| Familias | 4 × 48 señales (`fan`, `pump`, `slider`, `valve`) |
| Condiciones | 96 `normal` / 96 `abnormal` |
| Relaciones señal-ruido | 64 por cada −6, 0 y +6 dB |
| Activos | 16 (4 por familia) |
| Procedencia | `real` 192/192 |
| Licencia | CC BY-SA 4.0 en 192/192 |
| Integridad de manifiesto | 1,0; 192 SHA-256 únicos, 192 `signal_id` únicos |
| Calidad de etiquetas | 1,0; 16/16 activos con ambas condiciones |
| Brechas de cobertura | 0 |
| Validación de archivos | `valid: true` con `--verify-files --verify-audio` |
| Rechazos de importación | 0 |

Cada archivo real es WAVEX de 16 kHz, 8 canales y 10 s. El manifiesto combinado conserva `resource_id`, `noise_condition_db`, `provenance`, `license` y `sha256` por señal.

### 12.4 Particiones sin fuga

| Aspecto | Resultado |
|---|---|
| Semilla | 42 |
| Agrupación | `dataset_id + machine_family + asset_id` |
| Estratificación | `machine_family` |
| Grupos | 16 (4 activos por familia) |
| Grupos por partición | train 8 / validation 4 / evaluation 4 |
| Señales por partición | train 96 / validation 48 / evaluation 48 |
| Cobertura por partición | 4 familias, 2 condiciones y 3 relaciones SNR en cada una |
| Fuga de grupos o contenido | 0 |
| Huella de reproducibilidad | `0f6d653b4d6281d8952f739b3e69c2d7479892a8e2f64b9059a40d66e41598f2` |

La fracción objetivo era 70/15/15, pero con solo 16 grupos la regla de mínimo un grupo por partición produce una proporción efectiva 50/25/25. Se declara como limitación de representatividad; los conteos efectivos están en el manifiesto de particiones y en las métricas.

### 12.5 Procesamiento con AudioSense Core

Se analizaron **24 señales** (una normal y una anómala por recurso) con `ManifestSignalBank.analyze`, usando el **canal 0** de los 8 canales, a 16 kHz.

| Resultado | Valor |
|---|---|
| Análisis | 24 |
| `result_type` | `heuristic_estimate` en 24/24 |
| `data_source` | `dataset:mimii/real` en 24/24 |
| Familias / SNR | 4 familias × 3 relaciones cubiertas |
| Rango de frecuencia dominante | fan 66–72 Hz; pump 72–671 Hz; slider 186–248 Hz; valve 56–454 Hz |
| Rango de nivel | −50,5 a −36,5 dBFS (relativo, no dB SPL) |
| Anómalas clasificadas `Anomalo` | 8/12 |
| Normales clasificadas `Anomalo` | 6/12 |

Los resultados demuestran que el núcleo procesa señales reales multicanal sin errores y conserva procedencia y unidades. **No constituyen validación de detección**: el estado heurístico muestra falsos positivos y falsos negativos y F06 no se ha iniciado.

### 12.6 Reproducción

```bash
export AUDIOSENSE_DATA_ROOT="<raiz-externa>"
cd backend

# Adquisicion selectiva por recurso (repetir para los 12 del catalogo).
# Para reanudar: curl -L --fail --retry 8 -C - -o <archivo>.part <url-oficial>
python -m app.datasets.cli download --resource mimii-fan-0db

# Importacion de cada recurso extraido en <raiz>/mimii/extracted/<resource_id>
python -m app.datasets.cli import --resource mimii-fan-0db

# Manifiesto combinado con rutas relativas a la raiz extraida comun
python -m app.datasets.cli merge \
  --inputs "$AUDIOSENSE_DATA_ROOT"/mimii/manifests/mimii-fan-*.json \
           "$AUDIOSENSE_DATA_ROOT"/mimii/manifests/mimii-pump-*.json \
           "$AUDIOSENSE_DATA_ROOT"/mimii/manifests/mimii-slider-*.json \
           "$AUDIOSENSE_DATA_ROOT"/mimii/manifests/mimii-valve-*.json \
  --out "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii_all_12.json" \
  --prefix-resource-paths

python -m app.datasets.cli validate \
  --manifest "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii_all_12.json" \
  --root "$AUDIOSENSE_DATA_ROOT/mimii/extracted" \
  --verify-files --verify-audio

python -m app.datasets.cli partition \
  --manifest "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii_all_12.json" \
  --out "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii_all_12.partitions.json" \
  --seed 42 --stratify-by machine_family

python -m app.datasets.cli metrics \
  --manifest "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii_all_12.json" \
  --partitions "$AUDIOSENSE_DATA_ROOT/mimii/manifests/mimii_all_12.partitions.json"
```

La extracción usada es estratificada: los dos primeros clips ordenados por activo y condición de cada recurso. Las evidencias compactas se versionan en `docs/evidence/f04/`.

### 12.7 Limitaciones de representatividad

1. Se importaron 192 clips de una muestra estratificada; los 12 archivos completos contienen muchos más clips y se conservan sin procesar íntegramente.
2. Los clips provienen de 16 activos (4 por familia); la variabilidad industrial real es mayor.
3. Solo se analiza el canal 0 de 8; no se valida el arreglo de micrófonos ni una mezcla multicanal.
4. Las etiquetas son binarias de carpeta; no hay tipo, severidad ni causa de fallo.
5. Las particiones efectivas son 50/25/25 por el tamaño muestral, no 70/15/15.
6. Las condiciones de ruido son mezclas definidas por MIMII; no son dB SPL calibrados.
7. El estado `Normal`/`Anomalo` es heurístico y no se declara como detección validada.
8. No existe validación física instrumental; la licencia CC BY-SA 4.0 condiciona la redistribución.

### 12.8 Evidencias versionadas

- `docs/evidence/f04/mimii_all_12.json`: manifiesto combinado de 192 señales.
- `docs/evidence/f04/mimii_all_12.partitions.json`: particiones estratificadas y huella de reproducibilidad.
- `docs/evidence/f04/mimii_all_12.metrics.json`: cobertura, integridad, procedencia, etiquetas y fuga.
- `docs/evidence/f04/dsp_validation.json`: 24 análisis del núcleo y resultados por señal.
- `docs/evidence/f04/import_summary.json`: 12 recursos, bytes, SHA-256, grupos y validación.
