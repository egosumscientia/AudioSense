# R01 — Evidencia de auditoría de seguridad y resiliencia (Pilares I, II, V, VI)

Fecha: 2026-12-07. Referencia auditada: `3e3ae8e`; correcciones R01.2 sobre `main`.
Método: revisión estática dirigida, pruebas focalizadas, `pip-audit`, `npm audit`,
demostración con `TestClient` y ejecución de la validación F09.8. Sin escaneo masivo de logs.

## 1. Hallazgos demostrados y corrigidos

### 1.1 CORS reflectante con credenciales (corregido)

Antes de la corrección, `backend/app/main.py` declaraba `origins` pero configuraba
`allow_origin_regex=".*"` con `allow_credentials=True`. Demostración:

```text
Origin: http://evil.example -> 200 ACAO=http://evil.example ACAC=true
Origin: null               -> 200 ACAO=null               ACAC=true
```

Causa: la lista `origins` no se pasaba al middleware y el regex aceptaba cualquier origen.
Corrección: `allow_origins` explícito, configurable con `AUDIOSENSE_CORS_ORIGINS`, con
valores locales por defecto (3000/3001). Verificación: `test_cors_rechaza_origen_arbitrario`
y `test_cors_permite_frontend_local` pasan.

### 1.2 Entrenamiento sin puerta de laboratorio (corregido)

`POST /anomaly/train` escribía `models_store/model_if.pkl` sin `ALLOW_LAB_OPERATIONS`,
a diferencia de `/v2/train`. Causa: ruta heredada sin la guarda de `app/lab/safety.py`.
Corrección: `require_lab_enabled()` antes de entrenar, `403` si está deshabilitado y `500`
genérico sin filtrar la excepción. Verificación: `test_anomaly_train_exige_laboratorio`.

### 1.3 Recursos sin cota (corregidos)

| Hallazgo | Evidencia | Corrección | Verificación |
|---|---|---|---|
| `/analyze` leía el archivo completo sin límite | `main.py`, `utils/audio_processing.py` | `MAX_UPLOAD_BYTES = 64 MiB`, lectura acotada | `test_analyze_rechaza_subida_excesiva` |
| `/analyses/events?limit=` sin cota superior | `routers/analysis.py` | `le=1000` | `test_events_limite_acotado` |
| Segmentos Edge admitían payload de 1 GiB | `edge/storage.py` | cota de 64 MiB por bloque | `test_recuperacion_rechaza_payload_excesivo` |
| Inicialización concurrente del repositorio F10 | `routers/industrial.py` | `threading.Lock` | revisión y suite completa |

## 2. Hallazgos no bloqueantes y riesgos residuales

| Hallazgo | Evidencia | Clasificación | Mitigación / fase |
|---|---|---|---|
| API sin autenticación ni autorización | `main.py`, routers | Riesgo residual | F15; despliegue local, sin datos reales |
| Credenciales de desarrollo en `db.py`, `repository.py` y `docker-compose.yml` | `audiouser:audiopwd` | Riesgo residual | F15; no son credenciales de producción; rotación y secretos externos |
| Dependencias Python sin versiones fijas | `backend/requirements.txt` | Riesgo residual | F15; `pip-audit` sin vulnerabilidades conocidas; lock futuro |
| OPC UA permite usuario/contraseña con `security_policy="None"`; MQTT/TCP con TLS opcional | `adapters/opcua.py`, `mqtt.py`, `tcp.py`; aviso del servidor simulado | Riesgo residual | F15/F09 hardware; usar TLS y red aislada |
| Contenedores como root y frontend con servidor de desarrollo | Dockerfiles | Riesgo residual | F15 |
| Android permite cleartext y usa `http://` por defecto | `AndroidManifest.xml`, `SettingsStore.kt` | Riesgo residual | F15; desarrollo móvil suspendido, no se modifica |
| `move_asset` es lectura-modificación-escritura sin bloqueo | `industrial/repository.py` | Riesgo residual menor | F15; coordenadas acotadas, sin pérdida de seguridad |
| Migración `ADD COLUMN` no versionada ni bloqueada | `db.py` | Riesgo residual menor | F15/Alembic; despliegue actual de un worker |
| `POST /v2/generate` no es atómico (borra e inserta sintéticos) | `routers/developer.py` | Riesgo residual menor | Solo afecta `source='synthetic'` |
| Reinicio de dispositivo reutiliza `sequence=0` y colisiona con `block_id` | `edge/contracts.py`, `storage.py`; demostración con `IngestionService` | Riesgo residual | `block_id` es contrato congelado F09.0; requiere versión de contrato/sesión en F13. La pérdida se contabiliza como duplicado, no como silencio |

## 3. Controles verificados

- **Solo lectura industrial:** Modbus implementa FC3/FC4 y rechaza escritura; OPC UA solo
  `read_value`; firmware sin comandos de escritura. `test_f09x_industrial`,
  `test_firmware_no_expone_escritura` y `f09x_validate` pasan.
- **Secretos:** no hay claves privadas, tokens AWS/GitHub/OpenAI ni `.env` versionados.
  Las únicas credenciales son las locales de desarrollo citadas.
- **Dependencias:** `pip-audit -r backend/requirements.txt` → sin vulnerabilidades conocidas;
  `npm audit --omit=dev` → 0 vulnerabilidades.
- **Integridad:** CRC32 + SHA-256 en segmentos; recuperación de cola corrupta reportada;
  idempotencia por clave; `unaccounted_loss = 0` en la validación F09.8.
- **Base de datos:** migración aditiva; prueba PostgreSQL 1/1; respaldo/restauración
  verificado en base temporal (ver `docs/R01_BACKUP_RESTORE.md`).
- **Laboratorio:** `ALLOW_LAB_OPERATIONS` y borrado restringido a `source='synthetic'`.

## 4. Conclusión

No quedan incumplimientos bloqueantes demostrados de los pilares I, II, V y VI para el
alcance software. Los riesgos residuales se registran y se asignan a F15 o a una versión
de contrato futura; ninguno se presenta como resuelto.
