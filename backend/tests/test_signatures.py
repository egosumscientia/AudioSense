"""Firmas acusticas y agregacion por familia/activo/condicion."""

import math

import numpy as np
import pytest

from app.core import signatures, synthetic

SR = 16000


def test_firma_finita_y_reproducible():
    y = synthetic.tone(1000.0, 0.5, 1.0, SR)
    first = signatures.extract_signature(y, SR)
    second = signatures.extract_signature(y, SR)
    assert first["features"] == second["features"]
    assert list(first["features"]) == signatures.FEATURE_NAMES
    assert all(math.isfinite(value) for value in first["features"].values())
    assert first["features"]["log_rms_amplitude"] == pytest.approx(
        math.log10(0.5 / math.sqrt(2)), abs=1e-9
    )
    assert first["channel_policy"] == "single_channel_explicit"


def test_firma_distingue_tono_de_impulso():
    tone = signatures.extract_signature(synthetic.tone(1000.0, 0.5, 1.0, SR), SR)
    impulse = signatures.extract_signature(
        synthetic.impulse_train(100.0, 1.0, 1.0, SR), SR
    )
    assert impulse["features"]["crest_factor"] > tone["features"]["crest_factor"]
    assert impulse["features"]["kurtosis_excess"] > tone["features"]["kurtosis_excess"]


def test_firma_rechaza_multicanal_y_vacio():
    with pytest.raises(ValueError):
        signatures.extract_signature(np.zeros((100, 2)), SR)
    with pytest.raises(ValueError):
        signatures.extract_signature([], SR)


def test_resumen_por_grupo():
    records = [
        {"signal_id": "a", "machine_family": "fan", "asset_id": "fan/id_00", "condition": "normal", "noise_condition_db": 0},
        {"signal_id": "b", "machine_family": "fan", "asset_id": "fan/id_00", "condition": "normal", "noise_condition_db": 0},
        {"signal_id": "c", "machine_family": "fan", "asset_id": "fan/id_00", "condition": "abnormal", "noise_condition_db": 0},
    ]
    features = {
        "a": {name: 1.0 for name in signatures.FEATURE_NAMES},
        "b": {name: 3.0 for name in signatures.FEATURE_NAMES},
        "c": {name: 5.0 for name in signatures.FEATURE_NAMES},
    }
    summary = signatures.summarize_signatures(records, features)
    assert len(summary) == 2
    normal = [item for item in summary if item["group"]["condition"] == "normal"][0]
    assert normal["signals"] == 2
    assert normal["features"]["log_rms_amplitude"]["mean"] == pytest.approx(2.0)
    assert normal["features"]["log_rms_amplitude"]["std"] == pytest.approx(1.0)
    assert normal["features"]["log_rms_amplitude"]["median"] == pytest.approx(2.0)


def test_vector_de_firma_rechaza_no_finito():
    features = {name: 0.0 for name in signatures.FEATURE_NAMES}
    features["flatness"] = float("nan")
    with pytest.raises(ValueError):
        signatures.feature_vector(features)
