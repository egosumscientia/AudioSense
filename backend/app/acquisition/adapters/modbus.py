"""Adaptadores Modbus TCP/RTU estrictamente de solo lectura (F09.5).

Solo se implementan las funciones 3 (holding registers) y 4 (input registers).
No existen funciones de escritura, bobinas ni comandos de actuacion. Cada
variable declara registro, tipo, escala, unidad y direccion de lectura.
"""

from __future__ import annotations

import socket
import struct
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple

from app.acquisition.adapters.base import ReadOnlyAdapterMixin
from app.acquisition.contracts import (
    AdapterInfo,
    CalibrationStatus,
    DiscoveryCandidate,
    EventRecord,
    OperationalSample,
    QualityStatus,
    SampledSignal,
)

READ_FUNCTIONS = (3, 4)
MAX_READ_REGISTERS = 125
MAX_PDU_BYTES = 260


@dataclass(frozen=True)
class ModbusVariable:
    variable_id: str
    address: int
    function: int = 3
    data_type: str = "uint16"
    count: int = 1
    scale: float = 1.0
    offset: float = 0.0
    unit: str = ""
    word_order: str = "big"

    def __post_init__(self):
        if not self.variable_id:
            raise ValueError("variable_id obligatorio")
        if int(self.function) not in READ_FUNCTIONS:
            raise ValueError("solo funciones de lectura 3 y 4")
        if not 0 <= int(self.address) <= 65535:
            raise ValueError("address fuera de rango")
        expected = 2 if self.data_type in {"uint32", "int32", "float32"} else 1
        if int(self.count) != expected:
            raise ValueError(f"count debe ser {expected} para {self.data_type}")
        if self.data_type not in {"uint16", "int16", "uint32", "int32", "float32"}:
            raise ValueError("data_type no soportado")
        if self.word_order not in {"big", "little"}:
            raise ValueError("word_order invalido")
        if not self.unit:
            raise ValueError("unit obligatoria")

    @property
    def count_registers(self) -> int:
        return int(self.count)


@dataclass
class ModbusTcpConfig:
    device_id: str
    host: str = "127.0.0.1"
    port: int = 502
    unit_id: int = 1
    variables: Sequence[ModbusVariable | Dict[str, Any]] = ()
    timeout_s: float = 2.0
    reconnect_attempts: int = 3
    reconnect_backoff_s: float = 0.05
    max_registers_per_read: int = MAX_READ_REGISTERS
    provenance: str = "unknown"
    calibration_status: str = CalibrationStatus.UNKNOWN.value
    clock=time.time_ns

    def __post_init__(self):
        if not self.device_id:
            raise ValueError("device_id obligatorio")
        if not 1 <= int(self.port) <= 65535:
            raise ValueError("port fuera de rango")
        if not 0 <= int(self.unit_id) <= 255:
            raise ValueError("unit_id fuera de rango")
        if not 1 <= int(self.max_registers_per_read) <= MAX_READ_REGISTERS:
            raise ValueError("max_registers_per_read fuera de rango")
        variables = tuple(
            item if isinstance(item, ModbusVariable) else ModbusVariable(**item)
            for item in self.variables
        )
        if not variables:
            raise ValueError("se requiere al menos una variable")
        self.variables = variables


@dataclass
class ModbusRtuConfig:
    device_id: str
    serial_port: str = ""
    baudrate: int = 9600
    parity: str = "N"
    stopbits: int = 1
    bytesize: int = 8
    unit_id: int = 1
    variables: Sequence[ModbusVariable | Dict[str, Any]] = ()
    timeout_s: float = 2.0
    reconnect_attempts: int = 3
    reconnect_backoff_s: float = 0.05
    max_registers_per_read: int = MAX_READ_REGISTERS
    provenance: str = "unknown"
    calibration_status: str = CalibrationStatus.UNKNOWN.value
    clock=time.time_ns

    def __post_init__(self):
        if not self.device_id:
            raise ValueError("device_id obligatorio")
        if not 0 <= int(self.unit_id) <= 247:
            raise ValueError("unit_id fuera de rango RTU")
        if not 1 <= int(self.max_registers_per_read) <= MAX_READ_REGISTERS:
            raise ValueError("max_registers_per_read fuera de rango")
        variables = tuple(
            item if isinstance(item, ModbusVariable) else ModbusVariable(**item)
            for item in self.variables
        )
        if not variables:
            raise ValueError("se requiere al menos una variable")
        self.variables = variables


def modbus_crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF


def append_crc(data: bytes) -> bytes:
    return data + struct.pack("<H", modbus_crc16(data))


def _build_read_pdu(function: int, start: int, count: int) -> bytes:
    if int(function) not in READ_FUNCTIONS:
        raise PermissionError("solo lectura Modbus: funciones 3 y 4")
    if not 0 <= int(start) <= 65535:
        raise ValueError("start fuera de rango")
    if not 1 <= int(count) <= MAX_READ_REGISTERS:
        raise ValueError("count fuera de rango")
    if int(start) + int(count) - 1 > 65535:
        raise ValueError("rango de registros excede 65535")
    return struct.pack(">BHH", int(function), int(start), int(count))


def _parse_read_pdu(pdu: bytes, function: int, count: int) -> List[int]:
    if not pdu:
        raise ProtocolErrorModbus("respuesta Modbus vacia")
    if pdu[0] == (function | 0x80):
        code = pdu[1] if len(pdu) > 1 else -1
        raise ProtocolErrorModbus(f"excepcion Modbus {code}")
    if pdu[0] != function:
        raise ProtocolErrorModbus("funcion de respuesta distinta")
    if len(pdu) < 2:
        raise ProtocolErrorModbus("PDU truncada")
    byte_count = pdu[1]
    if byte_count != count * 2 or len(pdu) < 2 + byte_count:
        raise ProtocolErrorModbus("byte count incoherente")
    return list(struct.unpack(f">{count}H", pdu[2 : 2 + byte_count]))


class ProtocolErrorModbus(ValueError):
    pass


def _decode_value(variable: ModbusVariable, registers: Sequence[int]) -> float:
    if variable.data_type == "uint16":
        value: Any = registers[0]
    elif variable.data_type == "int16":
        value = struct.unpack(">h", struct.pack(">H", registers[0]))[0]
    else:
        if variable.word_order == "big":
            raw = struct.pack(">HH", registers[0], registers[1])
        else:
            raw = struct.pack(">HH", registers[1], registers[0])
        if variable.data_type == "uint32":
            value = struct.unpack(">I", raw)[0]
        elif variable.data_type == "int32":
            value = struct.unpack(">i", raw)[0]
        else:
            value = struct.unpack(">f", raw)[0]
    result = float(value) * float(variable.scale) + float(variable.offset)
    if not result == result or result in (float("inf"), float("-inf")):
        raise ProtocolErrorModbus("valor no finito")
    return result


class SerialTransport(Protocol):
    def write(self, data: bytes) -> None:
        ...

    def read(self, size: int, timeout: float) -> bytes:
        ...

    def close(self) -> None:
        ...


class SocketRtuTransport:
    """Transporte RTU sobre un socket local, usado por el simulador."""

    def __init__(self, host: str, port: int, timeout_s: float = 2.0):
        self.sock = socket.create_connection((host, int(port)), timeout=timeout_s)
        self.timeout_s = timeout_s

    def write(self, data: bytes) -> None:
        self.sock.sendall(data)

    def read(self, size: int, timeout: float) -> bytes:
        self.sock.settimeout(timeout)
        chunks = []
        remaining = size
        while remaining > 0:
            chunk = self.sock.recv(remaining)
            if not chunk:
                raise ConnectionError("enlace RTU cerrado")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def close(self) -> None:
        self.sock.close()


class SerialRtuTransport:
    """Transporte RTU real mediante pyserial."""

    def __init__(self, config: ModbusRtuConfig):
        if not config.serial_port:
            raise ValueError("serial_port obligatorio")
        try:
            import serial  # type: ignore
        except ImportError as exc:
            raise ImportError("pyserial es necesario para Modbus RTU") from exc
        self.serial = serial.Serial(
            port=config.serial_port,
            baudrate=config.baudrate,
            parity=config.parity,
            stopbits=config.stopbits,
            bytesize=config.bytesize,
            timeout=config.timeout_s,
        )

    def write(self, data: bytes) -> None:
        self.serial.write(data)
        self.serial.flush()

    def read(self, size: int, timeout: float) -> bytes:
        self.serial.timeout = timeout
        data = self.serial.read(size)
        if len(data) != size:
            raise ConnectionError("timeout de lectura RTU")
        return data

    def close(self) -> None:
        self.serial.close()


class ModbusBase(ReadOnlyAdapterMixin):
    info = AdapterInfo(
        adapter_id="modbus_readonly",
        name="Modbus de solo lectura (FC3/FC4)",
        version="1.0.0",
        protocols=("Modbus TCP", "Modbus RTU"),
        interfaces=("Ethernet", "RS-485"),
        read_only=True,
        discovery=False,
    )

    def _poll_variables(self, config) -> List[OperationalSample]:
        timestamp_ns = int(config.clock())
        sequence = self.sequence
        self.sequence += 1
        samples = []
        for variable in config.variables:
            registers = self.read_registers(
                variable.address, variable.count_registers, variable.function
            )
            samples.append(
                OperationalSample(
                    device_id=config.device_id,
                    variable_id=variable.variable_id,
                    timestamp_ns=timestamp_ns,
                    value=_decode_value(variable, registers),
                    unit=variable.unit,
                    quality=QualityStatus.GOOD,
                    provenance=config.provenance,
                    calibration_status=config.calibration_status,
                    sequence=sequence,
                    metadata={
                        "function": int(variable.function),
                        "address": int(variable.address),
                        "registers": list(registers),
                        "source": "modbus_read_only",
                    },
                )
            )
        return samples

    def discover(self) -> List[DiscoveryCandidate]:
        return []

    def read_signals(self, max_samples: int) -> List[SampledSignal]:
        return []

    def read_events(self) -> List[EventRecord]:
        return []


class ModbusTcpAdapter(ModbusBase):
    def __init__(self, config: Dict[str, Any] | ModbusTcpConfig):
        self.config = config if isinstance(config, ModbusTcpConfig) else ModbusTcpConfig(**config)
        self._sock: Optional[socket.socket] = None
        self._lock = threading.RLock()
        self._transaction = 0
        self.sequence = 0
        self.requests = 0
        self.reconnects = 0
        self.errors = 0

    def _next_transaction(self) -> int:
        self._transaction = self._transaction % 65535 + 1
        return self._transaction

    def open(self) -> Dict[str, Any]:
        with self._lock:
            self._close()
            last_error = None
            for attempt in range(max(1, self.config.reconnect_attempts)):
                try:
                    self._sock = socket.create_connection(
                        (self.config.host, int(self.config.port)),
                        timeout=self.config.timeout_s,
                    )
                    self._sock.settimeout(self.config.timeout_s)
                    return self.status()
                except OSError as exc:
                    last_error = exc
                    if attempt + 1 < self.config.reconnect_attempts:
                        time.sleep(self.config.reconnect_backoff_s * (2**attempt))
            raise ConnectionError(f"Modbus TCP no disponible: {last_error}")

    def _close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def close(self) -> None:
        with self._lock:
            self._close()

    def read_registers(self, start: int, count: int, function: int = 3) -> List[int]:
        pdu = _build_read_pdu(function, start, count)
        with self._lock:
            last_error: Optional[Exception] = None
            for attempt in range(max(1, self.config.reconnect_attempts)):
                try:
                    if self._sock is None:
                        self.open()
                    return self._read_once(pdu, function, count)
                except (ConnectionError, OSError, ProtocolErrorModbus) as exc:
                    last_error = exc
                    self.errors += 1
                    self._close()
                    if attempt + 1 < self.config.reconnect_attempts:
                        time.sleep(self.config.reconnect_backoff_s * (2**attempt))
            if isinstance(last_error, ProtocolErrorModbus):
                raise last_error
            raise ConnectionError(f"lectura Modbus TCP fallida: {last_error}")

    def _read_once(self, pdu: bytes, function: int, count: int) -> List[int]:
        assert self._sock is not None
        transaction = self._next_transaction()
        frame = struct.pack(">HHHB", transaction, 0, len(pdu) + 1, self.config.unit_id) + pdu
        self._sock.sendall(frame)
        self.requests += 1
        header = self._recv_exact(7)
        txn, protocol, length, unit = struct.unpack(">HHHB", header)
        if protocol != 0 or txn != transaction or unit != self.config.unit_id:
            raise ProtocolErrorModbus("cabecera MBAP invalida")
        if not 2 <= length <= MAX_PDU_BYTES + 1:
            raise ProtocolErrorModbus("longitud MBAP fuera de rango")
        response = self._recv_exact(length - 1)
        return _parse_read_pdu(response, function, count)

    def _recv_exact(self, size: int) -> bytes:
        assert self._sock is not None
        chunks = []
        remaining = size
        while remaining > 0:
            chunk = self._sock.recv(remaining)
            if not chunk:
                raise ConnectionError("conexion Modbus cerrada")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def read_variables(self) -> List[OperationalSample]:
        return self._poll_variables(self.config)

    def status(self) -> Dict[str, Any]:
        return {
            "adapter_id": self.info.adapter_id,
            "transport": "tcp",
            "host": self.config.host,
            "port": int(self.config.port),
            "unit_id": int(self.config.unit_id),
            "requests": self.requests,
            "reconnects": self.reconnects,
            "errors": self.errors,
        }


class ModbusRtuAdapter(ModbusBase):
    def __init__(
        self,
        config: Dict[str, Any] | ModbusRtuConfig,
        *,
        transport: Optional[SerialTransport] = None,
    ):
        self.config = config if isinstance(config, ModbusRtuConfig) else ModbusRtuConfig(**config)
        self._transport = transport
        self._lock = threading.RLock()
        self.sequence = 0
        self.requests = 0
        self.errors = 0

    def open(self) -> Dict[str, Any]:
        with self._lock:
            if self._transport is None:
                self._transport = SerialRtuTransport(self.config)
            return self.status()

    def close(self) -> None:
        with self._lock:
            if self._transport is not None:
                self._transport.close()
                self._transport = None

    def read_registers(self, start: int, count: int, function: int = 3) -> List[int]:
        pdu = _build_read_pdu(function, start, count)
        with self._lock:
            if self._transport is None:
                self.open()
            assert self._transport is not None
            last_error: Optional[Exception] = None
            for attempt in range(max(1, self.config.reconnect_attempts)):
                try:
                    frame = append_crc(bytes([self.config.unit_id]) + pdu)
                    self._transport.write(frame)
                    self.requests += 1
                    header = self._transport.read(3, self.config.timeout_s)
                    if header[0] != self.config.unit_id:
                        raise ProtocolErrorModbus("unit id RTU distinto")
                    if header[1] == (function | 0x80):
                        code = header[2]
                        self._transport.read(2, self.config.timeout_s)
                        raise ProtocolErrorModbus(f"excepcion Modbus {code}")
                    byte_count = header[2]
                    if byte_count != count * 2:
                        raise ProtocolErrorModbus("byte count RTU incoherente")
                    body = self._transport.read(byte_count + 2, self.config.timeout_s)
                    crc_ok = modbus_crc16(header + body[:-2]) == struct.unpack("<H", body[-2:])[0]
                    if not crc_ok:
                        raise ProtocolErrorModbus("CRC RTU no coincide")
                    return _parse_read_pdu(header[1:] + body[:-2], function, count)
                except (ConnectionError, OSError, ProtocolErrorModbus) as exc:
                    last_error = exc
                    self.errors += 1
                    try:
                        self._transport.close()
                    except Exception:
                        pass
                    self._transport = None
                    if attempt + 1 < self.config.reconnect_attempts:
                        time.sleep(self.config.reconnect_backoff_s * (2**attempt))
                        self.open()
            if isinstance(last_error, ProtocolErrorModbus):
                raise last_error
            raise ConnectionError(f"lectura Modbus RTU fallida: {last_error}")

    def read_variables(self) -> List[OperationalSample]:
        return self._poll_variables(self.config)

    def status(self) -> Dict[str, Any]:
        return {
            "adapter_id": self.info.adapter_id,
            "transport": "rtu",
            "serial_port": self.config.serial_port or "simulated",
            "unit_id": int(self.config.unit_id),
            "requests": self.requests,
            "errors": self.errors,
        }
