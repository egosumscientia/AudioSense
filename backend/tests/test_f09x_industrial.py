"""F09.5: Modbus TCP/RTU y OPC UA de solo lectura con servidores simulados."""

from __future__ import annotations

import struct

import pytest

from app.acquisition.adapters.modbus import (
    ModbusRtuAdapter,
    ModbusRtuConfig,
    ModbusTcpAdapter,
    ModbusTcpConfig,
    ModbusVariable,
    SocketRtuTransport,
    modbus_crc16,
)
from app.acquisition.adapters.modbus_sim import ModbusRtuServer, ModbusTcpServer
from app.acquisition.adapters.opcua import OpcUaAdapter, OpcUaConfig, OpcUaVariable
from app.acquisition.adapters.opcua_sim import OpcUaSimServer, node_id_text


def test_crc16_vector_conocido():
    assert modbus_crc16(b"\x01\x03\x00\x00\x00\x0a") == 0xCDC5


def test_modbus_tcp_lee_tipos_y_solo_lectura():
    current_words = struct.unpack(">HH", struct.pack(">f", 12.5))
    pressure_words = struct.unpack(">HH", struct.pack(">I", 100000))
    server = ModbusTcpServer(
        holding={
            0: 1500,
            1: current_words[0],
            2: current_words[1],
            3: 0xFFFB,
            4: pressure_words[0],
            5: pressure_words[1],
        }
    ).start()
    variables = [
        ModbusVariable("speed", 0, 3, "uint16", unit="rpm"),
        ModbusVariable("current", 1, 3, "float32", count=2, unit="A"),
        ModbusVariable("temperature", 3, 3, "int16", unit="°C"),
        ModbusVariable("pressure", 4, 3, "uint32", count=2, unit="Pa"),
    ]
    adapter = ModbusTcpAdapter(
        ModbusTcpConfig(
            device_id="plc-sim",
            host="127.0.0.1",
            port=server.port,
            unit_id=1,
            variables=variables,
            provenance="synthetic",
            calibration_status="uncalibrated_simulation",
        )
    )
    adapter.open()
    samples = adapter.read_variables()
    assert [sample.value for sample in samples] == [1500.0, 12.5, -5.0, 100000.0]
    assert [sample.unit for sample in samples] == ["rpm", "A", "°C", "Pa"]
    assert all(sample.provenance == "synthetic" for sample in samples)
    assert all(sample.sequence == 0 for sample in samples)
    with pytest.raises(PermissionError):
        adapter.read_registers(0, 1, 6)
    with pytest.raises(PermissionError):
        adapter.write(0, 1)
    assert server.write_requests == 0
    adapter.close()
    server.stop()


def test_modbus_rtu_lee_y_conserva_solo_lectura():
    server = ModbusRtuServer({0: 42, 1: 43}, unit_id=1).start()
    adapter = ModbusRtuAdapter(
        ModbusRtuConfig(
            device_id="rtu-sim",
            serial_port="",
            unit_id=1,
            variables=[ModbusVariable("value", 0, 3, "uint16", unit="rpm")],
            provenance="synthetic",
            calibration_status="uncalibrated_simulation",
            reconnect_attempts=1,
        ),
        transport=SocketRtuTransport("127.0.0.1", server.port),
    )
    adapter.open()
    samples = adapter.read_variables()
    assert samples[0].value == 42.0
    with pytest.raises(PermissionError):
        adapter.read_registers(0, 1, 16)
    assert server.write_requests == 0
    adapter.close()
    server.stop()


def test_modbus_rechaza_funcion_de_escritura_en_configuracion():
    with pytest.raises(ValueError):
        ModbusVariable("bad", 0, 6, "uint16", unit="rpm")


def test_opcua_lee_nodos_con_autenticacion():
    server = OpcUaSimServer(
        {"Speed": 1500.0, "Current": 12.5},
        username="f09x",
        password="secreto",
    ).start()
    try:
        adapter = OpcUaAdapter(
            OpcUaConfig(
                endpoint=server.endpoint,
                device_id="opcua-sim",
                username="f09x",
                password="secreto",
                variables=[
                    OpcUaVariable("speed", node_id_text(server.node_ids["Speed"]), "rpm"),
                    OpcUaVariable("current", node_id_text(server.node_ids["Current"]), "A"),
                ],
                provenance="synthetic",
                calibration_status="uncalibrated_simulation",
            )
        )
        adapter.open()
        samples = adapter.read_variables()
        assert [sample.value for sample in samples] == [1500.0, 12.5]
        assert all(sample.unit in {"rpm", "A"} for sample in samples)
        with pytest.raises(PermissionError):
            adapter.write("ns=2;s=Speed", 0)
        adapter.close()
    finally:
        server.stop()


def test_opcua_rechaza_credenciales_incorrectas():
    server = OpcUaSimServer(
        {"Speed": 1500.0}, username="f09x", password="secreto"
    ).start()
    try:
        adapter = OpcUaAdapter(
            OpcUaConfig(
                endpoint=server.endpoint,
                device_id="opcua-sim",
                username="f09x",
                password="incorrecta",
                variables=[
                    OpcUaVariable("speed", node_id_text(server.node_ids["Speed"]), "rpm")
                ],
                timeout_s=2.0,
            )
        )
        with pytest.raises(Exception):
            adapter.open()
    finally:
        server.stop()


def test_opcua_rechaza_politica_segura_sin_certificados():
    with pytest.raises(ValueError):
        OpcUaConfig(
            endpoint="opc.tcp://127.0.0.1:4840",
            device_id="x",
            security_policy="Basic256Sha256",
            variables=[OpcUaVariable("x", "ns=2;s=X", "rpm")],
        )
