"""Banco experimental de senales industriales (F04).

Catalogo versionado, adquisicion verificable, manifiestos, particiones y
metricas. Las senales quedan fuera del repositorio; solo se versionan codigo,
manifiestos, referencias y documentacion.
"""

from app.datasets.acquisition import (
    AcquisitionError,
    IntegrityError,
    acquire_resource,
    download_file,
    sha256_file,
    verify_file,
)
from app.datasets.catalog import (
    CATALOG_VERSION,
    CatalogError,
    catalog_digest,
    get_dataset,
    get_resource,
    list_resources,
    load_catalog,
)
from app.datasets.manifest import (
    MANIFEST_VERSION,
    BuildResult,
    ManifestError,
    build_manifest,
    load_manifest,
    manifest_sha256,
    validate_manifest,
    write_manifest,
)
from app.datasets.metrics import bank_metrics
from app.datasets.partitions import (
    PARTITION_VERSION,
    PartitionError,
    assign_partitions,
    verify_no_leakage,
)
from app.datasets.source import ManifestSignalBank, SignalBankError

__all__ = [
    "AcquisitionError",
    "BuildResult",
    "CATALOG_VERSION",
    "CatalogError",
    "IntegrityError",
    "MANIFEST_VERSION",
    "ManifestError",
    "ManifestSignalBank",
    "PARTITION_VERSION",
    "PartitionError",
    "SignalBankError",
    "acquire_resource",
    "assign_partitions",
    "bank_metrics",
    "build_manifest",
    "catalog_digest",
    "download_file",
    "get_dataset",
    "get_resource",
    "list_resources",
    "load_catalog",
    "load_manifest",
    "manifest_sha256",
    "sha256_file",
    "validate_manifest",
    "verify_file",
    "verify_no_leakage",
    "write_manifest",
]
