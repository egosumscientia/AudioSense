"""Resolucion de rutas externas para el banco de senales.

Ninguna ruta absoluta queda codificada: la raiz se toma de
``AUDIOSENSE_DATA_ROOT`` o, si no existe, de ``data/`` junto al repositorio.
Las senales permanecen fuera de Git.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping, Optional

DATA_ROOT_ENV = "AUDIOSENSE_DATA_ROOT"
DEFAULT_DATA_ROOT = Path(__file__).resolve().parents[3] / "data"


def data_root(
    *,
    env: Optional[Mapping[str, str]] = None,
    override: Optional[Path] = None,
) -> Path:
    """Raiz de datos: override explicito > variable de entorno > ``data/``."""
    if override is not None:
        return Path(override).expanduser().resolve()
    source = env if env is not None else os.environ
    configured = source.get(DATA_ROOT_ENV)
    if configured:
        return Path(configured).expanduser().resolve()
    return DEFAULT_DATA_ROOT.resolve()


def dataset_root(dataset_id: str, *, root: Optional[Path] = None) -> Path:
    return data_root(override=root) / dataset_id


def archive_dir(dataset_id: str, *, root: Optional[Path] = None) -> Path:
    return dataset_root(dataset_id, root=root) / "archives"


def extracted_dir(dataset_id: str, *, root: Optional[Path] = None) -> Path:
    return dataset_root(dataset_id, root=root) / "extracted"


def manifest_dir(dataset_id: str, *, root: Optional[Path] = None) -> Path:
    return dataset_root(dataset_id, root=root) / "manifests"


def experiments_dir(dataset_id: str, *, root: Optional[Path] = None) -> Path:
    return dataset_root(dataset_id, root=root) / "experiments"
