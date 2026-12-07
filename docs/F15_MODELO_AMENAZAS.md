# F15 — Modelo de amenazas y controles (alcance software)

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Alcance | Backend/API, PostgreSQL, frontend, sesiones, auditoría y despliegue local |
| Fuera de alcance | Seguridad física, de planta, de hardware y operación comercial real |
| Autorización | Argon2id y persistencia auth autorizados directamente por el usuario |

## 1. Activos

Credenciales (hashes Argon2id), tokens de sesión (solo SHA-256 en BD), roles y
permisos, bloqueos de cuenta, auditoría encadenada, datos de plataforma y
configuración/secretos.

## 2. Amenazas y controles

| Amenaza | Control | Evidencia |
|---|---|---|
| Robo de contraseña en BD | Argon2id con sal; CHECK de formato; nunca texto plano | `test_argon2id_and_session_token_hash_only`; restricción `ck_auth_users_argon2id` |
| Robo de token de sesión | Token aleatorio de 256 bits; solo SHA-256 en BD; cookie HttpOnly/SameSite=Strict/Secure con TLS | Test de hash de token; revisión de router |
| Fuerza bruta | 5 fallos → bloqueo 15 min persistido; auditoría | `test_lock_persists_and_blocks_correct_password` |
| Secuestro/replay de sesión | Expiración absoluta e inactividad; revocación; rotación en login; permisos recalculados | Tests de logout/revocación; persistencia tras reinicio |
| CSRF | SameSite=Strict + comprobación de `Origin` en métodos unsafe | Middleware; pruebas de API |
| Escalada de privilegios | Roles viewer/operator/admin; middleware 401/403; endpoints admin | `test_api_login_logout_and_authorization` |
| Inyección SQL | SQLAlchemy parametrizado; sin SQL construido con entrada | Revisión focalizada |
| Secretos en repositorio | Sin credenciales por defecto; `.env` fuera de Git; compose exige variables; bootstrap admin por entorno | `db.py`, `repository.py`, compose, `.env.example` |
| Dependencias vulnerables | Versiones directas fijadas; pip-audit y npm audit | `f15_pip_audit.log`; `f15_npm_audit.log` |
| Manipulación de auditoría | Cadena SHA-256 con cabeza bloqueada; verificación de cadena | `test_audit_chain_and_tamper_detection` |
| Exposición remota sin cifrar | Loopback por defecto; TLS obligatorio para host no local; entrada Docker exige TLS si se configura | `main.py`; `docker-entrypoint.sh`; compose loopback |
| Privilegios de contenedor | Backend/frontend multi-stage, usuario no root, `npm ci` y `next start` | Dockerfiles |
| Pérdida tras reinicio | Usuarios, roles, permisos, sesiones, revocaciones, bloqueos y auditoría en PostgreSQL | Tests PG con reinstanciación de engine |
| Abuso de usuarios desconocidos | Auditoría de intentos; no hay límite por IP para usuarios inexistentes | Riesgo residual |

## 3. Riesgos residuales

- Sin prueba de penetración externa ni revisión de terceros.
- Sin MFA, recuperación de contraseña, verificación de email ni límite por IP
  para usuarios desconocidos.
- Sin binding de sesión a IP/user-agent ni HSTS/proxy inverso; TLS y ciclo de
  certificados quedan en despliegue.
- Dependencias transitivas de Python no completamente bloqueadas; directas
  fijadas y auditadas.
- Contenedores no ejecutados en este entorno; validación estática.
- Android conserva cleartext por desarrollo suspendido; OPC UA/MQTT/TCP usan
  TLS opt-in en servicios simulados locales.
- Auditoría con usuarios/IP/user-agent; retención y purga no automatizadas.
- Seguridad física, metrológica y operativa no validada; sin despliegue público
  ni AWS.

## 4. Fuentes

`rfc9110` (semántica HTTP) y `rfc8446` (TLS 1.3) son las fuentes autorizadas
disponibles. Argon2id se implementa por autorización directa del usuario; su
registro bibliográfico en `docs/scientific/` queda pendiente de autorización.
No se incorporaron fuentes nuevas.
