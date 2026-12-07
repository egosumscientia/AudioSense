"""Particiones deterministas y sin fuga por activo o contenido."""

import hashlib

import pytest

from app.datasets.partitions import (
    SPLITS,
    PartitionError,
    assign_partitions,
    verify_no_leakage,
)


def make_manifest(assets=12):
    entries = []
    for index in range(assets):
        family = "fan" if index % 2 == 0 else "pump"
        asset_id = f"{family}/id_{index:02d}"
        for condition in ("normal", "abnormal"):
            signal_id = f"mimii/{asset_id}/{condition}/{index:04d}"
            entries.append(
                {
                    "signal_id": signal_id,
                    "dataset_id": "mimii",
                    "machine_family": family,
                    "asset_id": asset_id,
                    "condition": condition,
                    "sha256": hashlib.sha256(signal_id.encode()).hexdigest(),
                }
            )
    return {"entries": entries}


def test_particiones_cubren_todo_y_no_filtran_activos():
    manifest = make_manifest()
    partitions = assign_partitions(manifest, seed=7)
    assert set(partitions["assignments"]) == {
        entry["signal_id"] for entry in manifest["entries"]
    }
    assert sum(partitions["counts"].values()) == len(manifest["entries"])
    assert all(count > 0 for count in partitions["counts"].values())

    seen = {}
    for entry in manifest["entries"]:
        split = partitions["assignments"][entry["signal_id"]]
        assert seen.setdefault(entry["asset_id"], split) == split
    report = verify_no_leakage(manifest, partitions)
    assert report["valid"], report["errors"]
    assert report["checks"]["leaking_groups"] == []
    assert report["checks"]["leaking_hashes"] == []


def test_particiones_son_independientes_del_orden_de_entrada():
    manifest = make_manifest()
    reversed_manifest = {"entries": list(reversed(manifest["entries"]))}
    first = assign_partitions(manifest, seed=11)
    second = assign_partitions(reversed_manifest, seed=11)
    assert first["assignments"] == second["assignments"]
    assert first["reproducibility_sha256"] == second["reproducibility_sha256"]


def test_semilla_distinta_cambia_asignacion_pero_sigue_sin_fuga():
    manifest = make_manifest()
    first = assign_partitions(manifest, seed=1)
    second = assign_partitions(manifest, seed=2)
    assert first["reproducibility_sha256"] != second["reproducibility_sha256"]
    assert verify_no_leakage(manifest, second)["valid"]


def test_fracciones_invalidas_son_rechazadas():
    manifest = make_manifest()
    with pytest.raises(PartitionError):
        assign_partitions(manifest, fractions={"train": 0.5, "validation": 0.2, "evaluation": 0.2})
    with pytest.raises(PartitionError):
        assign_partitions(manifest, fractions={"train": 1.0, "validation": 0.0})


def test_pocos_grupos_no_rompe_reproducibilidad():
    manifest = make_manifest(assets=2)
    partitions = assign_partitions(manifest, seed=3)
    assert sum(partitions["counts"].values()) == len(manifest["entries"])
    assert partitions["warnings"]
    assert sum(1 for count in partitions["counts"].values() if count > 0) == 2
    assert verify_no_leakage(manifest, partitions)["valid"]


def test_estratificacion_por_familia_cubre_cada_particion():
    entries = []
    families = ("fan", "pump", "slider", "valve")
    for family in families:
        for index in range(4):
            asset_id = f"{family}/id_{index:02d}"
            for condition in ("normal", "abnormal"):
                signal_id = f"mimii/{asset_id}/{condition}/{index:04d}"
                entries.append(
                    {
                        "signal_id": signal_id,
                        "dataset_id": "mimii",
                        "machine_family": family,
                        "asset_id": asset_id,
                        "condition": condition,
                        "sha256": hashlib.sha256(signal_id.encode()).hexdigest(),
                    }
                )
    manifest = {"entries": entries}
    partitions = assign_partitions(
        manifest, seed=5, stratify_by="machine_family"
    )
    for split in SPLITS:
        covered = {
            entry["machine_family"]
            for entry in entries
            if partitions["assignments"][entry["signal_id"]] == split
        }
        assert covered == set(families)
    assert partitions["group_counts"] == {
        "train": 8,
        "validation": 4,
        "evaluation": 4,
    }
    assert verify_no_leakage(manifest, partitions)["valid"]


def test_detecta_fuga_inyectada():
    manifest = make_manifest()
    partitions = assign_partitions(manifest, seed=5)
    same_asset = [
        entry["signal_id"]
        for entry in manifest["entries"]
        if entry["asset_id"] == manifest["entries"][0]["asset_id"]
    ]
    current = partitions["assignments"][same_asset[0]]
    other = next(split for split in ("train", "validation", "evaluation") if split != current)
    partitions["assignments"][same_asset[1]] = other
    report = verify_no_leakage(manifest, partitions)
    assert not report["valid"]
    assert report["checks"]["leaking_groups"]
