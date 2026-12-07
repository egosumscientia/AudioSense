"""Construccion y validacion de manifiestos de senales.

El manifiesto es la unidad versionable del banco: describe cada archivo sin
incorporar el audio. Las rutas son relativas a la raiz de importacion y los
originales nunca se modifican.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import soundfile as sf

from app.core.provenance import KNOWN_SOURCES
from app.datasets.catalog import (
    CATALOG_VERSION,
    canonical_json,
    catalog_digest,
    sha256_json,
)

MANIFEST_VERSION = "1.0.0"
CONDITIONS = ("normal", "abnormal")
AUDIO_SUFFIXES = {".wav"}
_ASSET_RE = re.compile(r"^id_\d{2,}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

REQUIRED_ENTRY_FIELDS = (
    "signal_id",
    "dataset_id",
    "source",
    "license",
    "provenance",
    "machine_family",
    "asset_id",
    "condition",
    "labels",
    "sample_rate_hz",
    "channels",
    "duration_s",
    "sha256",
    "relative_path",
)


class ManifestError(ValueError):
    """Entrada o manifiesto invalido."""


@dataclass
class BuildResult:
    manifest: Dict[str, Any]
    rejected: List[Dict[str, str]] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_layout(
    relative_path: str,
    dataset: Dict[str, Any],
    resource_id: Optional[str] = None,
) -> Dict[str, str]:
    parts = Path(relative_path).parts
    if len(parts) < 4:
        raise ManifestError(
            "se esperaba <familia>/<activo>/<condicion>/<archivo>.wav"
        )
    family, asset, condition, filename = parts[-4:]
    if family not in dataset.get("machine_families", []):
        raise ManifestError(f"familia no catalogada: {family}")
    if not _ASSET_RE.match(asset):
        raise ManifestError(f"identificador de activo invalido: {asset}")
    if condition not in CONDITIONS:
        raise ManifestError(f"condicion no admitida: {condition}")
    if Path(filename).suffix.lower() not in AUDIO_SUFFIXES:
        raise ManifestError(f"extension no admitida: {filename}")
    dataset_id = dataset["dataset_id"]
    id_parts = [dataset_id]
    if resource_id:
        id_parts.append(resource_id)
    id_parts.extend([family, asset, condition, Path(filename).stem])
    return {
        "signal_id": "/".join(id_parts),
        "machine_family": family,
        "asset_id": f"{family}/{asset}",
        "condition": condition,
        "relative_path": Path(*parts).as_posix(),
    }


def _read_info(path: Path) -> sf._SoundFileInfo:
    try:
        info = sf.info(str(path))
        frames = min(int(info.frames), 4096)
        if frames <= 0:
            raise ManifestError("archivo sin frames")
        data, read_rate = sf.read(
            str(path), frames=frames, dtype="float32", always_2d=True
        )
    except ManifestError:
        raise
    except Exception as exc:  # decodificadores lanzan tipos variados
        raise ManifestError(f"audio ilegible o corrupto: {exc}") from exc
    if int(read_rate) != int(info.samplerate):
        raise ManifestError("frecuencia de muestreo inconsistente al decodificar")
    if data.size == 0 or not np.all(np.isfinite(data)):
        raise ManifestError("audio vacio o con valores no finitos")
    return info


def build_manifest(
    root: Path,
    dataset: Dict[str, Any],
    *,
    resource: Optional[Dict[str, Any]] = None,
    expected_sample_rate_hz: Optional[float] = None,
    expected_channels: Optional[int] = None,
    max_files: Optional[int] = None,
    catalog_version: str = CATALOG_VERSION,
    catalog_sha256: Optional[str] = None,
) -> BuildResult:
    """Recorre una raiz local, valida cada WAV y construye el manifiesto."""
    root = Path(root)
    if not root.is_dir():
        raise ManifestError(f"raiz de importacion inexistente: {root}")
    expected_sr = float(
        expected_sample_rate_hz
        if expected_sample_rate_hz is not None
        else dataset["sample_rate_hz"]
    )
    expected_ch = int(
        expected_channels
        if expected_channels is not None
        else dataset["channels"]
    )
    if expected_sr <= 0 or expected_ch <= 0:
        raise ManifestError("frecuencia y canales esperados deben ser > 0")

    paths = sorted(
        (path for path in root.rglob("*") if path.suffix.lower() in AUDIO_SUFFIXES),
        key=lambda path: path.relative_to(root).as_posix(),
    )
    if max_files is not None:
        if max_files <= 0:
            raise ManifestError("max_files debe ser > 0")
        paths = paths[:max_files]

    entries: List[Dict[str, Any]] = []
    rejected: List[Dict[str, str]] = []
    seen_hashes: Dict[str, str] = {}
    resource_id = resource.get("resource_id") if resource else None
    noise_db = resource.get("noise_condition_db") if resource else None

    for path in paths:
        relative = path.relative_to(root).as_posix()
        try:
            if path.is_symlink():
                raise ManifestError("enlace simbolico no admitido")
            resolved = path.resolve()
            if not resolved.is_relative_to(root.resolve()):
                raise ManifestError("ruta fuera de la raiz de importacion")
            layout = _parse_layout(relative, dataset, resource_id)
            info = _read_info(path)
            sample_rate = int(info.samplerate)
            channels = int(info.channels)
            duration = float(info.frames) / sample_rate if sample_rate else 0.0
            if sample_rate != expected_sr:
                raise ManifestError(
                    f"frecuencia {sample_rate} Hz distinta de la esperada {expected_sr:g} Hz"
                )
            if channels != expected_ch:
                raise ManifestError(
                    f"{channels} canal(es), se esperaba(n) {expected_ch}"
                )
            if duration <= 0:
                raise ManifestError("duracion no positiva")
            digest = sha256_file(path)
            if digest in seen_hashes:
                raise ManifestError(
                    f"contenido duplicado de {seen_hashes[digest]}"
                )
            seen_hashes[digest] = layout["signal_id"]
            entries.append(
                {
                    **layout,
                    "dataset_id": dataset["dataset_id"],
                    "resource_id": resource_id,
                    "source": dataset["source"]["record_url"],
                    "license": dataset["license"]["id"],
                    "provenance": dataset["provenance"],
                    "labels": [layout["condition"]],
                    "sample_rate_hz": sample_rate,
                    "channels": channels,
                    "duration_s": round(duration, 6),
                    "noise_condition_db": noise_db,
                    "sha256": digest,
                }
            )
        except (ManifestError, OSError) as exc:
            rejected.append({"relative_path": relative, "reason": str(exc)})

    entries.sort(key=lambda entry: entry["signal_id"])
    manifest = {
        "manifest_version": MANIFEST_VERSION,
        "catalog_version": catalog_version,
        "catalog_sha256": catalog_sha256 or "",
        "dataset_id": dataset["dataset_id"],
        "source": dataset["source"]["record_url"],
        "license": dataset["license"]["id"],
        "provenance": dataset["provenance"],
        "sample_rate_hz": expected_sr,
        "channels": expected_ch,
        "resource": resource_id,
        "noise_condition_db": noise_db,
        "entries": entries,
    }
    stats = {
        "candidates": len(paths),
        "accepted": len(entries),
        "rejected": len(rejected),
        "duration_s": round(sum(e["duration_s"] for e in entries), 6),
    }
    return BuildResult(manifest=manifest, rejected=rejected, stats=stats)


def manifest_sha256(manifest: Dict[str, Any]) -> str:
    """Huella estable: el orden de las entradas no altera el contenido."""
    canonical = {
        key: value for key, value in manifest.items() if key != "entries"
    }
    canonical["entries"] = sorted(
        manifest.get("entries", []), key=lambda entry: entry.get("signal_id", "")
    )
    return sha256_json(canonical)


def write_manifest(manifest: Dict[str, Any], path: Path) -> Path:
    """Escritura determinista y atomica del manifiesto."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = canonical_json(manifest)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(
        json.dumps(json.loads(payload), ensure_ascii=False, indent=2, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )
    os.replace(temp, path)
    return path


def merge_manifests(
    manifests: List[Dict[str, Any]],
    *,
    dataset: Dict[str, Any],
    prefix_resource_paths: bool = False,
) -> Dict[str, Any]:
    """Combina manifiestos de recursos distintos sin perder metadatos.

    Exige identidad de dataset, licencia, procedencia, frecuencia y canales.
    Rechaza identificadores o contenidos duplicados entre recursos.
    """
    if not manifests:
        raise ManifestError("no hay manifiestos para combinar")
    first = manifests[0]
    for index, manifest in enumerate(manifests):
        report = validate_manifest(manifest)
        if not report["valid"]:
            raise ManifestError(
                f"manifiesto {index} invalido: {'; '.join(report['errors'])}"
            )
        for field in (
            "dataset_id",
            "license",
            "provenance",
            "sample_rate_hz",
            "channels",
        ):
            if manifest.get(field) != first.get(field):
                raise ManifestError(f"manifiesto {index} difiere en {field}")
    if first.get("dataset_id") != dataset.get("dataset_id"):
        raise ManifestError("los manifiestos no corresponden al dataset indicado")

    entries: List[Dict[str, Any]] = []
    seen_ids = set()
    seen_hashes: Dict[str, str] = {}
    resources = set()
    for manifest in manifests:
        for entry in manifest["entries"]:
            signal_id = entry["signal_id"]
            digest = entry["sha256"]
            if signal_id in seen_ids:
                raise ManifestError(f"signal_id duplicado entre manifiestos: {signal_id}")
            if digest in seen_hashes:
                raise ManifestError(
                    f"contenido duplicado entre manifiestos: {signal_id}"
                )
            seen_ids.add(signal_id)
            seen_hashes[digest] = signal_id
            merged_entry = dict(entry)
            if prefix_resource_paths and entry.get("resource_id"):
                prefix = f"{entry['resource_id']}/"
                if not merged_entry["relative_path"].startswith(prefix):
                    merged_entry["relative_path"] = prefix + merged_entry["relative_path"]
            entries.append(merged_entry)
            if entry.get("resource_id"):
                resources.add(entry["resource_id"])

    entries.sort(key=lambda entry: entry["signal_id"])
    merged = {
        "manifest_version": MANIFEST_VERSION,
        "catalog_version": first.get("catalog_version", ""),
        "catalog_sha256": first.get("catalog_sha256", ""),
        "dataset_id": dataset["dataset_id"],
        "source": dataset["source"]["record_url"],
        "license": dataset["license"]["id"],
        "provenance": dataset["provenance"],
        "sample_rate_hz": first["sample_rate_hz"],
        "channels": first["channels"],
        "resource": None,
        "resources": sorted(resources),
        "noise_condition_db": None,
        "entries": entries,
    }
    report = validate_manifest(merged)
    if not report["valid"]:
        raise ManifestError("manifiesto combinado invalido: " + "; ".join(report["errors"]))
    return merged


def load_manifest(path: Path) -> Dict[str, Any]:
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            manifest = json.load(handle)
    except FileNotFoundError as exc:
        raise ManifestError(f"manifiesto inexistente: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ManifestError(f"manifiesto JSON invalido: {exc}") from exc
    if not isinstance(manifest, dict):
        raise ManifestError("el manifiesto debe ser un objeto JSON")
    return manifest


def validate_manifest(
    manifest: Dict[str, Any],
    *,
    root: Optional[Path] = None,
    catalog: Optional[Dict[str, Any]] = None,
    verify_files: bool = False,
    verify_audio: bool = False,
) -> Dict[str, Any]:
    """Valida esquema, metadatos y, opcionalmente, archivos y huellas."""
    errors: List[str] = []
    warnings: List[str] = []
    if not isinstance(manifest, dict):
        return {"valid": False, "errors": ["manifiesto no es un objeto"], "warnings": []}

    for key in ("manifest_version", "dataset_id", "provenance", "license", "entries"):
        if key not in manifest:
            errors.append(f"falta {key} en el manifiesto")
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        errors.append("entries debe ser una lista")
        entries = []
    elif not entries:
        errors.append("entries no puede estar vacio")

    provenance = manifest.get("provenance")
    if provenance not in KNOWN_SOURCES:
        errors.append(f"provenance de manifiesto invalida: {provenance!r}")
    if manifest.get("manifest_version") != MANIFEST_VERSION:
        warnings.append(
            f"version de manifiesto {manifest.get('manifest_version')!r} "
            f"distinta de {MANIFEST_VERSION}"
        )
    if not manifest.get("catalog_sha256"):
        warnings.append("manifiesto sin huella del catalogo")

    if catalog is not None:
        matched = [
            d
            for d in catalog.get("datasets", [])
            if d.get("dataset_id") == manifest.get("dataset_id")
        ]
        if not matched:
            errors.append("dataset_id no presente en el catalogo")
        else:
            dataset = matched[0]
            if manifest.get("license") != dataset["license"]["id"]:
                errors.append("licencia del manifiesto distinta de la catalogada")
            if manifest.get("provenance") != dataset["provenance"]:
                errors.append("procedencia del manifiesto distinta de la catalogada")
            if float(manifest.get("sample_rate_hz", 0)) != float(
                dataset["sample_rate_hz"]
            ):
                errors.append("frecuencia del manifiesto distinta de la catalogada")
            if int(manifest.get("channels", 0)) != int(dataset["channels"]):
                errors.append("canales del manifiesto distintos de los catalogados")
            declared_catalog_sha = manifest.get("catalog_sha256")
            if declared_catalog_sha and declared_catalog_sha != catalog_digest(catalog):
                errors.append("huella del catalogo distinta de la declarada")

    seen_ids = set()
    seen_hashes: Dict[str, str] = {}
    root_resolved = root.resolve() if root is not None else None
    if root is not None and not Path(root).is_dir():
        errors.append(f"raiz inexistente: {root}")

    for index, entry in enumerate(entries):
        prefix = f"entries[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{prefix} no es un objeto")
            continue
        missing = [key for key in REQUIRED_ENTRY_FIELDS if key not in entry]
        if missing:
            errors.append(f"{prefix} sin campos: {', '.join(missing)}")
            continue
        signal_id = entry["signal_id"]
        if signal_id in seen_ids:
            errors.append(f"signal_id duplicado: {signal_id}")
        seen_ids.add(signal_id)
        digest = str(entry.get("sha256", ""))
        if not _SHA256_RE.match(digest):
            errors.append(f"{prefix} sha256 invalido")
        elif digest in seen_hashes:
            errors.append(
                f"{prefix} contenido duplicado de {seen_hashes[digest]}"
            )
        else:
            seen_hashes[digest] = signal_id
        if entry.get("provenance") != provenance:
            errors.append(f"{prefix} procedencia distinta de la del manifiesto")
        if entry.get("license") != manifest.get("license"):
            errors.append(f"{prefix} licencia distinta de la del manifiesto")
        if entry.get("dataset_id") != manifest.get("dataset_id"):
            errors.append(f"{prefix} dataset_id distinto de la del manifiesto")
        if not entry.get("machine_family") or not entry.get("asset_id"):
            errors.append(f"{prefix} sin familia o activo")
        if entry.get("condition") not in CONDITIONS:
            errors.append(f"{prefix} condicion no admitida")
        labels = entry.get("labels")
        if not isinstance(labels, list) or entry.get("condition") not in labels:
            errors.append(f"{prefix} etiquetas inconsistentes con la condicion")
        for field_name in ("sample_rate_hz", "channels", "duration_s"):
            try:
                value = float(entry[field_name])
            except (TypeError, ValueError):
                errors.append(f"{prefix} {field_name} no numerico")
                continue
            if value <= 0:
                errors.append(f"{prefix} {field_name} debe ser > 0")
        relative = str(entry.get("relative_path", ""))
        rel_path = Path(relative)
        if not relative or rel_path.is_absolute() or ".." in rel_path.parts:
            errors.append(f"{prefix} ruta relativa insegura: {relative!r}")
        elif rel_path.suffix.lower() not in AUDIO_SUFFIXES:
            errors.append(f"{prefix} extension no admitida: {relative}")
        elif root_resolved is not None:
            target = (Path(root) / rel_path).resolve()
            if not target.is_relative_to(root_resolved):
                errors.append(f"{prefix} ruta fuera de la raiz: {relative}")
            elif not target.is_file():
                errors.append(f"{prefix} archivo inexistente: {relative}")
            elif target.is_symlink():
                errors.append(f"{prefix} enlace simbolico no admitido")
            elif verify_files and sha256_file(target) != digest:
                errors.append(f"{prefix} SHA-256 no coincide: {relative}")
            if verify_audio and target.is_file() and not target.is_symlink():
                try:
                    info = _read_info(target)
                except ManifestError as exc:
                    errors.append(f"{prefix} {exc}")
                else:
                    if int(info.samplerate) != int(float(entry["sample_rate_hz"])):
                        errors.append(f"{prefix} frecuencia real distinta del manifiesto")
                    if int(info.channels) != int(float(entry["channels"])):
                        errors.append(f"{prefix} canales reales distintos del manifiesto")

    counts = {
        "entries": len(entries),
        "unique_signal_ids": len(seen_ids),
        "unique_sha256": len(seen_hashes),
        "duration_s": round(
            sum(
                float(e.get("duration_s", 0))
                for e in entries
                if isinstance(e, dict)
            ),
            6,
        ),
    }
    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "counts": counts,
    }
