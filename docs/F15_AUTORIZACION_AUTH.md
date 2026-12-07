# F15 — Autorización directa de Argon2id y persistencia de autenticación

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Instrucción | Implementar persistencia integral de autenticación/autorización en PostgreSQL; Argon2id; solo hashes de tokens |
| Efecto | Supera el bloqueo de `docs/F15_BLOQUEO_REFERENCIAS.md` para este mecanismo |
| Fuentes nuevas | Ninguna incorporada |
| F13.5/F14 | No iniciadas |

## 1. Decisión

La instrucción directa del usuario autoriza expresamente:

- Argon2id para contraseñas, con sal y parámetros de coste;
- almacenar únicamente hashes SHA-256 de tokens de sesión;
- persistir usuarios, roles, permisos, sesiones, revocaciones, bloqueos y
  auditoría en PostgreSQL;
- migraciones versionadas, restricciones, índices y transacciones.

Estas decisiones se aplican en `app/security/` y `migrations/`. El bloqueo
bibliográfico de F15 se mantiene como hecho histórico, pero queda **superado
para Argon2id y la persistencia auth** por esta autorización directa.

## 2. Límites

- No se incorporaron NIST SP 800-63B, OWASP ASVS, RFC 9106, RFC 6265 ni otras
  fuentes; el diseño de sesiones/autorización es interno y se documenta en
  `docs/F15_MODELO_AMENAZAS.md`.
- Argon2id se usa por autorización directa, no como fuente bibliográfica
  registrada. Su ficha queda pendiente de autorización.
- F15 se acepta en alcance software; no se afirma seguridad física, de planta,
  metrológica ni operativa.
- No se despliega en AWS ni se expone públicamente.
