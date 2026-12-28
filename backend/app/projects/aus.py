"""Contenedor nativo AudioSense (.aus) versionado, portable e integro.

Formato: archivo ZIP con manifest.json + manifest.sha256 y entradas JSON/JSONL
y PCM de capturas del propio proyecto. Nunca incluye credenciales, sesiones,
usuarios ni datos de otros proyectos. SHA-256 verifica integridad; no autentica
origen ni validez fisica (NIST FIPS 180-4, ficha autorizada).
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import secrets
import stat
import tempfile
import uuid
import zipfile
import zlib
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

import numpy as np
from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError

from app.industrial.domain import INDICATOR_SPECS, PROVENANCES
from app.industrial.repository import (
    assets_table,
    captures,
    project_members_table,
    projects_table,
    readings_table,
    reports_table,
    sensors_table,
    parse_timestamp,
)
from app.projects import service

FORMAT_ID = "audiosense-aus"
FORMAT_VERSION = 1
MEDIA_TYPE = "application/vnd.audiosense.aus+zip"
DEFAULT_MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
DEFAULT_MAX_UNCOMPRESSED_BYTES = 256 * 1024 * 1024
DEFAULT_MAX_SIGNAL_BYTES = 32 * 1024 * 1024
DEFAULT_MAX_RECORDS = 200_000
MAX_LINE_BYTES = 4 * 1024 * 1024
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
SAFE_PATH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
SIGNAL_PATH_RE = re.compile(r"^signals/([A-Za-z0-9][A-Za-z0-9._-]{0,95})\.pcm$")
READING_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
REPORT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SENSITIVE_KEYS = service.SENSITIVE_KEYS | {"signal_path"}
REPORT_ENVELOPE_KEYS = {
    "report_id", "created_at", "content_sha256", "reproducible_sha256",
    "reproducibility", "created_now",
}
MANIFEST_KEYS = {
    "format_id", "format_version", "created_at", "schema_version",
    "platform_version", "data_version", "source_project_id", "counts",
    "files", "signals", "excluded", "integrity", "not_a_signature",
}
PROJECT_JSON_KEYS = {
    "format_version", "name", "company", "plant", "description",
    "environment", "capture_scope", "assets", "sensors",
}
READING_KEYS = {
    "reading_id", "asset_id", "sensor_id", "recorded_at", "condition",
    "provenance", "signal_seed", "signal_sha256", "indicators",
    "acquisition_health", "metadata", "signal_mode",
}
SIGNAL_MODES = (
    "capture_pcm", "synthetic_reconstructible",
    "excluded_external", "excluded_unavailable",
)
CAPTURE_KEYS = {
    "reading_id", "session_key", "sequence", "header", "pcm_path",
    "pcm_sha256", "pcm_size", "pending",
}
REQUIRED_FILES = ("project.json", "readings.jsonl", "reports.jsonl", "captures.jsonl")
REPORT_REQUIRED_KEYS = {
    "schema_version", "platform_version", "data_version", "report_type",
    "title", "author", "scope", "provenance", "units", "metrics",
    "comparisons", "alarms", "sample_sufficiency", "evidence", "signals",
    "limitations", "scientific_sources", "model_version", "result_type",
    "not_a_diagnosis", "claim", "report_id", "created_at",
    "content_sha256", "reproducible_sha256", "reproducibility",
}
INT32_MAX = 2**31 - 1
ZIP_READ_ERRORS = (
    zipfile.BadZipFile, zlib.error, OSError, EOFError, RuntimeError,
    NotImplementedError, ValueError,
)


class AusFormatError(ValueError):
    """Archivo .aus incompleto, corrupto o incompatible."""


def _max_archive_bytes() -> int:
    return int(os.getenv("AUS_MAX_BYTES", DEFAULT_MAX_ARCHIVE_BYTES))


def _max_uncompressed_bytes() -> int:
    return int(os.getenv("AUS_MAX_UNCOMPRESSED_BYTES", DEFAULT_MAX_UNCOMPRESSED_BYTES))


def _max_signal_bytes() -> int:
    return int(os.getenv("AUS_MAX_SIGNAL_BYTES", DEFAULT_MAX_SIGNAL_BYTES))


def _max_records() -> int:
    return int(os.getenv("AUS_MAX_RECORDS", DEFAULT_MAX_RECORDS))


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _reject_constant(value: str):
    raise AusFormatError(f"valor numerico no permitido: {value}")


def _parse_json(text: str, *, label: str) -> Any:
    try:
        return json.loads(text, parse_constant=_reject_constant)
    except AusFormatError:
        raise
    except Exception as exc:
        raise AusFormatError(f"JSON invalido en {label}") from exc


def _check_finite(value: Any, *, label: str) -> None:
    if isinstance(value, dict):
        for item in value.values():
            _check_finite(item, label=label)
    elif isinstance(value, list):
        for item in value:
            _check_finite(item, label=label)
    elif isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise AusFormatError(f"numero no finito en {label}")


def _finite_number(value: Any, *, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AusFormatError(f"numero invalido en {label}")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise AusFormatError(f"numero invalido en {label}") from exc
    if not math.isfinite(number):
        raise AusFormatError(f"numero no finito en {label}")
    return number


def _validate_indicators(value: Any, *, label: str, nyquist_hz: float) -> None:
    if not isinstance(value, dict) or not value:
        raise AusFormatError(f"indicadores invalidos en {label}")
    for key, raw in value.items():
        if not isinstance(key, str) or key not in INDICATOR_SPECS:
            raise AusFormatError(f"indicador no declarado en {label}: {key!r}")
        number = _finite_number(raw, label=f"{label}.indicators.{key}")
        if key in {"rms_amplitude", "peak_amplitude", "crest_factor",
                   "dominant_hz", "centroid_hz", "envelope_cv"} and number < 0.0:
            raise AusFormatError(f"indicador fuera de dominio en {label}: {key}")
        if key in {"flatness", "zero_crossing_rate"} or key.startswith("band_rel_"):
            if not 0.0 <= number <= 1.0:
                raise AusFormatError(f"indicador fuera de dominio en {label}: {key}")
        if key in {"dominant_hz", "centroid_hz"}:
            if nyquist_hz <= 0.0 or number > nyquist_hz + 1e-9 * max(1.0, nyquist_hz):
                raise AusFormatError(f"frecuencia espectral supera Nyquist en {label}: {key}")


def _validate_capture_header(header: Any, *, label: str) -> Dict[str, Any]:
    if not isinstance(header, dict):
        raise AusFormatError(f"cabecera de captura invalida en {label}")
    if header.get("capture") is not True:
        raise AusFormatError(f"cabecera de captura invalida en {label}")
    samples = header.get("samples")
    if type(samples) is not int or samples <= 0:
        raise AusFormatError(f"muestras de captura invalidas en {label}")
    rate = _finite_number(header.get("sample_rate_hz"), label=f"{label}.sample_rate_hz")
    if rate <= 0.0:
        raise AusFormatError(f"frecuencia de muestreo invalida en {label}")
    session_key = header.get("session_key")
    if not isinstance(session_key, str) or not session_key or len(session_key) > 64:
        raise AusFormatError(f"session_key invalido en {label}")
    return {"samples": samples, "sample_rate_hz": rate, "session_key": session_key}


def _validate_report_structure(payload: Dict[str, Any], *, rid: str) -> None:
    missing = REPORT_REQUIRED_KEYS - set(payload)
    if missing:
        raise AusFormatError(
            f"informe {rid} incompleto: faltan {', '.join(sorted(missing))}"
        )
    scope = payload.get("scope")
    if not isinstance(scope, dict) or not isinstance(scope.get("asset_ids"), list) \
            or not isinstance(scope.get("conditions"), list) \
            or not isinstance(scope.get("metrics"), list) \
            or not isinstance(scope.get("sensors"), list):
        raise AusFormatError(f"alcance invalido en informe {rid}")
    evidence = payload.get("evidence")
    if not isinstance(evidence, dict) or not isinstance(evidence.get("reading_ids"), list) \
            or not isinstance(evidence.get("signal_sha256_digest"), str):
        raise AusFormatError(f"evidencia invalida en informe {rid}")
    signals = payload.get("signals")
    if not isinstance(signals, list):
        raise AusFormatError(f"senales invalidas en informe {rid}")
    for item in signals:
        if not isinstance(item, dict):
            raise AusFormatError(f"senal invalida en informe {rid}")
        waveform = item.get("waveform")
        spectrum = item.get("spectrum")
        if not isinstance(waveform, dict) or not isinstance(spectrum, dict):
            raise AusFormatError(f"senal incompleta en informe {rid}")
        for block, field in ((waveform, "amplitude"), (spectrum, "amplitude")):
            values = block.get(field)
            if not isinstance(values, list):
                raise AusFormatError(f"serie invalida en informe {rid}")
            for number in values:
                _finite_number(number, label=f"informe {rid}.signal.{field}")
        peak = spectrum.get("peak_hz")
        if peak is not None:
            _finite_number(peak, label=f"informe {rid}.signal.peak_hz")
    try:
        from app.industrial.export import report_to_csv
        from app.industrial.reports import report_text_lines
        report_to_csv(payload)
        report_text_lines(payload)
    except AusFormatError:
        raise
    except Exception as exc:
        raise AusFormatError(f"estructura de informe invalida en {rid}") from exc


def _contains_sensitive(value: Any) -> Optional[str]:
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).lower() in SENSITIVE_KEYS:
                return str(key)
            found = _contains_sensitive(item)
            if found:
                return found
    elif isinstance(value, list):
        for item in value:
            found = _contains_sensitive(item)
            if found:
                return found
    return None


def _sanitize_metadata(value: Any) -> Any:
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if str(key).lower() in SENSITIVE_KEYS or key == "signal_path":
                continue
            result[key] = _sanitize_metadata(item)
        return result
    if isinstance(value, list):
        return [_sanitize_metadata(item) for item in value]
    return value


def _report_content_sha(payload: Dict[str, Any]) -> str:
    content = {k: v for k, v in payload.items() if k not in REPORT_ENVELOPE_KEYS}
    return _sha256_hex(canonical(content))


def _safe_path(path: Any) -> str:
    if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path or "\x00" in path:
        raise AusFormatError("ruta no permitida en el archivo .aus")
    if not SAFE_PATH_RE.fullmatch(path) or ".." in path.split("/") or "//" in path:
        raise AusFormatError(f"ruta no permitida en el archivo .aus: {path}")
    if path in ("project.json", "readings.jsonl", "reports.jsonl", "captures.jsonl"):
        return path
    if SIGNAL_PATH_RE.fullmatch(path):
        return path
    raise AusFormatError(f"entrada no permitida en el archivo .aus: {path}")


class _HashingEntry:
    def __init__(self, target):
        self.target = target
        self.hash = hashlib.sha256()
        self.size = 0

    def write(self, data: bytes) -> int:
        self.hash.update(data)
        self.size += len(data)
        return self.target.write(data)

    def write_text(self, text: str) -> int:
        return self.write(text.encode("utf-8"))


def export_project_aus(engine, user: Optional[dict], project_id: str):
    """Genera una instantanea consistente en un fichero temporal (memoria acotada)."""
    service.require_global(user, "read")
    temp = tempfile.TemporaryFile()
    try:
        conn = engine.connect()
        if conn.dialect.name == "postgresql":
            conn = conn.execution_options(isolation_level="REPEATABLE READ")
        with conn.begin():
            row, _role = service.require_project_access(conn, user, project_id)
            pid = project_id
            assets = [service.clean_row(r) for r in conn.execute(
                select(assets_table).where(assets_table.c.project_id == pid)
                .order_by(assets_table.c.asset_id)
            ).mappings().all()]
            sensors = [service.clean_row(r) for r in conn.execute(
                select(sensors_table).where(sensors_table.c.project_id == pid)
                .order_by(sensors_table.c.sensor_id)
            ).mappings().all()]
            if len(assets) > _max_records() or len(sensors) > _max_records():
                raise AusFormatError("demasiados activos o sensores para el formato")
            scope = json.loads(row["capture_scope"]) if row["capture_scope"] else None
            project_doc = {
                "format_version": FORMAT_VERSION,
                "name": row["name"],
                "company": row["company"],
                "plant": row["plant"],
                "description": row["description"],
                "environment": row["environment"],
                "capture_scope": scope,
                "assets": assets,
                "sensors": sensors,
            }
            # Metadatos de capturas + verificacion de PCM antes de escribir.
            capture_rows = conn.execute(
                select(
                    captures.c.reading_id, captures.c.session_key, captures.c.sequence,
                    captures.c.header, captures.c.pending,
                ).where(captures.c.project_id == pid).order_by(captures.c.reading_id)
            ).mappings().all()
            if len(capture_rows) > _max_records():
                raise AusFormatError("demasiadas capturas para el formato")
            capture_records: List[Dict[str, Any]] = []
            for cap in capture_rows:
                pcm = conn.execute(
                    select(captures.c.pcm).where(
                        captures.c.project_id == pid,
                        captures.c.reading_id == cap["reading_id"],
                    )
                ).scalar_one()
                pcm_sha = _sha256_hex(pcm)
                pcm_size = len(pcm)
                if pcm_size > _max_signal_bytes():
                    raise AusFormatError("senal de captura supera el limite permitido")
                header = json.loads(cap["header"])
                if _contains_sensitive(header):
                    raise AusFormatError("metadatos de captura contienen campos sensibles")
                capture_records.append({
                    "reading_id": cap["reading_id"],
                    "session_key": cap["session_key"],
                    "sequence": int(cap["sequence"]),
                    "header": header,
                    "pcm_path": f"signals/{cap['reading_id']}.pcm",
                    "pcm_sha256": pcm_sha,
                    "pcm_size": pcm_size,
                    "pending": bool(cap["pending"]),
                })
            capture_ids = {item["reading_id"] for item in capture_records}

            zf = zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED, allowZip64=True)
            files: List[Dict[str, Any]] = []
            try:
                def write_entry(path: str, kind: str, writer) -> None:
                    with zf.open(path, "w") as raw:
                        entry = _HashingEntry(raw)
                        writer(entry)
                    files.append({
                        "path": path, "kind": kind,
                        "sha256": entry.hash.hexdigest(), "size": entry.size,
                    })

                write_entry("project.json", "project_metadata",
                            lambda e: e.write(canonical(project_doc) + b"\n"))

                signal_counts = {
                    "capture_pcm": 0,
                    "synthetic_reconstructible": 0,
                    "excluded_external": 0,
                    "excluded_unavailable": 0,
                }
                seen_captures = set()
                reading_count = 0
                reading_stmt = (
                    select(readings_table)
                    .where(readings_table.c.project_id == pid)
                    .order_by(readings_table.c.reading_id)
                    .execution_options(yield_per=100)
                )
                reading_result = conn.execute(reading_stmt).mappings()

                def write_readings(entry: _HashingEntry) -> None:
                    nonlocal reading_count
                    for rec in reading_result:
                        if reading_count >= _max_records():
                            raise AusFormatError("demasiadas lecturas para el formato")
                        reading_count += 1
                        if not READING_ID_RE.fullmatch(rec["reading_id"]):
                            raise AusFormatError("reading_id invalido en la exportacion")
                        metadata = json.loads(rec["metadata"])
                        indicators = json.loads(rec["indicators"])
                        health = json.loads(rec["acquisition_health"])
                        sanitized = _sanitize_metadata(metadata)
                        if rec["reading_id"] in capture_ids:
                            mode = "capture_pcm"
                            seen_captures.add(rec["reading_id"])
                        elif metadata.get("signal_path") or metadata.get("data_class") == "reference_recording":
                            mode = "excluded_external"
                        elif rec["provenance"] == "synthetic" and metadata.get("scenario_id"):
                            mode = "synthetic_reconstructible"
                        else:
                            mode = "excluded_unavailable"
                        signal_counts[mode] += 1
                        doc = {
                            "reading_id": rec["reading_id"],
                            "asset_id": rec["asset_id"],
                            "sensor_id": rec["sensor_id"],
                            "recorded_at": rec["recorded_at"],
                            "condition": rec["condition"],
                            "provenance": rec["provenance"],
                            "signal_seed": int(rec["signal_seed"]),
                            "signal_sha256": rec["signal_sha256"],
                            "indicators": indicators,
                            "acquisition_health": health,
                            "metadata": sanitized,
                            "signal_mode": mode,
                        }
                        entry.write(canonical(doc) + b"\n")
                    if capture_ids - seen_captures:
                        raise AusFormatError("captura sin lectura asociada en el proyecto")

                write_entry("readings.jsonl", "readings", write_readings)

                report_count = 0

                def write_reports(entry: _HashingEntry) -> None:
                    nonlocal report_count
                    report_rows = conn.execute(
                        select(reports_table).where(reports_table.c.project_id == pid)
                        .order_by(reports_table.c.report_id)
                    ).mappings().all()
                    report_count = len(report_rows)
                    if report_count > _max_records():
                        raise AusFormatError("demasiados informes para el formato")
                    for rep in report_rows:
                        payload = json.loads(rep["payload"])
                        if payload.get("report_id") != rep["report_id"]:
                            raise AusFormatError("identificador de informe inconsistente")
                        if payload.get("content_sha256") != rep["content_sha256"]:
                            raise AusFormatError("hash de informe inconsistente")
                        if _report_content_sha(payload) != rep["content_sha256"]:
                            raise AusFormatError("contenido de informe no coincide con su SHA-256")
                        entry.write(canonical(payload) + b"\n")

                write_entry("reports.jsonl", "reports", write_reports)

                def write_captures(entry: _HashingEntry) -> None:
                    for cap in capture_records:
                        entry.write(canonical(cap) + b"\n")

                write_entry("captures.jsonl", "captures", write_captures)

                for cap in capture_records:
                    pcm = conn.execute(
                        select(captures.c.pcm).where(
                            captures.c.project_id == pid,
                            captures.c.reading_id == cap["reading_id"],
                        )
                    ).scalar_one()
                    if _sha256_hex(pcm) != cap["pcm_sha256"] or len(pcm) != cap["pcm_size"]:
                        raise AusFormatError("captura inconsistente durante la exportacion")
                    write_entry(cap["pcm_path"], "capture_signal", lambda e, data=pcm: e.write(data))

                files.sort(key=lambda item: item["path"])
                manifest = {
                    "format_id": FORMAT_ID,
                    "format_version": FORMAT_VERSION,
                    "created_at": service.now_iso(),
                    "schema_version": "f10.1",
                    "platform_version": "1.0.0",
                    "data_version": "f10-fixtures-v1",
                    "source_project_id": pid,
                    "counts": {
                        "assets": len(assets),
                        "sensors": len(sensors),
                        "readings": reading_count,
                        "reports": report_count,
                        "captures": len(capture_records),
                    },
                    "files": files,
                    "signals": signal_counts,
                    "excluded": [
                        "credentials", "secrets", "sessions", "auth_users",
                        "other_projects", "external_reference_recordings_not_authorized",
                    ],
                    "integrity": "SHA-256 por entrada y del manifiesto (NIST FIPS 180-4)",
                    "not_a_signature": True,
                }
                manifest_bytes = canonical(manifest) + b"\n"
                with zf.open("manifest.json", "w") as raw:
                    raw.write(manifest_bytes)
                with zf.open("manifest.sha256", "w") as raw:
                    raw.write((_sha256_hex(manifest_bytes) + "\n").encode("ascii"))
            finally:
                zf.close()
        temp.seek(0, os.SEEK_END)
        archive_size = temp.tell()
        if archive_size <= 0:
            raise AusFormatError("exportacion .aus vacia")
        if archive_size > _max_archive_bytes():
            raise AusFormatError("exportacion .aus supera el tamano maximo permitido")
        temp.seek(0)
        try:
            zcheck = zipfile.ZipFile(temp, "r")
        except zipfile.BadZipFile as exc:
            raise AusFormatError("exportacion .aus generada invalida") from exc
        try:
            checked = _validate_archive(zcheck)
            _validate_contents(zcheck, checked)
        except AusFormatError as exc:
            raise AusFormatError(
                "exportacion rechazada: el archivo generado no cumple las condiciones de aceptacion de importacion: "
                + str(exc)
            ) from exc
        finally:
            zcheck.close()
        temp.seek(0)
        return temp
    except BaseException as exc:
        temp.close()
        if isinstance(exc, (ValueError, TypeError)) and not isinstance(exc, AusFormatError):
            raise AusFormatError(f"exportacion rechazada: {exc}") from exc
        raise


def _read_zip_entry(zf: zipfile.ZipFile, info: zipfile.ZipInfo, *, limit: int) -> bytes:
    if info.file_size > limit:
        raise AusFormatError("entrada demasiado grande en el archivo .aus")
    try:
        with zf.open(info) as stream:
            data = stream.read(limit + 1)
    except AusFormatError:
        raise
    except ZIP_READ_ERRORS as exc:
        raise AusFormatError(f"entrada corrupta o ilegible en el archivo .aus: {info.filename}") from exc
    if len(data) != info.file_size or len(data) > limit:
        raise AusFormatError("tamano inconsistente en entrada del archivo .aus")
    return data


def _verify_entry(zf: zipfile.ZipFile, info: zipfile.ZipInfo, expected_sha: str, expected_size: int, *, limit: int) -> None:
    if info.file_size != expected_size or expected_size > limit:
        raise AusFormatError(f"tamano inconsistente en {info.filename}")
    digest = hashlib.sha256()
    total = 0
    try:
        with zf.open(info) as stream:
            while True:
                chunk = stream.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > expected_size or total > limit:
                    raise AusFormatError(f"tamano excedido en {info.filename}")
                digest.update(chunk)
    except AusFormatError:
        raise
    except ZIP_READ_ERRORS as exc:
        raise AusFormatError(f"entrada corrupta o ilegible en {info.filename}") from exc
    if total != expected_size:
        raise AusFormatError(f"entrada incompleta: {info.filename}")
    if digest.hexdigest() != expected_sha:
        raise AusFormatError(f"corrupcion SHA-256 en {info.filename}")


def _iter_jsonl(zf: zipfile.ZipFile, info: zipfile.ZipInfo, *, label: str) -> Iterator[Dict[str, Any]]:
    count = 0
    try:
        with zf.open(info) as stream:
            buffer = b""
            while True:
                chunk = stream.read(65536)
                if not chunk:
                    break
                buffer += chunk
                if len(buffer) > MAX_LINE_BYTES and b"\n" not in buffer:
                    raise AusFormatError(f"linea demasiado grande en {label}")
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if not line.strip():
                        continue
                    if len(line) > MAX_LINE_BYTES:
                        raise AusFormatError(f"linea demasiado grande en {label}")
                    count += 1
                    if count > _max_records():
                        raise AusFormatError(f"demasiados registros en {label}")
                    try:
                        text = line.decode("utf-8")
                    except UnicodeDecodeError as exc:
                        raise AusFormatError(f"UTF-8 invalido en {label}") from exc
                    item = _parse_json(text, label=label)
                    if not isinstance(item, dict):
                        raise AusFormatError(f"registro no objeto en {label}")
                    yield item
            if buffer.strip():
                if len(buffer) > MAX_LINE_BYTES:
                    raise AusFormatError(f"linea demasiado grande en {label}")
                count += 1
                if count > _max_records():
                    raise AusFormatError(f"demasiados registros en {label}")
                try:
                    text = buffer.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise AusFormatError(f"UTF-8 invalido en {label}") from exc
                item = _parse_json(text, label=label)
                if not isinstance(item, dict):
                    raise AusFormatError(f"registro no objeto en {label}")
                yield item
    except AusFormatError:
        raise
    except ZIP_READ_ERRORS as exc:
        raise AusFormatError(f"entrada corrupta o ilegible en {label}") from exc


def _validate_archive(zf: zipfile.ZipFile) -> Dict[str, Any]:
    infos = zf.infolist()
    names = [info.filename for info in infos]
    if len(set(names)) != len(names):
        raise AusFormatError("entradas duplicadas en el archivo .aus")
    if len(infos) > 10000:
        raise AusFormatError("demasiadas entradas en el archivo .aus")
    info_by_name: Dict[str, zipfile.ZipInfo] = {}
    for info in infos:
        name = info.filename
        if info.flag_bits & 0x1:
            raise AusFormatError("archivo .aus cifrado no admitido")
        mode = info.external_attr >> 16
        if mode and stat.S_ISLNK(mode):
            raise AusFormatError("enlaces simbolicos no permitidos en .aus")
        if name.endswith("/"):
            raise AusFormatError("entradas de directorio no permitidas en .aus")
        if name not in ("manifest.json", "manifest.sha256"):
            _safe_path(name)
        info_by_name[name] = info
    for required in ("manifest.json", "manifest.sha256", *REQUIRED_FILES):
        if required not in info_by_name:
            raise AusFormatError(f"archivo .aus incompleto: falta {required}")
    manifest_bytes = _read_zip_entry(zf, info_by_name["manifest.json"], limit=16 * 1024 * 1024)
    manifest_sha_text = _read_zip_entry(zf, info_by_name["manifest.sha256"], limit=256)
    try:
        manifest_sha = manifest_sha_text.decode("ascii").strip()
    except UnicodeDecodeError as exc:
        raise AusFormatError("manifest.sha256 corrupto") from exc
    if not SHA_RE.fullmatch(manifest_sha):
        raise AusFormatError("manifest.sha256 invalido")
    if _sha256_hex(manifest_bytes) != manifest_sha:
        raise AusFormatError("manifiesto corrupto: SHA-256 no coincide")
    manifest = _parse_json(manifest_bytes.decode("utf-8"), label="manifest.json")
    if not isinstance(manifest, dict):
        raise AusFormatError("manifiesto invalido")
    extra_manifest = set(manifest) - MANIFEST_KEYS
    if extra_manifest:
        raise AusFormatError("manifiesto con campos no permitidos")
    missing_manifest = MANIFEST_KEYS - set(manifest)
    if missing_manifest:
        raise AusFormatError(
            "manifiesto incompleto: faltan " + ", ".join(sorted(missing_manifest))
        )
    if manifest.get("format_id") != FORMAT_ID:
        raise AusFormatError("formato no reconocido (format_id incompatible)")
    version = manifest.get("format_version")
    if type(version) is not int or version != FORMAT_VERSION:
        raise AusFormatError(
            f"version de formato incompatible: {manifest.get('format_version')!r}"
        )
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise AusFormatError("manifiesto sin lista de archivos")
    file_entries: Dict[str, Dict[str, Any]] = {}
    total_size = 0
    max_uncompressed = _max_uncompressed_bytes()
    for item in files:
        if not isinstance(item, dict):
            raise AusFormatError("entrada de manifiesto invalida")
        if set(item) != {"path", "kind", "sha256", "size"}:
            raise AusFormatError("entrada de manifiesto con campos invalidos")
        path = _safe_path(item["path"])
        if path in file_entries:
            raise AusFormatError(f"ruta duplicada en manifiesto: {path}")
        sha = item["sha256"]
        size = item["size"]
        if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
            raise AusFormatError(f"SHA-256 invalido para {path}")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise AusFormatError(f"tamano invalido para {path}")
        kind = item["kind"]
        if kind not in ("project_metadata", "readings", "reports", "captures", "capture_signal"):
            raise AusFormatError(f"tipo de entrada no permitido: {kind}")
        if path == "project.json" and kind != "project_metadata":
            raise AusFormatError("tipo inconsistente para project.json")
        if path == "readings.jsonl" and kind != "readings":
            raise AusFormatError("tipo inconsistente para readings.jsonl")
        if path == "reports.jsonl" and kind != "reports":
            raise AusFormatError("tipo inconsistente para reports.jsonl")
        if path == "captures.jsonl" and kind != "captures":
            raise AusFormatError("tipo inconsistente para captures.jsonl")
        if path.startswith("signals/") and kind != "capture_signal":
            raise AusFormatError("tipo inconsistente para senal")
        if size > _max_signal_bytes() and path.startswith("signals/"):
            raise AusFormatError(f"senal demasiado grande: {path}")
        total_size += size
        if total_size > max_uncompressed:
            raise AusFormatError("contenido descomprimido supera el limite permitido")
        file_entries[path] = item
    for required in REQUIRED_FILES:
        if required not in file_entries:
            raise AusFormatError(f"archivo .aus incompleto: manifiesto sin {required}")
    expected_names = set(file_entries) | {"manifest.json", "manifest.sha256"}
    actual_names = set(info_by_name)
    if actual_names != expected_names:
        missing = sorted(expected_names - actual_names)
        extra = sorted(actual_names - expected_names)
        if missing:
            raise AusFormatError(f"archivo .aus incompleto: faltan {', '.join(missing)}")
        raise AusFormatError(f"archivo .aus con entradas no declaradas: {', '.join(extra)}")
    for path, item in file_entries.items():
        limit = _max_signal_bytes() if path.startswith("signals/") else max(_max_uncompressed_bytes(), 1)
        _verify_entry(zf, info_by_name[path], item["sha256"], item["size"], limit=limit)
    return {
        "manifest": manifest,
        "files": file_entries,
        "info_by_name": info_by_name,
    }


def _validate_contents(zf: zipfile.ZipFile, archive: Dict[str, Any]) -> Dict[str, Any]:
    """Controles estructurales e integridad compartidos por importacion y exportacion."""
    manifest = archive["manifest"]
    files = archive["files"]
    infos = archive["info_by_name"]

    project_doc = _parse_json(
        _read_zip_entry(zf, infos["project.json"], limit=4 * 1024 * 1024).decode("utf-8"),
        label="project.json",
    )
    if not isinstance(project_doc, dict):
        raise AusFormatError("project.json invalido")
    extra = set(project_doc) - PROJECT_JSON_KEYS
    if extra:
        raise AusFormatError(f"project.json con campos no permitidos: {', '.join(sorted(extra))}")
    project_version = project_doc.get("format_version")
    if type(project_version) is not int or project_version != FORMAT_VERSION:
        raise AusFormatError("project.json con version incompatible")
    missing = PROJECT_JSON_KEYS - set(project_doc)
    if missing:
        raise AusFormatError(f"project.json incompleto: faltan {', '.join(sorted(missing))}")
    if _contains_sensitive(project_doc):
        raise AusFormatError("project.json contiene campos sensibles no permitidos")
    meta_payload = {
        "name": project_doc["name"],
        "company": project_doc["company"],
        "plant": project_doc["plant"],
        "description": project_doc["description"],
        "environment": project_doc["environment"],
        "capture_scope": project_doc["capture_scope"],
    }
    try:
        metadata_clean = service.validate_project_metadata(meta_payload)
        raw_assets = project_doc["assets"]
        raw_sensors = project_doc["sensors"]
        if not isinstance(raw_assets, list) or not isinstance(raw_sensors, list):
            raise AusFormatError("assets y sensors deben ser listas")
        validated_assets = [service.validate_asset(item) for item in raw_assets]
        asset_ids = [item["asset_id"] for item in validated_assets]
        if len(set(asset_ids)) != len(asset_ids):
            raise AusFormatError("asset_id duplicado en project.json")
        validated_sensors = [
            service.validate_sensor(item, asset_ids=asset_ids) for item in raw_sensors
        ]
    except service.ProjectValidationError as exc:
        raise AusFormatError(str(exc)) from exc
    if metadata_clean.get("capture_scope") is not None and metadata_clean["environment"] != "physical_acquisition":
        raise AusFormatError("capture_scope solo se admite en entorno physical_acquisition")
    sensor_ids = [item["sensor_id"] for item in validated_sensors]
    if len(set(sensor_ids)) != len(sensor_ids):
        raise AusFormatError("sensor_id duplicado en project.json")
    sensor_owner = {item["sensor_id"]: item["asset_id"] for item in validated_sensors}
    sensor_nyquist = {
        item["sensor_id"]: float(item["sample_rate_hz"]) / 2.0
        for item in validated_sensors
    }
    asset_id_set = set(asset_ids)

    # Validacion de lecturas
    readings_seen: Dict[str, Dict[str, Any]] = {}
    for rec in _iter_jsonl(zf, infos["readings.jsonl"], label="readings.jsonl"):
        if set(rec) != READING_KEYS:
            raise AusFormatError("lectura con campos no permitidos o faltantes")
        rid = rec["reading_id"]
        if not isinstance(rid, str) or not READING_ID_RE.fullmatch(rid):
            raise AusFormatError("reading_id invalido")
        if rid in readings_seen:
            raise AusFormatError(f"reading_id duplicado: {rid}")
        asset_ref = rec["asset_id"]
        sensor_ref = rec["sensor_id"]
        if not isinstance(asset_ref, str) or asset_ref not in asset_id_set:
            raise AusFormatError(f"lectura {rid} referencia activo inexistente")
        if not isinstance(sensor_ref, str) or sensor_ref not in sensor_owner:
            raise AusFormatError(f"lectura {rid} referencia sensor inexistente")
        if sensor_owner[sensor_ref] != asset_ref:
            raise AusFormatError(f"lectura {rid} con sensor ajeno al activo")
        try:
            parse_timestamp(rec["recorded_at"])
        except (TypeError, ValueError) as exc:
            raise AusFormatError(f"fecha invalida en lectura {rid}") from exc
        if (
            not isinstance(rec["condition"], str)
            or not rec["condition"]
            or len(rec["condition"]) > 32
        ):
            raise AusFormatError(f"condicion invalida en lectura {rid}")
        if rec["provenance"] not in PROVENANCES:
            raise AusFormatError(f"procedencia invalida en lectura {rid}")
        seed = rec["signal_seed"]
        if type(seed) is not int or seed < 0 or seed > INT32_MAX:
            raise AusFormatError(f"semilla invalida en lectura {rid}")
        if not isinstance(rec["signal_sha256"], str) or not SHA_RE.fullmatch(rec["signal_sha256"]):
            raise AusFormatError(f"SHA-256 de senal invalido en lectura {rid}")
        for field in ("indicators", "acquisition_health", "metadata"):
            if not isinstance(rec[field], dict):
                raise AusFormatError(f"{field} invalido en lectura {rid}")
            _check_finite(rec[field], label=f"lectura {rid}.{field}")
            if _contains_sensitive(rec[field]):
                raise AusFormatError(f"campos sensibles no permitidos en lectura {rid}")
        _validate_indicators(
            rec["indicators"], label=f"lectura {rid}",
            nyquist_hz=sensor_nyquist.get(sensor_ref, 0.0),
        )
        if rec.get("signal_mode") not in SIGNAL_MODES:
            raise AusFormatError(f"signal_mode invalido en lectura {rid}")
        readings_seen[rid] = rec
        if len(readings_seen) > _max_records():
            raise AusFormatError("demasiadas lecturas en el archivo .aus")

    # Capturas y senales
    capture_entries: List[Dict[str, Any]] = []
    capture_ids = set()
    referenced_signal_paths = set()
    for cap in _iter_jsonl(zf, infos["captures.jsonl"], label="captures.jsonl"):
        if set(cap) != CAPTURE_KEYS:
            raise AusFormatError("captura con campos no permitidos o faltantes")
        rid = cap["reading_id"]
        if not isinstance(rid, str) or rid not in readings_seen:
            raise AusFormatError(f"captura referencia lectura inexistente: {rid}")
        if rid in capture_ids:
            raise AusFormatError(f"captura duplicada para lectura {rid}")
        if not isinstance(cap["session_key"], str) or not cap["session_key"] or len(cap["session_key"]) > 64:
            raise AusFormatError(f"session_key invalido en captura {rid}")
        seq = cap["sequence"]
        if type(seq) is not int or seq < 0 or seq > INT32_MAX:
            raise AusFormatError(f"secuencia invalida en captura {rid}")
        if not isinstance(cap["header"], dict) or _contains_sensitive(cap["header"]):
            raise AusFormatError(f"cabecera de captura invalida en {rid}")
        cap_header = _validate_capture_header(cap["header"], label=f"captura {rid}")
        if cap_header["session_key"] != cap["session_key"]:
            raise AusFormatError(f"session_key incoherente en captura {rid}")
        reading_meta = readings_seen[rid]["metadata"]
        if not isinstance(reading_meta, dict) or _contains_sensitive(reading_meta):
            raise AusFormatError(f"metadatos de captura invalidos en {rid}")
        meta_header = _validate_capture_header(reading_meta, label=f"lectura {rid}")
        if (
            meta_header["samples"] != cap_header["samples"]
            or meta_header["sample_rate_hz"] != cap_header["sample_rate_hz"]
            or meta_header["session_key"] != cap_header["session_key"]
        ):
            raise AusFormatError(f"metadatos de captura incoherentes en {rid}")
        expected_path = f"signals/{rid}.pcm"
        if not isinstance(cap["pcm_path"], str) or cap["pcm_path"] != expected_path or expected_path not in files:
            raise AusFormatError(f"ruta de senal invalida en captura {rid}")
        if cap["pcm_path"] in referenced_signal_paths:
            raise AusFormatError(f"senal duplicada: {cap['pcm_path']}")
        referenced_signal_paths.add(cap["pcm_path"])
        entry = files[expected_path]
        if cap["pcm_sha256"] != entry["sha256"] or cap["pcm_size"] != entry["size"]:
            raise AusFormatError(f"senal de captura no coincide con el manifiesto: {rid}")
        if cap["pcm_sha256"] != readings_seen[rid]["signal_sha256"]:
            raise AusFormatError(f"senal de captura no coincide con la lectura {rid}")
        if cap["pcm_size"] > _max_signal_bytes():
            raise AusFormatError(f"senal de captura demasiado grande: {rid}")
        if cap["pcm_size"] != meta_header["samples"] * 8:
            raise AusFormatError(f"tamano PCM incompatible con muestras en captura {rid}")
        if not isinstance(cap["pending"], bool):
            raise AusFormatError(f"estado pending invalido en captura {rid}")
        try:
            pcm_raw = _read_zip_entry(zf, infos[expected_path], limit=_max_signal_bytes())
            pcm_values = np.frombuffer(pcm_raw, dtype="<f8")
        except AusFormatError:
            raise
        except (TypeError, ValueError) as exc:
            raise AusFormatError(f"PCM invalido en captura {rid}") from exc
        if pcm_values.size != meta_header["samples"] or not np.all(np.isfinite(pcm_values)):
            raise AusFormatError(f"PCM no finito o inconsistente en captura {rid}")
        capture_ids.add(rid)
        capture_entries.append(cap)
    manifest_signal_paths = {
        path for path, item in files.items() if item["kind"] == "capture_signal"
    }
    if manifest_signal_paths != referenced_signal_paths:
        raise AusFormatError("el archivo .aus contiene senales no referenciadas o faltantes")

    # Informes
    reports_seen: List[Dict[str, Any]] = []
    report_ids = set()
    report_hashes = set()
    for payload in _iter_jsonl(zf, infos["reports.jsonl"], label="reports.jsonl"):
        if _contains_sensitive(payload):
            raise AusFormatError("informe con campos sensibles no permitidos")
        rid = payload.get("report_id")
        sha = payload.get("content_sha256")
        if not isinstance(rid, str) or not REPORT_ID_RE.fullmatch(rid):
            raise AusFormatError("report_id invalido")
        if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
            raise AusFormatError("content_sha256 invalido en informe")
        if rid in report_ids:
            raise AusFormatError(f"report_id duplicado: {rid}")
        if sha in report_hashes:
            raise AusFormatError(f"content_sha256 duplicado en informes: {sha}")
        if payload.get("reproducible_sha256") not in (None, sha):
            raise AusFormatError("reproducible_sha256 inconsistente")
        _check_finite(payload, label=f"informe {rid}")
        try:
            if _report_content_sha(payload) != sha:
                raise AusFormatError(f"informe {rid} no coincide con su SHA-256")
        except (TypeError, ValueError) as exc:
            if isinstance(exc, AusFormatError):
                raise
            raise AusFormatError(f"informe {rid} no serializable") from exc
        if not isinstance(payload.get("created_at"), str):
            raise AusFormatError(f"created_at invalido en informe {rid}")
        _validate_report_structure(payload, rid=rid)
        scope = payload["scope"]
        for aid in scope["asset_ids"]:
            if not isinstance(aid, str):
                raise AusFormatError(f"informe {rid} referencia activo invalida")
            if aid not in asset_id_set:
                raise AusFormatError(f"informe {rid} referencia activo inexistente")
        for sid in scope["sensors"]:
            if not isinstance(sid, str):
                raise AusFormatError(f"informe {rid} referencia sensor invalida")
            if sid not in sensor_owner:
                raise AusFormatError(f"informe {rid} referencia sensor inexistente")
        for reading_id in payload["evidence"]["reading_ids"]:
            if not isinstance(reading_id, str):
                raise AusFormatError(f"informe {rid} referencia lectura invalida")
            if reading_id not in readings_seen:
                raise AusFormatError(f"informe {rid} referencia lectura inexistente")
        report_ids.add(rid)
        report_hashes.add(sha)
        reports_seen.append(payload)

    # Verificar conteos y clasificacion de senales del manifiesto
    counts = manifest.get("counts")
    if not isinstance(counts, dict) or set(counts) != {
        "assets", "sensors", "readings", "reports", "captures",
    }:
        raise AusFormatError("conteos del manifiesto invalidos")
    if any(type(value) is not int or value < 0 for value in counts.values()):
        raise AusFormatError("conteos del manifiesto invalidos")
    expected_counts = {
        "assets": len(validated_assets),
        "sensors": len(validated_sensors),
        "readings": len(readings_seen),
        "reports": len(reports_seen),
        "captures": len(capture_entries),
    }
    if any(counts.get(k) != v for k, v in expected_counts.items()):
        raise AusFormatError("archivo .aus incompleto: conteos no coinciden con el contenido")
    signal_manifest = manifest.get("signals")
    if not isinstance(signal_manifest, dict) or set(signal_manifest) != {
        "capture_pcm", "synthetic_reconstructible",
        "excluded_external", "excluded_unavailable",
    }:
        raise AusFormatError("resumen de senales del manifiesto invalido")
    if any(type(value) is not int or value < 0 for value in signal_manifest.values()):
        raise AusFormatError("resumen de senales del manifiesto invalido")
    computed_signals = {
        "capture_pcm": 0,
        "synthetic_reconstructible": 0,
        "excluded_external": 0,
        "excluded_unavailable": 0,
    }
    for rid, rec in readings_seen.items():
        mode = rec["signal_mode"]
        if mode == "capture_pcm" and rid not in capture_ids:
            raise AusFormatError(f"lectura {rid} declara captura PCM inexistente")
        if mode != "capture_pcm" and rid in capture_ids:
            raise AusFormatError(f"captura {rid} sin modo capture_pcm")
        computed_signals[mode] += 1
    if computed_signals != signal_manifest:
        raise AusFormatError("resumen de senales no coincide con el contenido")
    return {
        "metadata_clean": metadata_clean,
        "validated_assets": validated_assets,
        "validated_sensors": validated_sensors,
    }


def import_project_aus(engine, user: Optional[dict], fileobj) -> Dict[str, Any]:
    """Valida de forma atomica y crea un proyecto nuevo a partir de un .aus."""
    service.require_global(user, "write")
    uid = int(user["user_id"])
    if fileobj is None:
        raise AusFormatError("archivo .aus ausente")
    try:
        fileobj.seek(0, os.SEEK_END)
        size = fileobj.tell()
        fileobj.seek(0)
    except Exception as exc:
        raise AusFormatError("archivo .aus no legible") from exc
    if size <= 0:
        raise AusFormatError("archivo .aus vacio")
    if size > _max_archive_bytes():
        raise AusFormatError("archivo .aus supera el tamano maximo permitido")
    try:
        zf = zipfile.ZipFile(fileobj, "r")
    except zipfile.BadZipFile as exc:
        raise AusFormatError("archivo .aus corrupto o no es un contenedor valido") from exc
    try:
        archive = _validate_archive(zf)
        context = _validate_contents(zf, archive)
    finally:
        zf.close()
    metadata_clean = context["metadata_clean"]
    validated_assets = context["validated_assets"]
    validated_sensors = context["validated_sensors"]

    now = service.now_iso()
    new_id = f"PRJ-{uuid.uuid4().hex[:12].upper()}"
    scope = metadata_clean.get("capture_scope")
    try:
        with engine.begin() as conn:
            while service._project_row(conn, new_id) is not None:
                new_id = f"PRJ-{uuid.uuid4().hex[:12].upper()}"
            conn.execute(insert(projects_table).values(
                project_id=new_id,
                name=metadata_clean["name"],
                company=metadata_clean["company"],
                plant=metadata_clean["plant"],
                description=metadata_clean["description"],
                environment=metadata_clean["environment"],
                owner_user_id=uid,
                capture_scope=(
                    json.dumps(scope, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                    if scope else None
                ),
                created_at=now,
                updated_at=now,
                revision=1,
            ))
            service.register_project_owner(conn, new_id, uid, now)
            if validated_assets:
                conn.execute(insert(assets_table), [
                    {**item, "project_id": new_id} for item in validated_assets
                ])
            if validated_sensors:
                conn.execute(insert(sensors_table), [
                    {**item, "project_id": new_id} for item in validated_sensors
                ])
            zf_import = zipfile.ZipFile(fileobj, "r")
            try:
                chunk: List[Dict[str, Any]] = []
                for rec in _iter_jsonl(zf_import, zf_import.getinfo("readings.jsonl"), label="readings.jsonl"):
                    chunk.append({
                        "project_id": new_id,
                        "reading_id": rec["reading_id"],
                        "asset_id": rec["asset_id"],
                        "sensor_id": rec["sensor_id"],
                        "recorded_at": rec["recorded_at"],
                        "condition": rec["condition"],
                        "provenance": rec["provenance"],
                        "signal_seed": int(rec["signal_seed"]),
                        "signal_sha256": rec["signal_sha256"],
                        "indicators": canonical(rec["indicators"]).decode("utf-8"),
                        "acquisition_health": canonical(rec["acquisition_health"]).decode("utf-8"),
                        "metadata": canonical(rec["metadata"]).decode("utf-8"),
                    })
                    if len(chunk) >= 200:
                        conn.execute(insert(readings_table), chunk)
                        chunk = []
                if chunk:
                    conn.execute(insert(readings_table), chunk)
                for cap in _iter_jsonl(zf_import, zf_import.getinfo("captures.jsonl"), label="captures.jsonl"):
                    info = zf_import.getinfo(cap["pcm_path"])
                    pcm = _read_zip_entry(zf_import, info, limit=_max_signal_bytes())
                    if _sha256_hex(pcm) != cap["pcm_sha256"] or len(pcm) != cap["pcm_size"]:
                        raise AusFormatError(f"senal de captura corrupta al importar: {cap['reading_id']}")
                    conn.execute(insert(captures).values(
                        project_id=new_id,
                        reading_id=cap["reading_id"],
                        session_key=cap["session_key"],
                        sequence=int(cap["sequence"]),
                        header=canonical(cap["header"]).decode("utf-8"),
                        pcm=pcm,
                        pending=bool(cap["pending"]),
                    ))
                for payload in _iter_jsonl(zf_import, zf_import.getinfo("reports.jsonl"), label="reports.jsonl"):
                    conn.execute(insert(reports_table).values(
                        project_id=new_id,
                        report_id=payload["report_id"],
                        content_sha256=payload["content_sha256"],
                        created_at=payload["created_at"],
                        payload=canonical(payload).decode("utf-8"),
                    ))
            finally:
                zf_import.close()
    except AusFormatError:
        raise
    except IntegrityError as exc:
        raise AusFormatError("importacion rechazada por integridad referencial") from exc
    return service.get_project(engine, user, new_id)
