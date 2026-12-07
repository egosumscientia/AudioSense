"""Adquisicion selectiva: SHA-256, MD5 oficial y no alteracion de originales."""

import hashlib
from pathlib import Path

import pytest

from app.datasets.acquisition import (
    AcquisitionError,
    DownloadTooLarge,
    IntegrityError,
    acquire_resource,
    download_file,
    read_sha256_sidecar,
    write_sha256_sidecar,
)


def make_resource(tmp_path: Path, payload: bytes, *, md5: bool = True):
    source = tmp_path / "official.bin"
    source.write_bytes(payload)
    resource = {
        "resource_id": "fixture-1",
        "filename": "fixture.bin",
        "url": source.as_uri(),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }
    if md5:
        resource["official_md5"] = hashlib.md5(payload).hexdigest()
    return resource


def test_descarga_selectiva_verifica_sha256(tmp_path):
    resource = make_resource(tmp_path, b"contenido industrial")
    dest = tmp_path / "out"
    result = acquire_resource(resource, dest)
    assert result["status"] == "downloaded"
    assert result["verified_by"] == ["sha256", "official_md5"]
    assert (dest / "fixture.bin").read_bytes() == b"contenido industrial"


def test_sha256_incorrecto_no_promueve_archivo(tmp_path):
    resource = make_resource(tmp_path, b"datos")
    dest = tmp_path / "out"
    with pytest.raises(IntegrityError):
        acquire_resource(resource, dest, expected_sha256="0" * 64)
    assert not (dest / "fixture.bin").exists()
    assert not list(dest.glob("*.part"))


def test_archivo_existente_se_verifica_y_conserva(tmp_path):
    resource = make_resource(tmp_path, b"datos")
    dest = tmp_path / "out"
    dest.mkdir()
    existing = dest / "fixture.bin"
    existing.write_bytes(b"datos")
    result = acquire_resource(resource, dest)
    assert result["status"] == "already_present"
    assert existing.read_bytes() == b"datos"


def test_md5_oficial_sin_sha256_fijado(tmp_path):
    resource = make_resource(tmp_path, b"datos")
    resource["sha256"] = None
    result = acquire_resource(resource, tmp_path / "out")
    assert result["verified_by"] == ["official_md5"]
    assert len(result["sha256"]) == 64


def test_limite_explicito_evita_descarga_masiva(tmp_path):
    resource = make_resource(tmp_path, b"x" * 4096)
    with pytest.raises(DownloadTooLarge):
        acquire_resource(resource, tmp_path / "out", max_bytes=1024)
    assert not (tmp_path / "out" / "fixture.bin").exists()


def test_filename_inseguro_es_rechazado(tmp_path):
    resource = make_resource(tmp_path, b"datos")
    resource["filename"] = "../escape.bin"
    with pytest.raises(AcquisitionError):
        acquire_resource(resource, tmp_path / "out")


def test_sidecar_sha256_es_reproducible(tmp_path):
    archive = tmp_path / "a.bin"
    archive.write_bytes(b"abc")
    expected = hashlib.sha256(b"abc").hexdigest()
    sidecar = write_sha256_sidecar(archive)
    assert sidecar.name == "a.bin.sha256"
    assert read_sha256_sidecar(archive) == expected


def test_descarga_sin_huella_es_rechazada(tmp_path):
    target = tmp_path / "x.bin"
    with pytest.raises(IntegrityError):
        download_file((tmp_path / "f").as_uri(), target)
