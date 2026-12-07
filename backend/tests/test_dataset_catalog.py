"""Catalogo versionado: fuente oficial, licencia y metadatos."""

import copy

import pytest

from app.datasets.catalog import (
    CatalogError,
    catalog_digest,
    get_dataset,
    get_resource,
    list_resources,
    load_catalog,
    validate_catalog,
)
from app.datasets.config import archive_dir, data_root


def test_catalogo_mimii_es_oficial_y_completo():
    catalog = load_catalog()
    dataset = get_dataset(catalog, "mimii")
    assert dataset["provenance"] == "real"
    assert dataset["license"]["id"] == "CC-BY-SA-4.0"
    assert dataset["source"]["record_id"] == "3384388"
    assert dataset["source"]["record_url"] == "https://zenodo.org/records/3384388"
    assert dataset["sample_rate_hz"] == 16000
    assert dataset["channels"] == 8
    assert set(dataset["machine_families"]) == {"fan", "pump", "slider", "valve"}

    resources = list_resources(catalog, dataset_id="mimii")
    assert len(resources) == 12
    assert {r["machine_family"] for r in resources} == {"fan", "pump", "slider", "valve"}
    assert {r["noise_condition_db"] for r in resources} == {-6, 0, 6}
    for resource in resources:
        assert resource["url"].startswith("https://zenodo.org/")
        assert resource["official_md5"]
        assert resource["size_bytes"] > 0


def test_catalogo_es_determinista():
    catalog = load_catalog()
    assert catalog_digest(catalog) == catalog_digest(copy.deepcopy(catalog))
    assert len(catalog_digest(catalog)) == 64


def test_recurso_no_catalogado_es_error():
    catalog = load_catalog()
    dataset = get_dataset(catalog, "mimii")
    with pytest.raises(CatalogError):
        get_resource(dataset, "no-existe")


def test_catalogo_rechaza_procedencia_invalida():
    catalog = copy.deepcopy(load_catalog())
    catalog["datasets"][0]["provenance"] = "invented"
    errors = validate_catalog(catalog)
    assert any("provenance" in error for error in errors)


def test_ruta_externa_es_parametrizable(tmp_path):
    configured = tmp_path / "adata"
    assert data_root(env={"AUDIOSENSE_DATA_ROOT": str(configured)}) == configured.resolve()
    override = tmp_path / "otra"
    assert data_root(env={"AUDIOSENSE_DATA_ROOT": str(configured)}, override=override) == override.resolve()
    assert archive_dir("mimii", root=override) == override.resolve() / "mimii" / "archives"
    assert data_root(env={}).name == "data"


def test_catalogo_rechaza_ruta_en_filename():
    catalog = copy.deepcopy(load_catalog())
    catalog["datasets"][0]["resources"][0]["filename"] = "../fan.zip"
    errors = validate_catalog(catalog)
    assert any("filename" in error for error in errors)
