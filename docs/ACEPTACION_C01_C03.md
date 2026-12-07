# Acta de aceptación formal — C01, C02 y C03

| Campo | Valor |
|---|---|
| Documento | Registro único de aceptación de C01–C03 |
| Fecha | 2026-12-07 |
| Línea base verificada | `38d58ce` (`main`), sobre C01 `88c93ba`, C02 `b1c5e09`, C03 `19143ac` |
| Plan rector | `docs/PLAN_MAESTRO_AUDIOSENSE.md` v0.1.1 |
| Decisión | **Aceptadas** |
| Modalidad | Validación exclusivamente software |

## 1. Alcance aceptado

Se aceptan conjuntamente las fases C01, C02 y C03 por cumplir sus entregables, evidencias y condiciones de cierre. Este documento sustituye cualquier acto de aceptación parcial y evita procedimientos independientes por fase.

| Fase | Alcance entregado | Evidencia principal |
|---|---|---|
| C01 | Saneamiento científico de magnitudes, unidades, estimadores y validaciones | `test_units.py` (13), `test_features.py` (8), `test_audio_processing.py` (9); commit `88c93ba` |
| C02 | Núcleo DSP, features y entrenamiento independientes; adaptadores en los bordes | `test_core_audio.py` (3), `test_core_independence.py` (3), `test_core_training.py` (6); commit `b1c5e09` |
| C03 | Laboratorio aislado y procedencia explícita de datos y resultados | `test_lab_isolation.py` (8), `test_provenance.py` (4); commit `19143ac` |

## 2. Evidencia de pruebas

- Conjunto previo reportado: **54 pruebas, 54 aprobadas**.
- Reejecución en la línea base `38d58ce`: **54 aprobadas, 0 fallidas**.
- Con F04 incorporado en esta misma línea de trabajo: **90 aprobadas, 0 fallidas** (54 previas + 36 focalizadas de F04).
- No se repitieron regresiones adicionales ni se crearon procedimientos alternativos de aceptación.

## 3. Defectos críticos conocidos

No se registran defectos críticos abiertos en C01–C03. Las advertencias de obsolescencia de `datetime.utcnow()` en el laboratorio no afectan resultados ni integridad de datos y quedan como deuda técnica menor.

## 4. Limitaciones residuales

1. **Sin sensores físicos, banco de ensayo ni maquinaria:** la validación es algorítmica; no instrumental.
2. **Sin calibración metrológica:** los niveles se expresan en dBFS y no en dB SPL calibrados.
3. **Sin ensayos industriales en campo:** no se afirman capacidades diagnósticas o predictivas validadas en planta.
4. **Hardware Edge no disponible:** las fases posteriores se validarán con fuentes simuladas y adaptadores desacoplados.
5. Las grabaciones industriales públicas, cuando se incorporen, no sustituyen la validación física.

Estas limitaciones se mantienen vigentes, se declaran en cada entrega y no bloquean la ejecución ni la aceptación software, conforme a la adenda prevalente del Plan Maestro.

## 5. Decisión y efecto

Se declara la **aceptación formal de C01, C02 y C03**. Con ello se habilita F04 conforme al grafo de dependencias del Plan Maestro. La aceptación no modifica contratos de interfaz ni capacidades previamente declaradas, y no autoriza afirmaciones de validación física.
