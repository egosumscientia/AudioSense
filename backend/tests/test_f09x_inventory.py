"""F09.1: inventario industrial legible por software y trazable."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "docs" / "industrial" / "inventory.json"
SCHEMA = ROOT / "docs" / "industrial" / "inventory.schema.json"
DEVICE_KEYS = {
    "id", "category", "family", "manufacturer", "model", "magnitude", "units",
    "resolution", "sample_rate_hz", "bandwidth_hz", "power", "conditioning",
    "calibration", "interface", "protocol", "sdk", "license", "restrictions",
    "documentation", "adapter_required", "level", "evidence", "limitations",
}
SENSOR_FAMILIES = {
    "micrófono MEMS", "micrófono electret", "micrófono dinámico",
    "micrófono piezoeléctrico", "micrófono de contacto", "micrófono de medición",
    "ultrasonido", "acelerómetro MEMS", "acelerómetro IEPE",
    "acelerómetro piezoeléctrico", "velocidad", "desplazamiento", "encoder",
    "tacómetro", "temperatura", "corriente", "tensión", "potencia", "presión",
    "caudal", "nivel", "torque", "esfuerzo", "variables ambientales",
}
INTERFACE_NAMES = {
    "I²S", "PDM", "TDM", "SPI", "I²C", "UART", "GPIO", "ADC", "IEPE",
    "4–20 mA", "0–10 V", "±10 V", "RS-232", "RS-485", "CAN", "Ethernet", "USB",
}
PROTOCOL_NAMES = {
    "MQTT", "TCP/IP", "UDP", "HTTP", "WebSocket", "Modbus TCP", "Modbus RTU",
    "OPC UA", "PROFINET", "EtherNet/IP", "EtherCAT", "CANopen", "IO-Link",
    "Wi-Fi", "Bluetooth / BLE", "LTE / 5G", "NTP", "PTP",
}


def load():
    return json.loads(INVENTORY.read_text(encoding="utf-8"))


def device_rows(data):
    for category in (
        "sensors", "microcontrollers", "embedded_computers", "plcs", "drives",
        "daq_instrumentation",
    ):
        yield from data["categories"][category]


def test_esquema_y_estructura():
    data = load()
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("2020-12/schema")
    assert data["schema_version"] == "1.0.0"
    assert data["levels"]["C5"] == "Validación industrial"
    assert data["counts"]["total"] == sum(
        len(rows) for rows in data["categories"].values()
    )


def test_identificadores_unicos_y_campos_completos():
    data = load()
    ids = [row["id"] for rows in data["categories"].values() for row in rows]
    assert len(ids) == len(set(ids))
    for row in device_rows(data):
        assert DEVICE_KEYS <= set(row), row["id"]
        assert row["manufacturer"] and row["model"] and row["adapter_required"]
        assert row["level"] in {"C0", "C1", "C2", "C3", "C4", "C5"}


def test_documentacion_para_nivel_c1():
    data = load()
    for rows in data["categories"].values():
        for row in rows:
            docs = row.get("documentation") or []
            if row["level"] != "C0":
                assert docs, row["id"]
            for entry in docs:
                assert entry["url"].startswith("http")
                assert "..." not in entry["url"]
                assert entry["title"]


def test_familias_exigidas():
    data = load()
    sensor_families = {row["family"] for row in data["categories"]["sensors"]}
    assert SENSOR_FAMILIES <= sensor_families
    assert {"ESP32", "STM32", "RP2040", "RP2350", "Arduino", "Nordic"} <= {
        row["family"] for row in data["categories"]["microcontrollers"]
    }
    assert {"Raspberry Pi", "BeagleBone", "Jetson"} <= {
        row["family"] for row in data["categories"]["embedded_computers"]
    }
    assert {"Siemens", "Rockwell", "Schneider", "ABB", "Mitsubishi", "Omron", "Beckhoff", "WAGO", "Delta"} <= {
        row["family"] for row in data["categories"]["plcs"]
    }
    assert {"ABB", "Siemens", "Danfoss", "Schneider", "Yaskawa", "Mitsubishi"} <= {
        row["family"] for row in data["categories"]["drives"]
    }
    assert {"NI", "Dewesoft", "HBK", "Advantech", "MCC", "Brüel & Kjær", "PCB Piezotronics", "GRAS"} <= {
        row["family"] for row in data["categories"]["daq_instrumentation"]
    }
    assert INTERFACE_NAMES <= {row["name"] for row in data["categories"]["interfaces"]}
    assert PROTOCOL_NAMES <= {row["name"] for row in data["categories"]["protocols"]}


def test_niveles_no_sobredeclarados():
    data = load()
    # Sin hardware real ni ensayo industrial no se atribuyen C4/C5.
    assert data["counts"]["by_level"].get("C4", 0) == 0
    assert data["counts"]["by_level"].get("C5", 0) == 0
    # Los dispositivos de catálogo no superan C3 y los C3 se justifican.
    for row in device_rows(data):
        assert row["level"] in {"C0", "C1", "C2", "C3"}


def test_protocolos_industriales_solo_lectura():
    data = load()
    for row in data["categories"]["protocols"]:
        assert row["read_only"] is True
