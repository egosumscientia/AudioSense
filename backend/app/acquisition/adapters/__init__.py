"""Adaptadores de adquisicion F09 ampliada."""

from app.acquisition.adapters.base import AcquisitionAdapter, ReadOnlyAdapterMixin
from app.acquisition.adapters.simulated import (
    SimulatedMultisensorAdapter,
    simulated_factory,
)
from app.acquisition.adapters.tcp import TcpFrameAdapter
from app.acquisition.adapters.mqtt import MqttAdapter, MqttPublisher
from app.acquisition.adapters.modbus import ModbusRtuAdapter, ModbusTcpAdapter
from app.acquisition.adapters.opcua import OpcUaAdapter
from app.acquisition.adapters.usb_audio import UsbAudioAdapter, VirtualUsbAudioDevice
from app.acquisition.adapters.daq import DaqChannelConfig, DaqProfile, VirtualDaqAdapter

__all__ = [
    "AcquisitionAdapter",
    "ReadOnlyAdapterMixin",
    "SimulatedMultisensorAdapter",
    "simulated_factory",
    "TcpFrameAdapter",
    "MqttAdapter",
    "MqttPublisher",
    "ModbusTcpAdapter",
    "ModbusRtuAdapter",
    "OpcUaAdapter",
    "UsbAudioAdapter",
    "VirtualUsbAudioDevice",
    "DaqChannelConfig",
    "DaqProfile",
    "VirtualDaqAdapter",
]
