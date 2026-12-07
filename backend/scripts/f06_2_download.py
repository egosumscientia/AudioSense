"""Descarga verificada de MIMII DUE y MIMII DG.

Uso:
    python scripts/f06_2_download.py <raiz-f06_2> [workers]

Requiere red y espacio suficiente; no se ejecuta en tests. Verifica el MD5
oficial de Zenodo, escribe sidecar SHA-256 y reanuda archivos .part.
"""

import json
import os
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.datasets.acquisition import (  # noqa: E402
    read_sha256_sidecar,
    verify_file,
    write_sha256_sidecar,
)

RECORDS = {"mimii_due": 4740355, "mimii_dg": 6529888}


def fetch_record(record_id):
    with urllib.request.urlopen(
        f"https://zenodo.org/api/records/{record_id}", timeout=60
    ) as response:
        return json.load(response)


def sync(resource, dest):
    final = dest / resource["key"]
    part = Path(str(final) + ".part")
    expected_sha = read_sha256_sidecar(final)
    expected_md5 = resource["checksum"].split(":", 1)[1]
    if final.exists():
        result = verify_file(
            final, expected_sha256=expected_sha, expected_md5=expected_md5
        )
        write_sha256_sidecar(final, result["sha256"])
        return {**result, "key": resource["key"], "status": "skipped_verified"}
    if part.exists() and part.stat().st_size == int(resource["size"]):
        result = verify_file(
            part, expected_sha256=expected_sha, expected_md5=expected_md5
        )
    else:
        subprocess.run(
            [
                "curl", "-L", "--fail", "--retry", "8", "--retry-delay", "10",
                "-C", "-", "-o", str(part), resource["links"]["self"],
            ],
            check=True,
        )
        result = verify_file(
            part, expected_sha256=expected_sha, expected_md5=expected_md5
        )
    os.replace(part, final)
    write_sha256_sidecar(final, result["sha256"])
    return {**result, "key": resource["key"], "status": "downloaded"}


def main():
    if len(sys.argv) < 2:
        raise SystemExit("uso: f06_2_download.py <raiz-f06_2> [workers]")
    root = Path(sys.argv[1]).resolve()
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    root.mkdir(parents=True, exist_ok=True)
    failures = []
    for dataset, record_id in RECORDS.items():
        record = fetch_record(record_id)
        dest = root / dataset / "archives"
        dest.mkdir(parents=True, exist_ok=True)
        (root / dataset / "official_record.json").write_text(
            json.dumps(
                {
                    "record_id": record["id"],
                    "doi": record.get("doi"),
                    "version": record.get("metadata", {}).get("version"),
                    "publication_date": record.get("metadata", {}).get("publication_date"),
                    "title": record.get("metadata", {}).get("title"),
                    "license": record.get("metadata", {}).get("license"),
                    "files": record.get("files", []),
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(sync, resource, dest): resource
                for resource in record.get("files", [])
            }
            for future in as_completed(futures):
                resource = futures[future]
                try:
                    print(json.dumps(future.result(), sort_keys=True), flush=True)
                except Exception as exc:
                    failures.append((dataset, resource["key"], str(exc)))
                    print(
                        json.dumps(
                            {
                                "dataset": dataset,
                                "key": resource["key"],
                                "status": "failed",
                                "error": str(exc),
                            },
                            sort_keys=True,
                        ),
                        flush=True,
                    )
    print(json.dumps({"failures": failures, "count": len(failures)}), flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
