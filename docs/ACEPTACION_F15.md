# Acta de aceptación F15 — Seguridad y preparación comercial (alcance software)

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Fase | F15 |
| Dependencia | F13 aceptada con alcance limitado (`docs/ACEPTACION_F13.md`) |
| Alcance | Autenticación, autorización, sesiones, credenciales, auditoría, secretos, TLS local, dependencias y despliegue estático |
| Decisión | **ACEPTADA EN ALCANCE SOFTWARE DE SEGURIDAD BÁSICA CON RIESGOS RESIDUALES** |
| F13.5/F14 | No iniciadas |
| Despliegue público/AWS | No autorizado; no ejecutado |

## 1. Alcance entregado

1. Persistencia PostgreSQL de usuarios, roles, permisos, sesiones, revocaciones,
   bloqueos y auditoría.
2. Migraciones versionadas Alembic (`0001_security`, `0002_seed_security`) con
   restricciones de integridad, claves foráneas e índices.
3. Argon2id para contraseñas; SHA-256 únicamente para hashes de tokens de sesión.
4. Login/logout, sesión con expiración absoluta e inactividad, revocación,
   bloqueo tras cinco fallos y auditoría encadenada SHA-256.
5. Autorización por roles viewer/operator/admin en middleware; endpoints admin;
   frontend con login, logout y cookies `HttpOnly`/`SameSite=Strict`/`Secure` con TLS.
6. Secretos fuera del repositorio: sin URL/credenciales por defecto; compose exige
   variables; bootstrap admin solo por entorno.
7. Dependencias directas Python fijadas; `pip-audit` y `npm audit` sin hallazgos.
8. TLS: host nativo no local exige certificado/clave; entrada Docker exige TLS si
   `AUDIOSENSE_REQUIRE_TLS=1`; puertos compose en loopback.
9. Contenedores multi-stage, usuario no root, `npm ci`/`next start`.
10. Modelo de amenazas y controles en `docs/F15_MODELO_AMENAZAS.md`.

## 2. Verificación

| Prueba / evidencia | Resultado |
|---|---|
| `tests/test_f15_security_pg.py` contra PostgreSQL real | **8/8** |
| Migraciones upgrade head idempotentes | 0002_seed_security |
| Esquema: tablas, checks, FKs e índices | Verificados |
| Argon2id y hash de token | Verificados; token crudo no se almacena |
| Sesión/revocación/bloqueo tras reinstanciar engine | Verificados |
| Cadena de auditoría y detección de manipulación | Verificada |
| Suite backend completa | **320 passed, 10 skipped** |
| Frontend `next build` | exit 0 |
| `pip-audit -r requirements.txt` | sin vulnerabilidades conocidas |
| `npm audit --omit=dev` | 0 vulnerabilidades |

Evidencias: `docs/evidence/f15_pg_tests.log`, `f15_pytest_final.log`,
`f15_pip_audit.log`, `f15_npm_audit.log`, `f15_frontend_build_final.log`.
Una ejecución aislada de reconexión TCP falló de forma transitoria y pasó al
repetirse focalizada y en la suite; no se relaciona con F15 y queda como
observación de estabilidad local.

## 3. Riesgos residuales

- Sin prueba de penetración externa ni auditoría de terceros.
- Sin MFA, recuperación de contraseña, verificación de email ni límite por IP
  para usuarios desconocidos.
- Sin binding de sesión a IP/user-agent, HSTS/proxy inverso ni automatización del
  ciclo de certificados.
- Dependencias transitivas Python no bloqueadas por completo; directas fijadas.
- Contenedores no ejecutados en este entorno; validación estática.
- Android conserva cleartext (desarrollo suspendido); OPC UA/MQTT/TCP con TLS
  opt-in en servicios simulados locales.
- Auditoría con usuarios/IP/user-agent; retención/purga no automatizadas.
- Seguridad física, metrológica, de planta y operativa no validada.
- Argon2id se usa por autorización directa del usuario; su ficha bibliográfica
  queda pendiente de autorización. No se incorporaron fuentes nuevas.

## 4. Patrimonio y límites

F13, F06–F06.4, datasets y evidencias históricas se preservan. No se reabre la
línea científica, no se modifican aplicaciones móviles, no se inicia F14 ni
F13.5 y no se declara validación física o comercial completa.

## 5. Decisión

**F15 ACEPTADA EN ALCANCE SOFTWARE DE SEGURIDAD BÁSICA CON RIESGOS RESIDUALES.**
La autenticación y la persistencia de seguridad están implementadas y
verificadas contra PostgreSQL real. La preparación comercial queda limitada a
software local; seguridad física, operativa y prueba de penetración externa
permanecen pendientes y declaradas.
