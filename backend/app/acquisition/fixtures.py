"""Dispositivos y adaptadores simulados de demostracion F09.2.

No representan equipos fisicos: declaran procedencia sintetica y calibracion de
simulacion. Sirven para registro, descubrimiento, ingesta e integracion F10.
"""

from __future__ import annotations

from typing import Any, Dict

from app.acquisition.contracts import (
    Calibration,
    CalibrationStatus,
    ChannelKind,
    ChannelSpec,
    DeviceCapabilities,
    DeviceSpec,
    DeviceState,
)
from app.acquisition.registry import AdapterRegistry, DeviceRegistry
from app.acquisition.adapters.simulated import simulated_factory
from app.acquisition.adapters.simulated import SimulatedMultisensorAdapter

UNIT_FS = "amplitud digital (FS=1.0)"


def _sim_calibration(unit: str) -> Calibration:
    return Calibration(
        calibration_id="sim-uncalibrated",
        method="simulacion determinista",
        reference="sin referencia metrologica",
        sensitivity=None,
        unit=unit,
        status=CalibrationStatus.UNCALIBRATED_SIMULATION,
    )


def demo_devices() -> tuple[DeviceSpec, ...]:
    mic = DeviceSpec(
        device_id="mic-esp32-01",
        manufacturer="Espressif (referencia)",
        model="ESP32-S3-WROOM-1 + micrófono I2S simulado",
        serial="SIM-MIC-001",
        firmware="f09x-sim-1.0",
        adapter_id="simulated_multisensor",
        interface="I2S",
        protocol="TCP/IP",
        provenance="synthetic",
        state=DeviceState.ONLINE,
        capabilities=DeviceCapabilities(
            discovery=True,
            read_only=True,
            max_channels=3,
            max_sample_rate_hz=48000.0,
            block_size=1024,
            timestamping=True,
            operational_variables=True,
            events=True,
            protocols=("I2S", "TCP/IP", "MQTT"),
        ),
        channels=(
            ChannelSpec(
                channel_id="ch0",
                device_id="mic-esp32-01",
                name="Canal acústico 0",
                kind=ChannelKind.AUDIO,
                unit=UNIT_FS,
                sample_rate_hz=16000.0,
                bandwidth_hz=7000.0,
                resolution_bits=24,
                calibration=_sim_calibration(UNIT_FS),
                capabilities={"coupling": "AC", "simulated": True},
            ),
            ChannelSpec(
                channel_id="ch1",
                device_id="mic-esp32-01",
                name="Canal acústico 1",
                kind=ChannelKind.AUDIO,
                unit=UNIT_FS,
                sample_rate_hz=16000.0,
                bandwidth_hz=7000.0,
                resolution_bits=24,
                calibration=_sim_calibration(UNIT_FS),
                capabilities={"coupling": "AC", "simulated": True},
            ),
        ),
        metadata={"inventory_id": "mcu.espressif.esp32s3", "simulated": True},
    )
    plc = DeviceSpec(
        device_id="plc-s7-01",
        manufacturer="Siemens (referencia)",
        model="SIMATIC S7-1200 CPU 1214C simulada",
        serial="SIM-PLC-001",
        firmware="sim-4.5",
        adapter_id="simulated_multisensor",
        interface="Ethernet",
        protocol="OPC UA",
        provenance="synthetic",
        state=DeviceState.ONLINE,
        capabilities=DeviceCapabilities(
            discovery=True,
            read_only=True,
            max_channels=3,
            timestamping=True,
            operational_variables=True,
            events=True,
            protocols=("OPC UA", "PROFINET"),
        ),
        channels=(
            ChannelSpec(
                channel_id="speed",
                device_id="plc-s7-01",
                name="Velocidad de motor",
                kind=ChannelKind.SPEED,
                unit="rpm",
                calibration=_sim_calibration("rpm"),
                capabilities={"read_only": True, "simulated": True},
            ),
            ChannelSpec(
                channel_id="current",
                device_id="plc-s7-01",
                name="Corriente de motor",
                kind=ChannelKind.ANALOG_CURRENT,
                unit="A",
                calibration=_sim_calibration("A"),
                capabilities={"read_only": True, "simulated": True},
            ),
            ChannelSpec(
                channel_id="temperature",
                device_id="plc-s7-01",
                name="Temperatura de rodamiento",
                kind=ChannelKind.TEMPERATURE,
                unit="°C",
                calibration=_sim_calibration("°C"),
                capabilities={"read_only": True, "simulated": True},
            ),
        ),
        metadata={"inventory_id": "plc.siemens.s71200", "simulated": True},
    )
    daq = DeviceSpec(
        device_id="daq-usb-01",
        manufacturer="Interfaz USB Audio (referencia)",
        model="Dispositivo UAC2 virtual",
        serial="SIM-DAQ-001",
        firmware="uac2-sim-1.0",
        adapter_id="simulated_multisensor",
        interface="USB",
        protocol="USB Audio",
        provenance="synthetic",
        state=DeviceState.ONLINE,
        capabilities=DeviceCapabilities(
            discovery=True,
            read_only=True,
            max_channels=2,
            max_sample_rate_hz=48000.0,
            block_size=512,
            timestamping=True,
            protocols=("USB Audio",),
        ),
        channels=(
            ChannelSpec(
                channel_id="left",
                device_id="daq-usb-01",
                name="Canal izquierdo",
                kind=ChannelKind.AUDIO,
                unit=UNIT_FS,
                sample_rate_hz=48000.0,
                bandwidth_hz=20000.0,
                resolution_bits=24,
                calibration=_sim_calibration(UNIT_FS),
                capabilities={"coupling": "AC", "simulated": True},
            ),
            ChannelSpec(
                channel_id="right",
                device_id="daq-usb-01",
                name="Canal derecho",
                kind=ChannelKind.AUDIO,
                unit=UNIT_FS,
                sample_rate_hz=48000.0,
                bandwidth_hz=20000.0,
                resolution_bits=24,
                calibration=_sim_calibration(UNIT_FS),
                capabilities={"coupling": "AC", "simulated": True},
            ),
        ),
        metadata={"inventory_id": "if.usb", "simulated": True},
    )
    return (mic, plc, daq)


def demo_registry() -> DeviceRegistry:
    registry = DeviceRegistry()
    for device in demo_devices():
        registry.register(device)
    return registry


def demo_adapter_registry() -> AdapterRegistry:
    registry = AdapterRegistry()
    registry.register(SimulatedMultisensorAdapter.info, simulated_factory)
    return registry


def demo_adapter_config(device: DeviceSpec, **overrides: Any) -> Dict[str, Any]:
    config: Dict[str, Any] = {
        "device": device,
        "stream_id": "signals",
        "duration_s": 0.25,
        "seed": 1234,
        "block_size": 1024,
        "variable_period": 1,
        "event_every": 4,
    }
    config.update(overrides)
    return config
