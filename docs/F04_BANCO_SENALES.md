# F04 — Banco experimental de señales industriales

| Campo | Valor |
|---|---|
| Fase | F04 |
| Estado técnico | Completado; aceptación formal pendiente |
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
| Muestreo | 16 kHz, mono, clips de 10 s |
| Recursos | 12 archivos ZIP (4 familias × ruido −6/0/+6 dB) |
| Tamaño por archivo | ~6,9–10,9 GB |
| Integridad oficial | MD5 publicado por Zenodo; SHA-256 se fija en la primera adquisición verificada |

No se incorporan otros conjuntos: MIMII cubre las familias industriales previstas y su licencia es compatible. Cualquier incorporación futura exige ampliar el catálogo con fuente oficial, licencia y huellas, sin ampliar el alcance de F04.

## 3. Procedimiento de adquisición

Requisitos: conexión a la fuente oficial, espacio libre suficiente y hash oficial. No se descarga el catálogo completo ni se automatizan descargas masivas.

```bash
cd backend

# 1. Consultar el catálogo y elegir un unico recurso.
python -m app.datasets.cli catalog

# 2. Adquirir de forma selectiva. Verifica el MD5 oficial de Zenodo.
python -m app.datasets.cli download \
  --resource mimii-fan-0db \
  --dest ../data/mimii

# 3. Fijar y reutilizar SHA-256 en adquisiciones posteriores.
python -m app.datasets.cli download \
  --resource mimii-fan-0db \
  --dest ../data/mimii \
  --sha256 "$(cut -d' ' -f1 ../data/mimii/0_dB_fan.zip.sha256)"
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
  --root ../data/mimii/fan \
  --manifest ../manifests/mimii-fan-0db.json \
  --report ../manifests/mimii-fan-0db.rejected.json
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
  --manifest ../manifests/mimii-fan-0db.json \
  --root ../data/mimii/fan \
  --verify-files --verify-audio
```

## 5. Particiones sin fuga

```bash
python -m app.datasets.cli partition \
  --manifest ../manifests/mimii-fan-0db.json \
  --out ../manifests/mimii-fan-0db.partitions.json \
  --seed 42
```

- Particiones: `train` 70 %, `validation` 15 %, `evaluation` 15 % (configurables y normalizadas).
- Agrupación por defecto: `dataset_id + machine_family + asset_id`.
- Todos los clips de un activo caen en una sola partición; también se verifica que un SHA-256 no aparezca en dos particiones.
- La asignación depende de `seed` y de hashes estables de los grupos, no del orden de entrada.
- `verify_no_leakage` rechaza cobertura incompleta, grupos o contenidos compartidos entre particiones.
- Si hay menos grupos que particiones, la partición vacía se advierte explícitamente; no se inventan datos.

## 6. Métricas del banco

```bash
python -m app.datasets.cli metrics \
  --manifest ../manifests/mimii-fan-0db.json \
  --partitions ../manifests/mimii-fan-0db.partitions.json \
  --out ../manifests/mimii-fan-0db.metrics.json
```

Métricas calculadas por `bank_metrics`:

| Grupo | Contenido |
|---|---|
| Cobertura | conteo por familia y condición; brechas `normal`/`abnormal` por familia |
| Integridad | proporción de señales con metadatos y SHA-256 válidos; duplicados de identificador y contenido |
| Procedencia | conteo `real`/`synthetic`/`unknown` y licencias |
| Calidad de etiquetas | condición admitida, coherencia etiqueta/condición, activos con ambas condiciones |
| Reproducibilidad | SHA-256 del manifiesto, de las particiones, semilla, fracciones y huella combinada |
| Particiones | conteos, grupos y verificación de fuga |

## 7. Integración con el núcleo

El puerto `app.core.ports.SignalSource` define `fetch_signals()`. El adaptador `app.datasets.source.ManifestSignalBank`:

- implementa el puerto y entrega entradas con procedencia y huella;
- carga audio mono verificando SHA-256, frecuencia y canales;
- delega el análisis en `app.core.audio.analyze_signal`, sin duplicar DSP;
- rechaza rutas fuera de la raíz y archivos alterados.

Las pruebas demuestran que importar el núcleo no carga el banco ni el laboratorio, y que el banco no importa FastAPI, SQLAlchemy ni `app.lab`.

## 8. Almacenamiento, licencias y redistribución

- Señales y archivos comprimidos: fuera del repositorio (`data/`, ignorado por Git).
- Versionados: catálogo, manifiestos, particiones, métricas, código y documentación.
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

Pruebas focalizadas (36): catálogo, adquisición e integridad, manifiestos y rechazos, particiones sin fuga, métricas e integración DSP. Resultado en la línea base de esta entrega: **90 pruebas aprobadas, 0 fallidas** (54 previas + 36 de F04). No se ejecutaron regresiones generales adicionales ni se incorporaron capacidades de F05.
