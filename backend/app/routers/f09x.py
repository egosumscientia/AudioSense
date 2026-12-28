"""API de integracion F09 ampliada con la plataforma F10.

Expone registro, canales, descubrimiento, configuracion, senales y variables.
Los datos de demostracion son sinteticos; no se presentan como diagnostico.
"""

from __future__ import annotations

import math
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.acquisition.contracts import (
    ChannelQuality,
    OperationalSample,
    QualityStatus,
    SampledSignal,
)
from app.acquisition.fixtures import (
    demo_adapter_config,
    demo_adapter_registry,
    demo_registry,
)
from app.acquisition.ingestion import IngestionService
from app.acquisition.registry import DiscoveryService

router = APIRouter(prefix="/v3/f09x", tags=["F09 ampliada"])

_DEMO: Optional[Dict[str, Any]] = None
_LOCK = threading.Lock()


def _finite_json(value: Any) -> bool:
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, (bool, int, str)) or value is None:
        return True
    if isinstance(value, list):
        return all(_finite_json(item) for item in value)
    if isinstance(value, dict):
        return all(isinstance(key, str) and _finite_json(item) for key, item in value.items())
    return False


class DeviceConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Optional[str] = None
    firmware: Optional[str] = Field(default=None, max_length=120)
    metadata: Optional[Dict[str, Any]] = None

    @model_validator(mode="after")
    def validate_metadata(self):
        if self.metadata is not None and not _finite_json(self.metadata):
            raise ValueError("metadata debe contener valores JSON finitos")
        return self


def _signal(
    device_id: str,
    stream_id: str,
    sequence: int,
    sample_rate: float,
    channels: tuple[str, ...],
    units: tuple[str, ...],
    frequency: float,
    start_sample: int,
    n_samples: int = 256,
    block_index: int = 0,
) -> SampledSignal:
    t = (start_sample + np.arange(n_samples)) / sample_rate
    payload = np.column_stack([
        (0.2 / (index + 1)) * np.sin(2 * np.pi * frequency * t + index * 0.2)
        for index in range(len(channels))
    ])
    return SampledSignal(
        device_id=device_id,
        stream_id=stream_id,
        sequence=sequence,
        start_sample=start_sample,
        sample_rate_hz=sample_rate,
        channel_ids=channels,
        acquired_monotonic_ns=block_index * 1_000_000,
        device_time_ns=int(round(start_sample / sample_rate * 1e9)),
        payload=payload,
        units=units,
        quality=tuple(ChannelQuality(channel_id=channel_id) for channel_id in channels),
        provenance="synthetic",
        calibration_status="uncalibrated_simulation",
    )


def _build_demo() -> Dict[str, Any]:
    registry = demo_registry()
    root = tempfile.mkdtemp(prefix="audiosense-f09x-api-")
    service = IngestionService(registry, root)
    service.open()
    signals: Dict[str, Dict[str, Any]] = {}
    definitions = (
        ("mic-esp32-01", "mic-esp32-01/signals", 16000.0, ("ch0", "ch1"), 440.0),
        ("daq-usb-01", "daq-usb-01/signals", 48000.0, ("left", "right"), 1000.0),
    )
    for device_id, stream_id, rate, channels, frequency in definitions:
        units = tuple("amplitud digital (FS=1.0)" for _ in channels)
        blocks = []
        for index in range(4):
            item = _signal(
                device_id, stream_id, index, rate, channels, units,
                frequency, index * 256, block_index=index,
            )
            service.ingest_signal(item)
            blocks.append(item.payload)
        payload = np.vstack(blocks)
        device = registry.get(device_id)
        signals[stream_id] = {
            "stream_id": stream_id,
            "device_id": device_id,
            "sample_rate_hz": rate,
            "channel_ids": list(channels),
            "units": list(units),
            "provenance": "synthetic",
            "calibration_status": "uncalibrated_simulation",
            "start_time_ns": 0,
            "sample_count": int(payload.shape[0]),
            "payload": payload,
            "quality": [
                {"channel_id": channel, "status": "good", "flags": []}
                for channel in channels
            ],
            "device_version": device.version,
        }
    variables: List[Dict[str, Any]] = []
    for sequence in range(10):
        for variable_id, unit, base in (
            ("speed", "rpm", 1500.0),
            ("current", "A", 12.5),
            ("temperature", "°C", 48.0),
        ):
            sample = OperationalSample(
                device_id="plc-s7-01",
                variable_id=variable_id,
                timestamp_ns=int(sequence * 1_000_000_000),
                value=base + sequence * 0.1,
                unit=unit,
                quality=QualityStatus.GOOD,
                provenance="synthetic",
                sequence=sequence,
            )
            service.ingest_variable(sample)
            variables.append(sample.as_dict())
    return {
        "registry": registry,
        "service": service,
        "signals": signals,
        "variables": variables,
        "root": root,
    }


def get_demo() -> Dict[str, Any]:
    global _DEMO
    with _LOCK:
        if _DEMO is None:
            _DEMO = _build_demo()
        return _DEMO


def _resolve_signal(stream_id: str) -> Dict[str, Any]:
    demo = get_demo()
    if stream_id not in demo["signals"]:
        raise HTTPException(status_code=404, detail=f"stream desconocido: {stream_id}")
    return demo["signals"][stream_id]


@router.get("/health")
def health() -> dict:
    demo = get_demo()
    status = demo["service"].status()
    return {
        "status": "ok",
        "devices": len(demo["registry"].list_devices()),
        "streams": len(demo["signals"]),
        "variables": len(demo["variables"]),
        "totals": status["totals"],
        "unaccounted_loss_blocks": status["totals"]["unaccounted"],
        "loss_invariant_holds": status["loss_invariant_holds"],
        "not_a_diagnosis": True,
    }


@router.get("/devices")
def devices() -> dict:
    demo = get_demo()
    snapshot = demo["registry"].snapshot()
    return {
        "devices": snapshot["devices"],
        "count": snapshot["count"],
        "version_sha256": snapshot["sha256"],
        "not_a_diagnosis": True,
    }


@router.get("/devices/{device_id}/channels")
def device_channels(device_id: str) -> dict:
    demo = get_demo()
    try:
        device = demo["registry"].get(device_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "device_id": device.device_id,
        "version": device.version,
        "channels": [channel.as_dict() for channel in device.channels],
        "not_a_diagnosis": True,
    }


@router.patch("/devices/{device_id}")
def configure_device(device_id: str, update: DeviceConfigUpdate) -> dict:
    demo = get_demo()
    changes = {key: value for key, value in update.model_dump().items() if value is not None}
    if not changes:
        raise HTTPException(status_code=400, detail="sin cambios")
    try:
        device = demo["registry"].configure(device_id, **changes)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"device": device.as_dict(), "not_a_diagnosis": True}


@router.get("/discovery")
def discovery() -> dict:
    demo = get_demo()
    adapters = demo_adapter_registry()
    candidates = []
    errors = []
    for device in demo["registry"].list_devices():
        service = DiscoveryService(adapters)
        result = service.discover(
            ["simulated_multisensor"],
            configs={"simulated_multisensor": demo_adapter_config(device)},
        )
        candidates.extend(result["candidates"])
        errors.extend(result["errors"])
    return {
        "candidates": candidates,
        "errors": errors,
        "auto_registered": 0,
        "requires_explicit_registration": True,
        "not_a_diagnosis": True,
    }


@router.get("/signals/{stream_id:path}")
def signal_view(
    stream_id: str,
    max_points: int = Query(default=512, ge=16, le=4096),
) -> dict:
    stream = _resolve_signal(stream_id)
    payload = stream["payload"]
    count = payload.shape[0]
    step = max(1, int(np.ceil(count / max_points)))
    decimated = payload[::step]
    times = (np.arange(decimated.shape[0]) * step) / stream["sample_rate_hz"]
    series = [
        {
            "channel_id": channel_id,
            "unit": stream["units"][index],
            "values": decimated[:, index].round(8).tolist(),
        }
        for index, channel_id in enumerate(stream["channel_ids"])
    ]
    return {
        "stream_id": stream_id,
        "device_id": stream["device_id"],
        "sample_rate_hz": stream["sample_rate_hz"],
        "channel_ids": stream["channel_ids"],
        "units": stream["units"],
        "provenance": stream["provenance"],
        "calibration_status": stream["calibration_status"],
        "quality": stream["quality"],
        "sample_count": stream["sample_count"],
        "points": decimated.shape[0],
        "time_s": times.round(9).tolist(),
        "series": series,
        "not_a_diagnosis": True,
        "not_spl": True,
    }


@router.get("/variables")
def variable_view(device_id: Optional[str] = Query(default=None)) -> dict:
    demo = get_demo()
    if device_id is not None:
        try:
            demo["registry"].get(device_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    rows = [
        row for row in demo["variables"]
        if device_id is None or row["device_id"] == device_id
    ]
    return {
        "variables": rows,
        "count": len(rows),
        "read_only": True,
        "not_a_diagnosis": True,
    }
