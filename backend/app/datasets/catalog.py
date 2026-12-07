"""Catalogo versionado de datasets publicos.

El catalogo es un documento JSON auditable. Este modulo solo lo carga y
valida; no descarga ni modifica datos. La procedencia declarada por dataset
solo admite ``real``, ``synthetic`` o ``unknown``.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from app.core.provenance import KNOWN_SOURCES

CATALOG_VERSION = "1.0.0"
CATALOG_DIR = Path(__file__).resolve().parent / "catalogs"
DEFAULT_CATALOG_PATH = CATALOG_DIR / "mimii_v1.json"

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_MD5_RE = re.compile(r"^[0-9a-f]{32}$")


class CatalogError(ValueError):
    """Catalogo ausente, mal formado o inconsistente."""


def canonical_json(payload: Any) -> str:
    """Serializacion determinista usada para huellas y manifiestos."""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_json(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def load_catalog(path: Optional[Path] = None) -> Dict[str, Any]:
    target = Path(path) if path else DEFAULT_CATALOG_PATH
    try:
        with target.open("r", encoding="utf-8") as handle:
            catalog = json.load(handle)
    except FileNotFoundError as exc:
        raise CatalogError(f"catalogo no encontrado: {target}") from exc
    except json.JSONDecodeError as exc:
        raise CatalogError(f"catalogo JSON invalido: {exc}") from exc
    errors = validate_catalog(catalog)
    if errors:
        raise CatalogError("; ".join(errors))
    return catalog


def _require(condition: bool, message: str, errors: List[str]) -> None:
    if not condition:
        errors.append(message)


def validate_catalog(catalog: Dict[str, Any]) -> List[str]:
    """Devuelve errores estructurales; lista vacia si el catalogo es valido."""
    errors: List[str] = []
    if not isinstance(catalog, dict):
        return ["el catalogo debe ser un objeto JSON"]
    if not catalog.get("catalog_version"):
        errors.append("falta catalog_version")
    datasets = catalog.get("datasets")
    if not isinstance(datasets, list) or not datasets:
        errors.append("datasets debe ser una lista no vacia")
        return errors

    seen_datasets = set()
    for index, dataset in enumerate(datasets):
        prefix = f"datasets[{index}]"
        if not isinstance(dataset, dict):
            errors.append(f"{prefix} debe ser un objeto")
            continue
        dataset_id = dataset.get("dataset_id")
        _require(bool(dataset_id), f"{prefix} sin dataset_id", errors)
        if dataset_id in seen_datasets:
            errors.append(f"dataset_id duplicado: {dataset_id}")
        seen_datasets.add(dataset_id)

        provenance = dataset.get("provenance")
        _require(
            provenance in KNOWN_SOURCES,
            f"{prefix} provenance invalida: {provenance!r}",
            errors,
        )
        license_info = dataset.get("license")
        _require(
            isinstance(license_info, dict) and bool(license_info.get("id")),
            f"{prefix} sin licencia declarada",
            errors,
        )
        source = dataset.get("source")
        _require(
            isinstance(source, dict) and bool(source.get("record_url")),
            f"{prefix} sin fuente oficial",
            errors,
        )

        try:
            sample_rate = float(dataset.get("sample_rate_hz", 0))
            channels = int(dataset.get("channels", 0))
            duration = float(dataset.get("duration_s", 0))
        except (TypeError, ValueError):
            errors.append(f"{prefix} metadatos numericos invalidos")
            sample_rate = channels = duration = 0
        _require(sample_rate > 0, f"{prefix} sample_rate_hz debe ser > 0", errors)
        _require(channels > 0, f"{prefix} channels debe ser > 0", errors)
        _require(duration > 0, f"{prefix} duration_s debe ser > 0", errors)

        families = dataset.get("machine_families")
        conditions = dataset.get("conditions")
        _require(
            isinstance(families, list) and bool(families),
            f"{prefix} sin machine_families",
            errors,
        )
        _require(
            isinstance(conditions, list) and bool(conditions),
            f"{prefix} sin conditions",
            errors,
        )

        resources = dataset.get("resources")
        if not isinstance(resources, list) or not resources:
            errors.append(f"{prefix} resources debe ser una lista no vacia")
            continue
        seen_resources = set()
        for rindex, resource in enumerate(resources):
            rprefix = f"{prefix}.resources[{rindex}]"
            if not isinstance(resource, dict):
                errors.append(f"{rprefix} debe ser un objeto")
                continue
            resource_id = resource.get("resource_id")
            _require(bool(resource_id), f"{rprefix} sin resource_id", errors)
            if resource_id in seen_resources:
                errors.append(f"resource_id duplicado: {resource_id}")
            seen_resources.add(resource_id)
            filename = resource.get("filename")
            _require(bool(filename), f"{rprefix} sin filename", errors)
            if filename and Path(filename).name != filename:
                errors.append(f"{rprefix} filename no puede contener rutas: {filename}")
            _require(
                isinstance(resource.get("url"), str)
                and resource["url"].startswith(("https://", "http://", "file://")),
                f"{rprefix} url no soportada",
                errors,
            )
            if families and resource.get("machine_family") not in families:
                errors.append(f"{rprefix} machine_family fuera del catalogo")
            sha256 = resource.get("sha256")
            if sha256 is not None and not _SHA256_RE.match(str(sha256)):
                errors.append(f"{rprefix} sha256 invalido")
            md5 = resource.get("official_md5")
            if md5 is not None and not _MD5_RE.match(str(md5)):
                errors.append(f"{rprefix} official_md5 invalido")
            if sha256 is None and md5 is None:
                errors.append(f"{rprefix} sin hash de integridad")
            size = resource.get("size_bytes")
            if size is not None and (not isinstance(size, int) or size <= 0):
                errors.append(f"{rprefix} size_bytes invalido")
    return errors


def get_dataset(catalog: Dict[str, Any], dataset_id: str) -> Dict[str, Any]:
    for dataset in catalog.get("datasets", []):
        if dataset.get("dataset_id") == dataset_id:
            return dataset
    raise CatalogError(f"dataset no catalogado: {dataset_id}")


def get_resource(dataset: Dict[str, Any], resource_id: str) -> Dict[str, Any]:
    for resource in dataset.get("resources", []):
        if resource.get("resource_id") == resource_id:
            return resource
    raise CatalogError(
        f"recurso no catalogado en {dataset.get('dataset_id')}: {resource_id}"
    )


def list_resources(
    catalog: Dict[str, Any],
    *,
    dataset_id: Optional[str] = None,
    machine_family: Optional[str] = None,
) -> List[Dict[str, Any]]:
    datasets = catalog.get("datasets", [])
    if dataset_id is not None:
        datasets = [get_dataset(catalog, dataset_id)]
    resources: Iterable[Dict[str, Any]] = (
        resource for dataset in datasets for resource in dataset.get("resources", [])
    )
    if machine_family is not None:
        resources = (
            resource
            for resource in resources
            if resource.get("machine_family") == machine_family
        )
    return list(resources)


def catalog_digest(catalog: Dict[str, Any]) -> str:
    """Huella estable del catalogo completo (incluye version y recursos)."""
    return sha256_json(catalog)
