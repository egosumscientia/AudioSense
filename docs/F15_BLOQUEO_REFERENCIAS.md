# F15 — Bloqueo de prerrequisito bibliográfico

| Campo | Valor |
|---|---|
| Fecha | 2026-12-07 |
| Fase | F15 — Seguridad y preparación comercial |
| Dependencia | F13 aceptada con alcance limitado (`docs/ACEPTACION_F13.md`) |
| Estado | **No iniciada; bloqueada por referencias autorizadas insuficientes** |
| Código modificado | Ninguno |
| Despliegue público/AWS | No autorizado; no ejecutado |

> **Adenda 2026-12-07.** La instrucción directa del usuario autorizó Argon2id y
> la persistencia de autenticación/autorización; este bloqueo se supera para ese
> mecanismo (`docs/F15_AUTORIZACION_AUTH.md`). No se incorporaron fuentes nuevas.
> El resto de riesgos y la falta de fuentes generales de sesiones/autorización
> se conservan declarados.

## 1. Verificación de la biblioteca autorizada

Se consultó únicamente el índice de `docs/scientific/sources.json` y sus
fichas. Para los temas prioritarios de F15 solo existen:

| Referencia | Aporta | No aporta |
|---|---|---|
| `rfc8446` | TLS 1.3, autenticación del servidor y confidencialidad en tránsito | Gestión de certificados, secretos, rotación, sesiones o autorización |
| `rfc9110` | Semántica HTTP, métodos, estados e idempotencia | Mecanismos de autenticación, sesiones, credenciales, CSRF o autorización de aplicaciones |

No hay fuentes autorizadas sobre:

- autenticación de usuarios y factores;
- almacenamiento de credenciales y funciones de derivación de claves
  (password hashing/KDF);
- gestión de sesiones, fijación de sesión, expiración, revocación y CSRF;
- modelos de autorización, roles y permisos;
- protección contra fuerza bruta y bloqueo de cuentas;
- auditoría de eventos de seguridad;
- endurecimiento de aplicaciones y despliegue comercial.

## 2. Consecuencia

La implementación de autenticación real, administración de usuarios/roles,
sesiones, credenciales seguras y auditoría exigida por F15 carece de
fundamentación externa autorizada. Incorporar OWASP, NIST SP 800-63, RFC 6265,
RFC 6750, RFC 7519, RFC 7914, Argon2 u otra literatura sin autorización
expresa violaría la política científica y de fuentes del Plan Maestro.

Por tanto, **F15 se detiene antes de modificar código**. No se crean tablas de
usuarios, endpoints de login, sesiones ni cambios de frontend. El aislamiento
local vigente se mantiene y no se expone ningún servicio.

## 3. Autorización solicitada

Se solicita autorización para ampliar la biblioteca autorizada en estas
categorías, sin incorporarlas todavía:

1. **Identidad y autenticación:** NIST SP 800-63B y OWASP ASVS (capítulos de
   autenticación y gestión de sesiones).
2. **Credenciales y KDF:** NIST SP 800-132, RFC 7914 (scrypt) y/o RFC 9106
   (Argon2), según el mecanismo elegido.
3. **Sesiones y CSRF:** OWASP Session Management Cheat Sheet y RFC 6265
   (cookies), o RFC 6750/RFC 7519 si se opta por tokens.
4. **Autorización:** NIST SP 800-162 (ABAC) u OWASP ASVS (control de acceso).
5. **Auditoría y endurecimiento:** NIST SP 800-92 (gestión de logs) y una guía
   de despliegue reconocida (NIST SP 800-52 para TLS, CIS Benchmarks para
   sistemas).
6. **Cadena de suministro:** política de dependencias fijadas y auditoría;
   puede sustentarse en la práctica interna y en las herramientas ya usadas,
   sin fuente científica nueva.

La autorización debe indicar qué referencias y ediciones se incorporan a
`docs/scientific/`; no se descargan ni citan en esta intervención.

## 4. Comprobación mínima pendiente

Tras la autorización:

1. Registrar las fuentes autorizadas con identificador, sección y aplicación.
2. Implementar autenticación, sesiones, roles/permisos, CSRF, límites de fuerza
   bruta, secretos, TLS y auditoría con pruebas focalizadas.
3. Ejecutar la validación de seguridad, persistencia y operación local.
4. Emitir `docs/ACEPTACION_F15.md` distinguiendo seguridad software validada de
   seguridad física/operativa pendiente.

Sin esa autorización no se inicia F15 ni se modifica el código. F13.5 y F14 no
se inician.
