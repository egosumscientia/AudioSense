"""Manifiestos: metadatos, rechazo de entradas invalidas y determinismo."""

import copy
import hashlib
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from app.datasets.manifest import (
    ManifestError,
    build_manifest,
    load_manifest,
    manifest_sha256,
    merge_manifests,
    validate_manifest,
    write_manifest,
)


def dataset_fixture():
    return {
        "dataset_id": "mimii",
        "source": {"record_url": "https://zenodo.org/records/3384388"},
        "license": {"id": "CC-BY-SA-4.0"},
        "provenance": "real",
        "sample_rate_hz": 16000,
        "channels": 1,
        "duration_s": 0.2,
        "machine_families": ["fan"],
        "conditions": ["normal", "abnormal"],
    }


RESOURCE = {
    "resource_id": "mimii-fan-0db",
    "machine_family": "fan",
    "noise_condition_db": 0,
}


def write_wav(path: Path, *, sr: int = 16000, freq: float = 440.0, seconds: float = 0.2):
    path.parent.mkdir(parents=True, exist_ok=True)
    t = np.arange(int(sr * seconds), dtype=float) / sr
    sf.write(str(path), 0.1 * np.sin(2 * np.pi * freq * t), sr, subtype="PCM_16")


def make_tree(root: Path):
    write_wav(root / "fan/id_00/normal/00000000.wav", freq=440)
    write_wav(root / "fan/id_00/abnormal/00000001.wav", freq=880)
    write_wav(root / "fan/id_02/normal/00000002.wav", freq=660)
    write_wav(root / "fan/id_02/abnormal/00000003.wav", freq=990)
    # Corrupto, frecuencia incompatible, duplicado exacto y ruta fuera de esquema.
    (root / "fan/id_04/normal").mkdir(parents=True)
    (root / "fan/id_04/normal/corrupto.wav").write_bytes(b"no es audio")
    write_wav(root / "fan/id_06/normal/otra_sr.wav", sr=8000)
    duplicate = root / "fan/id_08/normal/duplicado.wav"
    duplicate.parent.mkdir(parents=True)
    duplicate.write_bytes((root / "fan/id_00/normal/00000000.wav").read_bytes())
    write_wav(root / "fan/readme.wav")


def tree_hashes(root: Path):
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_importa_manifiesto_y_rechaza_invalidos_sin_alterar_originales(tmp_path):
    root = tmp_path / "mimii"
    make_tree(root)
    before = tree_hashes(root)

    result = build_manifest(root, dataset_fixture(), resource=RESOURCE)
    assert result.stats["accepted"] == 4
    assert result.stats["rejected"] == 4
    reasons = " | ".join(item["reason"] for item in result.rejected)
    assert "corrupto" in reasons or "ilegible" in reasons
    assert "frecuencia" in reasons
    assert "duplicado" in reasons
    assert "se esperaba" in reasons
    assert tree_hashes(root) == before

    entries = result.manifest["entries"]
    assert [entry["signal_id"] for entry in entries] == sorted(
        entry["signal_id"] for entry in entries
    )
    first = entries[0]
    assert first["provenance"] == "real"
    assert first["license"] == "CC-BY-SA-4.0"
    assert first["machine_family"] == "fan"
    assert first["asset_id"] == "fan/id_00"
    assert first["condition"] in {"normal", "abnormal"}
    assert first["labels"] == [first["condition"]]
    assert first["sample_rate_hz"] == 16000
    assert first["channels"] == 1
    assert first["duration_s"] == pytest.approx(0.2, abs=1e-6)
    assert len(first["sha256"]) == 64
    assert first["noise_condition_db"] == 0


def test_manifiesto_es_determinista(tmp_path):
    root = tmp_path / "mimii"
    make_tree(root)
    first = build_manifest(root, dataset_fixture(), resource=RESOURCE)
    second = build_manifest(root, dataset_fixture(), resource=RESOURCE)
    assert manifest_sha256(first.manifest) == manifest_sha256(second.manifest)
    path_a = write_manifest(first.manifest, tmp_path / "a.json")
    path_b = write_manifest(second.manifest, tmp_path / "b.json")
    assert path_a.read_bytes() == path_b.read_bytes()
    assert load_manifest(path_a)["entries"] == first.manifest["entries"]


def test_validacion_completa_con_archivos_y_audio(tmp_path):
    root = tmp_path / "mimii"
    make_tree(root)
    result = build_manifest(root, dataset_fixture(), resource=RESOURCE)
    report = validate_manifest(
        result.manifest, root=root, verify_files=True, verify_audio=True
    )
    assert report["valid"], report["errors"]
    assert report["counts"]["entries"] == 4


def test_validacion_detecta_archivo_alterado(tmp_path):
    root = tmp_path / "mimii"
    make_tree(root)
    result = build_manifest(root, dataset_fixture(), resource=RESOURCE)
    target = root / result.manifest["entries"][0]["relative_path"]
    target.write_bytes(target.read_bytes() + b"\x00")
    report = validate_manifest(result.manifest, root=root, verify_files=True)
    assert not report["valid"]
    assert any("SHA-256" in error for error in report["errors"])


def test_validacion_rechaza_ruta_insegura(tmp_path):
    root = tmp_path / "mimii"
    make_tree(root)
    result = build_manifest(root, dataset_fixture(), resource=RESOURCE)
    tampered = copy.deepcopy(result.manifest)
    tampered["entries"][0]["relative_path"] = "../fuera.wav"
    report = validate_manifest(tampered, root=root)
    assert not report["valid"]
    assert any("insegura" in error for error in report["errors"])


def test_validacion_rechaza_campo_faltante(tmp_path):
    result = build_manifest(
        _root_with_one_file(tmp_path), dataset_fixture(), resource=RESOURCE
    )
    tampered = copy.deepcopy(result.manifest)
    del tampered["entries"][0]["license"]
    report = validate_manifest(tampered)
    assert not report["valid"]
    assert any("campos" in error for error in report["errors"])


def _root_with_one_file(tmp_path: Path) -> Path:
    root = tmp_path / "simple"
    write_wav(root / "fan/id_00/normal/00000000.wav")
    return root


def test_combina_recursos_conservando_etiquetas(tmp_path):
    first_root = _root_with_one_file(tmp_path / "a")
    second_root = tmp_path / "b" / "simple"
    write_wav(second_root / "fan/id_02/abnormal/00000002.wav", freq=880)
    first = build_manifest(
        first_root, dataset_fixture(), resource=RESOURCE
    ).manifest
    second = build_manifest(
        second_root,
        dataset_fixture(),
        resource={"resource_id": "mimii-fan-6db", "machine_family": "fan", "noise_condition_db": 6},
    ).manifest
    merged = merge_manifests(
        [first, second], dataset=dataset_fixture(), prefix_resource_paths=True
    )
    assert len(merged["entries"]) == 2
    assert merged["resources"] == ["mimii-fan-0db", "mimii-fan-6db"]
    assert {entry["noise_condition_db"] for entry in merged["entries"]} == {0, 6}
    assert {entry["condition"] for entry in merged["entries"]} == {"normal", "abnormal"}
    assert all(
        entry["relative_path"].startswith(entry["resource_id"] + "/")
        for entry in merged["entries"]
    )


def test_raiz_inexistente_es_error(tmp_path):
    with pytest.raises(ManifestError):
        build_manifest(tmp_path / "no-existe", dataset_fixture())
