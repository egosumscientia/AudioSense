"""Metricas verificables de cobertura, integridad, procedencia y etiquetas."""

import hashlib

from app.datasets.metrics import bank_metrics
from app.datasets.partitions import assign_partitions


def make_manifest():
    entries = []
    plan = [
        ("fan", "id_00", "normal"),
        ("fan", "id_00", "abnormal"),
        ("fan", "id_02", "normal"),
        ("pump", "id_01", "normal"),
    ]
    for index, (family, asset, condition) in enumerate(plan):
        signal_id = f"mimii/{family}/{asset}/{condition}/{index:04d}"
        entries.append(
            {
                "signal_id": signal_id,
                "dataset_id": "mimii",
                "machine_family": family,
                "asset_id": f"{family}/{asset}",
                "condition": condition,
                "labels": [condition],
                "provenance": "real",
                "license": "CC-BY-SA-4.0",
                "sample_rate_hz": 16000,
                "channels": 1,
                "duration_s": 10.0,
                "noise_condition_db": 0,
                "relative_path": f"{family}/{asset}/{condition}/{index:04d}.wav",
                "sha256": hashlib.sha256(signal_id.encode()).hexdigest(),
            }
        )
    return {
        "manifest_version": "1.0.0",
        "dataset_id": "mimii",
        "provenance": "real",
        "license": "CC-BY-SA-4.0",
        "sample_rate_hz": 16000,
        "channels": 1,
        "catalog_sha256": "a" * 64,
        "entries": entries,
    }


def test_cobertura_por_familia_y_condicion():
    metrics = bank_metrics(make_manifest())
    assert metrics["signals"] == 4
    assert metrics["duration_s"] == 40.0
    assert metrics["coverage"]["by_family"]["fan"]["conditions"] == {
        "abnormal": 1,
        "normal": 2,
    }
    assert metrics["coverage"]["by_family"]["pump"]["conditions"] == {"normal": 1}
    assert metrics["coverage"]["by_noise_condition"] == {"0 dB": 4}
    assert metrics["coverage"]["by_family_noise"]["fan"] == {"0 dB": 3}
    assert {"machine_family": "pump", "missing_condition": "abnormal"} in metrics["coverage"]["gaps"]


def test_integridad_procedencia_y_calidad_de_etiquetas():
    metrics = bank_metrics(make_manifest())
    assert metrics["integrity"]["ratio"] == 1.0
    assert metrics["integrity"]["duplicate_sha256"] == []
    assert metrics["provenance"]["provenance"] == "real"
    assert metrics["provenance"]["counts"] == {"real": 4}
    assert metrics["provenance"]["licenses"] == {"CC-BY-SA-4.0": 4}
    assert metrics["label_quality"]["ratio"] == 1.0
    assert metrics["label_quality"]["assets_with_both_conditions"] == 1


def test_metrica_detecta_duplicados_y_etiqueta_inconsistente():
    manifest = make_manifest()
    manifest["entries"][1]["sha256"] = manifest["entries"][0]["sha256"]
    manifest["entries"][2]["labels"] = ["desconocida"]
    metrics = bank_metrics(manifest)
    assert metrics["integrity"]["duplicate_sha256"] == [manifest["entries"][0]["sha256"]]
    assert metrics["label_quality"]["ratio"] < 1.0


def test_reproducibilidad_incluye_particiones():
    manifest = make_manifest()
    partitions = assign_partitions(manifest, seed=9)
    metrics = bank_metrics(manifest, partitions)
    assert metrics["reproducibility"]["manifest_sha256"]
    assert metrics["reproducibility"]["partition_sha256"] == partitions["reproducibility_sha256"]
    assert metrics["reproducibility"]["seed"] == 9
    assert metrics["partitions"]["leakage"]["valid"]
    assert sum(metrics["partitions"]["counts"].values()) == 4
    assert sum(
        split["entries"] for split in metrics["partitions"]["coverage"].values()
    ) == 4


def test_manifiesto_vacio_no_falla():
    metrics = bank_metrics({"entries": []})
    assert metrics["signals"] == 0
    assert metrics["integrity"]["ratio"] == 0.0
    assert metrics["provenance"]["provenance"] == "unknown"
