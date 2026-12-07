"""Registro versionado de dispositivos, canales y adaptadores (F09.2).

No hay ramas por fabricante: un adaptador se identifica por su contrato y sus
capacidades. La configuracion es inmutable y cada cambio incrementa la version
del dispositivo, de modo que una ingesta pueda vincular bloque y configuracion.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import replace
from typing import Any, Callable, Dict, Iterable, List, Optional, Protocol

from app.acquisition.contracts import (
    AdapterInfo,
    ChannelSpec,
    DeviceCapabilities,
    DeviceSpec,
    DeviceState,
    DiscoveryCandidate,
)


class AdapterFactory(Protocol):
    def __call__(self, config: Dict[str, Any]) -> Any:
        ...


class DeviceRegistry:
    """Registro concurrencia-seguro con versionado optimista por dispositivo."""

    def __init__(self):
        self._lock = threading.RLock()
        self._devices: Dict[str, DeviceSpec] = {}
        self._history: List[Dict[str, Any]] = []

    def register(self, device: DeviceSpec, *, replace_existing: bool = False) -> DeviceSpec:
        if not isinstance(device, DeviceSpec):
            raise TypeError("se esperaba DeviceSpec")
        with self._lock:
            if device.device_id in self._devices and not replace_existing:
                raise ValueError(f"dispositivo ya registrado: {device.device_id}")
            self._devices[device.device_id] = device
            self._record("register", device.device_id, device.version)
            return device

    def get(self, device_id: str) -> DeviceSpec:
        with self._lock:
            if device_id not in self._devices:
                raise KeyError(f"dispositivo desconocido: {device_id}")
            return self._devices[device_id]

    def list_devices(self) -> List[DeviceSpec]:
        with self._lock:
            return [self._devices[key] for key in sorted(self._devices)]

    def channels(self, device_id: str) -> List[ChannelSpec]:
        return list(self.get(device_id).channels)

    def channel(self, device_id: str, channel_id: str) -> ChannelSpec:
        return self.get(device_id).channel(channel_id)

    def add_channel(self, device_id: str, channel: ChannelSpec) -> DeviceSpec:
        with self._lock:
            device = self.get(device_id)
            if channel.device_id != device_id:
                raise ValueError("el canal pertenece a otro dispositivo")
            if any(existing.channel_id == channel.channel_id for existing in device.channels):
                raise ValueError(f"canal ya registrado: {channel.channel_id}")
            updated = replace(
                device,
                channels=tuple(device.channels) + (channel,),
                version=device.version + 1,
            )
            self._devices[device_id] = updated
            self._record("add_channel", device_id, updated.version)
            return updated

    def configure(self, device_id: str, **changes: Any) -> DeviceSpec:
        allowed = {"state", "firmware", "metadata", "capabilities", "serial"}
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"campos no configurables: {sorted(unknown)}")
        with self._lock:
            device = self.get(device_id)
            kwargs: Dict[str, Any] = {}
            if "state" in changes:
                kwargs["state"] = DeviceState(changes["state"])
            if "firmware" in changes:
                kwargs["firmware"] = changes["firmware"]
            if "serial" in changes:
                kwargs["serial"] = changes["serial"]
            if "metadata" in changes:
                metadata = dict(device.metadata)
                metadata.update(changes["metadata"])
                kwargs["metadata"] = metadata
            if "capabilities" in changes:
                capabilities = changes["capabilities"]
                kwargs["capabilities"] = (
                    capabilities
                    if isinstance(capabilities, DeviceCapabilities)
                    else DeviceCapabilities(**capabilities)
                )
            updated = replace(device, version=device.version + 1, **kwargs)
            self._devices[device_id] = updated
            self._record("configure", device_id, updated.version)
            return updated

    def remove(self, device_id: str) -> DeviceSpec:
        with self._lock:
            device = self.get(device_id)
            del self._devices[device_id]
            self._record("remove", device_id, device.version + 1)
            return device

    def set_state(self, device_id: str, state: DeviceState | str) -> DeviceSpec:
        return self.configure(device_id, state=state)

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            devices = [self._devices[key].as_dict() for key in sorted(self._devices)]
            payload = {"devices": devices, "count": len(devices)}
            canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
            payload["sha256"] = hashlib.sha256(canonical.encode()).hexdigest()
            return payload

    def history(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(entry) for entry in self._history]

    def _record(self, action: str, device_id: str, version: int) -> None:
        self._history.append(
            {"action": action, "device_id": device_id, "version": int(version)}
        )
        if len(self._history) > 10_000:
            del self._history[:1_000]


class AdapterRegistry:
    """Registro de fabricas de adaptadores independiente de fabricante."""

    def __init__(self):
        self._lock = threading.RLock()
        self._infos: Dict[str, AdapterInfo] = {}
        self._factories: Dict[str, AdapterFactory] = {}

    def register(
        self, info: AdapterInfo, factory: AdapterFactory
    ) -> AdapterInfo:
        if not info.manufacturer_independent:
            raise ValueError("los adaptadores deben ser independientes de fabricante")
        if not info.read_only:
            raise ValueError("F09 ampliada solo admite adaptadores de lectura")
        with self._lock:
            if info.adapter_id in self._factories:
                raise ValueError(f"adaptador ya registrado: {info.adapter_id}")
            self._infos[info.adapter_id] = info
            self._factories[info.adapter_id] = factory
            return info

    def get_info(self, adapter_id: str) -> AdapterInfo:
        with self._lock:
            if adapter_id not in self._infos:
                raise KeyError(f"adaptador desconocido: {adapter_id}")
            return self._infos[adapter_id]

    def create(self, adapter_id: str, config: Optional[Dict[str, Any]] = None) -> Any:
        with self._lock:
            if adapter_id not in self._factories:
                raise KeyError(f"adaptador desconocido: {adapter_id}")
            factory = self._factories[adapter_id]
        return factory(dict(config or {}))

    def list_adapters(self) -> List[AdapterInfo]:
        with self._lock:
            return [self._infos[key] for key in sorted(self._infos)]

    def snapshot(self) -> Dict[str, Any]:
        return {"adapters": [info.as_dict() for info in self.list_adapters()]}


class DiscoveryService:
    """Descubre cuando el protocolo lo permite; no inventa dispositivos."""

    def __init__(self, adapters: AdapterRegistry):
        self.adapters = adapters

    def discover(
        self,
        adapter_ids: Optional[Iterable[str]] = None,
        configs: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        configs = configs or {}
        selected = list(adapter_ids) if adapter_ids is not None else [
            info.adapter_id for info in self.adapters.list_adapters()
        ]
        candidates: List[Dict[str, Any]] = []
        errors: List[Dict[str, str]] = []
        unsupported: List[str] = []
        for adapter_id in selected:
            info = self.adapters.get_info(adapter_id)
            if not info.discovery:
                unsupported.append(adapter_id)
                continue
            adapter = self.adapters.create(adapter_id, configs.get(adapter_id, {}))
            try:
                if hasattr(adapter, "open"):
                    adapter.open()
                found = adapter.discover() if hasattr(adapter, "discover") else []
                for candidate in found:
                    if not isinstance(candidate, DiscoveryCandidate):
                        raise TypeError("discover debe devolver DiscoveryCandidate")
                    candidates.append(candidate.as_dict())
            except Exception as exc:  # el descubrimiento no tumba el resto
                errors.append({"adapter_id": adapter_id, "error": str(exc)})
            finally:
                if hasattr(adapter, "close"):
                    try:
                        adapter.close()
                    except Exception:
                        pass
        candidates.sort(key=lambda row: (row["adapter_id"], row["device_id"]))
        return {
            "candidates": candidates,
            "errors": errors,
            "unsupported_discovery": unsupported,
            "auto_registered": 0,
            "requires_explicit_registration": True,
        }
