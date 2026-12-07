"""Exportacion CSV y PDF de informes F10.5, sin dependencias nuevas.

El PDF se construye con los objetos basicos de PDF 1.4 y la fuente estandar
Helvetica. No se copia codigo externo ni se incorpora un motor de informes.
"""

from __future__ import annotations

import csv
import io
import textwrap
import unicodedata
from typing import Any, Dict, List

from app.industrial.reports import report_text_lines

CSV_MEDIA_TYPE = "text/csv; charset=utf-8"
PDF_MEDIA_TYPE = "application/pdf"


def report_to_csv(report: Dict[str, Any]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["seccion", "campo", "valor"])
    metadata = [
        ("informe", "report_id", report["report_id"]),
        ("informe", "title", report["title"]),
        ("informe", "author", report["author"]),
        ("informe", "platform_version", report["platform_version"]),
        ("informe", "data_version", report["data_version"]),
        ("informe", "content_sha256", report["content_sha256"]),
        ("informe", "reproducible_sha256", report["reproducible_sha256"]),
        ("alcance", "assets", ",".join(report["scope"]["asset_ids"])),
        ("alcance", "readings", report["scope"]["readings"]),
        ("alcance", "from", report["scope"]["from"] or ""),
        ("alcance", "to", report["scope"]["to"] or ""),
        ("alcance", "conditions", ",".join(report["scope"]["conditions"])),
        ("alcance", "metrics", ",".join(report["scope"]["metrics"])),
        ("alcance", "sensors", ",".join(report["scope"]["sensors"])),
        ("configuracion", "report_type", report["report_type"]),
        ("configuracion", "model_version", report["model_version"]),
        ("procedencia", "counts", report["provenance"]["counts"]),
        ("procedencia", "statement", report["provenance"]["statement"]),
    ]
    for section, field, value in metadata:
        writer.writerow([section, field, value])
    writer.writerow([])
    writer.writerow(
        [
            "asset_id", "metric", "unit", "description", "n", "mean", "sd",
            "ci_low", "ci_high", "confidence", "sample_sufficient",
            "provenance",
        ]
    )
    for item in report["metrics"]:
        writer.writerow(
            [
                item["asset_id"],
                item["metric"],
                item["indicator"]["unit"],
                item["indicator"]["description"],
                item["n"],
                item["mean"],
                item["sd"],
                item["ci_low"],
                item["ci_high"],
                item["confidence"],
                item["sample_sufficient"],
                ",".join(sorted(report["provenance"]["counts"])),
            ]
        )
    writer.writerow([])
    writer.writerow(["rule_id", "triggered_count"])
    for rule_id, count in sorted(report["alarms"]["triggered_by_rule"].items()):
        writer.writerow([rule_id, count])
    writer.writerow([])
    writer.writerow(["limitacion"])
    for item in report["limitations"]:
        writer.writerow([item])
    return buffer.getvalue().encode("utf-8")


def _ascii(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", str(text))
    return normalized.encode("ascii", "ignore").decode("ascii")


def _escape_pdf(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(lines: List[str], width: int = 92) -> List[str]:
    wrapped: List[str] = []
    for line in lines:
        if not line:
            wrapped.append("")
            continue
        parts = textwrap.wrap(
            _ascii(line), width=width, break_long_words=True, break_on_hyphens=False
        )
        wrapped.extend(parts or [""])
    return wrapped


class _PdfBuilder:
    def __init__(self) -> None:
        self.objects: List[bytes] = []

    def add(self, body: bytes) -> int:
        self.objects.append(body)
        return len(self.objects)

    def build(self) -> bytes:
        header = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
        output = bytearray(header)
        offsets = [0]
        for index, body in enumerate(self.objects, start=1):
            offsets.append(len(output))
            output.extend(f"{index} 0 obj\n".encode("ascii"))
            output.extend(body)
            output.extend(b"\nendobj\n")
        xref_offset = len(output)
        output.extend(f"xref\n0 {len(self.objects) + 1}\n".encode("ascii"))
        output.extend(b"0000000000 65535 f \n")
        for offset in offsets[1:]:
            output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
        output.extend(
            (
                f"trailer\n<< /Size {len(self.objects) + 1} /Root 1 0 R >>\n"
                f"startxref\n{xref_offset}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(output)


def report_to_pdf(report: Dict[str, Any]) -> bytes:
    lines = _wrap(report_text_lines(report))
    per_page = 52
    pages = [lines[i : i + per_page] for i in range(0, len(lines), per_page)]
    if not pages:
        pages = [["Sin contenido"]]

    builder = _PdfBuilder()
    catalog_id = builder.add(b"<< /Type /Catalog /Pages 2 0 R >>")
    pages_id = builder.add(b"")  # se completa al final
    font_id = builder.add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
        b"/Encoding /WinAnsiEncoding >>"
    )
    page_ids: List[int] = []
    for page_lines in pages:
        commands = ["BT", "/F1 9 Tf", "40 802 Td", "14 TL"]
        for line in page_lines:
            commands.append(f"({_escape_pdf(line)}) Tj")
            commands.append("T*")
        commands.append("ET")
        stream = "\n".join(commands).encode("ascii")
        content_id = builder.add(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream"
        )
        page_id = builder.add(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 595 842] "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    builder.objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>"
    ).encode("ascii")
    assert catalog_id == 1
    return builder.build()


def content_disposition(filename: str) -> str:
    safe = "".join(
        ch for ch in filename if ch.isalnum() or ch in ("-", "_", ".")
    ) or "audiosense"
    return f'attachment; filename="{safe}"'
