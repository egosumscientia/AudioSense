"""Adaptador OPC UA de solo lectura (F09.5).

Lee variables numericas por NodeId. No expone escritura, metodos, llamadas a
servicios ni cambios de nodo. Soporta autenticacion por usuario/contrasena y
politicas de seguridad OPC UA con certificados.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from asyncua import ua
from asyncua.sync import Client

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


@dataclass(frozen=True)
class OpcUaVariable:
    variable_id: str
    node_id: str
    unit: str
    scale: float = 1.0
    offset: float = 0.0

    def __post_init__(self):
        if not self.variable_id or not self.node_id or not self.unit:
            raise ValueError("variable_id, node_id y unit son obligatorios")


@dataclass
class OpcUaConfig:
    endpoint: str
    device_id: str
    variables: Sequence[OpcUaVariable | Dict[str, Any]] = ()
    username: Optional[str] = None
    password: Optional[str] = None
    security_policy: str = "None"
    certificate: Optional[str] = None
    private_key: Optional[str] = None
    server_certificate: Optional[str] = None
    timeout_s: float = 4.0
    reconnect_attempts: int = 2
    reconnect_backoff_s: float = 0.1
    max_nodes: int = 1000
    provenance: str = "unknown"
    calibration_status: str = CalibrationStatus.UNKNOWN.value
    clock=time.time_ns

    def __post_init__(self):
        if not self.endpoint or not self.device_id:
            raise ValueError("endpoint y device_id son obligatorios")
        if self.password is not None and self.username is None:
            raise ValueError("password exige username")
        if self.security_policy not in {"None", "Basic256Sha256"}:
            raise ValueError("security_policy no soportada")
        if self.security_policy != "None" and not (
            self.certificate and self.private_key and self.server_certificate
        ):
            raise ValueError("politica segura exige certificate, private_key y server_certificate")
        variables = tuple(
            item if isinstance(item, OpcUaVariable) else OpcUaVariable(**item)
            for item in self.variables
        )
        if not variables:
            raise ValueError("se requiere al menos una variable")
        if len(variables) > int(self.max_nodes):
            raise ValueError("numero de nodos excede max_nodes")
        self.variables = variables


class OpcUaAdapter(ReadOnlyAdapterMixin):
    info = AdapterInfo(
        adapter_id="opcua_readonly",
        name="OPC UA de solo lectura con autenticacion",
        version="1.0.0",
        protocols=("OPC UA", "TLS"),
        interfaces=("Ethernet",),
        read_only=True,
        discovery=False,
    )

    def __init__(self, config: Dict[str, Any] | OpcUaConfig):
        self.config = config if isinstance(config, OpcUaConfig) else OpcUaConfig(**config)
        self.client: Optional[Client] = None
        self._lock = threading.RLock()
        self.sequence = 0
        self.reads = 0
        self.reconnects = 0
        self.errors = 0

    def _connect(self) -> Client:
        client = Client(url=self.config.endpoint, timeout=self.config.timeout_s)
        if self.config.username is not None:
            client.set_user(self.config.username)
            if self.config.password is not None:
                client.set_password(self.config.password)
        if self.config.security_policy != "None":
            from asyncua.crypto import security_policies

            policy = getattr(security_policies, f"SecurityPolicy{self.config.security_policy}")
            client.set_security(
                policy,
                self.config.certificate,
                self.config.private_key,
                server_certificate=self.config.server_certificate,
            )
        try:
            client.connect()
        except Exception:
            try:
                client.disconnect()
            except Exception:
                pass
            finally:
                try:
                    client._stop_own_tloop()
                except Exception:
                    pass
            raise
        return client

    def open(self) -> Dict[str, Any]:
        with self._lock:
            self._disconnect()
            self.client = self._connect()
            return self.status()

    def _disconnect(self) -> None:
        if self.client is not None:
            try:
                self.client.disconnect()
            except Exception:
                pass
            self.client = None

    def close(self) -> None:
        with self._lock:
            self._disconnect()

    def discover(self) -> List[DiscoveryCandidate]:
        return []

    def _read_once(self) -> List[OperationalSample]:
        assert self.client is not None
        timestamp_ns = int(self.config.clock())
        sequence = self.sequence
        self.sequence += 1
        samples = []
        for variable in self.config.variables:
            node = self.client.get_node(variable.node_id)
            raw = node.read_value()
            if isinstance(raw, (bool, int, float)):
                value = float(raw)
            else:
                raise TypeError(f"nodo {variable.node_id} no es numerico: {type(raw)}")
            value = value * float(variable.scale) + float(variable.offset)
            if value != value or value in (float("inf"), float("-inf")):
                raise ValueError(f"valor no finito en {variable.node_id}")
            self.reads += 1
            samples.append(
                OperationalSample(
                    device_id=self.config.device_id,
                    variable_id=variable.variable_id,
                    timestamp_ns=timestamp_ns,
                    value=value,
                    unit=variable.unit,
                    quality=QualityStatus.GOOD,
                    provenance=self.config.provenance,
                    calibration_status=self.config.calibration_status,
                    sequence=sequence,
                    metadata={
                        "node_id": variable.node_id,
                        "source": "opcua_read_only",
                    },
                )
            )
        return samples

    def read_variables(self) -> List[OperationalSample]:
        with self._lock:
            if self.client is None:
                self.open()
            last_error: Optional[Exception] = None
            for attempt in range(max(1, self.config.reconnect_attempts)):
                try:
                    return self._read_once()
                except Exception as exc:
                    last_error = exc
                    self.errors += 1
                    self._disconnect()
                    if attempt + 1 < self.config.reconnect_attempts:
                        time.sleep(self.config.reconnect_backoff_s * (2**attempt))
                        self.client = self._connect()
            raise ConnectionError(f"lectura OPC UA fallida: {last_error}")

    def read_signals(self, max_samples: int) -> List[SampledSignal]:
        return []

    def read_events(self) -> List[EventRecord]:
        return []

    def status(self) -> Dict[str, Any]:
        return {
            "adapter_id": self.info.adapter_id,
            "endpoint": self.config.endpoint,
            "security_policy": self.config.security_policy,
            "username": self.config.username is not None,
            "reads": self.reads,
            "reconnects": self.reconnects,
            "errors": self.errors,
        }
