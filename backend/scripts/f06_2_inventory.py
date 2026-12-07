"""F06.2: inventario, integridad, independencia y particiones de MIMII DUE/DG.

No extrae audio de MIMII DG (conjunto confirmatorio reservado). Solo lee
directorios centrales ZIP para inventario y auditoria CRC; extrae una muestra
acotada de MIMII DUE secciones de desarrollo 00-01 para manifiesto ligero.
No entrena modelos.
"""

import hashlib
import json
import re
import shutil
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

import soundfile as sf

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

FAMILIES = {
    "fan": "fan",
    "pump": "pump",
    "slider": "slide_rail",
    "slide_rail": "slide_rail",
    "slide rail": "slide_rail",
    "valve": "valve",
    "gearbox": "gearbox",
    "bearing": "bearing",
}
SECTION_RE = re.compile(r"section[_-]?(\d+)", re.IGNORECASE)
SAMPLE_PER_GROUP = 1
DEV_SECTIONS = {"00", "01"}
RESERVED_DUE_SECTION = "02"


def parse_member(member, family_hint):
    parts = PurePosixPath(member).parts
    text = "/".join(parts).lower()
    family = family_hint
    for part in parts:
        key = part.lower()
        if key in FAMILIES:
            family = FAMILIES[key]
            break
    section_match = SECTION_RE.search(text)
    section = section_match.group(1).zfill(2) if section_match else "unknown"
    domain = "source" if "source" in text else "target" if "target" in text else "unknown"
    condition = "anomaly" if ("anomaly" in text or "abnormal" in text) else "normal" if "normal" in text else "unknown"
    subset = "test" if "test" in text else "train" if "train" in text else "unknown"
    return {
        "family": family,
        "section": section,
        "domain": domain,
        "condition": condition,
        "subset": subset,
    }


def family_hint(archive_name):
    stem = Path(archive_name).stem.lower()
    for key in sorted(FAMILIES, key=len, reverse=True):
        if key in stem:
            return FAMILIES[key]
    return "unknown"


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan_archives(archives, dataset, crc_index, coverage, members_by_dataset):
    for archive in sorted(archives):
        hint = family_hint(archive.name)
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                if not info.filename.lower().endswith(".wav"):
                    continue
                parsed = parse_member(info.filename, hint)
                key = (
                    dataset,
                    parsed["family"],
                    parsed["section"],
                    parsed["domain"],
                    parsed["condition"],
                    parsed["subset"],
                )
                coverage[key] += 1
                crc_key = (info.CRC, info.file_size)
                crc_index[crc_key].append((dataset, archive.name, info.filename))
                members_by_dataset[dataset].append((archive, info, parsed))


def main():
    if len(sys.argv) < 3:
        raise SystemExit(
            "uso: f06_2_inventory.py <f06_2_root> <mimii_original_archives>"
        )
    root = Path(sys.argv[1]).resolve()
    original_archives = Path(sys.argv[2]).resolve()
    output = root / "evidence"
    output.mkdir(parents=True, exist_ok=True)
    coverage = Counter()
    crc_index = defaultdict(list)
    members_by_dataset = defaultdict(list)

    scan_archives(
        sorted((root / "mimii_due" / "archives").glob("*.zip")),
        "mimii_due",
        crc_index,
        coverage,
        members_by_dataset,
    )
    scan_archives(
        sorted((root / "mimii_dg" / "archives").glob("*.zip")),
        "mimii_dg",
        crc_index,
        coverage,
        members_by_dataset,
    )
    # CRC del MIMII original: solo directorio central, sin extraer audio.
    scan_archives(
        sorted(original_archives.glob("*.zip")),
        "mimii_original",
        crc_index,
        coverage,
        members_by_dataset,
    )

    # Muestra acotada de MIMII DUE, solo secciones de desarrollo 00-01.
    samples_dir = root / "mimii_due" / "samples"
    sample_manifest = []
    selected_groups = set()
    for archive, info, parsed in members_by_dataset["mimii_due"]:
        if parsed["section"] not in DEV_SECTIONS:
            continue
        if parsed["subset"] != "test" or parsed["condition"] == "unknown":
            continue
        group = (parsed["family"], parsed["section"], parsed["domain"], parsed["condition"])
        if group in selected_groups:
            continue
        selected_groups.add(group)
        relative = PurePosixPath(info.filename)
        if relative.is_absolute() or ".." in relative.parts:
            raise SystemExit(f"ruta ZIP insegura: {info.filename}")
        target = samples_dir / Path(*relative.parts)
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(archive) as zf, zf.open(info) as source, target.open("wb") as dest:
                shutil.copyfileobj(source, dest, length=1024 * 1024)
        try:
            audio_info = sf.info(str(target))
        except Exception as exc:
            raise SystemExit(f"audio invalido {info.filename}: {exc}")
        sample_manifest.append(
            {
                **parsed,
                "dataset": "mimii_due",
                "archive": archive.name,
                "member": info.filename,
                "sha256": sha256(target),
                "size_bytes": target.stat().st_size,
                "sample_rate_hz": int(audio_info.samplerate),
                "channels": int(audio_info.channels),
                "duration_s": float(audio_info.frames) / audio_info.samplerate,
                "usage": "development_sample",
            }
        )
    # Auditoria CRC entre datasets (sin extraer audio de DG).
    dataset_pairs = [("mimii_due", "mimii_original"), ("mimii_dg", "mimii_original"), ("mimii_due", "mimii_dg")]
    duplicate_candidates = {}
    for left, right in dataset_pairs:
        candidates = []
        for key, entries in crc_index.items():
            datasets = {entry[0] for entry in entries}
            if left in datasets and right in datasets:
                candidates.append(
                    {
                        "crc32": key[0],
                        "size": key[1],
                        "entries": [list(entry) for entry in entries if entry[0] in (left, right)][:10],
                    }
                )
        duplicate_candidates[f"{left}_vs_{right}"] = {
            "candidate_count": len(candidates),
            "examples": candidates[:10],
        }

    original_manifest_path = original_archives.parent / "manifests" / "f06" / "mimii_all_12.json"
    original_manifest = json.loads(original_manifest_path.read_text(encoding="utf-8"))
    original_hashes = {entry["sha256"] for entry in original_manifest["entries"]}
    sample_hashes = {entry["sha256"] for entry in sample_manifest}
    sample_overlap = sorted(original_hashes & sample_hashes)
    coverage_rows = [
        {
            "dataset": key[0],
            "family": key[1],
            "section": key[2],
            "domain": key[3],
            "condition": key[4],
            "subset": key[5],
            "wav_files": count,
        }
        for key, count in sorted(coverage.items())
    ]
    coverage_payload = {"counts": coverage_rows}
    assets = {}
    for row in coverage_rows:
        if row["dataset"] not in ("mimii_due", "mimii_dg"):
            continue
        asset_id = f"{row['dataset']}/{row['family']}/{row['section']}"
        item = assets.setdefault(
            asset_id,
            {
                "dataset": row["dataset"],
                "family": row["family"],
                "section": row["section"],
                "domains": set(),
                "conditions": set(),
                "subsets": set(),
                "wav_files": 0,
            },
        )
        item["domains"].add(row["domain"])
        item["conditions"].add(row["condition"])
        item["subsets"].add(row["subset"])
        item["wav_files"] += row["wav_files"]
    for asset_id, item in assets.items():
        if item["dataset"] == "mimii_due":
            if item["section"] in ("00",):
                item["role"] = "development_fit"
            elif item["section"] in ("01",):
                item["role"] = "development_validation"
            elif item["section"] == RESERVED_DUE_SECTION:
                item["role"] = "confirmatory_reserved"
            else:
                item["role"] = "additional_training_reserved"
        else:
            item["role"] = "external_confirmatory_reserved"
        item["domains"] = sorted(item["domains"])
        item["conditions"] = sorted(item["conditions"])
        item["subsets"] = sorted(item["subsets"])
    (output / "asset_inventory.json").write_text(
        json.dumps({"assets": assets}, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    inventory = {
        "datasets": {},
        "samples": {
            "count": len(sample_manifest),
            "groups": len(selected_groups),
            "parse_rate": len(sample_manifest) / max(1, len(selected_groups)),
        },
        "independence": {
            "crc_candidates": duplicate_candidates,
            "sample_sha256_overlap_with_original_f06": sample_overlap,
            "method": "CRC32+size sobre directorios centrales; DG no se extrae. La coincidencia CRC es candidata, no prueba de duplicidad.",
        },
    }
    for dataset in ("mimii_due", "mimii_dg"):
        records = members_by_dataset[dataset]
        inventory["datasets"][dataset] = {
            "archives": len(list((root / dataset / "archives").glob("*.zip"))),
            "wav_members": len(records),
            "families": sorted({entry[2]["family"] for entry in records}),
            "sections": sorted({entry[2]["section"] for entry in records}),
            "domains": sorted({entry[2]["domain"] for entry in records}),
            "conditions": sorted({entry[2]["condition"] for entry in records}),
            "subsets": sorted({entry[2]["subset"] for entry in records}),
        }

    integrity = {}
    for dataset in ("mimii_due", "mimii_dg"):
        record_path = root / dataset / "official_record.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        items = []
        for resource in record.get("files", []):
            archive = root / dataset / "archives" / resource["key"]
            sidecar = Path(str(archive) + ".sha256")
            items.append(
                {
                    "key": resource["key"],
                    "official_md5": resource["checksum"].split(":", 1)[1],
                    "official_size": resource["size"],
                    "present": archive.is_file(),
                    "size_ok": archive.is_file() and archive.stat().st_size == resource["size"],
                    "sha256_sidecar": sidecar.is_file(),
                    "sha256": sidecar.read_text(encoding="ascii").split()[0]
                    if sidecar.is_file()
                    else None,
                }
            )
        integrity[dataset] = {
            "record_id": record.get("record_id"),
            "doi": record.get("doi"),
            "version": record.get("version"),
            "license": record.get("license"),
            "files": items,
            "all_present": all(item["present"] and item["size_ok"] and item["sha256_sidecar"] for item in items),
        }
    disk = shutil.disk_usage(root)
    capacity = {
        "root_label": root.name,
        "total_bytes": disk.total,
        "used_bytes": disk.used,
        "free_bytes": disk.free,
        "free_gib": round(disk.free / 1024**3, 2),
    }
    partition_plan = {
        "criteria": {
            "roc_auc_min": 0.75,
            "pr_auc_min": 0.65,
            "sensitivity_min": 0.60,
            "specificity_min": 0.80,
            "target_specificity": 0.90,
            "bootstrap_n": 1000,
            "bootstrap_seed": 42,
        },
        "development": {
            "fit": "MIMII DUE dev sections 00 (normal references; source/target)",
            "validation": "MIMII DUE dev section 01",
            "scenario_intra_asset": "referencia normal del mismo activo/seccion; test en dominio source/target",
            "scenario_cross_asset": "dejar fuera activo/seccion; sin referencia normal del objetivo",
        },
        "confirmatory_reserved": {
            "mimii_due_section": RESERVED_DUE_SECTION,
            "mimii_dg": "todos los archivos y secciones; sin acceso de audio en F06.2",
            "rule": "No se usan para ajuste, seleccion, umbral ni calibracion; medicion unica al cerrar el protocolo.",
        },
        "additional_training_reserved": "MIMII DUE eval_data_*_train, secciones 03-05, solo normales de entrenamiento; no contienen test etiquetado.",
        "no_training_in_f06_2": True,
    }
    for name, payload in (
        ("coverage.json", coverage_payload),
        ("archive_inventory.json", inventory),
        ("partition_plan.json", partition_plan),
        ("capacity.json", capacity),
        ("sample_manifest.json", {"samples": sample_manifest}),
        ("download_integrity.json", integrity),
    ):
        (output / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for dataset in ("mimii_due", "mimii_dg"):
        source = root / dataset / "official_record.json"
        if source.is_file():
            shutil.copyfile(source, output / f"{dataset}_official_record.json")
    print(json.dumps({
        "inventory": inventory["datasets"],
        "sample_count": len(sample_manifest),
        "crc_candidates": {key: value["candidate_count"] for key, value in duplicate_candidates.items()},
        "sample_overlap": len(sample_overlap),
        "capacity": capacity,
    }, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
