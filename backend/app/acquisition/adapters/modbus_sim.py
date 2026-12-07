"""Servidores Modbus TCP/RTU simulados para validacion F09.5.

Registran toda peticion. Las funciones de escritura no modifican registros y
se contabilizan como intentos rechazados.
"""

from __future__ import annotations

import socket
import struct
import threading
from typing import Dict, List, Optional, Tuple

from app.acquisition.adapters.modbus import MAX_PDU_BYTES, append_crc, modbus_crc16


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _read_exact(conn: socket.socket, size: int) -> bytes:
    chunks = []
    remaining = size
    while remaining > 0:
        chunk = conn.recv(remaining)
        if not chunk:
            raise ConnectionError("conexion cerrada")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


class ModbusTcpServer:
    def __init__(self, holding: Dict[int, int], input_registers: Optional[Dict[int, int]] = None):
        self.holding = dict(holding)
        self.input_registers = dict(input_registers or {})
        self.port = _free_port()
        self._listener = socket.socket()
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind(("127.0.0.1", self.port))
        self._listener.listen(4)
        self._listener.settimeout(5.0)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self.requests: List[Tuple[int, int, int, int]] = []
        self.write_requests = 0
        self._stop = threading.Event()

    def start(self):
        self._thread.start()
        return self

    def _serve(self):
        try:
            while not self._stop.is_set():
                try:
                    conn, _ = self._listener.accept()
                except socket.timeout:
                    return
                except OSError:
                    return
                try:
                    conn.settimeout(5.0)
                    self._handle(conn)
                finally:
                    conn.close()
        finally:
            self._listener.close()

    def _handle(self, conn: socket.socket):
        while not self._stop.is_set():
            try:
                header = _read_exact(conn, 7)
            except (ConnectionError, socket.timeout):
                return
            transaction, protocol, length, unit = struct.unpack(">HHHB", header)
            if protocol != 0 or not 2 <= length <= MAX_PDU_BYTES + 1:
                return
            pdu = _read_exact(conn, length - 1)
            if not pdu:
                return
            function = pdu[0]
            if function in (3, 4):
                start, count = struct.unpack(">HH", pdu[1:5])
                self.requests.append((unit, function, start, count))
                registers = self.holding if function == 3 else self.input_registers
                values = [registers.get(address, 0) & 0xFFFF for address in range(start, start + count)]
                response = bytes([function, count * 2]) + struct.pack(f">{count}H", *values)
            else:
                self.write_requests += 1
                self.requests.append((unit, function, 0, 0))
                response = bytes([function | 0x80, 1])
            conn.sendall(
                struct.pack(">HHHB", transaction, 0, len(response) + 1, unit) + response
            )

    def stop(self):
        self._stop.set()
        try:
            self._listener.close()
        except OSError:
            pass
        self._thread.join(timeout=3.0)


class ModbusRtuServer:
    def __init__(self, holding: Dict[int, int], unit_id: int = 1):
        self.holding = dict(holding)
        self.unit_id = int(unit_id)
        self.port = _free_port()
        self._listener = socket.socket()
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind(("127.0.0.1", self.port))
        self._listener.listen(4)
        self._listener.settimeout(5.0)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self.requests: List[Tuple[int, int, int, int]] = []
        self.write_requests = 0
        self._stop = threading.Event()

    def start(self):
        self._thread.start()
        return self

    def _serve(self):
        try:
            while not self._stop.is_set():
                try:
                    conn, _ = self._listener.accept()
                except socket.timeout:
                    return
                except OSError:
                    return
                try:
                    conn.settimeout(5.0)
                    self._handle(conn)
                finally:
                    conn.close()
        finally:
            self._listener.close()

    def _handle(self, conn: socket.socket):
        while not self._stop.is_set():
            try:
                frame = _read_exact(conn, 8)
            except (ConnectionError, socket.timeout):
                return
            if modbus_crc16(frame[:-2]) != struct.unpack("<H", frame[-2:])[0]:
                return
            unit, function = frame[0], frame[1]
            if unit != self.unit_id:
                continue
            if function in (3, 4):
                start, count = struct.unpack(">HH", frame[2:6])
                self.requests.append((unit, function, start, count))
                values = [self.holding.get(address, 0) & 0xFFFF for address in range(start, start + count)]
                pdu = bytes([function, count * 2]) + struct.pack(f">{count}H", *values)
            else:
                self.write_requests += 1
                self.requests.append((unit, function, 0, 0))
                pdu = bytes([function | 0x80, 1])
            conn.sendall(append_crc(bytes([unit]) + pdu))

    def stop(self):
        self._stop.set()
        try:
            self._listener.close()
        except OSError:
            pass
        self._thread.join(timeout=3.0)
