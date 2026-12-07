# R01.4 — Aislamiento local efectivo (Pilar VI)

Fecha: 2026-12-07. Referencia base: `db1e880`. Autenticación y endurecimiento de
comunicaciones siguen pendientes y asignados a F15; este documento no los presenta
como resueltos.

## 1. Medidas aplicadas

1. `backend/app/main.py`: el arranque nativo usa `AUDIOSENSE_HOST` con valor por
   defecto `127.0.0.1` (antes `0.0.0.0`).
2. `docker-compose.yml`: los puertos se publican solo en loopback
   (`127.0.0.1:8000:8000`, `127.0.0.1:3001:3000`).
3. CORS: lista explícita de orígenes locales (`3000`/`3001`); un origen arbitrario
   no recibe `Access-Control-Allow-Origin`.

## 2. Verificación ejecutada

Servidor nativo en `127.0.0.1:8011`, base SQLite temporal:

```text
GET / -> {"status":"ok"}
lsof -nP -iTCP:8011 -sTCP:LISTEN:
  Python ... TCP 127.0.0.1:8011 (LISTEN)
Origin: http://evil.example -> sin Access-Control-Allow-Origin
Origin: http://localhost:3000 -> Access-Control-Allow-Origin: http://localhost:3000
```

Evidencia: `r01_4_isolation_lsof.txt` y las pruebas `test_cors_*` de
`backend/tests/test_r01_regressions.py`.

## 3. Alcance y límites

- El aislamiento es efectivo para ejecución nativa y para el compose actual: el
  servicio no queda expuesto en interfaces no loopback.
- Una configuración explícita de `AUDIOSENSE_HOST=0.0.0.0`, un cambio de publicación
  de puertos o un despliegue remoto anulan este aislamiento; sin autenticación, la
  API quedaría accesible en la red.
- No se revalida el emulador Android en R01.4; el desarrollo móvil permanece
  suspendido. `10.0.2.2` sigue apuntando al host local en el emulador.
- TLS, autenticación, autorización y mínimo privilegio de contenedores se consolidan
  en F15; no se declaran implementados.
