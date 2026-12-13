# AS-VAL-03-E · Metodología estadística y validación de F06

| Campo | Estado |
|---|---|
| Tipo | Protocolo estadístico prerregistrado |
| Estado | **CONGELADO v1.0** por aprobación expresa del 2026-12-13; sin ejecución |
| Entregable | AS-VAL-03, punto 6 |
| Ejecución | Ninguna en esta fase |
| F06 | Sin aceptación científica; no se reinterpreta |

## 1. Punto de partida

F06–F06.4 produjeron resultados negativos que se conservan: F06 0/4 familias con AUC 0,296–0,603; F06.1 demostró desplazamiento entre activos; F06.2 aceptó un banco solo en el alcance de datos; F06.3 obtuvo 0/5 familias; F06.4 obtuvo 0/4 y no superó F06.3. Los criterios originales no se flexibilizan: ROC-AUC ≥0,75; PR-AUC ≥0,65; sensibilidad ≥0,60; especificidad ≥0,80.

Este protocolo no afirma que F06 haya mejorado. Define cómo se diseñaría una validación científica admisible y qué resultados serían necesarios para cambiar el dictamen. Hasta entonces, F06 permanece sin aceptación.

## 2. Población, unidad y estimando

- **Población**: activos industriales de una familia definida, bajo condiciones operativas declaradas y con etiquetas normales/anómalas verificadas.
- **Unidad de análisis**: el activo físico y la sesión, no la ventana individual. Las ventanas solapadas no son réplicas independientes.
- **Clúster**: activo; las sesiones y ventanas anidadas se agrupan.
- **Estimando principal**: capacidad de discriminar normales de anómalos en activos no vistos, por familia.
- **Estimandos secundarios**: transferencia entre dominios, adaptación intraactivo, calibración de probabilidades y falsos avisos por tiempo.

Se separan explícitamente:

1. **Transferencia entre activos**: ajuste en unos activos y evaluación en activos distintos.
2. **Adaptación intraactivo**: referencias normales del mismo activo y evaluación en sesiones o tiempos posteriores.
3. **Transferencia entre dominios**: condiciones, entornos o regímenes distintos.

No se promedian estos regímenes ni se presenta uno como si fuera otro.

## 3. Hipótesis y regla de decisión

Para cada familia y régimen:

- **Hipótesis de superioridad**: el detector discrimina mejor que el azar; el criterio de aceptación exige además alcanzar los umbrales F.
- **Hipótesis de no inferioridad**: solo si se declara un margen antes de la prueba; no se usa para rescatar un resultado inferior a F.
- **Hipótesis de equivalencia**: solo para comparar implementaciones, no para aceptar utilidad industrial.

La decisión se basa en el estimador puntual y su IC95 agrupado. Regla:

- **Cumple** si el estimador alcanza el umbral F y el IC no cruza la frontera de decisión.
- **Incumple** si el IC queda por debajo del umbral.
- **Indeterminado** si el IC cruza el umbral o la muestra es insuficiente.
- **Fuera de alcance** si la población o la etiqueta no permiten el estimando.

La regla exacta para intervalos que cruzan el umbral se congela antes de abrir la prueba. No se decide después de ver el IC.

### 3.1 Reglas por caso

| Caso | H0 | H1 | Regla de decisión |
|---|---|---|---|
| CASO-12 | `\|Δ\| > N` (no equivalencia con el oráculo) | `\|Δ\| ≤ N` (equivalencia) | Cumple si el IC95 agrupado de la diferencia queda dentro de `±N`; incumple si queda fuera; indeterminado si cruza. La utilidad industrial de D05 no se dictamina. |
| CASO-13 | El detector no reproduce el contrato congelado: decisión, latencia o falsos avisos declarados | El detector reproduce el contrato | Contrato determinista con X; en estocástico se reporta sensibilidad y falsos avisos con IC. No hay umbral de utilidad industrial. |
| CASO-18 | `\|Δ\| > N` o la dirección del score difiere de la declarada | `\|Δ\| ≤ N` y la dirección coincide | Cumple si el IC de la diferencia queda dentro de `±N` y la dirección coincide; incumple si queda fuera o la dirección se invierte; indeterminado si cruza. |
| CASO-19 | AUC ≤0,75; PR-AUC ≤0,65; sensibilidad ≤0,60; especificidad ≤0,80 | El estimador supera el umbral correspondiente | Cumple si el estimador puntual ≥ umbral **y** el límite inferior del IC95 agrupado ≥ umbral; incumple si el límite superior < umbral; indeterminado si el IC cruza el umbral. Brier/ECE son secundarios. |
| CASO-20 | AUC ≤0,75 en transferencia o en adaptación, por separado | AUC >0,75 en el régimen correspondiente | Se evalúa cada régimen con la regla de CASO-19; no se declara superioridad entre regímenes sin margen de no inferioridad prespecificado. |

La regla conservadora de CASO-19/20 exige que el límite inferior del IC alcance el umbral. Si el proyecto prefiere otra regla, debe aprobarla antes de abrir la prueba y no cambiarla después. Las diferencias se calculan con bootstrap agrupado por activo/sesión, con réplicas fijadas antes y sin miradas repetidas.

## 4. Particiones y control de fuga

- Partición por activo físico para transferencia; por activo y tiempo para adaptación.
- Ningún activo de evaluación aparece en ajuste, selección, calibración o normalización.
- El test normal/anómalo no se usa para elegir modelo, umbral, ventana ni hiperparámetro.
- La normalización, selección de rasgos y calibración se ajustan dentro del pliegue de entrenamiento.
- El umbral se elige en validación interna, nunca en test.
- Se guardan índices de partición, hashes de modelo y semillas.
- Se audita el solapamiento de audio, activos, sesiones y derivados antes de abrir la evaluación.

Una fuga detectada invalida la evaluación. No se “corrige” reejecutando hasta obtener un resultado aceptable.

## 5. Tamaño, potencia y precisión

El tamaño no se hereda de las 1000 réplicas históricas. Esa cifra y la semilla 42 se conservan como **referencia de reproducibilidad**, no como prueba de suficiencia.

Antes de abrir la prueba se fija:

- Efecto mínimo relevante para el uso industrial.
- Dispersión piloto obtenida en datos independientes.
- Precisión deseada del IC.
- Número de activos y sesiones por familia.
- Número de réplicas bootstrap.
- Procedimiento de cálculo, fórmula o simulación, y su código.

El cálculo se hace por simulación o aproximación declarada, con el pilotaje documentado. No se usa potencia observada post hoc. Si no se alcanza el mínimo de activos o sesiones, el resultado es **indeterminado**, no “tendencia favorable”.

## 6. Métricas

| Métrica | Definición y control | Umbral |
|---|---|---|
| ROC-AUC | Clase positiva = anómalo; empates declarados; IC agrupado | ≥0,75 |
| PR-AUC | Precisión media, no integral trapezoidal; prevalencia declarada | ≥0,65 |
| Sensibilidad | A especificidad fija declarada | ≥0,60 |
| Especificidad | A sensibilidad fija declarada; objetivo de calibración 0,90 | ≥0,80 |
| Brier | Solo si hay probabilidades calibradas | ≤0,25 secundario |
| ECE | Bins fijados antes; solo si hay probabilidades | ≤0,10 secundario |
| Falsos avisos | Por tiempo y por régimen, separados de la tasa de acierto | Reportar |
| Latencia de alarma | Desde el cambio conocido hasta el aviso | Reportar |

La precisión media, la clase positiva, los empates y la prevalencia se congelan. Un cambio de cualquiera de ellos cambia la métrica y exige nueva versión.

## 7. Umbral y calibración

- El umbral se selecciona en validación interna con un criterio declarado: especificidad objetivo, coste de error o punto de operación.
- El umbral de test se congela antes de abrir el test.
- La dirección de la puntuación se documenta: en SQL la rareza disminuye `score_samples`; en F06 aumenta su negativo. No se intercambian umbrales.
- La calibración se evalúa con curva de fiabilidad, Brier y ECE si el modelo produce probabilidades.
- Una probabilidad no calibrada no se presenta como probabilidad de fallo.
- El umbral histórico gamma de cuantil 0,90 y su fallback empírico se conservan como configuración declarada, no como garantía.

## 8. Incertidumbre y multiplicidad

- IC95 por bootstrap agrupado por activo, con réplicas fijadas antes.
- No se usa bootstrap por ventana ni se tratan ventanas solapadas como independientes.
- Para varias familias y varios estimandos se declara la familia de hipótesis.
- Control de multiplicidad: Holm para error global por familia si el dictamen es por familia; Benjamini–Hochberg solo como análisis secundario declarado.
- Se reportan todos los intervalos, no solo los favorables.
- Un fallo obligatorio no se promedia con éxitos de otra familia.

## 9. F06: qué haría falta para cambiar el dictamen

Para una validación confirmatoria de F06 se exigiría:

1. Banco independiente admitido según [`AS-VAL-03_CORPORA.md`](AS-VAL-03_CORPORA.md), sin solapamiento con MIMII/DCASE/F04–F06.
2. Modelo, parámetros, umbral, semilla y código congelados antes de abrir el test.
3. Particiones por activo y dominio; test intacto.
4. Tamaño calculado por potencia y precisión, no por convención.
5. Criterios F sin relajación.
6. IC agrupado y multiplicidad declarada.
7. Evaluación confirmatoria única; sin reentrenar tras ver el test.
8. Resultado negativo conservado y publicado.

Si falta cualquiera de estos requisitos, F06 sigue sin aceptación. Un AUC alto en un banco no independiente no cambia el dictamen.

## 10. D05 y D09: estimadores y avisos

D05 (SNR) y D09 (aviso de cambio) no tienen calibración externa de bandas ni reglas por familia. Por tanto:

- Se reporta sesgo, dispersión, IC, falsos avisos por tiempo y sensibilidad por régimen.
- No se declara utilidad industrial hasta fijar margen de error y coste de error.
- No se usa un umbral normativo inventado.
- La equivalencia de implementación se evalúa con la clave N; la utilidad se mantiene como cuestión abierta.

## 11. Datos faltantes, exclusiones y resultados negativos

- Se declara el flujo de inclusión, exclusiones y faltantes.
- No se imputa con información del test.
- El análisis principal es por casos completos; cualquier imputación es secundaria y declarada.
- Se conservan fallos, exclusiones y resultados negativos.
- No se elimina un activo “difícil” después de ver el resultado.
- No se repite la evaluación confirmatoria para buscar significancia.

## 12. Reproducibilidad

Se conservan: semillas, índices de partición, versión del banco, hashes de audio, hash del modelo, versión de dependencias, entorno EXP-01, configuración, número de réplicas bootstrap y código de análisis. La reproducibilidad estadística se declara como tal; no se confunde con reproducibilidad bit a bit.

## 13. Estado

Protocolo estadístico diseñado, no ejecutado. No se abrió ningún banco, no se ajustó ningún modelo, no se calcularon métricas y F06 permanece sin aceptación científica.
