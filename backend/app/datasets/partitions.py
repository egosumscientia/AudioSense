"""Particiones reproducibles sin fuga de informacion.

La unidad de agrupacion por defecto es ``dataset_id + familia + activo``:
todos los clips de un mismo activo caen en una sola particion. La asignacion
depende de una semilla y del orden estable de las huellas SHA-256 de los
grupos, no del orden de entrada.
"""

from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from app.datasets.catalog import sha256_json
from app.datasets.manifest import manifest_sha256

PARTITION_VERSION = "1.0.0"
SPLITS = ("train", "validation", "evaluation")
DEFAULT_FRACTIONS = {"train": 0.70, "validation": 0.15, "evaluation": 0.15}
GROUP_FIELDS = ("dataset_id", "machine_family", "asset_id")


class PartitionError(ValueError):
    """Particion invalida o con fuga de informacion."""


def _normalize_fractions(
    fractions: Optional[Mapping[str, float]],
) -> Dict[str, float]:
    raw = dict(DEFAULT_FRACTIONS if fractions is None else fractions)
    if set(raw) != set(SPLITS):
        raise PartitionError(f"se requieren exactamente las particiones {SPLITS}")
    normalized = {split: float(raw[split]) for split in SPLITS}
    if any(value < 0 for value in normalized.values()):
        raise PartitionError("las fracciones no pueden ser negativas")
    total = sum(normalized.values())
    if abs(total - 1.0) > 1e-6:
        raise PartitionError(f"las fracciones deben sumar 1 (suman {total})")
    return normalized


def _group_key(entry: Dict[str, Any], fields: Sequence[str]) -> str:
    values = []
    for field in fields:
        value = entry.get(field)
        if field == "asset_id" and not value:
            value = entry.get("recording_id")
        if value in (None, ""):
            raise PartitionError(
                f"entrada {entry.get('signal_id')!r} sin campo de agrupacion {field!r}"
            )
        values.append(str(value))
    return "|".join(values)


def _stable_order(groups: Iterable[str], seed: int) -> List[str]:
    return sorted(
        groups,
        key=lambda group: (
            hashlib.sha256(f"{seed}|{group}".encode("utf-8")).hexdigest(),
            group,
        ),
    )


def _allocate(counts_groups: int, fractions: Dict[str, float]) -> Tuple[Dict[str, int], List[str]]:
    """Reparte grupos por mayor residuo y evita particiones vacias evitables."""
    warnings: List[str] = []
    positive = [split for split in SPLITS if fractions[split] > 0]
    if counts_groups < len(positive):
        counts = {split: 0 for split in SPLITS}
        for split in sorted(
            positive, key=lambda name: (fractions[name], name), reverse=True
        )[:counts_groups]:
            counts[split] = 1
        warnings.append(
            "hay menos grupos que particiones solicitadas; alguna particion queda vacia"
        )
    else:
        ideal = {split: fractions[split] * counts_groups for split in SPLITS}
        counts = {split: int(math.floor(ideal[split])) for split in SPLITS}
        remaining = counts_groups - sum(counts.values())
        remainders = sorted(
            SPLITS,
            key=lambda split: (ideal[split] - counts[split], fractions[split], split),
            reverse=True,
        )
        for split in remainders[:remaining]:
            counts[split] += 1
        for split in positive:
            if counts[split] == 0:
                donor = max(SPLITS, key=lambda candidate: (counts[candidate], candidate))
                if counts[donor] > 1:
                    counts[donor] -= 1
                    counts[split] += 1
    if sum(counts.values()) != counts_groups:
        raise PartitionError("reparto interno inconsistente")
    return counts, warnings


def assign_partitions(
    manifest: Dict[str, Any],
    *,
    seed: int = 42,
    fractions: Optional[Mapping[str, float]] = None,
    group_fields: Sequence[str] = GROUP_FIELDS,
    stratify_by: Optional[str] = None,
) -> Dict[str, Any]:
    """Asigna cada senal a train/validation/evaluation de forma determinista.

    ``stratify_by`` reparte los grupos dentro de cada estrato (por ejemplo,
    ``machine_family``) para que cada particion cubra todos los dominios.
    """
    entries = manifest.get("entries")
    if not isinstance(entries, list) or not entries:
        raise PartitionError("el manifiesto no contiene senales")
    if int(seed) < 0:
        raise PartitionError("seed debe ser >= 0")
    normalized = _normalize_fractions(fractions)
    fields = tuple(group_fields)
    if not fields:
        raise PartitionError("group_fields no puede estar vacio")

    groups: Dict[str, List[str]] = {}
    group_stratum: Dict[str, str] = {}
    for entry in entries:
        signal_id = entry.get("signal_id")
        if not signal_id:
            raise PartitionError("entrada sin signal_id")
        key = _group_key(entry, fields)
        groups.setdefault(key, []).append(signal_id)
        if stratify_by:
            stratum = str(entry.get(stratify_by) or "unknown")
            previous = group_stratum.setdefault(key, stratum)
            if previous != stratum:
                raise PartitionError(
                    f"el grupo {key} cruza estratos {previous!r} y {stratum!r}"
                )

    strata: Dict[str, List[str]] = {}
    for key in groups:
        strata.setdefault(group_stratum.get(key, "__all__"), []).append(key)

    group_assignment: Dict[str, str] = {}
    warnings: List[str] = []
    for stratum in sorted(strata):
        ordered_groups = _stable_order(strata[stratum], int(seed))
        counts, stratum_warnings = _allocate(len(ordered_groups), normalized)
        warnings.extend(
            (f"{stratum}: {message}" if stratify_by else message)
            for message in stratum_warnings
        )
        cursor = 0
        for split in SPLITS:
            for group in ordered_groups[cursor : cursor + counts[split]]:
                group_assignment[group] = split
            cursor += counts[split]

    assignments: Dict[str, str] = {}
    for group, signal_ids in groups.items():
        for signal_id in signal_ids:
            assignments[signal_id] = group_assignment[group]
    assignments = dict(sorted(assignments.items()))

    entry_counts = {split: 0 for split in SPLITS}
    for split in assignments.values():
        entry_counts[split] += 1
    group_counts = {split: 0 for split in SPLITS}
    for split in group_assignment.values():
        group_counts[split] += 1
    payload = {
        "partition_version": PARTITION_VERSION,
        "seed": int(seed),
        "fractions": normalized,
        "group_fields": list(fields),
        "stratify_by": stratify_by,
        "manifest_sha256": manifest_sha256(manifest),
        "assignments": assignments,
        "groups": dict(sorted(group_assignment.items())),
        "counts": entry_counts,
        "group_counts": group_counts,
    }
    result = {
        **payload,
        "warnings": warnings,
        "reproducibility_sha256": sha256_json(payload),
    }
    report = verify_no_leakage(manifest, result, group_fields=fields)
    if not report["valid"]:
        raise PartitionError("; ".join(report["errors"]))
    return result


def verify_no_leakage(
    manifest: Dict[str, Any],
    partitions: Dict[str, Any],
    *,
    group_fields: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Comprueba cobertura completa y ausencia de fuga por grupo, activo o contenido."""
    errors: List[str] = []
    entries = manifest.get("entries")
    if not isinstance(entries, list) or not entries:
        return {"valid": False, "errors": ["manifiesto sin entradas"]}
    assignments = partitions.get("assignments")
    if not isinstance(assignments, dict):
        return {"valid": False, "errors": ["particiones sin assignments"]}
    fields = tuple(
        group_fields or partitions.get("group_fields") or GROUP_FIELDS
    )

    expected_ids = {entry.get("signal_id") for entry in entries}
    if set(assignments) != expected_ids:
        missing = expected_ids - set(assignments)
        extra = set(assignments) - expected_ids
        if missing:
            errors.append(f"senales sin particion: {len(missing)}")
        if extra:
            errors.append(f"senales ajenas al manifiesto: {len(extra)}")

    by_group: Dict[str, set] = {}
    by_hash: Dict[str, set] = {}
    for entry in entries:
        signal_id = entry.get("signal_id")
        split = assignments.get(signal_id)
        if split not in SPLITS:
            errors.append(f"particion invalida para {signal_id}: {split!r}")
            continue
        key = _group_key(entry, fields)
        by_group.setdefault(key, set()).add(split)
        digest = entry.get("sha256")
        if digest:
            by_hash.setdefault(str(digest), set()).add(split)

    leaking_groups = sorted(key for key, splits in by_group.items() if len(splits) > 1)
    leaking_hashes = sorted(digest for digest, splits in by_hash.items() if len(splits) > 1)
    if leaking_groups:
        errors.append(f"grupos con fuga entre particiones: {len(leaking_groups)}")
    if leaking_hashes:
        errors.append(f"contenidos identicos entre particiones: {len(leaking_hashes)}")

    return {
        "valid": not errors,
        "errors": errors,
        "checks": {
            "entries": len(entries),
            "groups": len(by_group),
            "unique_content": len(by_hash),
            "leaking_groups": leaking_groups,
            "leaking_hashes": leaking_hashes,
        },
    }


def annotated_entries(
    manifest: Dict[str, Any], partitions: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Copia de las entradas con su particion asignada."""
    assignments = partitions.get("assignments", {})
    result = []
    for entry in manifest.get("entries", []):
        result.append({**entry, "split": assignments.get(entry.get("signal_id"))})
    return result
