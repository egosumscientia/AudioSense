"""Adquisicion selectiva y verificable de datasets publicos.

No descarga el catalogo completo: cada llamada adquiere un unico recurso
explicito. La integridad se comprueba con SHA-256 cuando esta fijado y con el
MD5 oficial del repositorio en la primera adquisicion. El archivo se escribe
primero en un temporal y solo se promueve tras verificar la huella.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.request import urlopen

CHUNK_SIZE = 1024 * 1024
ALLOWED_SCHEMES = ("https://", "http://", "file://")


class AcquisitionError(RuntimeError):
    """Error de adquisicion o de uso del catalogo."""


class IntegrityError(AcquisitionError):
    """La huella calculada no coincide con la esperada."""


class DownloadTooLarge(AcquisitionError):
    """La descarga excede el limite explicito de bytes."""


def _hasher(algo: str):
    return hashlib.new(algo)


def file_hashes(path: Path, algos: tuple = ("sha256", "md5")) -> Dict[str, str]:
    """Calcula varias huellas en una sola lectura (archivos de varios GB)."""
    digests = {algo: _hasher(algo) for algo in algos}
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            for digest in digests.values():
                digest.update(chunk)
    return {algo: digest.hexdigest() for algo, digest in digests.items()}


def hash_file(path: Path, algo: str = "sha256") -> str:
    return file_hashes(path, (algo,))[algo]


def sha256_file(path: Path) -> str:
    return hash_file(path, "sha256")


def md5_file(path: Path) -> str:
    return hash_file(path, "md5")


def verify_file(
    path: Path,
    *,
    expected_sha256: Optional[str] = None,
    expected_md5: Optional[str] = None,
) -> Dict[str, Any]:
    """Verifica un archivo existente sin modificarlo."""
    path = Path(path)
    if not path.is_file():
        raise AcquisitionError(f"archivo inexistente: {path}")
    hashes = file_hashes(path)
    actual_sha = hashes["sha256"]
    actual_md5 = hashes["md5"]
    basis = []
    if expected_sha256:
        if not hmac.compare_digest(actual_sha, str(expected_sha256).lower()):
            raise IntegrityError(
                f"SHA-256 no coincide para {path.name}: "
                f"esperado {expected_sha256}, obtenido {actual_sha}"
            )
        basis.append("sha256")
    if expected_md5:
        if not hmac.compare_digest(actual_md5, str(expected_md5).lower()):
            raise IntegrityError(
                f"MD5 oficial no coincide para {path.name}: "
                f"esperado {expected_md5}, obtenido {actual_md5}"
            )
        basis.append("official_md5")
    if not basis:
        raise IntegrityError(
            f"sin huella esperada para {path.name}; fije SHA-256 o MD5 oficial"
        )
    return {
        "path": str(path),
        "sha256": actual_sha,
        "md5": actual_md5,
        "bytes": path.stat().st_size,
        "verified_by": basis,
    }


def _safe_filename(resource: Dict[str, Any]) -> str:
    filename = str(resource.get("filename") or "")
    if not filename or Path(filename).name != filename:
        raise AcquisitionError(f"filename inseguro o ausente: {filename!r}")
    return filename


def download_file(
    url: str,
    destination: Path,
    *,
    expected_sha256: Optional[str] = None,
    expected_md5: Optional[str] = None,
    max_bytes: Optional[int] = None,
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """Descarga un archivo a ``destination`` y lo verifica antes de promoverlo."""
    if not url.startswith(ALLOWED_SCHEMES):
        raise AcquisitionError(f"esquema de URL no permitido: {url}")
    if not expected_sha256 and not expected_md5:
        raise IntegrityError("se requiere SHA-256 o MD5 oficial para adquirir")
    if max_bytes is not None and max_bytes <= 0:
        raise AcquisitionError("max_bytes debe ser > 0")

    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(f"el destino ya existe: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)

    sha_digest = _hasher("sha256")
    md5_digest = _hasher("md5")
    total = 0
    temp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".part",
            delete=False,
        ) as temp:
            temp_path = Path(temp.name)
            with urlopen(url, timeout=timeout) as response:
                declared = response.headers.get("Content-Length")
                if declared and max_bytes is not None and int(declared) > max_bytes:
                    raise DownloadTooLarge(
                        f"tamano declarado {declared} excede max_bytes={max_bytes}"
                    )
                while True:
                    chunk = response.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    total += len(chunk)
                    if max_bytes is not None and total > max_bytes:
                        raise DownloadTooLarge(
                            f"descarga excede max_bytes={max_bytes}"
                        )
                    sha_digest.update(chunk)
                    md5_digest.update(chunk)
                    temp.write(chunk)

        actual_sha = sha_digest.hexdigest()
        actual_md5 = md5_digest.hexdigest()
        basis = []
        if expected_sha256:
            if not hmac.compare_digest(actual_sha, str(expected_sha256).lower()):
                raise IntegrityError(
                    f"SHA-256 no coincide para {destination.name}: "
                    f"esperado {expected_sha256}, obtenido {actual_sha}"
                )
            basis.append("sha256")
        if expected_md5:
            if not hmac.compare_digest(actual_md5, str(expected_md5).lower()):
                raise IntegrityError(
                    f"MD5 oficial no coincide para {destination.name}: "
                    f"esperado {expected_md5}, obtenido {actual_md5}"
                )
            basis.append("official_md5")

        os.replace(temp_path, destination)
        temp_path = None
        return {
            "path": str(destination),
            "sha256": actual_sha,
            "md5": actual_md5,
            "bytes": total,
            "verified_by": basis,
        }
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink()
            except FileNotFoundError:
                pass


def acquire_resource(
    resource: Dict[str, Any],
    destination_dir: Path,
    *,
    expected_sha256: Optional[str] = None,
    max_bytes: Optional[int] = None,
) -> Dict[str, Any]:
    """Adquiere un recurso catalogado de forma selectiva.

    Si el archivo ya existe se verifica y se conserva intacto. Un desajuste de
    integridad nunca sobrescribe el original.
    """
    filename = _safe_filename(resource)
    destination = Path(destination_dir) / filename
    expected_sha = expected_sha256 or resource.get("sha256")
    if not expected_sha:
        # Reutiliza la huella fijada tras una primera adquisicion verificada.
        expected_sha = read_sha256_sidecar(destination)
    expected_md5 = resource.get("official_md5")
    if not expected_sha and not expected_md5:
        raise IntegrityError(f"recurso sin huella de integridad: {resource.get('resource_id')}")
    if destination.exists():
        result = verify_file(
            destination,
            expected_sha256=expected_sha,
            expected_md5=expected_md5,
        )
        result["status"] = "already_present"
        result["resource_id"] = resource.get("resource_id")
        return result

    result = download_file(
        str(resource["url"]),
        destination,
        expected_sha256=expected_sha,
        expected_md5=expected_md5,
        max_bytes=max_bytes,
    )
    result["status"] = "downloaded"
    result["resource_id"] = resource.get("resource_id")
    return result


def write_sha256_sidecar(path: Path, digest: Optional[str] = None) -> Path:
    """Registra la huella SHA-256 junto al archivo, de forma atomica."""
    path = Path(path)
    digest = digest or sha256_file(path)
    sidecar = path.with_name(path.name + ".sha256")
    temp = sidecar.with_name(sidecar.name + ".tmp")
    temp.write_text(f"{digest}  {path.name}\n", encoding="ascii")
    os.replace(temp, sidecar)
    return sidecar


def read_sha256_sidecar(path: Path) -> Optional[str]:
    sidecar = Path(str(path) + ".sha256")
    if not sidecar.is_file():
        return None
    first = sidecar.read_text(encoding="ascii").split()
    return first[0].lower() if first else None
