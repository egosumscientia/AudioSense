# oasis_mqtt_311 — MQTT Version 3.1.1

| Campo | Valor |
|---|---|
| Autor | OASIS |
| Título | MQTT Version 3.1.1 |
| Año | 2014 |
| URL | https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html |
| Licencia | Copyright OASIS; especificación pública |
| Redistribución | Solo ficha y enlace; no se incluye el documento |

## Aporta

Formato de CONNECT, SUBSCRIBE, PUBLISH QoS 0/1, PUBACK, PINGREQ y PINGRESP; identificadores de paquete y semántica de sesión limpia. Fundamenta `app/acquisition/adapters/mqtt.py` y el contrato `audiosense.mqtt.block/1`.

## No aporta

No valida la seguridad del broker ni la autenticación; esta depende de la configuración del broker y de TLS. No demuestra compatibilidad con dispositivos concretos.
