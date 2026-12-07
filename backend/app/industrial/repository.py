"""Repositorio SQLite deterministico de la plataforma F10.

No depende de PostgreSQL ni de un servicio externo. El camino por defecto es
en memoria; un fichero explicito permite persistir catalogos e informes sin
introducir datos volumetricos en el repositorio.
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import threading
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.industrial import fixtures
from app.industrial.domain import (
    CONDITION_LABELS,
    INDICATOR_SPECS,
    PROVENANCES,
    validate_provenance,
)

ORDERINGS = ("asc", "desc")


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest_items(items: Iterable[Dict[str, Any]]) -> str:
    payload = _canonical(list(items)).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def parse_timestamp(value: Optional[str]) -> Optional[str]:
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"timestamp ISO-8601 no valido: {value!r}") from exc
    return parsed.isoformat()


class PlatformRepository:
    """Catalogo, historicos, planos e informes en una unica conexion."""

    def __init__(self, path: str = ":memory:", *, seed: bool = True):
        self.path = str(path)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            self.path, check_same_thread=False
        )
        self._connection.row_factory = sqlite3.Row
        self._create_schema()
        if seed and self.count("readings") == 0:
            self.seed()

    # ------------------------------------------------------------------ base
    def _execute(self, sql: str, params: Iterable[Any] = ()):
        with self._lock:
            cur = self._connection.execute(sql, tuple(params))
            self._connection.commit()
            return cur

    def _query(self, sql: str, params: Iterable[Any] = ()) -> List[sqlite3.Row]:
        with self._lock:
            return list(self._connection.execute(sql, tuple(params)))

    def _create_schema(self) -> None:
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS assets (
                asset_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                family TEXT NOT NULL,
                zone TEXT NOT NULL,
                x REAL NOT NULL,
                y REAL NOT NULL,
                width REAL NOT NULL,
                height REAL NOT NULL,
                description TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS sensors (
                sensor_id TEXT PRIMARY KEY,
                asset_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                sample_rate_hz REAL NOT NULL,
                channels INTEGER NOT NULL,
                bandwidth_hz REAL NOT NULL,
                calibration_status TEXT NOT NULL,
                provenance TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS readings (
                reading_id TEXT PRIMARY KEY,
                asset_id TEXT NOT NULL,
                sensor_id TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                condition TEXT NOT NULL,
                provenance TEXT NOT NULL,
                signal_seed INTEGER NOT NULL,
                signal_sha256 TEXT NOT NULL,
                indicators TEXT NOT NULL,
                acquisition_health TEXT NOT NULL,
                metadata TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_readings_time
                ON readings(recorded_at, asset_id, sensor_id);
            CREATE INDEX IF NOT EXISTS idx_readings_asset
                ON readings(asset_id, sensor_id, recorded_at);
            CREATE TABLE IF NOT EXISTS reports (
                report_id TEXT PRIMARY KEY,
                content_sha256 TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                payload TEXT NOT NULL
            );
            """
        )
        self._connection.commit()

    def seed(self) -> None:
        with self._lock:
            for asset in fixtures.ASSETS:
                self._connection.execute(
                    "INSERT OR REPLACE INTO assets VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        asset.asset_id, asset.name, asset.family, asset.zone,
                        asset.x, asset.y, asset.width, asset.height,
                        asset.description,
                    ),
                )
            for asset in fixtures.ASSETS:
                for sensor in fixtures.sensors_for_asset(asset):
                    self._connection.execute(
                        "INSERT OR REPLACE INTO sensors VALUES (?,?,?,?,?,?,?,?)",
                        (
                            sensor.sensor_id, sensor.asset_id, sensor.kind,
                            sensor.sample_rate_hz, sensor.channels,
                            sensor.bandwidth_hz, sensor.calibration_status,
                            sensor.provenance,
                        ),
                    )
            for reading in fixtures.generate_readings():
                self._connection.execute(
                    "INSERT OR REPLACE INTO readings VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        reading.reading_id, reading.asset_id, reading.sensor_id,
                        reading.recorded_at, reading.condition, reading.provenance,
                        reading.signal_seed, reading.signal_sha256,
                        _canonical(reading.indicators),
                        _canonical(reading.acquisition_health),
                        _canonical(reading.metadata),
                    ),
                )
            self._connection.commit()

    def count(self, table: str) -> int:
        if table not in ("assets", "sensors", "readings", "reports"):
            raise ValueError("tabla no permitida")
        row = self._query(f"SELECT COUNT(*) AS n FROM {table}")[0]
        return int(row["n"])

    def provenance_counts(self) -> Dict[str, int]:
        rows = self._query(
            "SELECT provenance, COUNT(*) AS n FROM readings GROUP BY provenance"
        )
        counts = {str(row["provenance"]): int(row["n"]) for row in rows}
        for value in PROVENANCES:
            counts.setdefault(value, 0)
        return counts

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    # --------------------------------------------------------------- catalogo
    def assets(self) -> List[Dict[str, Any]]:
        return [dict(row) for row in self._query(
            "SELECT * FROM assets ORDER BY zone, name"
        )]

    def get_asset(self, asset_id: str) -> Optional[Dict[str, Any]]:
        rows = self._query("SELECT * FROM assets WHERE asset_id = ?", (asset_id,))
        return dict(rows[0]) if rows else None

    def sensors(self, asset_id: Optional[str] = None) -> List[Dict[str, Any]]:
        if asset_id:
            rows = self._query(
                "SELECT * FROM sensors WHERE asset_id = ? ORDER BY sensor_id",
                (asset_id,),
            )
        else:
            rows = self._query(
                "SELECT * FROM sensors ORDER BY asset_id, sensor_id"
            )
        result = []
        for row in rows:
            item = dict(row)
            item["unit"] = "amplitud digital (FS=1.0)"
            item["not_spl"] = True
            result.append(item)
        return result

    def get_sensor(self, sensor_id: str) -> Optional[Dict[str, Any]]:
        rows = self._query("SELECT * FROM sensors WHERE sensor_id = ?", (sensor_id,))
        return dict(rows[0]) if rows else None

    # -------------------------------------------------------------- lecturas
    @staticmethod
    def _reading(row: sqlite3.Row) -> Dict[str, Any]:
        item = dict(row)
        item["indicators"] = json.loads(item["indicators"])
        item["indicator_meta"] = {
            key: dict(INDICATOR_SPECS[key])
            for key in item["indicators"]
            if key in INDICATOR_SPECS
        }
        item["acquisition_health"] = json.loads(item["acquisition_health"])
        item["metadata"] = json.loads(item["metadata"])
        item["condition_label"] = CONDITION_LABELS.get(
            item["condition"], item["condition"]
        )
        item["units_policy"] = "dBFS no es SPL; calibracion fisica pendiente"
        item["not_a_diagnosis"] = True
        return item

    def query_readings(
        self,
        *,
        asset_id: Optional[str] = None,
        sensor_id: Optional[str] = None,
        from_ts: Optional[str] = None,
        to_ts: Optional[str] = None,
        provenance: Optional[str] = None,
        condition: Optional[str] = None,
        page: int = 1,
        per_page: int = 25,
        order: str = "asc",
    ) -> Dict[str, Any]:
        if int(page) < 1:
            raise ValueError("page debe ser >= 1")
        if not 1 <= int(per_page) <= 200:
            raise ValueError("per_page debe estar en [1, 200]")
        if order not in ORDERINGS:
            raise ValueError("order debe ser 'asc' o 'desc'")
        if asset_id and self.get_asset(asset_id) is None:
            raise LookupError(f"activo no encontrado: {asset_id}")
        if sensor_id and self.get_sensor(sensor_id) is None:
            raise LookupError(f"sensor no encontrado: {sensor_id}")
        start = parse_timestamp(from_ts)
        end = parse_timestamp(to_ts)
        if start and end and start > end:
            raise ValueError("from no puede superar a to")
        provenance = validate_provenance(provenance)

        clauses = []
        params: List[Any] = []
        for column, value in (
            ("asset_id", asset_id),
            ("sensor_id", sensor_id),
            ("provenance", provenance),
            ("condition", condition),
        ):
            if value:
                clauses.append(f"{column} = ?")
                params.append(value)
        if start:
            clauses.append("recorded_at >= ?")
            params.append(start)
        if end:
            clauses.append("recorded_at <= ?")
            params.append(end)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        total = int(self._query(
            f"SELECT COUNT(*) AS n FROM readings {where}", params
        )[0]["n"])
        offset = (int(page) - 1) * int(per_page)
        rows = self._query(
            f"SELECT * FROM readings {where} "
            f"ORDER BY recorded_at {order.upper()}, asset_id, sensor_id "
            "LIMIT ? OFFSET ?",
            [*params, int(per_page), offset],
        )
        items = [self._reading(row) for row in rows]
        pages = math.ceil(total / int(per_page)) if total else 0
        return {
            "items": items,
            "page": int(page),
            "per_page": int(per_page),
            "total": total,
            "pages": pages,
            "has_next": int(page) < pages,
            "has_prev": int(page) > 1,
            "order": order,
            "filters": {
                "asset_id": asset_id,
                "sensor_id": sensor_id,
                "from": start,
                "to": end,
                "provenance": provenance,
                "condition": condition,
            },
            "result_sha256": digest_items(items),
            "deterministic": True,
        }

    def get_reading(self, reading_id: str) -> Optional[Dict[str, Any]]:
        rows = self._query(
            "SELECT * FROM readings WHERE reading_id = ?", (reading_id,)
        )
        return self._reading(rows[0]) if rows else None

    def latest_readings(self, asset_id: Optional[str] = None) -> List[Dict[str, Any]]:
        clauses = "WHERE asset_id = ?" if asset_id else ""
        params: Tuple[Any, ...] = (asset_id,) if asset_id else ()
        rows = self._query(
            f"""
            SELECT r.* FROM readings r
            JOIN (
                SELECT asset_id, sensor_id, MAX(recorded_at) AS recorded_at
                FROM readings {clauses}
                GROUP BY asset_id, sensor_id
            ) latest
            ON r.asset_id = latest.asset_id
               AND r.sensor_id = latest.sensor_id
               AND r.recorded_at = latest.recorded_at
            ORDER BY r.asset_id, r.sensor_id
            """,
            params,
        )
        return [self._reading(row) for row in rows]

    # ------------------------------------------------------------------ plan
    def move_asset(
        self, asset_id: str, x: float, y: float, *, bounds: Tuple[float, float]
    ) -> Dict[str, Any]:
        asset = self.get_asset(asset_id)
        if asset is None:
            raise LookupError(f"activo no encontrado: {asset_id}")
        for value in (x, y):
            if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError("coordenadas deben ser numeros finitos")
        width, height = float(asset["width"]), float(asset["height"])
        max_x, max_y = float(bounds[0]) - width, float(bounds[1]) - height
        if not 0.0 <= float(x) <= max_x or not 0.0 <= float(y) <= max_y:
            raise ValueError(
                f"coordenadas fuera del plano: x en [0, {max_x}], "
                f"y en [0, {max_y}]"
            )
        self._execute(
            "UPDATE assets SET x = ?, y = ? WHERE asset_id = ?",
            (float(x), float(y), asset_id),
        )
        return self.get_asset(asset_id)  # type: ignore[return-value]

    # --------------------------------------------------------------- informes
    def save_report(
        self, *, report_id: str, content_sha256: str, created_at: str,
        payload: Dict[str, Any],
    ) -> Tuple[Dict[str, Any], bool]:
        existing = self._query(
            "SELECT payload FROM reports WHERE content_sha256 = ?",
            (content_sha256,),
        )
        if existing:
            return json.loads(existing[0]["payload"]), False
        self._execute(
            "INSERT INTO reports VALUES (?,?,?,?)",
            (report_id, content_sha256, created_at, _canonical(payload)),
        )
        return payload, True

    def get_report(self, report_id: str) -> Optional[Dict[str, Any]]:
        rows = self._query(
            "SELECT payload FROM reports WHERE report_id = ?", (report_id,)
        )
        return json.loads(rows[0]["payload"]) if rows else None

    def reports(self) -> List[Dict[str, Any]]:
        rows = self._query(
            "SELECT report_id, content_sha256, created_at FROM reports "
            "ORDER BY created_at DESC"
        )
        return [dict(row) for row in rows]

    # --------------------------------------------------------------- resumen
    def summary(self) -> Dict[str, Any]:
        return {
            "assets": self.count("assets"),
            "sensors": self.count("sensors"),
            "readings": self.count("readings"),
            "reports": self.count("reports"),
            "provenances": [p for p in PROVENANCES],
            "conditions": list(CONDITION_LABELS),
        }
