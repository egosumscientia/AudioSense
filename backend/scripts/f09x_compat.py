#!/usr/bin/env python3
"""Actualiza la matriz de compatibilidad F09 solo con evidencia demostrada.

Se ejecuta despues de f09x_inventory.py y de las validaciones F09.2-F09.8.
C4/C5 nunca se asignan desde este script.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in __import__("sys").path:
    __import__("sys").path.insert(0, str(SCRIPTS))
INVENTORY = ROOT / "docs" / "industrial" / "inventory.json"
OUT_MD = ROOT / "docs" / "industrial" / "COMPATIBILITY.md"
EVIDENCE = "docs/evidence/f09_expanded"

PROFILES = [
    {
        "id": "profile.esp32_asf1",
        "item_ids": ["mcu.espressif.esp32s3"],
        "level": "C3",
        "scope": "Firmware ESP32-S3 compilado para I2S/ADC y protocolo ASF1 validado con simulador host; no hay hardware.",
        "evidence": ["f09_3_firmware.json", "f09_8_validation.json"],
    },
    {
        "id": "profile.i2s",
        "item_ids": ["if.i2s"],
        "level": "C3",
        "scope": "Ruta I2S del firmware compilada y protocolo simulado; no se validaron relojes ni niveles eléctricos.",
        "evidence": ["f09_3_firmware.json", "f09_8_validation.json"],
    },
    {
        "id": "profile.ethernet",
        "item_ids": ["if.ethernet"],
        "level": "C3",
        "scope": "TCP, MQTT, Modbus TCP y OPC UA sobre sockets locales; no red industrial.",
        "evidence": ["f09_4_transports.json", "f09_5_industrial.json", "f09_8_validation.json"],
    },
    {
        "id": "profile.rs485",
        "item_ids": ["if.rs485"],
        "level": "C3",
        "scope": "Modbus RTU sobre socket simulado; no RS-485 físico ni aislamiento.",
        "evidence": ["f09_5_industrial.json"],
    },
    {
        "id": "profile.usb",
        "item_ids": ["if.usb"],
        "level": "C3",
        "scope": "USB Audio virtual, parser UAC y backend opcional; no dispositivo USB físico.",
        "evidence": ["f09_6_audio_daq.json"],
    },
    {
        "id": "profile.mqtt",
        "item_ids": ["proto.mqtt"],
        "level": "C3",
        "scope": "MQTT 3.1.1 QoS 1 con Mosquitto local, TLS y autenticación; no broker industrial.",
        "evidence": ["f09_4_transports.json"],
    },
    {
        "id": "profile.tcp",
        "item_ids": ["proto.tcp"],
        "level": "C3",
        "scope": "TCP/ASF1 con servidor local, TLS, reconexión e idempotencia; no red industrial.",
        "evidence": ["f09_4_transports.json"],
    },
    {
        "id": "profile.modbus_tcp",
        "item_ids": ["proto.modbus_tcp"],
        "level": "C3",
        "scope": "FC3/FC4 con servidor Modbus TCP simulado; mapa de registros de fabricante pendiente.",
        "evidence": ["f09_5_industrial.json"],
    },
    {
        "id": "profile.modbus_rtu",
        "item_ids": ["proto.modbus_rtu"],
        "level": "C3",
        "scope": "FC3/FC4 y CRC16 sobre socket simulado; no RS-485 ni equipo real.",
        "evidence": ["f09_5_industrial.json"],
    },
    {
        "id": "profile.opcua",
        "item_ids": ["proto.opcua"],
        "level": "C3",
        "scope": "Lectura de nodos y autenticación con servidor OPC UA local; NoSecurity; certificados no probados.",
        "evidence": ["f09_5_industrial.json"],
    },
    {
        "id": "profile.ntp",
        "item_ids": ["proto.ntp"],
        "level": "C3",
        "scope": "Offset, retardo y percentiles validados con reloj virtual F09.0; no NTP fisico.",
        "evidence": ["docs/evidence/f09/f09_validation.json"],
    },
    {
        "id": "profile.adc",
        "item_ids": ["if.adc"],
        "level": "C2",
        "scope": "Firmware ADC compilado y arquitectura de adquisición; sin validación de señal ADC real.",
        "evidence": ["f09_3_firmware.json"],
    },
]


def profile_evidence(profile: dict) -> str:
    return "; ".join(
        name if name.startswith("docs/") else f"{EVIDENCE}/{name}"
        for name in profile["evidence"]
    )


def apply() -> dict:
    data = json.loads(INVENTORY.read_text(encoding="utf-8"))
    rows = {
        row["id"]: row
        for category in data["categories"].values()
        for row in category
    }
    profiles = []
    for profile in PROFILES:
        for item_id in profile["item_ids"]:
            if item_id not in rows:
                raise KeyError(f"elemento inexistente: {item_id}")
            row = rows[item_id]
            row["level"] = profile["level"]
            row["evidence"] = (
                f"Validacion {profile['id']} ({profile['level']}): {profile['scope']} "
                f"Evidencia: {profile_evidence(profile)}"
            )
            limitations = row.get("limitations", "")
            row["limitations"] = (
                limitations
                + " Nivel C3/C2 de software: no demuestra compatibilidad electrica, "
                "metrologica ni industrial."
            ).strip()
            profiles_for_row = list(row.get("validation_profiles", []))
            if profile["id"] not in profiles_for_row:
                profiles_for_row.append(profile["id"])
            row["validation_profiles"] = profiles_for_row
        profiles.append(
            {
                **profile,
                "evidence": profile_evidence(profile),
                "demonstrated": date.today().isoformat(),
            }
        )
    data["validation_profiles"] = profiles
    data["compatibility_note"] = (
        "C2/C3 actualizados solo por f09x_compat.py desde evidencia demostrada. "
        "C4/C5 no se atribuyen sin hardware y ensayo industrial. Un C3 de protocolo "
        "no implica compatibilidad de un modelo concreto."
    )
    counts = Counter(
        row["level"] for category in data["categories"].values() for row in category
    )
    data["counts"]["by_level"] = dict(sorted(counts.items()))
    data["compatibility_updated"] = date.today().isoformat()
    INVENTORY.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data


def render(data: dict) -> str:
    counts = data["counts"]["by_level"]
    lines = [
        "# Matriz de compatibilidad F09",
        "",
        "Actualizada por `backend/scripts/f09x_compat.py` desde evidencia demostrada. "
        "No se edita a mano.",
        "",
        "| Nivel | Elementos | Significado |",
        "|---|---:|---|",
    ]
    for level in ("C0", "C1", "C2", "C3", "C4", "C5"):
        lines.append(f"| {level} | {counts.get(level, 0)} | {data['levels'][level]} |")
    lines += ["", "## Perfiles validados", ""]
    for profile in data.get("validation_profiles", []):
        lines += [
            f"### {profile['id']} — {profile['level']}",
            "",
            f"- Elementos: {', '.join(f'`{item}`' for item in profile['item_ids'])}",
            f"- Alcance: {profile['scope']}",
            f"- Evidencia: {profile['evidence']}",
            "",
        ]
    lines += [
        "## Regla",
        "",
        "C2 acredita adaptador implementado. C3 acredita validación con simulación o "
        "emulación. C4 exige hardware real y C5 ensayo industrial; ambos permanecen "
        "en 0. La compatibilidad eléctrica, metrológica y de mapas de registros de "
        "modelos concretos sigue pendiente.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    from f09x_inventory import render_markdown

    data = apply()
    OUT_MD.write_text(render(data), encoding="utf-8")
    (ROOT / "docs" / "industrial" / "INVENTORY.md").write_text(
        render_markdown(data), encoding="utf-8"
    )
    print(json.dumps(data["counts"]["by_level"], ensure_ascii=False))
    print(OUT_MD)


if __name__ == "__main__":
    main()
