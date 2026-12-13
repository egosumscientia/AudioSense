# Biblioteca científica de AudioSense

Biblioteca permanente de fundamentación externa para el núcleo DSP. Su función es vincular **fuente → ecuación → implementación → prueba → resultado**, no sustituir la validación experimental ni afirmar validación física.

## Jerarquía de autoridad

1. Artículos revisados por pares (IEEE y equivalentes).
2. Normas técnicas y documentación institucional (NIST, AES, IEEE SA).
3. Libros técnicos reconocidos.
4. Documentación de software (SciPy), solo como contraste numérico complementario.

Una fuente externa respalda un método; no certifica esta implementación. La conformidad se demuestra con las pruebas de `backend/tests/` y los informes de `docs/`.

## Política de fuentes

- No se inventan referencias, DOIs, ecuaciones ni resultados.
- No se considera documentación generada por agentes como autoridad científica independiente.
- Los documentos protegidos se registran con ficha y enlace oficial; no se copian.
- Solo se incluyen documentos completos cuando la licencia autoriza su redistribución.
- Toda copia local autorizada conserva SHA-256 y atribución.
- Las capacidades sin evidencia suficiente se marcan como **no validadas**.

## Contenido

| Archivo | Contenido |
|---|---|
| [AS-VAL-01](AS-VAL-01.md) | Inventario y matriz de trazabilidad, vacíos y protocolo futuro de contraste y rendimiento anonimizado |
| [AS-VAL-02](AS-VAL-02.md) · [Matriz de 103 registros](AS-VAL-02.csv) | Aplicabilidad, fuentes, acceso y criterios preliminares de contraste |
| [AS-VAL-03](AS-VAL-03.md) · [Cobertura de 103 registros](AS-VAL-03_COVERAGE.csv) · [Catálogo de 30 casos](AS-VAL-03_CASES.csv) | Diseño experimental y tolerancias **congelados v1.0** el 2026-12-13; sin ejecución ni aceptación |
| [AS-VAL-03.1](AS-VAL-03.1.md) | Revisión crítica y dictamen de **conformidad condicionada**; correcciones documentales mínimas |
| [AS-VAL-03.2](AS-VAL-03.2.md) | Resolución definitiva de tolerancias, presupuestos EXP-01, banco F06, aserciones por ID y mapa G0–G5; **congelada v1.0** |
| [AS-VAL-04](AS-VAL-04.md) · [Dictámenes 206](AS-VAL-04_05_VERDICTS.csv) | Validación estática matemática y física; 0 no conformidades demostradas |
| [AS-VAL-05](AS-VAL-05.md) | Validación estática de código y estándares; 5 correcciones mínimas y 8/8 pruebas PostgreSQL |
| [Registro de congelación](AS-VAL-03_FREEZE.md) | Versión, SHA-256, alcance, excepciones y claves habilitadas |
| [`AS-VAL-03_STATIC.md`](AS-VAL-03_STATIC.md) · [`AS-VAL-03_DYNAMIC.md`](AS-VAL-03_DYNAMIC.md) · [`AS-VAL-03_CORPORA.md`](AS-VAL-03_CORPORA.md) | Protocolos estático, dinámico independiente y selección documental de bancos |
| [`AS-VAL-03_STATISTICS.md`](AS-VAL-03_STATISTICS.md) · [`AS-VAL-03_SIMULTANEOUS.md`](AS-VAL-03_SIMULTANEOUS.md) | Metodología estadística y comparación simultánea |
| [`AS-VAL-03_INTEGRAL.md`](AS-VAL-03_INTEGRAL.md) · [`AS-VAL-03_PERFORMANCE.md`](AS-VAL-03_PERFORMANCE.md) · [`AS-VAL-03_CUSTODY.md`](AS-VAL-03_CUSTODY.md) | Validación integral, rendimiento EXP-01 y custodia de evidencias |
| `sources.json` | Registro estructurado: autores, DOI, edición, procedencia, licencia, redistribución y SHA-256 |
| `bibliography.bib` | Bibliografía BibTeX |
| `cards/` | Fichas de cada fuente; obligatorias para documentos protegidos |
| `documents/` | Copias completas solo si la licencia lo autoriza, con sidecar SHA-256 |
| `FOUNDATIONS.md` | Ecuaciones, unidades, supuestos y límites numéricos del DSP |
| `DETECTION_FOUNDATIONS.md` | Firmas, detectores, umbrales, métricas y calibración F06 |
| `DCASE_AE_REFERENCE.md` | Autoencoder denso log-mel oficial DCASE 2022 y desviaciones F06.4 |
| `TRACEABILITY.md` | Matriz fuente → ecuación → implementación → prueba → resultado |
| `VALIDATION_REPORT.md` | Contraste numérico, discrepancias, correcciones y capacidades no validadas |

## Verificación de copias locales

```bash
cd docs/scientific/documents
shasum -a 256 -c nist_sp811e2008.pdf.sha256 saito2015_plos_one.pdf.sha256 mimii2019_dcase.pdf.sha256
```

Copias incluidas con licencia de redistribución verificada:

- **NIST SP 811e2008**: obra del Gobierno de EE. UU. en dominio público en EE. UU., con derecho no exclusivo de reimpresión concedido por NIST.
- **MIMII (DCASE 2019)**: CC BY 4.0.
- **Saito & Rehmsmeier (2015)**: CC BY 4.0.

Todas se reproducen con atribución y sin alteraciones; sus sidecars SHA-256 están en `documents/`.

## Mantenimiento

Toda nueva ecuación, estimador, característica o heurística del núcleo requiere: fuente registrada, ficha, fila de trazabilidad y prueba con resultado. Una fuente sin licencia de redistribución no se copia; se enlaza y se documenta su estado.
