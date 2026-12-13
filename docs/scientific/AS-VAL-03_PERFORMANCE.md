# AS-VAL-03-P · Rendimiento computacional del entorno anonimizado EXP-01

| Campo | Estado |
|---|---|
| Tipo | Protocolo de rendimiento prerregistrado |
| Estado | **CONGELADO v1.0** por aprobación expresa del 2026-12-13; sin ejecución |
| Entregable | AS-VAL-03, punto 9 |
| Ejecución | Ninguna en esta fase |
| Host | EXP-01, único identificador admitido |

## 1. Alcance y límite de la alegación

El protocolo mide CPU, RAM, E/S, latencias p50/p95/p99, RTF, concurrencia, capacidad de procesamiento, estabilidad y pérdida de muestras de la cadena real. Los resultados corresponden exclusivamente a EXP-01, al SHA evaluado y a la carga declarada. No son garantías universales ni una norma de rendimiento.

La cadena de G4 es la misma de G3: PostgreSQL real, FastAPI, Next.js y Chromium real. No se admite SQLite, `TestClient`, render estático, mock ni servicio sustituto. Si una ruta no existe, la métrica queda pendiente y no se declara aceptación integral.

Los criterios H01–H10 y los escenarios L provienen de AS-VAL-01 y de la clave L de AS-VAL-02. Este documento no los redefine.

## 2. Métricas y fórmulas

| ID | Métrica | Fórmula o unidad | Punto de observación |
|---|---|---|---|
| H01 | Reserva CPU | Δtiempo CPU/Δpared en equivalentes de núcleo; porcentaje normalizado al presupuesto | Proceso y grupo; contraste con suma |
| H02 | RAM | Memoria privada, residente y pico en MiB; memoria compartida contada una vez | Proceso y grupo |
| H03 | Plazos | ms desde último dato disponible hasta salida, con cola, servicio, confirmación y presentación; percentil de rango `ceil(p·n)` | Trazas externas por ID |
| H04 | Caudal | Muestras útiles/s por canal, bloques/s, solicitudes/s y duración útil/tiempo de pared | Emisor frente a contador de persistencia |
| H05 | RTF | Tiempo de servicio/(N/fs) por bloque o archivo; sin multiplicar por canales; sin espera de captura | Servicio y persistencia por separado |
| H06 | Concurrencia | Flujos y clientes simultáneos; éxito por cliente; máximo sostenible | Generador externo y API |
| H07 | Retención | Crecimiento neto en bytes/h y bytes/muestra; modelos, índices, segmentos, JSONL, SQL y exportaciones separados | Inventario lógico antes/después |
| H08 | E/S | Bytes leídos/escritos por s, operaciones/s, espera y duración de escritura durable en ms | Contadores de proceso y volumen dedicado |
| H09 | Estabilidad | Pendiente de RAM tras calentamiento; cambio de p95 y caudal en ventanas de 5 min | Observador de aplicación completa |
| H10 | Integridad | Faltantes = esperadas − índices únicos válidos; pérdida % = 100·faltantes/esperadas; duplicados, corruptos, desorden y descartes separados | Contador externo por canal y sesión |

No se suman percentiles entre componentes ni se promedian rutas distintas. Un p99 con menos de 1000 observaciones por condición es exploratorio y no recibe dictamen hasta completar la muestra autorizada.

## 3. Criterios H01–H10

| ID | Aceptación nominal propuesta |
|---|---|
| H01 | p95 agregado ≤80 % del presupuesto; ninguna media de 60 s >90 % |
| H02 | Pico ≤80 % del presupuesto fijado antes; sin agotamiento ni intercambio sostenido durante 60 s |
| H03 | p50/p95/p99 según el escenario y la frontera temporal declarados |
| H04 | 100 % de la oferta nominal completada en régimen; drenaje ≤2 s para flujo; sin crecimiento continuo de cola |
| H05 | p95 ≤0,8 y p99 ≤1 por flujo; se informa también el tiempo total con cola |
| H06 | Cada cliente cumple H03–H05 según su ruta; cero errores inesperados, hambre o vencimientos |
| H07 | Crecimiento ≤110 % del presupuesto previsto por esquema y carga; sin truncado; proyección de 24 h dentro de cuota |
| H08 | p99 de escritura de flujo ≤50 ms por lote nominal; cero fallos de E/S |
| H09 | 8 h sin reinicios; crecimiento de RAM ≤1 % de la inicial/h; último p95 ≤110 % del primero; caudal ≥99 % del inicial |
| H10 | Cero pérdidas, duplicados persistidos, corrupción o huecos no declarados; en fallo inducido, conciliación del 100 % de incidencias |

H02 y H07 quedan **indeterminados** si el presupuesto de memoria o almacenamiento no se congela antes. No se sustituye el presupuesto por una cifra observada después.

### 3.1 Presupuestos cuantitativos EXP-01

Los valores siguientes son **presupuestos experimentales**, no capacidades medidas del host ni garantías universales. El host debe satisfacerlos o el escalón correspondiente queda indeterminado. La capacidad real se registra de forma anonimizada y no se infiere de estos números.

| Recurso | Presupuesto | Derivación operativa | Condición |
|---|---|---|---|
| CPU app | 1,0 core-equivalente por flujo; 8,0 a 8 flujos | RTF p95 ≤0,8 deja 20 % de holgura; un núcleo por flujo | H01 p95 ≤0,8 core/flujo; si el host no dispone, escalón indeterminado |
| RAM app | 4 GiB | API, DSP, captura y exportador con 8 flujos, modelo y buffers | H02 pico ≤3,2 GiB; sin swap |
| RAM PostgreSQL | 4 GiB | shared_buffers, work_mem y conexiones para 8 clientes | Contabilidad separada; memoria compartida contada una vez |
| RAM sistema/observador | 2 GiB | SO, navegador y observador externo | Fuera de H02 de la app |
| Almacenamiento | 40 GiB | 8 flujos PCM16 16k = 22,1 GB/día; +20 % BD/índices; +10 % JSONL/export; +2 GB informes ≈30,7 GB; 110 % ≈33,8 GB | H07 dentro de 40 GiB; proyección 24 h |
| E/S sostenida | 4 MB/s | 8 flujos × 32 kB/s = 256 kB/s crudos; ×4 por WAL/índices/segmentos ≈1 MB/s; holgura ×4 | H08; sin fallos de E/S |
| E/S pico | 8 MB/s | Ráfagas de lote/WAL | Sin crecimiento sostenido de cola |
| Latencias | L de §4: 40/80/100; 25,6/51,2/64; 250/800/1000; 100/250/500; 250/750/1500; 1000/3000/5000 ms | Frontera temporal declarada por ruta | H03 |
| RTF | p95 ≤0,8; p99 ≤1,0 | 20 % de holgura en p95; plazo en p99 | H05 |
| Concurrencia | 1, 2, 4 y 8 flujos/clientes | 8 flujos × 1 core = 8 core-equivalentes; máximo evaluado, sin extrapolar | H06 |
| Capacidad | 128 000 muestras/s; 125 bloques/s a 1024; 80 bloques/s a 1600/100 ms; 8 archivos/s; 8 consultas/s | 8 flujos × 16 kHz; bloques/s = muestras/s ÷ tamaño de bloque | H04 |
| Estabilidad | 8 h; RAM ≤1 %/h; p95 ≤110 % inicial; caudal ≥99 % | Un turno industrial; 24 h solo proyección | H09 |
| Pérdida | 0; fallo inducido 1/1000 conciliado al 100 % | Requisito de integridad | H10 |

La capacidad de 8 flujos no se extrapola a 16 o más. Si el host supera el presupuesto, no se declara una capacidad mayor sin una campaña autorizada. Los presupuestos se congelan antes de medir: si un componente los excede, el resultado es incumplimiento o indeterminado, nunca un presupuesto reajustado después de ver los datos.

### 3.2 Reglas inequívocas de aceptación L/H

- **L:** percentil de rango cercano `ceil(p·n)`; cada una de las tres repeticiones debe cumplir p50, p95 y p99 de su ruta. No se promedian repeticiones ni rutas. `p99` con `n<1000` es exploratorio y no recibe dictamen. La frontera temporal se declara antes de medir.
- **H01/H02:** p95 de CPU ≤80 % de `B_CPU`; pico de RAM ≤80 % de `B_RAM`; sin media de 60 s >90 % ni swap sostenido.
- **H03:** L por ruta y repetición; no se suma ni se promedia entre componentes.
- **H04:** 100 % de la oferta nominal en régimen; drenaje ≤2 s en flujo; sin crecimiento continuo de cola.
- **H05:** RTF p95 ≤0,8 y p99 ≤1,0 por flujo; se informa el tiempo total con cola.
- **H06:** cada cliente cumple H03–H05; cero errores inesperados, hambre o vencimientos.
- **H07:** crecimiento ≤110 % del presupuesto previsto; sin truncado; proyección de 24 h dentro de 40 GiB.
- **H08:** p99 de escritura de flujo ≤50 ms por lote nominal; cero fallos de E/S; sostenido ≤4 MB/s y pico ≤8 MB/s.
- **H09:** 8 h sin reinicios; RAM ≤1 %/h; último p95 ≤110 % del primero; caudal ≥99 % del inicial.
- **H10:** cero pérdidas, duplicados persistidos, corrupción o huecos no declarados; fallo inducido 1/1000 conciliado al 100 %.
- Un fallo obligatorio detiene la escalada; no se compensa con éxitos de otra fila. H02/H07 sin presupuesto congelado son indeterminados.

## 4. Escenarios de latencia

| Escenario | Carga ofrecida y frontera temporal | p50 / p95 / p99 en ms |
|---|---|---|
| Flujo | PCM16 mono 16 kHz, 1600 muestras cada 100 ms por flujo, desde cierre de bloque hasta confirmación persistente | 40 / 80 / 100 |
| Flujo 64 ms | PCM 1024 muestras a 16 kHz por flujo; RTF de servicio p95 ≤0,8 y p99 ≤1, equivalentes a 51,2 y 64 ms | 25,6 / 51,2 / 64 |
| Archivo | WAV PCM16 mono 16 kHz de 1 s cada segundo por cliente, desde envío hasta JSON completo de `/analyze` | 250 / 800 / 1000 |
| Modelo | Paquete congelado y ventana completa; una consulta `/anomaly/stream` por segundo por cliente | 100 / 250 / 500 |
| Interfaz | Alternar dashboard, signals, history y compare cada 2 s por cliente; acción a pintura de datos | 250 / 750 / 1500 |
| Informe | Cada 30 s crear informe del mismo alcance y descargar CSV y PDF; medir creación y cada descarga por separado | 1000 / 3000 / 5000 |

El escenario histórico de 1600 muestras y 100 ms exige adaptar el protocolo experimental a bloques admitidos antes de medir. El escenario de 1024 muestras y 64 ms es una propuesta adicional y no demuestra el escenario de 100 ms. No se reinterpretan retrospectivamente los límites L.

## 5. Diseño de carga

1. Fijar SHA, versiones, configuración de producción, autenticación activa, un trabajador API, PostgreSQL aislado, cliente web real, semilla 4201 y conjunto sintético reproducible nuevo.
2. Congelar cuotas de memoria, CPU y almacenamiento; calcular presupuesto por número de registros, tamaño codificado, índices, rotación y exportaciones.
3. Usar la misma instantánea inicial por repetición; sin tareas ajenas variables.
4. Separar arranque frío, reposo de 5 min, calentamiento de 5 min y régimen de 15 min por escalón.
5. Tres repeticiones por escalón; restaurar el estado entre repeticiones.
6. Escalar 1, 2, 4 y 8 flujos o clientes; primero cada eje aislado y después mezcla nominal de un flujo y un cliente de cada ruta disponible.
7. Emisión abierta a ritmo fijo, sin esperar respuestas anteriores.
8. Interrumpir la escalada al primer incumplimiento sostenido durante 60 s, pérdida o riesgo de agotar cuota.
9. Registrar saturación y recuperación al volver al nominal.
10. Estabilidad de 8 h solo en la mezcla nominal previamente apta.
11. Fallo inducido separado: un bloque omitido y uno repetido por cada 1000, sin mezclar con régimen normal.

Máximo sostenible: mayor escalón que cumple todas las filas aplicables en las tres repeticiones.

## 6. Instrumentación

- Contadores del sistema operativo por proceso y por grupo; observador externo de carga.
- Trazas de la aplicación y contadores de hilo disponibles; no se altera código en esta fase.
- PostgreSQL: tiempos de consulta, confirmación, bloqueos y crecimiento.
- Navegador: pintura de datos y navegación, no solo tiempo de respuesta HTTP.
- Exportador: creación y cada descarga por separado.
- Cuando varias etapas comparten proceso, se atribuyen por trazas y contadores; no se divide arbitrariamente la memoria ni se suman etapas solapadas. Los costes compartidos se etiquetan.
- El observador se separa de la aplicación y se mide su perturbación con control emparejado; objetivo ≤2 % de cambio en caudal y p95.
- Si falta instrumentación suficiente, la métrica queda pendiente. No se modifica código para inventarla.

## 7. Privacidad del host

Solo se publica: EXP-01, SHA de software, versión de protocolo, escenario, carga, condición inicial, repetición, tiempos relativos, código de componente, métrica, unidad, incertidumbre, criterio y dictamen.

Se prohíbe registrar o publicar fabricante, modelo, procesador, capacidades instaladas, números de serie, nombre de equipo, usuario, direcciones de red, rutas personales o identificadores derivados. Se agrega en origen, se evitan pares de cifras que permitan reconstruir la capacidad instalada y se revisa manualmente antes de conservar o difundir.

## 8. Repeticiones y dictamen

- Tres repeticiones por escalón, según AS-VAL-01.
- 8 h una vez, solo tras un nominal apto.
- Fallo inducido en prueba separada.
- No se repite hasta obtener un resultado favorable.
- Se publican n, distribución por repetición y ruta, IC95 por bloques temporales, errores y vencimientos sobre el total ofrecido.
- Un fallo obligatorio no se promedia con éxitos de otra ruta.

## 9. Evidencia

Se conservan: SHA, configuración, presupuestos, comandos, versiones, series temporales agregadas, percentiles con n, contadores, trazas, manifiesto y dictamen. La custodia se rige por [`AS-VAL-03_CUSTODY.md`](AS-VAL-03_CUSTODY.md).

## 10. Estado

Protocolo de rendimiento diseñado, no ejecutado. No se midió CPU, RAM, E/S, latencia, RTF, concurrencia, estabilidad ni pérdida de muestras.
