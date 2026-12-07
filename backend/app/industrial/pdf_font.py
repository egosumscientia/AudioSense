"""Fuente TrueType Unicode embebida para los PDF de F10.

Implementacion minima de lectura de tablas TrueType (cmap, hmtx, head, hhea,
maxp) y generacion de objetos PDF Type0/Identity-H. La fuente Noto Sans se
distribuye bajo SIL Open Font License 1.1; no se copia codigo de terceros.
"""

from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Set, Tuple

FONT_PATH = Path(__file__).resolve().parent / "fonts" / "NotoSans-Regular.ttf"
MATH_FONT_PATH = Path(__file__).resolve().parent / "fonts" / "NotoSansMath-Regular.ttf"
FONT_NAME = "NotoSans-Regular"
FALLBACK = "?"
FALLBACKS = {
    "→": "->", "←": "<-",
    "−": "-", "–": "-", "…": "...", "“": '"', "”": '"',
    "‘": "'", "’": "'", "⁄": "/",
}


def _u16(data: bytes, offset: int) -> int:
    return struct.unpack_from(">H", data, offset)[0]


def _i16(data: bytes, offset: int) -> int:
    return struct.unpack_from(">h", data, offset)[0]


def _u32(data: bytes, offset: int) -> int:
    return struct.unpack_from(">I", data, offset)[0]


def _tables(data: bytes) -> Dict[str, Tuple[int, int]]:
    count = _u16(data, 4)
    result = {}
    for index in range(count):
        offset = 12 + index * 16
        tag = data[offset : offset + 4].decode("latin-1")
        result[tag] = (_u32(data, offset + 8), _u32(data, offset + 12))
    return result


class TrueTypeFont:
    def __init__(self, path: Path = FONT_PATH):
        self.path = Path(path)
        self.data = self.path.read_bytes()
        self.tables = _tables(self.data)
        head = self.tables["head"][0]
        hhea = self.tables["hhea"][0]
        maxp = self.tables["maxp"][0]
        self.units_per_em = _u16(self.data, head + 18)
        self.bbox = (
            _i16(self.data, head + 36),
            _i16(self.data, head + 38),
            _i16(self.data, head + 40),
            _i16(self.data, head + 42),
        )
        self.ascender = _i16(self.data, hhea + 4)
        self.descender = _i16(self.data, hhea + 6)
        self.num_hmetrics = _u16(self.data, hhea + 34)
        self.num_glyphs = _u16(self.data, maxp + 4)
        self.cmap = self._parse_cmap()
        self.hmtx = self.tables["hmtx"][0]
        self.used: Set[int] = set()

    # ------------------------------------------------------------------ cmap
    def _parse_cmap(self) -> Dict[int, int]:
        cmap_offset = self.tables["cmap"][0]
        count = _u16(self.data, cmap_offset + 2)
        candidates = []
        for index in range(count):
            record = cmap_offset + 4 + index * 8
            platform = _u16(self.data, record)
            encoding = _u16(self.data, record + 2)
            offset = cmap_offset + _u32(self.data, record + 4)
            candidates.append((platform, encoding, offset))
        # Prefer Windows Unicode BMP/full repertoire.
        for platform, encoding, offset in candidates:
            if platform == 3 and encoding in (1, 10):
                fmt = _u16(self.data, offset)
                if fmt == 4:
                    return self._cmap_format4(offset)
                if fmt == 12:
                    return self._cmap_format12(offset)
        for platform, encoding, offset in candidates:
            if _u16(self.data, offset) == 4:
                return self._cmap_format4(offset)
        raise ValueError("la fuente no contiene cmap Unicode soportado")

    def _cmap_format4(self, offset: int) -> Dict[int, int]:
        seg_count = _u16(self.data, offset + 6) // 2
        end_base = offset + 14
        start_base = end_base + 2 * seg_count + 2
        delta_base = start_base + 2 * seg_count
        range_base = delta_base + 2 * seg_count
        mapping: Dict[int, int] = {}
        for segment in range(seg_count):
            end = _u16(self.data, end_base + 2 * segment)
            start = _u16(self.data, start_base + 2 * segment)
            delta = _i16(self.data, delta_base + 2 * segment)
            range_offset = _u16(self.data, range_base + 2 * segment)
            if start == 0xFFFF and end == 0xFFFF:
                continue
            for code in range(start, min(end, 0xFFFE) + 1):
                if range_offset == 0:
                    gid = (code + delta) & 0xFFFF
                else:
                    address = (
                        range_base + 2 * segment + range_offset
                        + 2 * (code - start)
                    )
                    gid = _u16(self.data, address)
                    if gid:
                        gid = (gid + delta) & 0xFFFF
                if gid and gid < self.num_glyphs:
                    mapping[code] = gid
        return mapping

    def _cmap_format12(self, offset: int) -> Dict[int, int]:
        groups = _u32(self.data, offset + 12)
        mapping: Dict[int, int] = {}
        for index in range(groups):
            base = offset + 16 + index * 12
            start = _u32(self.data, base)
            end = _u32(self.data, base + 4)
            start_gid = _u32(self.data, base + 8)
            if end < start or end > 0x10FFFF:
                continue
            for code in range(start, end + 1):
                mapping[code] = start_gid + (code - start)
        return mapping

    # --------------------------------------------------------------- metrics
    def glyph_id(self, codepoint: int) -> int:
        return self.cmap.get(codepoint, 0)

    def advance_width(self, gid: int) -> int:
        if gid < self.num_hmetrics:
            return _u16(self.data, self.hmtx + 4 * gid)
        last = self.hmtx + 4 * (self.num_hmetrics - 1)
        return _u16(self.data, last)

    def width_1000(self, gid: int) -> int:
        return round(self.advance_width(gid) * 1000.0 / self.units_per_em)

    # ------------------------------------------------------------------ text
    def encode(self, text: str) -> str:
        codes: List[int] = []
        for char in str(text):
            replacement = FALLBACKS.get(char, char)
            for item in replacement:
                codepoint = ord(item)
                if codepoint > 0xFFFF:
                    codepoint = ord(FALLBACK)
                if self.glyph_id(codepoint) == 0 and item not in (" ", "\n"):
                    codepoint = ord(FALLBACK)
                self.used.add(codepoint)
                codes.append(codepoint)
        return "".join(f"{code:04X}" for code in codes)

    def used_codepoints(self) -> List[int]:
        return sorted(self.used or {ord(FALLBACK)})

    def cid_to_gid_stream(self) -> bytes:
        maximum = max(self.used_codepoints())
        stream = bytearray(2 * (maximum + 1))
        for codepoint in self.used_codepoints():
            gid = self.glyph_id(codepoint)
            stream[2 * codepoint : 2 * codepoint + 2] = gid.to_bytes(2, "big")
        return bytes(stream)

    def widths_array(self) -> str:
        parts = []
        for codepoint in self.used_codepoints():
            gid = self.glyph_id(codepoint)
            parts.append(f"{codepoint} [{self.width_1000(gid)}]")
        return "[ " + " ".join(parts) + " ]"

    def to_unicode_stream(self) -> bytes:
        entries = []
        for codepoint in self.used_codepoints():
            entries.append(f"<{codepoint:04X}> <{codepoint:04X}>")
        body = "\n".join(entries)
        stream = (
            "/CIDInit /ProcSet findresource begin\n"
            "12 dict begin\n"
            "begincmap\n"
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            "/CMapName /Adobe-Identity-UCS def\n"
            "/CMapType 2 def\n"
            "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
            f"{len(entries)} beginbfchar\n{body}\nendbfchar\n"
            "endcmap\n"
            "CMapName currentdict /CMap defineresource pop\n"
            "end\nend\n"
        )
        return stream.encode("ascii")

    def font_descriptor_bbox(self) -> tuple:
        scale = 1000.0 / self.units_per_em
        return tuple(round(value * scale) for value in self.bbox)

    def ascent_1000(self) -> int:
        return round(self.ascender * 1000.0 / self.units_per_em)

    def descent_1000(self) -> int:
        return round(self.descender * 1000.0 / self.units_per_em)


class CompositeFont:
    """Noto Sans para texto y Noto Sans Math para simbolos ausentes."""

    def __init__(self, primary_path: Path = FONT_PATH, math_path: Path = MATH_FONT_PATH):
        self.primary = TrueTypeFont(primary_path)
        self.math = TrueTypeFont(math_path)

    def encode_runs(self, text: str) -> List[Tuple[str, str]]:
        runs: List[Tuple[str, List[int]]] = []
        current: str | None = None
        codes: List[int] = []
        for char in str(text):
            replacement = FALLBACKS.get(char, char)
            for item in replacement:
                codepoint = ord(item)
                if codepoint > 0xFFFF:
                    codepoint = ord(FALLBACK)
                if self.primary.glyph_id(codepoint):
                    key = "F1"
                elif self.math.glyph_id(codepoint):
                    key = "F2"
                    self.math.used.add(codepoint)
                else:
                    key = "F1"
                    codepoint = ord(FALLBACK)
                if key == "F1":
                    self.primary.used.add(codepoint)
                if current is not None and key != current:
                    runs.append((current, codes))
                    codes = []
                current = key
                codes.append(codepoint)
        if current is not None:
            runs.append((current, codes))
        return [
            (key, "".join(f"{code:04X}" for code in values))
            for key, values in runs
        ]

    @property
    def needs_math(self) -> bool:
        return bool(self.math.used)


@lru_cache(maxsize=1)
def load_font(path: str = str(FONT_PATH)) -> TrueTypeFont:
    return TrueTypeFont(Path(path))
