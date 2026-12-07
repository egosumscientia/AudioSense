"""Metricas verificables del banco de senales.

Cobertura por familia y condicion, integridad, procedencia, calidad de
etiquetas y reproducibilidad. No se calculan metricas de modelo: F04 solo
gobierna datos.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.provenance import normalize_source, summarize_sources
from app.datasets.catalog import sha256_json
from app.datasets.manifest import CONDITIONS, manifest_sha256
from app.datasets.partitions import verify_no_leakage

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 6) if denominator else 0.0


def bank_metrics(
    manifest: Dict[str, Any],
    partitions: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    entries = [entry for entry in manifest.get("entries", []) if isinstance(entry, dict)]
    total = len(entries)

    by_family: Dict[str, Dict[str, Any]] = {}
    condition_counts: Counter = Counter()
    provenance_counts: Counter = Counter()
    license_counts: Counter = Counter()
    asset_conditions: Dict[str, set] = defaultdict(set)
    gaps: List[Dict[str, str]] = []

    for entry in entries:
        family = str(entry.get("machine_family") or "unknown")
        condition = str(entry.get("condition") or "unknown")
        condition_counts[condition] += 1
        provenance_counts[normalize_source(entry.get("provenance"))] += 1
        license_counts[str(entry.get("license") or "unknown")] += 1
        family_data = by_family.setdefault(
            family, {"total": 0, "conditions": Counter()}
        )
        family_data["total"] += 1
        family_data["conditions"][condition] += 1
        asset = str(entry.get("asset_id") or entry.get("signal_id"))
        asset_conditions[asset].add(condition)

    for family, data in by_family.items():
        for condition in CONDITIONS:
            if data["conditions"].get(condition, 0) == 0:
                gaps.append({"machine_family": family, "missing_condition": condition})
        data["conditions"] = dict(sorted(data["conditions"].items()))

    id_counts = Counter(entry.get("signal_id") for entry in entries)
    hash_counts = Counter(entry.get("sha256") for entry in entries if entry.get("sha256"))
    duplicate_ids = sorted(str(key) for key, count in id_counts.items() if count > 1)
    duplicate_hashes = sorted(str(key) for key, count in hash_counts.items() if count > 1)

    valid_entries = 0
    invalid_sha = 0
    invalid_metadata = 0
    for entry in entries:
        ok = True
        if not _SHA256_RE.match(str(entry.get("sha256", ""))):
            invalid_sha += 1
            ok = False
        try:
            positive = (
                float(entry.get("sample_rate_hz", 0)) > 0
                and int(entry.get("channels", 0)) > 0
                and float(entry.get("duration_s", 0)) > 0
            )
        except (TypeError, ValueError):
            positive = False
        relative = str(entry.get("relative_path") or "")
        safe_path = bool(relative) and not Path(relative).is_absolute() and ".." not in Path(relative).parts
        if not positive or not safe_path:
            invalid_metadata += 1
            ok = False
        if ok:
            valid_entries += 1

    labeled = 0
    labels_consistent = 0
    for entry in entries:
        condition = entry.get("condition")
        labels = entry.get("labels")
        if condition in CONDITIONS:
            labeled += 1
        if isinstance(labels, list) and condition in labels:
            labels_consistent += 1

    assets_with_conditions = {
        asset: sorted(conditions) for asset, conditions in sorted(asset_conditions.items())
    }
    assets_with_both = sum(
        1
        for conditions in assets_with_conditions.values()
        if set(CONDITIONS).issubset(conditions)
    )

    provenance = summarize_sources(
        [{"source": entry.get("provenance")} for entry in entries]
    )
    reproducibility = {
        "manifest_sha256": manifest_sha256(manifest) if entries else None,
        "partition_sha256": (
            partitions.get("reproducibility_sha256") if partitions else None
        ),
        "seed": partitions.get("seed") if partitions else None,
        "fractions": partitions.get("fractions") if partitions else None,
    }
    reproducibility["combined_sha256"] = sha256_json(reproducibility)

    result: Dict[str, Any] = {
        "signals": total,
        "duration_s": round(sum(float(e.get("duration_s", 0)) for e in entries), 6),
        "coverage": {
            "by_family": dict(sorted(by_family.items())),
            "by_condition": dict(sorted(condition_counts.items())),
            "families": sorted(by_family),
            "conditions": sorted(condition_counts),
            "gaps": gaps,
        },
        "integrity": {
            "signals": total,
            "valid_signals": valid_entries,
            "ratio": _ratio(valid_entries, total),
            "invalid_sha256": invalid_sha,
            "invalid_metadata": invalid_metadata,
            "duplicate_signal_ids": duplicate_ids,
            "duplicate_sha256": duplicate_hashes,
        },
        "provenance": {
            "counts": dict(sorted(provenance_counts.items())),
            "provenance": provenance["provenance"],
            "licenses": dict(sorted(license_counts.items())),
        },
        "label_quality": {
            "signals": total,
            "allowed_condition": labeled,
            "labels_consistent": labels_consistent,
            "ratio": _ratio(labels_consistent, total),
            "assets": len(assets_with_conditions),
            "assets_with_both_conditions": assets_with_both,
        },
        "reproducibility": reproducibility,
    }
    if partitions is not None:
        result["partitions"] = {
            "counts": partitions.get("counts"),
            "group_counts": partitions.get("group_counts"),
            "seed": partitions.get("seed"),
            "fractions": partitions.get("fractions"),
            "leakage": verify_no_leakage(manifest, partitions),
        }
    return result
