"""F08: sensores simulados, escenarios, adquisición y alarmas deterministas."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from app.core import envelope, spectral
from app.lab import acquisition, alarms, scenarios, sensors, sources

SR = 16000
BACKEND = Path(__file__).resolve().parents[1]


def tone(amp=0.2, freq=1000.0, seconds=1.0):
    t = np.arange(int(SR * seconds)) / SR
    return amp * np.sin(2.0 * np.pi * freq * t)


def base_sensor(**kwargs):
    params = dict(
        sensor_id="mic-1", kind="microphone", sample_rate_hz=SR, channels=1,
        gain=1.0, bandwidth_hz=7000.0, noise_rms=0.0, bit_depth=24, full_scale=1.0,
    )
    params.update(kwargs)
    return sensors.SensorSpec(**params)


def base_source(**kwargs):
    params = dict(
        source_id="fan-1", family="fan", condition="nominal",
        fundamental_hz=1000.0, amplitude=0.2, harmonics=(), noise_rms=0.0,
    )
    params.update(kwargs)
    return sources.SourceSpec(**params)


def test_sensor_ganancia_y_cuantizacion():
    data = tone(0.2)[:, None]
    output, metadata = sensors.apply_sensor(data, base_sensor(gain=2.0), seed=1)
    assert np.sqrt(np.mean(output**2)) == pytest.approx(0.4 / np.sqrt(2), rel=1e-3)
    assert metadata["provenance"] == "synthetic"
    assert metadata["calibration_status"] == "uncalibrated_simulation"
    assert metadata["quantization_step"] > 0


def test_sensor_ruido_reproducible_y_canales_independientes():
    data = np.zeros((SR, 2))
    first, _ = sensors.apply_sensor(data, base_sensor(channels=2, noise_rms=0.01), seed=7)
    second, _ = sensors.apply_sensor(data, base_sensor(channels=2, noise_rms=0.01), seed=7)
    assert np.array_equal(first, second)
    assert not np.array_equal(first[:, 0], first[:, 1])
    assert np.std(first[:, 0]) == pytest.approx(0.01, rel=0.05)


def test_sensor_ancho_de_banda_atenua():
    data = tone(0.2, freq=4000.0)[:, None]
    output, _ = sensors.apply_sensor(
        data, base_sensor(bandwidth_hz=500.0), seed=1
    )
    assert np.sqrt(np.mean(output**2)) < 0.2 / np.sqrt(2) * 0.5


def test_fuente_armonicos_y_verdad():
    source = base_source(harmonics=((2, 0.1),))
    data, truth = sources.render_source(source, SR, 1.0, seed=3)
    spectrum = spectral.fft_spectrum(data[:, 0], SR, window="boxcar")
    peak = spectrum.freqs_hz[int(np.argmax(spectrum.amplitude))]
    assert peak == pytest.approx(1000.0)
    assert truth["effective_fundamental_hz"] == 1000.0
    assert truth["provenance"] == "synthetic"
    assert truth["not_a_fault_diagnosis"] is True


def test_fuente_modulacion_recuperable():
    source = base_source(modulation_hz=50.0, modulation_depth=0.5)
    data, truth = sources.render_source(source, SR, 2.0, seed=3)
    spectrum = envelope.envelope_spectrum(data[:, 0], SR, window="boxcar")
    peak = spectrum.freqs_hz[int(np.argmax(spectrum.amplitude[1:])) + 1]
    assert peak == pytest.approx(50.0, abs=1.0)
    assert truth["modulation_hz"] == 50.0


def test_escenario_reproducible_y_semilla_distinta():
    spec = scenarios.ScenarioSpec(
        scenario_id="demo", description="demo", seed=11, sample_rate_hz=SR,
        duration_s=1.0, channels=1,
        source=base_source(noise_rms=0.01), sensor=base_sensor(),
    )
    first = scenarios.generate_scenario(spec)
    second = scenarios.generate_scenario(spec)
    assert np.array_equal(first.data, second.data)
    assert first.sha256 == second.sha256
    assert first.manifest()["provenance"] == "synthetic"
    other = scenarios.generate_scenario(
        scenarios.ScenarioSpec(**{**spec.__dict__, "seed": 12})
    )
    assert first.sha256 != other.sha256


def test_adquisicion_por_bloques_reconstruye_y_declara_procedencia():
    spec = scenarios.ScenarioSpec(
        scenario_id="acq", description="acq", seed=5, sample_rate_hz=SR,
        duration_s=0.5, channels=2,
        source=base_source(), sensor=base_sensor(channels=2, noise_rms=0.001),
    )
    result = scenarios.generate_scenario(spec)
    device = acquisition.SimulatedAcquisitionSource(result, block_size=1000)
    assert isinstance(device, acquisition.AcquisitionSource)
    metadata = device.open()
    assert metadata["provenance"] == "synthetic"
    blocks = []
    while True:
        frame = device.read(1000)
        if frame is None:
            break
        blocks.append(frame.data)
        assert frame.timestamps_s.size == frame.data.shape[0]
    device.close()
    assert np.array_equal(np.vstack(blocks), result.data)
    with pytest.raises(RuntimeError):
        device.read(10)


def test_alarmas_deterministas_no_son_diagnostico():
    rule = alarms.AlarmRule(
        rule_id="rms", feature="rms_dbfs", comparator="above", threshold=-20.0,
        unit="dBFS", description="nivel alto",
    )
    result = alarms.evaluate_alarm(-10.0, rule)
    assert result["triggered"] is True
    assert result["result_type"] == "measurement_change"
    assert result["is_diagnosis"] is False
    assert "diagnostico" in result["claim"]
    assert alarms.evaluate_alarm(-30.0, rule)["triggered"] is False


def test_entradas_invalidas():
    with pytest.raises(ValueError):
        sensors.SensorSpec(sensor_id="x", kind="otro", sample_rate_hz=SR, channels=1)
    with pytest.raises(ValueError):
        sensors.SensorSpec(
            sensor_id="x", kind="microphone", sample_rate_hz=SR, channels=1,
            bandwidth_hz=SR,
        )
    with pytest.raises(ValueError):
        sources.SourceSpec(source_id="x", family="fan", condition="normal", fundamental_hz=0)
    with pytest.raises(ValueError):
        scenarios.ScenarioSpec(
            scenario_id="x", description="x", seed=1, sample_rate_hz=SR,
            duration_s=1.0, channels=2,
            source=base_source(), sensor=base_sensor(channels=1),
        )


def test_laboratorio_no_importa_framework_ni_base_de_datos():
    code = """
import sys
import app.lab.sensors
import app.lab.sources
import app.lab.scenarios
import app.lab.acquisition
import app.lab.alarms
forbidden = {"fastapi", "starlette", "sqlalchemy", "psycopg", "psycopg2"}
assert not (forbidden & set(sys.modules))
assert "app.lab.safety" not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
