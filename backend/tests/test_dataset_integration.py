"""Integracion banco-nucleo y desacoplamiento de adaptadores."""

import copy
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from app.core.ports import SignalSource
from app.datasets.manifest import build_manifest, write_manifest
from app.datasets.source import ManifestSignalBank, SignalBankError

BACKEND = Path(__file__).resolve().parents[1]


def dataset_fixture(*, channels=1):
    return {
        "dataset_id": "mimii",
        "source": {"record_url": "https://zenodo.org/records/3384388"},
        "license": {"id": "CC-BY-SA-4.0"},
        "provenance": "real",
        "sample_rate_hz": 16000,
        "channels": channels,
        "duration_s": 1.0,
        "machine_families": ["fan"],
        "conditions": ["normal", "abnormal"],
    }


def make_bank(tmp_path: Path):
    root = tmp_path / "mimii"
    for asset, condition, freq in (
        ("id_00", "normal", 1000.0),
        ("id_00", "abnormal", 1500.0),
    ):
        path = root / "fan" / asset / condition / "00000000.wav"
        path.parent.mkdir(parents=True, exist_ok=True)
        t = np.arange(16000, dtype=float) / 16000
        sf.write(str(path), 0.2 * np.sin(2 * np.pi * freq * t), 16000)
    result = build_manifest(
        root,
        dataset_fixture(),
        resource={"resource_id": "mimii-fan-0db", "machine_family": "fan", "noise_condition_db": 0},
    )
    manifest_path = write_manifest(result.manifest, tmp_path / "manifest.json")
    return root, result.manifest, manifest_path


def test_adaptador_satisface_puerto_y_alimenta_el_nucleo(tmp_path):
    root, manifest, manifest_path = make_bank(tmp_path)
    bank = ManifestSignalBank.from_files(root, manifest_path)
    assert isinstance(bank, SignalSource)
    assert len(bank.fetch_signals()) == 2

    signal_id = manifest["entries"][0]["signal_id"]
    y, sr = bank.load_signal(signal_id)
    assert sr == 16000
    assert y.ndim == 1 and y.size == 16000

    analysis = bank.analyze(signal_id)
    assert analysis["sample_rate_hz"] == 16000
    assert analysis["result_type"] == "heuristic_estimate"
    assert analysis["data_source"] == "dataset:mimii/real"
    assert analysis["dominant_freq_hz"] in {1000, 1500}


def test_adaptador_exige_y_selecciona_canal_en_audio_multicanal(tmp_path):
    root = tmp_path / "multi"
    path = root / "fan/id_00/normal/00000000.wav"
    path.parent.mkdir(parents=True)
    t = np.arange(16000, dtype=float) / 16000
    frequencies = [300.0 + 100.0 * index for index in range(8)]
    data = np.column_stack(
        [0.1 * np.sin(2 * np.pi * freq * t) for freq in frequencies]
    )
    sf.write(str(path), data, 16000)
    result = build_manifest(
        root,
        dataset_fixture(channels=8),
        resource={"resource_id": "mimii-fan-0db", "machine_family": "fan", "noise_condition_db": 0},
    )
    manifest = result.manifest
    bank = ManifestSignalBank(root, manifest)
    signal_id = manifest["entries"][0]["signal_id"]
    with pytest.raises(SignalBankError):
        bank.load_signal(signal_id)
    y, sr = bank.load_signal(signal_id, channel=3)
    assert sr == 16000
    assert y.ndim == 1 and y.size == 16000
    analysis = bank.analyze(signal_id, channel=3, machine_type="fan")
    assert analysis["channel_index"] == 3
    assert analysis["dominant_freq_hz"] == pytest.approx(frequencies[3], abs=5)


def test_adaptador_detecta_archivo_alterado(tmp_path):
    root, manifest, manifest_path = make_bank(tmp_path)
    bank = ManifestSignalBank.from_files(root, manifest_path)
    signal_id = manifest["entries"][0]["signal_id"]
    target = root / manifest["entries"][0]["relative_path"]
    target.write_bytes(target.read_bytes() + b"\x00")
    with pytest.raises(SignalBankError):
        bank.load_signal(signal_id)


def test_adaptador_rechaza_ruta_fuera_de_raiz(tmp_path):
    root, manifest, manifest_path = make_bank(tmp_path)
    tampered = copy.deepcopy(manifest)
    tampered["entries"][0]["relative_path"] = "../fuera.wav"
    bank = ManifestSignalBank(root, tampered, verify_hash=False)
    with pytest.raises(SignalBankError):
        bank.load_signal(tampered["entries"][0]["signal_id"])


def test_nucleo_no_importa_banco_ni_laboratorio():
    code = """
import sys
import app.core.audio
assert "app.datasets" not in sys.modules
assert "app.datasets.source" not in sys.modules
assert "app.lab" not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_banco_no_importa_framework_web_ni_base_de_datos():
    code = """
import sys
import app.datasets.source
forbidden = {"fastapi", "starlette", "sqlalchemy", "psycopg", "psycopg2"}
loaded = forbidden & set(sys.modules)
assert not loaded, sorted(loaded)
assert "app.lab" not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
