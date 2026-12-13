"""Adaptador de persistencia F10 sobre SQLAlchemy.

El runtime usa PostgreSQL (``DATABASE_URL``), conforme a la arquitectura del
Plan Maestro. Las pruebas pueden inyectar SQLite en memoria mediante la misma
interfaz, sin duplicar contratos ni logica de consulta.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import (
    Column,
    Float,
    Index,
    Integer,
    LargeBinary,
    Boolean,
    MetaData,
    String,
    Table,
    Text,
    and_,
    create_engine,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

from app.industrial import fixtures
from app.industrial.domain import (
    CONDITION_LABELS,
    INDICATOR_SPECS,
    PROVENANCES,
    validate_provenance,
)

ORDERINGS = ("asc", "desc")
DEFAULT_DATABASE_URL = os.getenv("AUDIOSENSE_F10_DB") or os.getenv("DATABASE_URL")

metadata = MetaData()

assets_table = Table(
    "f10_assets",
    metadata,
    Column("asset_id", String(64), primary_key=True),
    Column("name", String(200), nullable=False),
    Column("family", String(64), nullable=False),
    Column("zone", String(64), nullable=False),
    Column("x", Float, nullable=False),
    Column("y", Float, nullable=False),
    Column("width", Float, nullable=False),
    Column("height", Float, nullable=False),
    Column("description", Text, nullable=False, default=""),
)

sensors_table = Table(
    "f10_sensors",
    metadata,
    Column("sensor_id", String(96), primary_key=True),
    Column("asset_id", String(64), nullable=False),
    Column("kind", String(32), nullable=False),
    Column("sample_rate_hz", Float, nullable=False),
    Column("channels", Integer, nullable=False),
    Column("bandwidth_hz", Float, nullable=False),
    Column("calibration_status", String(64), nullable=False),
    Column("provenance", String(16), nullable=False),
)

readings_table = Table(
    "f10_readings",
    metadata,
    Column("reading_id", String(96), primary_key=True),
    Column("asset_id", String(64), nullable=False),
    Column("sensor_id", String(96), nullable=False),
    Column("recorded_at", String(40), nullable=False),
    Column("condition", String(32), nullable=False),
    Column("provenance", String(16), nullable=False),
    Column("signal_seed", Integer, nullable=False),
    Column("signal_sha256", String(64), nullable=False),
    Column("indicators", Text, nullable=False),
    Column("acquisition_health", Text, nullable=False),
    Column("metadata", Text, nullable=False),
    Index("idx_f10_readings_time", "recorded_at", "asset_id", "sensor_id"),
    Index("idx_f10_readings_asset", "asset_id", "sensor_id", "recorded_at"),
)

scope_table = Table(
    "f10_capture_scope", metadata,
    Column("singleton", Integer, primary_key=True),
    Column("config", Text, nullable=False),
)

# PCM persistido antes de publicar la lectura. Permite reanudar tras una interrupción.
captures = Table(
    "f10_capture", metadata,
    Column("reading_id", String(96), primary_key=True),
    Column("session_key", String(64), nullable=False),
    Column("sequence", Integer, nullable=False),
    Column("header", Text, nullable=False),
    Column("pcm", LargeBinary, nullable=False),
    Column("pending", Boolean, nullable=False, index=True),
    Index("idx_capture_session", "session_key", "sequence", unique=True),
)

reports_table = Table(
    "f10_reports",
    metadata,
    Column("report_id", String(64), primary_key=True),
    Column("content_sha256", String(64), nullable=False, unique=True),
    Column("created_at", String(40), nullable=False),
    Column("payload", Text, nullable=False),
)


def _canonical(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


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


def _make_engine(url: str):
    if url in (":memory:", "sqlite://", "sqlite:///:memory:"):
        url = "sqlite+pysqlite:///:memory:"
    kwargs: Dict[str, Any] = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
    return create_engine(url, **kwargs)


class PlatformRepository:
    """Catalogo, historicos, planos e informes con SQLAlchemy."""

    def __init__(
        self,
        url: Optional[str] = None,
        *,
        seed: bool = True,
        database_url: Optional[str] = None,
        capture_scope: Optional[dict] = None,
    ):
        self.database_url = (
            database_url
            or url
            or os.getenv("AUDIOSENSE_F10_DB")
            or os.getenv("DATABASE_URL")
            or DEFAULT_DATABASE_URL
        )
        if not self.database_url:
            raise ValueError(
                "DATABASE_URL o AUDIOSENSE_F10_DB es obligatoria; no hay "
                "credenciales por defecto"
            )
        self._lock = threading.RLock()
        self.engine = _make_engine(str(self.database_url))
        self._create_schema()
        try:
            self.capture_scope = self._bind_scope(capture_scope)
        except Exception:
            self.engine.dispose()
            raise
        if self.capture_scope is None and seed and self.count("readings") == 0:
            self.seed()

    @classmethod
    def configured(cls):
        raw = os.getenv("AUDIOSENSE_CAPTURE_SCOPE")
        if raw is None:
            return cls()
        scope = json.loads(raw)
        if not isinstance(scope, dict) or not os.getenv("AUDIOSENSE_F10_DB"):
            raise ValueError("captura requiere alcance y base dedicada")
        return cls(capture_scope=scope)

    def _bind_scope(self, scope):
        # Un despliegue y una base por empresa y procedencia. Nunca adoptar datos existentes.
        config = _canonical(scope)
        if scope is not None:
            if set(scope) != {"company", "provenance", "devices"} or scope["provenance"] not in ("real", "synthetic"):
                raise ValueError("alcance de captura invalido")
            devices = scope["devices"]
            if not isinstance(devices, dict) or not devices or len(set(devices.values())) != len(devices):
                raise ValueError("asignacion dispositivo-activo no univoca")
            for code in [scope["company"], *devices, *devices.values()]:
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}", code):
                    raise ValueError("codigo de captura invalido")
        with self.engine.begin() as conn:
            saved = conn.scalar(select(scope_table.c.config))
            if saved is not None:
                if saved != config:
                    raise ValueError("base vinculada a otro alcance")
                return json.loads(saved)
            if scope is not None:
                for table in (assets_table, sensors_table, readings_table, reports_table, captures):
                    if conn.execute(select(table.c[0]).limit(1)).first():
                        raise ValueError("captura requiere base vacia")
            conn.execute(insert(scope_table).values(singleton=1, config=config))
            if scope is not None:
                for i, asset in enumerate(sorted(devices.values())):
                    conn.execute(insert(assets_table).values(
                        asset_id=asset, name=asset, family="audio", zone="captura",
                        x=30+140*(i%4), y=40+90*(i//4), width=120, height=72))
                    conn.execute(insert(sensors_table).values(
                        sensor_id=asset+"-mic", asset_id=asset, kind="microphone",
                        sample_rate_hz=16000, channels=1, bandwidth_hz=8000,
                        calibration_status="unknown" if scope["provenance"] == "real" else "uncalibrated_simulation",
                        provenance=scope["provenance"]))
        return json.loads(config)

    def catalog(self):
        result = fixtures.catalog()
        result["sensors"] = self.sensors()
        if self.capture_scope:
            result["assets"] = self.assets()
            result["conditions"] = [{"condition": "capture", "label": "Captura"}]
        return result

    def capture_pcm(self, reading_id):
        with self.engine.connect() as conn:
            return conn.execute(select(captures.c.pcm).where(
                captures.c.reading_id == reading_id)).scalar_one()

    # --------------------------------------------------------------- captura
    def latest_capture_header(self, session_key: str) -> Optional[Dict[str, Any]]:
        with self.engine.connect() as conn:
            latest = conn.execute(
                select(captures.c.header)
                .where(captures.c.session_key == session_key)
                .order_by(captures.c.sequence.desc())
                .limit(1)
            ).scalar()
        return json.loads(latest) if latest else None

    def pending_capture_pcm(self, reading_id: str) -> Optional[bytes]:
        with self.engine.connect() as conn:
            return conn.scalar(
                select(captures.c.pcm).where(
                    captures.c.reading_id == reading_id,
                    captures.c.pending.is_(True),
                )
            )

    def saved_capture_header(self, reading_id: str) -> Optional[Dict[str, Any]]:
        with self.engine.connect() as conn:
            saved = conn.scalar(
                select(captures.c.header).where(captures.c.reading_id == reading_id)
            )
        return json.loads(saved) if saved else None

    def pending_capture_headers(self) -> List[Dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.scalars(
                select(captures.c.header).where(captures.c.pending.is_(True))
            ).all()
        return [json.loads(row) for row in rows]

    def insert_capture_block(
        self,
        *,
        reading_id: str,
        session_key: str,
        sequence: int,
        header: Dict[str, Any],
        pcm: bytes,
    ) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                insert(captures).values(
                    reading_id=reading_id,
                    session_key=session_key,
                    sequence=int(sequence),
                    header=json.dumps(header),
                    pcm=pcm,
                    pending=True,
                )
            )

    def insert_capture_reading(
        self,
        *,
        reading_id: str,
        asset_id: str,
        sensor_id: str,
        recorded_at: str,
        provenance: str,
        signal_sha256: str,
        indicators: Dict[str, Any],
        health: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                insert(readings_table).values(
                    reading_id=reading_id,
                    asset_id=asset_id,
                    sensor_id=sensor_id,
                    recorded_at=recorded_at,
                    condition="capture",
                    provenance=provenance,
                    signal_seed=0,
                    signal_sha256=signal_sha256,
                    indicators=json.dumps(indicators, allow_nan=False),
                    acquisition_health=json.dumps(health),
                    metadata=json.dumps(metadata),
                )
            )

    def mark_capture_published(self, reading_id: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(captures)
                .where(captures.c.reading_id == reading_id)
                .values(pending=False)
            )

    @property
    def path(self) -> str:
        return str(self.database_url)

    def _create_schema(self) -> None:
        metadata.create_all(self.engine)

    # ------------------------------------------------------------------ base
    def seed(self) -> None:
        if self.capture_scope:
            raise ValueError("siembra deshabilitada en captura")
        with self._lock, self.engine.begin() as conn:
            for asset in fixtures.ASSETS:
                values = {
                    "asset_id": asset.asset_id,
                    "name": asset.name,
                    "family": asset.family,
                    "zone": asset.zone,
                    "x": asset.x,
                    "y": asset.y,
                    "width": asset.width,
                    "height": asset.height,
                    "description": asset.description,
                }
                existing = conn.execute(
                    select(assets_table.c.asset_id).where(
                        assets_table.c.asset_id == asset.asset_id
                    )
                ).first()
                if existing:
                    conn.execute(
                        update(assets_table)
                        .where(assets_table.c.asset_id == asset.asset_id)
                        .values(**values)
                    )
                else:
                    conn.execute(insert(assets_table).values(**values))
            for asset in fixtures.ASSETS:
                for sensor in fixtures.sensors_for_asset(asset):
                    values = {
                        "sensor_id": sensor.sensor_id,
                        "asset_id": sensor.asset_id,
                        "kind": sensor.kind,
                        "sample_rate_hz": sensor.sample_rate_hz,
                        "channels": sensor.channels,
                        "bandwidth_hz": sensor.bandwidth_hz,
                        "calibration_status": sensor.calibration_status,
                        "provenance": sensor.provenance,
                    }
                    existing = conn.execute(
                        select(sensors_table.c.sensor_id).where(
                            sensors_table.c.sensor_id == sensor.sensor_id
                        )
                    ).first()
                    if existing:
                        conn.execute(
                            update(sensors_table)
                            .where(sensors_table.c.sensor_id == sensor.sensor_id)
                            .values(**values)
                        )
                    else:
                        conn.execute(insert(sensors_table).values(**values))
            readings = [
                {
                    "reading_id": reading.reading_id,
                    "asset_id": reading.asset_id,
                    "sensor_id": reading.sensor_id,
                    "recorded_at": reading.recorded_at,
                    "condition": reading.condition,
                    "provenance": reading.provenance,
                    "signal_seed": reading.signal_seed,
                    "signal_sha256": reading.signal_sha256,
                    "indicators": _canonical(reading.indicators),
                    "acquisition_health": _canonical(reading.acquisition_health),
                    "metadata": _canonical(reading.metadata),
                }
                for reading in fixtures.generate_readings()
            ]
            if readings:
                existing_ids = {
                    row[0]
                    for row in conn.execute(
                        select(readings_table.c.reading_id)
                    ).fetchall()
                }
                fresh = [
                    row for row in readings
                    if row["reading_id"] not in existing_ids
                ]
                if fresh:
                    conn.execute(insert(readings_table), fresh)

    def count(self, table: str) -> int:
        mapping = {
            "assets": assets_table,
            "sensors": sensors_table,
            "readings": readings_table,
            "reports": reports_table,
        }
        if table not in mapping:
            raise ValueError("tabla no permitida")
        with self.engine.connect() as conn:
            return int(
                conn.execute(select(func.count()).select_from(mapping[table])).scalar()
                or 0
            )

    def provenance_counts(self) -> Dict[str, int]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(
                    readings_table.c.provenance,
                    func.count().label("n"),
                ).group_by(readings_table.c.provenance)
            ).fetchall()
        counts = {str(row[0]): int(row[1]) for row in rows}
        for value in PROVENANCES:
            counts.setdefault(value, 0)
        return counts

    def close(self) -> None:
        with self._lock:
            self.engine.dispose()

    # --------------------------------------------------------------- catalogo
    def assets(self) -> List[Dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(assets_table).order_by(
                    assets_table.c.zone, assets_table.c.name
                )
            ).fetchall()
        return [dict(row._mapping) for row in rows]

    def get_asset(self, asset_id: str) -> Optional[Dict[str, Any]]:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(assets_table).where(
                    assets_table.c.asset_id == asset_id
                )
            ).first()
        return dict(row._mapping) if row else None

    def sensors(self, asset_id: Optional[str] = None) -> List[Dict[str, Any]]:
        statement = select(sensors_table)
        if asset_id:
            statement = statement.where(sensors_table.c.asset_id == asset_id)
        statement = statement.order_by(
            sensors_table.c.asset_id, sensors_table.c.sensor_id
        )
        with self.engine.connect() as conn:
            rows = conn.execute(statement).fetchall()
        result = []
        for row in rows:
            item = dict(row._mapping)
            item["unit"] = "amplitud digital (FS=1.0)"
            item["not_spl"] = True
            result.append(item)
        return result

    def get_sensor(self, sensor_id: str) -> Optional[Dict[str, Any]]:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(sensors_table).where(
                    sensors_table.c.sensor_id == sensor_id
                )
            ).first()
        return dict(row._mapping) if row else None

    # -------------------------------------------------------------- lecturas
    @staticmethod
    def _reading(row) -> Dict[str, Any]:
        item = dict(row._mapping)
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
        for column, value in (
            (readings_table.c.asset_id, asset_id),
            (readings_table.c.sensor_id, sensor_id),
            (readings_table.c.provenance, provenance),
            (readings_table.c.condition, condition),
        ):
            if value:
                clauses.append(column == value)
        if start:
            clauses.append(readings_table.c.recorded_at >= start)
        if end:
            clauses.append(readings_table.c.recorded_at <= end)
        where = and_(*clauses) if clauses else None

        count_statement = select(func.count()).select_from(readings_table)
        statement = select(readings_table)
        if where is not None:
            count_statement = count_statement.where(where)
            statement = statement.where(where)
        with self.engine.connect() as conn:
            total = int(conn.execute(count_statement).scalar() or 0)
            order_column = (
                readings_table.c.recorded_at.asc()
                if order == "asc"
                else readings_table.c.recorded_at.desc()
            )
            statement = (
                statement.order_by(
                    order_column,
                    readings_table.c.asset_id,
                    readings_table.c.sensor_id,
                )
                .offset((int(page) - 1) * int(per_page))
                .limit(int(per_page))
            )
            rows = conn.execute(statement).fetchall()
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
        with self.engine.connect() as conn:
            row = conn.execute(
                select(readings_table).where(
                    readings_table.c.reading_id == reading_id
                )
            ).first()
        return self._reading(row) if row else None

    def latest_readings(self, asset_id: Optional[str] = None) -> List[Dict[str, Any]]:
        latest = (
            select(
                readings_table.c.asset_id,
                readings_table.c.sensor_id,
                func.max(readings_table.c.recorded_at).label("recorded_at"),
            )
            .group_by(readings_table.c.asset_id, readings_table.c.sensor_id)
            .subquery()
        )
        statement = select(readings_table).join(
            latest,
            and_(
                readings_table.c.asset_id == latest.c.asset_id,
                readings_table.c.sensor_id == latest.c.sensor_id,
                readings_table.c.recorded_at == latest.c.recorded_at,
            ),
        )
        if asset_id:
            statement = statement.where(readings_table.c.asset_id == asset_id)
        statement = statement.order_by(
            readings_table.c.asset_id, readings_table.c.sensor_id
        )
        with self.engine.connect() as conn:
            rows = conn.execute(statement).fetchall()
        return [self._reading(row) for row in rows]

    # ------------------------------------------------------------------ plan
    def move_asset(
        self, asset_id: str, x: float, y: float, *, bounds: Tuple[float, float]
    ) -> Dict[str, Any]:
        for value in (x, y):
            if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError("coordenadas deben ser numeros finitos")
        with self.engine.begin() as conn:
            statement = select(assets_table).where(
                assets_table.c.asset_id == asset_id
            )
            if conn.dialect.name == "postgresql":
                statement = statement.with_for_update()
            row = conn.execute(statement).first()
            if row is None:
                raise LookupError(f"activo no encontrado: {asset_id}")
            asset = dict(row._mapping)
            width, height = float(asset["width"]), float(asset["height"])
            max_x, max_y = float(bounds[0]) - width, float(bounds[1]) - height
            if not 0.0 <= float(x) <= max_x or not 0.0 <= float(y) <= max_y:
                raise ValueError(
                    f"coordenadas fuera del plano: x en [0, {max_x}], "
                    f"y en [0, {max_y}]"
                )
            conn.execute(
                update(assets_table)
                .where(assets_table.c.asset_id == asset_id)
                .values(x=float(x), y=float(y))
            )
            updated = conn.execute(
                select(assets_table).where(assets_table.c.asset_id == asset_id)
            ).first()
        return dict(updated._mapping)  # type: ignore[union-attr]

    # --------------------------------------------------------------- informes
    def save_report(
        self, *, report_id: str, content_sha256: str, created_at: str,
        payload: Dict[str, Any],
    ) -> Tuple[Dict[str, Any], bool]:
        try:
            with self.engine.begin() as conn:
                existing = conn.execute(
                    select(reports_table.c.payload).where(
                        reports_table.c.content_sha256 == content_sha256
                    )
                ).first()
                if existing:
                    return json.loads(existing[0]), False
                conn.execute(
                    insert(reports_table).values(
                        report_id=report_id,
                        content_sha256=content_sha256,
                        created_at=created_at,
                        payload=_canonical(payload),
                    )
                )
        except IntegrityError:
            with self.engine.connect() as conn:
                existing = conn.execute(
                    select(reports_table.c.payload).where(
                        reports_table.c.content_sha256 == content_sha256
                    )
                ).first()
            if existing:
                return json.loads(existing[0]), False
            raise
        return payload, True

    def get_report(self, report_id: str) -> Optional[Dict[str, Any]]:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(reports_table.c.payload).where(
                    reports_table.c.report_id == report_id
                )
            ).first()
        return json.loads(row[0]) if row else None

    def reports(self) -> List[Dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(
                    reports_table.c.report_id,
                    reports_table.c.content_sha256,
                    reports_table.c.created_at,
                ).order_by(reports_table.c.created_at.desc())
            ).fetchall()
        return [dict(row._mapping) for row in rows]

    # --------------------------------------------------------------- resumen
    def summary(self) -> Dict[str, Any]:
        return {
            "assets": self.count("assets"),
            "sensors": self.count("sensors"),
            "readings": self.count("readings"),
            "reports": self.count("reports"),
            "provenances": [p for p in PROVENANCES],
            "conditions": ["capture"] if self.capture_scope else list(CONDITION_LABELS),
            "backend": (
                "postgresql"
                if str(self.database_url).startswith("postgresql")
                else "sqlite"
            ),
        }
