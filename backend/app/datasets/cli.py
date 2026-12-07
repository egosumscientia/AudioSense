"""CLI minima del banco de senales (sin servidor web ni base de datos).

Ejemplos:
    python -m app.datasets.cli catalog
    python -m app.datasets.cli download --resource mimii-fan-0db --dest data/mimii
    python -m app.datasets.cli import --resource mimii-fan-0db --root data/mimii/fan --manifest manifests/mimii-fan.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.datasets.acquisition import acquire_resource, write_sha256_sidecar
from app.datasets.catalog import catalog_digest, get_dataset, get_resource, load_catalog
from app.datasets.config import archive_dir, extracted_dir
from app.datasets.manifest import (
    build_manifest,
    load_manifest,
    manifest_sha256,
    merge_manifests,
    validate_manifest,
    write_manifest,
)
from app.datasets.metrics import bank_metrics
from app.datasets.partitions import assign_partitions


def _print(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))


def _load_context(args: argparse.Namespace) -> Dict[str, Any]:
    catalog = load_catalog(Path(args.catalog) if args.catalog else None)
    dataset = get_dataset(catalog, args.dataset)
    resource = None
    if getattr(args, "resource", None):
        resource = get_resource(dataset, args.resource)
    root = Path(args.data_root) if getattr(args, "data_root", None) else None
    return {
        "catalog": catalog,
        "dataset": dataset,
        "resource": resource,
        "data_root": root,
    }


def cmd_catalog(args: argparse.Namespace) -> int:
    context = _load_context(args)
    _print(
        {
            "catalog_version": context["catalog"].get("catalog_version"),
            "catalog_sha256": catalog_digest(context["catalog"]),
            "datasets": context["catalog"].get("datasets", []),
        }
    )
    return 0


def cmd_download(args: argparse.Namespace) -> int:
    context = _load_context(args)
    resource = context["resource"]
    dest = (
        Path(args.dest)
        if args.dest
        else archive_dir(context["dataset"]["dataset_id"], root=context["data_root"])
    )
    result = acquire_resource(
        resource,
        dest,
        expected_sha256=args.sha256,
        max_bytes=args.max_bytes,
    )
    result["catalog_sha256"] = catalog_digest(context["catalog"])
    result["sidecar"] = str(write_sha256_sidecar(Path(result["path"])))
    _print(result)
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    context = _load_context(args)
    dataset = context["dataset"]
    resource = context["resource"]
    if args.root:
        root = Path(args.root)
    else:
        root = extracted_dir(dataset["dataset_id"], root=context["data_root"])
        if resource:
            root = root / resource["resource_id"]
    result = build_manifest(
        root,
        dataset,
        resource=resource,
        max_files=args.max_files,
        catalog_version=context["catalog"].get("catalog_version", ""),
        catalog_sha256=catalog_digest(context["catalog"]),
    )
    families = {entry["machine_family"] for entry in result.manifest["entries"]}
    if not result.manifest["entries"]:
        _print(
            {
                "error": "sin senales validas para importar",
                "stats": result.stats,
                "rejected": result.rejected[:50],
            }
        )
        return 2
    if resource and families - {resource.get("machine_family")}:
        raise SystemExit(
            "el recurso declara familia "
            f"{resource.get('machine_family')!r}, pero la raiz contiene {sorted(families)}"
        )
    write_manifest(result.manifest, Path(args.manifest))
    report = {
        "manifest": str(Path(args.manifest)),
        "manifest_sha256": manifest_sha256(result.manifest),
        "stats": result.stats,
        "rejected": result.rejected[:50],
        "rejected_truncated": len(result.rejected) > 50,
    }
    if args.report:
        Path(args.report).write_text(
            json.dumps(
                {"stats": result.stats, "rejected": result.rejected},
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
    _print(report)
    return 0 if not result.rejected else 1


def cmd_validate(args: argparse.Namespace) -> int:
    context = _load_context(args)
    manifest = load_manifest(Path(args.manifest))
    report = validate_manifest(
        manifest,
        root=Path(args.root) if args.root else None,
        catalog=context["catalog"],
        verify_files=args.verify_files,
        verify_audio=args.verify_audio,
    )
    _print(report)
    return 0 if report["valid"] else 2


def cmd_merge(args: argparse.Namespace) -> int:
    context = _load_context(args)
    manifests = [load_manifest(Path(path)) for path in args.inputs]
    merged = merge_manifests(
        manifests,
        dataset=context["dataset"],
        prefix_resource_paths=args.prefix_resource_paths,
    )
    write_manifest(merged, Path(args.out))
    _print(
        {
            "out": str(Path(args.out)),
            "entries": len(merged["entries"]),
            "resources": merged["resources"],
            "manifest_sha256": manifest_sha256(merged),
        }
    )
    return 0


def cmd_partition(args: argparse.Namespace) -> int:
    manifest = load_manifest(Path(args.manifest))
    partitions = assign_partitions(
        manifest, seed=args.seed, stratify_by=args.stratify_by
    )
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(
        json.dumps(partitions, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    _print(
        {
            "out": str(Path(args.out)),
            "seed": partitions["seed"],
            "fractions": partitions["fractions"],
            "counts": partitions["counts"],
            "group_counts": partitions["group_counts"],
            "stratify_by": partitions["stratify_by"],
            "reproducibility_sha256": partitions["reproducibility_sha256"],
            "leakage": "sin fuga",
        }
    )
    return 0


def cmd_metrics(args: argparse.Namespace) -> int:
    manifest = load_manifest(Path(args.manifest))
    partitions = load_manifest(Path(args.partitions)) if args.partitions else None
    metrics = bank_metrics(manifest, partitions)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(
            json.dumps(metrics, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    _print(metrics)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Banco de senales AudioSense F04")
    parser.add_argument("--catalog", help="ruta alternativa al catalogo JSON")
    parser.add_argument("--dataset", default="mimii", help="dataset catalogado")
    parser.add_argument(
        "--data-root",
        help="raiz externa de datos (por defecto AUDIOSENSE_DATA_ROOT o data/)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    catalog_parser = sub.add_parser("catalog", help="muestra el catalogo versionado")
    catalog_parser.set_defaults(func=cmd_catalog)

    download_parser = sub.add_parser("download", help="adquiere un recurso selectivo")
    download_parser.add_argument("--resource", required=True)
    download_parser.add_argument(
        "--dest", help="destino explicito; por defecto <data-root>/<dataset>/archives"
    )
    download_parser.add_argument("--sha256", help="SHA-256 esperado del archivo")
    download_parser.add_argument(
        "--max-bytes", type=int, help="limite explicito de descarga"
    )
    download_parser.set_defaults(func=cmd_download)

    import_parser = sub.add_parser("import", help="importa una raiz local")
    import_parser.add_argument("--resource")
    import_parser.add_argument(
        "--root", help="raiz local; por defecto <data-root>/<dataset>/extracted[/<recurso>]"
    )
    import_parser.add_argument("--manifest", required=True)
    import_parser.add_argument("--max-files", type=int)
    import_parser.add_argument("--report", help="ruta del reporte de rechazos")
    import_parser.set_defaults(func=cmd_import)

    validate_parser = sub.add_parser("validate", help="valida un manifiesto")
    validate_parser.add_argument("--manifest", required=True)
    validate_parser.add_argument("--root")
    validate_parser.add_argument("--verify-files", action="store_true")
    validate_parser.add_argument("--verify-audio", action="store_true")
    validate_parser.set_defaults(func=cmd_validate)

    merge_parser = sub.add_parser("merge", help="combina manifiestos de recursos")
    merge_parser.add_argument("--inputs", nargs="+", required=True)
    merge_parser.add_argument("--out", required=True)
    merge_parser.add_argument(
        "--prefix-resource-paths",
        action="store_true",
        help="antepone <resource_id>/ a relative_path (raiz extraida comun)",
    )
    merge_parser.set_defaults(func=cmd_merge)

    partition_parser = sub.add_parser("partition", help="crea particiones sin fuga")
    partition_parser.add_argument("--manifest", required=True)
    partition_parser.add_argument("--out", required=True)
    partition_parser.add_argument("--seed", type=int, default=42)
    partition_parser.add_argument(
        "--stratify-by",
        help="campo de estratificacion, por ejemplo machine_family",
    )
    partition_parser.set_defaults(func=cmd_partition)

    metrics_parser = sub.add_parser("metrics", help="calcula metricas del banco")
    metrics_parser.add_argument("--manifest", required=True)
    metrics_parser.add_argument("--partitions")
    metrics_parser.add_argument("--out")
    metrics_parser.set_defaults(func=cmd_metrics)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
