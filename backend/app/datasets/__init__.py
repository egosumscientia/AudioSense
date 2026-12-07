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
from app.datasets.config import (
    DATA_ROOT_ENV,
    archive_dir,
    data_root,
    dataset_root,
    experiments_dir,
    extracted_dir,
    manifest_dir,
)
from app.datasets.manifest import (
    MANIFEST_VERSION,
    BuildResult,
    ManifestError,
    build_manifest,
    load_manifest,
    manifest_sha256,
    merge_manifests,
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
    "DATA_ROOT_ENV",
    "IntegrityError",
    "MANIFEST_VERSION",
    "ManifestError",
    "ManifestSignalBank",
    "PARTITION_VERSION",
    "PartitionError",
    "SignalBankError",
    "acquire_resource",
    "archive_dir",
    "assign_partitions",
    "bank_metrics",
    "build_manifest",
    "catalog_digest",
    "data_root",
    "dataset_root",
    "download_file",
    "experiments_dir",
    "extracted_dir",
    "get_dataset",
    "get_resource",
    "list_resources",
    "load_catalog",
    "load_manifest",
    "manifest_dir",
    "manifest_sha256",
    "merge_manifests",
    "sha256_file",
    "validate_manifest",
    "verify_file",
    "verify_no_leakage",
    "write_manifest",
]
