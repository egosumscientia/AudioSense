"""F08: genera escenarios sinteticos y valida repetibilidad/contratos."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core import dsp, envelope, spectral  # noqa: E402
from app.lab import acquisition, alarms, scenarios, sensors, sources  # noqa: E402


def write_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def make_scenarios():
    mic = sensors.SensorSpec(
        sensor_id="mic-sim-16k", kind="microphone", sample_rate_hz=16000,
        channels=1, gain=1.0, bandwidth_hz=7000.0, noise_rms=0.002,
        bit_depth=16, full_scale=1.0,
    )
    vibration = sensors.SensorSpec(
        sensor_id="accel-sim-25k6", kind="accelerometer", sample_rate_hz=25600,
        channels=2, gain=1.0, bandwidth_hz=10000.0, noise_rms=0.0005,
        bit_depth=24, full_scale=1.0, input_unit="m/s^2 (sintetico)",
    )
    return [
        scenarios.ScenarioSpec(
            scenario_id="acoustic_nominal", description="tono fundamental y armonicos",
            seed=101, sample_rate_hz=16000, duration_s=5.0, channels=1,
            source=sources.SourceSpec(
                source_id="fan-nominal", family="fan", condition="nominal",
                fundamental_hz=1000.0, amplitude=0.4,
                harmonics=((2, 0.1), (3, 0.05)), noise_rms=0.001,
            ),
            sensor=mic,
        ),
        scenarios.ScenarioSpec(
            scenario_id="acoustic_harmonic", description="armonicos conocidos",
            seed=102, sample_rate_hz=16000, duration_s=5.0, channels=1,
            source=sources.SourceSpec(
                source_id="pump-harmonic", family="pump", condition="change",
                fundamental_hz=500.0, amplitude=0.3,
                harmonics=((2, 0.2), (3, 0.1)), noise_rms=0.001,
            ),
            sensor=mic,
        ),
        scenarios.ScenarioSpec(
            scenario_id="acoustic_modulated", description="modulacion AM conocida",
            seed=103, sample_rate_hz=16000, duration_s=5.0, channels=1,
            source=sources.SourceSpec(
                source_id="fan-modulated", family="fan", condition="change",
                fundamental_hz=2000.0, amplitude=0.3,
                modulation_hz=50.0, modulation_depth=0.5, noise_rms=0.001,
            ),
            sensor=mic,
        ),
        scenarios.ScenarioSpec(
            scenario_id="acoustic_transient", description="impulsos y resonancia",
            seed=104, sample_rate_hz=16000, duration_s=5.0, channels=1,
            source=sources.SourceSpec(
                source_id="slider-transient", family="slider", condition="change",
                fundamental_hz=300.0, amplitude=0.2,
                impulse_rate_hz=20.0, impulse_amplitude=0.5,
                resonance_hz=1200.0, resonance_decay=8.0,
                resonance_amplitude=0.3, noise_rms=0.001,
            ),
            sensor=mic,
        ),
        scenarios.ScenarioSpec(
            scenario_id="vibration_2ch", description="vibracion sintetica 2 canales",
            seed=105, sample_rate_hz=25600, duration_s=5.0, channels=2,
            source=sources.SourceSpec(
                source_id="gearbox-vibration", family="gearbox", condition="nominal",
                fundamental_hz=120.0, amplitude=0.2,
                harmonics=((2, 0.1),), noise_rms=0.002,
            ),
            sensor=vibration,
        ),
    ]


def main():
    if len(sys.argv) < 2:
        raise SystemExit("uso: f08_generate.py <f08_root>")
    root = Path(sys.argv[1]).resolve()
    scenarios_dir = root / "scenarios"
    manifests_dir = root / "manifests"
    results_dir = root / "results"
    for path in (scenarios_dir, manifests_dir, results_dir):
        path.mkdir(parents=True, exist_ok=True)
    validation = []
    manifest = []
    for spec in make_scenarios():
        result = scenarios.generate_scenario(spec)
        wav_path = scenarios_dir / f"{spec.scenario_id}.wav"
        sf.write(str(wav_path), result.data, int(spec.sample_rate_hz))
        wav_sha = hashlib.sha256(wav_path.read_bytes()).hexdigest()
        repeated = scenarios.generate_scenario(spec)
        changed_spec = scenarios.ScenarioSpec(**{**spec.__dict__, "seed": spec.seed + 1000})
        changed = scenarios.generate_scenario(changed_spec)
        acquisition_device = acquisition.SimulatedAcquisitionSource(result, block_size=1024)
        metadata = acquisition_device.open()
        reconstructed = acquisition_device.read_all(1024)
        acquisition_device.close()
        acquisition_ok = np.array_equal(reconstructed, result.data)
        spectrum = spectral.fft_spectrum(result.data[:, 0], result.sample_rate_hz, window="boxcar")
        dominant = float(spectrum.freqs_hz[int(np.argmax(spectrum.amplitude[1:])) + 1])
        resolution = result.sample_rate_hz / result.data.shape[0]
        frequency_error = abs(dominant - result.source_truth["effective_fundamental_hz"])
        rms = dsp.rms_amplitude(result.data[:, 0])
        alarm_rule = alarms.AlarmRule(
            rule_id="rms_high", feature="rms_dbfs", comparator="above",
            threshold=-20.0, unit="dBFS", description="nivel medido alto",
        )
        alarm = alarms.evaluate_alarm(dsp.amplitude_to_dbfs(rms), alarm_rule)
        harmonic_checks = []
        for order, expected_amplitude in result.source_truth.get("harmonics", []):
            target = order * result.source_truth["effective_fundamental_hz"]
            index = int(np.argmin(np.abs(spectrum.freqs_hz - target)))
            observed = float(spectrum.amplitude[index])
            error = abs(observed - expected_amplitude)
            harmonic_checks.append({
                "order": int(order),
                "target_hz": target,
                "expected_amplitude": float(expected_amplitude),
                "observed_amplitude": observed,
                "absolute_error": error,
                "within_10_percent": bool(error <= 0.10 * max(expected_amplitude, 1e-12)),
            })
        modulation_check = None
        if result.source_truth.get("modulation_hz", 0.0) > 0:
            env_spectrum = envelope.envelope_spectrum(result.data[:, 0], result.sample_rate_hz, window="boxcar")
            peak_index = int(np.argmax(env_spectrum.amplitude[1:])) + 1
            peak = float(env_spectrum.freqs_hz[peak_index])
            modulation_check = {
                "expected_hz": float(result.source_truth["modulation_hz"]),
                "observed_hz": peak,
                "absolute_error_hz": abs(peak - result.source_truth["modulation_hz"]),
                "within_1_hz": bool(abs(peak - result.source_truth["modulation_hz"]) <= 1.0),
            }
        entry = {
            "scenario_id": spec.scenario_id,
            "description": spec.description,
            "sample_rate_hz": int(spec.sample_rate_hz),
            "channels": int(spec.channels),
            "samples": int(result.data.shape[0]),
            "duration_s": float(result.data.shape[0] / spec.sample_rate_hz),
            "wav": wav_path.name,
            "wav_sha256": wav_sha,
            "data_sha256": result.sha256,
            "provenance": "synthetic",
            "repeatable_same_seed": bool(result.sha256 == repeated.sha256 and np.array_equal(result.data, repeated.data)),
            "different_seed_changes": bool(result.sha256 != changed.sha256),
            "acquisition_reconstructed": bool(acquisition_ok),
            "acquisition_metadata": metadata,
            "dominant_hz_observed": dominant,
            "dominant_hz_expected": result.source_truth["effective_fundamental_hz"],
            "frequency_resolution_hz": resolution,
            "frequency_error_hz": frequency_error,
            "frequency_within_2_bins": bool(frequency_error <= 2.0 * resolution),
            "rms_amplitude": rms,
            "rms_dbfs": dsp.amplitude_to_dbfs(rms),
            "alarm": alarm,
            "harmonic_checks": harmonic_checks,
            "modulation_check": modulation_check,
            "source_truth": result.source_truth,
            "sensor": result.sensor_metadata,
        }
        validation.append(entry)
        manifest.append(result.manifest())
    # Validacion del modelo de sensor con silencio y ruido conocido.
    silence = np.zeros((16000, 1))
    sensor_spec = sensors.SensorSpec(
        sensor_id="mic-noise-test", kind="microphone", sample_rate_hz=16000,
        channels=1, gain=1.0, bandwidth_hz=7000.0, noise_rms=0.01,
        bit_depth=16, full_scale=1.0,
    )
    noise_output, noise_meta = sensors.apply_sensor(silence, sensor_spec, seed=9)
    noise_std = float(np.std(noise_output))
    sensor_check = {
        "noise_rms_expected": 0.01,
        "noise_rms_observed": noise_std,
        "noise_relative_error": abs(noise_std - 0.01) / 0.01,
        "quantization_step": noise_meta["quantization_step"],
        "provenance": noise_meta["provenance"],
    }
    summary = {
        "scenarios": len(validation),
        "all_repeatable": all(item["repeatable_same_seed"] for item in validation),
        "all_seed_sensitive": all(item["different_seed_changes"] for item in validation),
        "all_acquisition_reconstructed": all(item["acquisition_reconstructed"] for item in validation),
        "all_frequency_within_2_bins": all(item["frequency_within_2_bins"] for item in validation),
        "all_harmonics_within_10_percent": all(
            check["within_10_percent"]
            for item in validation for check in item["harmonic_checks"]
        ),
        "all_modulations_within_1_hz": all(
            item["modulation_check"] is None or item["modulation_check"]["within_1_hz"]
            for item in validation
        ),
        "alarms_are_not_diagnosis": all(not item["alarm"]["is_diagnosis"] for item in validation),
        "sensor_check": sensor_check,
    }
    payload = {"summary": summary, "scenarios": validation}
    write_json(results_dir / "f08_validation.json", payload)
    write_json(manifests_dir / "f08_manifest.json", {"scenarios": manifest})
    print(json.dumps(summary, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
