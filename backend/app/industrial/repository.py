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
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import (
    Column,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Boolean,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    and_,
    create_engine,
    event,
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
LEGACY_PROJECT_ID = "legacy-f10"


class ProjectRevisionConflict(RuntimeError):
    """La revision esperada no coincide con la revision actual del proyecto."""
DEFAULT_DATABASE_URL = os.getenv("AUDIOSENSE_F10_DB") or os.getenv("DATABASE_URL")

metadata = MetaData()

projects_table = Table(
    "f10_projects",
    metadata,
    Column("project_id", String(64), primary_key=True),
    Column("name", String(200), nullable=False),
    Column("company", String(200), nullable=False, default="", server_default=""),
    Column("plant", String(200), nullable=False, default="", server_default=""),
    Column("description", Text, nullable=False, default="", server_default=""),
    Column("environment", String(32), nullable=False, default="experimental", server_default="experimental"),
    Column("owner_user_id", Integer, nullable=True),
    Column("capture_scope", Text, nullable=True),
    Column("created_at", String(40), nullable=False),
    Column("updated_at", String(40), nullable=False),
    Column("revision", Integer, nullable=False, default=1, server_default="1"),
    UniqueConstraint("project_id", name="uq_f10_projects_id"),
    Index("idx_f10_projects_owner", "owner_user_id"),
)

project_members_table = Table(
    "f10_project_members",
    metadata,
    Column("project_id", String(64), ForeignKey("f10_projects.project_id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", Integer, primary_key=True),
    Column("role", String(32), nullable=False, default="viewer", server_default="viewer"),
    Column("created_at", String(40), nullable=False),
    Index("idx_f10_project_members_user", "user_id"),
)

active_projects_table = Table(
    "f10_active_projects",
    metadata,
    Column("user_id", Integer, primary_key=True),
    Column("project_id", String(64), ForeignKey("f10_projects.project_id", ondelete="CASCADE"), nullable=False),
    Column("updated_at", String(40), nullable=False),
)

assets_table = Table(
    "f10_assets",
    metadata,
    Column("project_id", String(64), ForeignKey("f10_projects.project_id", ondelete="CASCADE"), primary_key=True, default=LEGACY_PROJECT_ID, server_default=LEGACY_PROJECT_ID),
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
    Column("project_id", String(64), ForeignKey("f10_projects.project_id", ondelete="CASCADE"), primary_key=True, default=LEGACY_PROJECT_ID, server_default=LEGACY_PROJECT_ID),
    Column("sensor_id", String(96), primary_key=True),
    Column("asset_id", String(64), nullable=False),
    Column("kind", String(32), nullable=False),
    Column("sample_rate_hz", Float, nullable=False),
    Column("channels", Integer, nullable=False),
    Column("bandwidth_hz", Float, nullable=False),
    Column("calibration_status", String(64), nullable=False),
    Column("provenance", String(16), nullable=False),
    ForeignKeyConstraint(["project_id", "asset_id"], ["f10_assets.project_id", "f10_assets.asset_id"], ondelete="CASCADE", name="fk_f10_sensors_asset"),
)

readings_table = Table(
    "f10_readings",
    metadata,
    Column("project_id", String(64), ForeignKey("f10_projects.project_id", ondelete="CASCADE"), primary_key=True, default=LEGACY_PROJECT_ID, server_default=LEGACY_PROJECT_ID),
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
    ForeignKeyConstraint(["project_id", "asset_id"], ["f10_assets.project_id", "f10_assets.asset_id"], ondelete="CASCADE", name="fk_f10_readings_asset"),
    ForeignKeyConstraint(["project_id", "sensor_id"], ["f10_sensors.project_id", "f10_sensors.sensor_id"], ondelete="CASCADE", name="fk_f10_readings_sensor"),
    Index("idx_f10_readings_time", "project_id", "recorded_at", "asset_id", "sensor_id"),
    Index("idx_f10_readings_asset", "project_id", "asset_id", "sensor_id", "recorded_at"),
)

scope_table = Table(
    "f10_capture_scope", metadata,
    Column("singleton", Integer, primary_key=True),
    Column("config", Text, nullable=False),
)

# PCM persistido antes de publicar la lectura. Permite reanudar tras una interrupción.
captures = Table(
    "f10_capture", metadata,
    Column("project_id", String(64), ForeignKey("f10_projects.project_id", ondelete="CASCADE"), primary_key=True, default=LEGACY_PROJECT_ID, server_default=LEGACY_PROJECT_ID),
    Column("reading_id", String(96), primary_key=True),
    Column("session_key", String(64), nullable=False),
    Column("sequence", Integer, nullable=False),
    Column("header", Text, nullable=False),
    Column("pcm", LargeBinary, nullable=False),
    Column("pending", Boolean, nullable=False, index=True),
    Index("idx_capture_session", "project_id", "session_key", "sequence", unique=True),
)

reports_table = Table(
    "f10_reports",
    metadata,
    Column("project_id", String(64), ForeignKey("f10_projects.project_id", ondelete="CASCADE"), primary_key=True, default=LEGACY_PROJECT_ID, server_default=LEGACY_PROJECT_ID),
    Column("report_id", String(64), primary_key=True),
    Column("content_sha256", String(64), nullable=False),
    Column("created_at", String(40), nullable=False),
    Column("payload", Text, nullable=False),
    UniqueConstraint("project_id", "content_sha256", name="uq_f10_reports_content"),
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
    except (TypeError, ValueError) as exc:
        raise ValueError(f"timestamp ISO-8601 no valido: {value!r}") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc)
    return parsed.isoformat()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_engine(url: str, *, rls_user_id: Optional[int] = None):
    if url in (":memory:", "sqlite://", "sqlite:///:memory:"):
        url = "sqlite+pysqlite:///:memory:"
    kwargs: Dict[str, Any] = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
        eng = create_engine(url, **kwargs)

        @event.listens_for(eng, "connect")
        def _sqlite_fk(dbapi_connection, _record):
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
            finally:
                cursor.close()

        return eng
    eng = create_engine(url, **kwargs)
    if eng.dialect.name == "postgresql":
        @event.listens_for(eng, "connect")
        def _pg_rls(dbapi_connection, _record):
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute(
                    "SELECT set_config('app.user_id', %s, false)",
                    ("" if rls_user_id is None else str(rls_user_id),),
                )
                dbapi_connection.commit()
            finally:
                cursor.close()
    return eng


_ENGINE_CACHE: Dict[Tuple[str, Optional[int]], Any] = {}
_ENGINE_CACHE_LOCK = threading.Lock()


def get_database_url() -> str:
    url = os.getenv("AUDIOSENSE_F10_DB") or os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL
    if not url:
        raise ValueError("DATABASE_URL o AUDIOSENSE_F10_DB es obligatoria; no hay credenciales por defecto")
    return str(url)


def ensure_legacy_project_row(conn) -> None:
    existing = conn.execute(
        select(projects_table.c.project_id).where(
            projects_table.c.project_id == LEGACY_PROJECT_ID
        )
    ).first()
    if existing is not None:
        return
    now = _now_iso()
    try:
        conn.execute(
            insert(projects_table).values(
                project_id=LEGACY_PROJECT_ID,
                name="Proyecto heredado F10",
                company="",
                plant="",
                description="Datos y resultados previos a AS-UX-02, preservados sin cambios.",
                environment="experimental",
                owner_user_id=None,
                capture_scope=None,
                created_at=now,
                updated_at=now,
                revision=1,
            )
        )
    except IntegrityError:
        pass


def get_engine_for_user(user_id: Optional[int], url: Optional[str] = None):
    """Motor cacheado por (URL, usuario) con contexto RLS fijado en conexión."""
    resolved = str(url or get_database_url())
    key = (resolved, user_id)
    with _ENGINE_CACHE_LOCK:
        engine = _ENGINE_CACHE.get(key)
        if engine is None:
            engine = _make_engine(resolved, rls_user_id=user_id)
            metadata.create_all(engine)
            _ENGINE_CACHE[key] = engine
        return engine


class PlatformRepository:
    """Catalogo, historicos, planos e informes con SQLAlchemy."""

    def __init__(
        self,
        url: Optional[str] = None,
        *,
        seed: Optional[bool] = None,
        database_url: Optional[str] = None,
        capture_scope: Optional[dict] = None,
        project_id: Optional[str] = None,
        user_id: Optional[int] = None,
        engine=None,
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
        self.project_id = project_id or LEGACY_PROJECT_ID
        self.user_id = user_id
        self._lock = threading.RLock()
        if engine is not None:
            self.engine = engine
            self._owns_engine = False
        else:
            self.engine = _make_engine(str(self.database_url), rls_user_id=user_id)
            self._owns_engine = True
        self._create_schema()
        try:
            if self.project_id == LEGACY_PROJECT_ID:
                self._ensure_legacy_project()
                self.capture_scope = self._bind_scope(capture_scope)
                if seed is None:
                    seed = True
                if self.capture_scope is None and seed and self.count("readings") == 0:
                    self.seed()
            else:
                row = self._project_row()
                if row is None:
                    raise LookupError(f"proyecto no encontrado: {self.project_id}")
                scope = row["capture_scope"]
                self.capture_scope = json.loads(scope) if scope else None
        except Exception:
            if self._owns_engine:
                self.engine.dispose()
            raise

    @classmethod
    def configured(cls):
        """Abre la captura sobre un proyecto explicita y efectivamente autorizado.

        Exige AUDIOSENSE_CAPTURE_PROJECT_ID y AUDIOSENSE_CAPTURE_USER_ID; el
        usuario debe pertenecer al proyecto con rol operador o administrador y
        el proyecto debe ser de adquisicion fisica con alcance de captura.
        """
        project_id = os.getenv("AUDIOSENSE_CAPTURE_PROJECT_ID", "").strip()
        user_raw = os.getenv("AUDIOSENSE_CAPTURE_USER_ID", "").strip()
        if not project_id or not user_raw:
            raise ValueError(
                "captura requiere proyecto autorizado: defina AUDIOSENSE_CAPTURE_PROJECT_ID y AUDIOSENSE_CAPTURE_USER_ID"
            )
        try:
            uid = int(user_raw)
        except ValueError as exc:
            raise ValueError("AUDIOSENSE_CAPTURE_USER_ID invalido") from exc
        if uid < 1:
            raise ValueError("AUDIOSENSE_CAPTURE_USER_ID invalido")
        url = os.getenv("AUDIOSENSE_F10_DB") or os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL
        if not url:
            raise ValueError(
                "DATABASE_URL o AUDIOSENSE_F10_DB es obligatoria; no hay credenciales por defecto"
            )
        engine = get_engine_for_user(uid, str(url))
        with engine.connect() as conn:
            row = conn.execute(
                select(projects_table).where(projects_table.c.project_id == project_id)
            ).mappings().first()
            if row is None:
                raise PermissionError("proyecto de captura inexistente o no autorizado")
            role = conn.execute(
                select(project_members_table.c.role).where(
                    project_members_table.c.project_id == project_id,
                    project_members_table.c.user_id == uid,
                )
            ).scalar()
        if role not in ("operator", "admin"):
            raise PermissionError(
                "se requiere rol operador o administrador del proyecto para capturar"
            )
        if row["environment"] != "physical_acquisition":
            raise ValueError("la captura solo se admite en un proyecto physical_acquisition")
        if not row["capture_scope"]:
            raise ValueError("el proyecto no tiene alcance de captura autorizado")
        scope = json.loads(row["capture_scope"])
        repo = cls.for_project(project_id, user_id=uid, url=str(url))
        for asset_id in sorted(set(scope.get("devices", {}).values())):
            if repo.get_asset(asset_id) is None:
                raise ValueError(f"activo de captura inexistente en el proyecto: {asset_id}")
            if repo.get_sensor(asset_id + "-mic") is None:
                raise ValueError(f"sensor de captura inexistente en el proyecto: {asset_id}-mic")
        return repo

    @classmethod
    def for_project(
        cls, project_id: str, *, user_id: Optional[int] = None,
        url: Optional[str] = None,
    ):
        resolved = str(url or get_database_url())
        engine = get_engine_for_user(user_id, resolved)
        return cls(
            url=resolved, project_id=project_id, user_id=user_id,
            seed=False, engine=engine,
        )

    def _project_row(self):
        with self.engine.connect() as conn:
            return conn.execute(
                select(projects_table).where(
                    projects_table.c.project_id == self.project_id
                )
            ).mappings().first()

    def _ensure_legacy_project(self) -> None:
        with self.engine.begin() as conn:
            ensure_legacy_project_row(conn)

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
                    if conn.execute(
                        select(table.c.project_id).where(
                            table.c.project_id == LEGACY_PROJECT_ID
                        ).limit(1)
                    ).first():
                        raise ValueError("captura requiere base vacia")
            conn.execute(insert(scope_table).values(singleton=1, config=config))
            if scope is not None:
                for i, asset in enumerate(sorted(devices.values())):
                    conn.execute(insert(assets_table).values(
                        project_id=LEGACY_PROJECT_ID,
                        asset_id=asset, name=asset, family="audio", zone="captura",
                        x=30+140*(i%4), y=40+90*(i//4), width=120, height=72))
                    conn.execute(insert(sensors_table).values(
                        project_id=LEGACY_PROJECT_ID,
                        sensor_id=asset+"-mic", asset_id=asset, kind="microphone",
                        sample_rate_hz=16000, channels=1, bandwidth_hz=8000,
                        calibration_status="unknown" if scope["provenance"] == "real" else "uncalibrated_simulation",
                        provenance=scope["provenance"]))
        return json.loads(config)

    def catalog(self):
        if self.project_id == LEGACY_PROJECT_ID and not self.capture_scope:
            result = fixtures.catalog()
            result["sensors"] = self.sensors()
            return result
        return {
            "assets": self.assets(),
            "sensors": self.sensors(),
            "conditions": (
                [{"condition": "capture", "label": "Captura"}]
                if self.capture_scope
                else [
                    {"condition": key, "label": label}
                    for key, label in (
                        ("nominal", "Carga nominal"),
                        ("carga_alta", "Carga alta"),
                        ("carga_baja", "Carga baja"),
                    )
                ]
            ),
            "data_version": "f10-fixtures-v1",
        }

    def capture_pcm(self, reading_id):
        with self.engine.connect() as conn:
            pcm = conn.execute(select(captures.c.pcm).where(
                captures.c.project_id == self.project_id,
                captures.c.reading_id == reading_id)).scalar_one_or_none()
        if pcm is None:
            raise LookupError(f"captura no encontrada: {reading_id}")
        return pcm

    # --------------------------------------------------------------- captura
    def latest_capture_header(self, session_key: str) -> Optional[Dict[str, Any]]:
        with self.engine.connect() as conn:
            latest = conn.execute(
                select(captures.c.header)
                .where(
                    captures.c.project_id == self.project_id,
                    captures.c.session_key == session_key,
                )
                .order_by(captures.c.sequence.desc())
                .limit(1)
            ).scalar()
        return json.loads(latest) if latest else None

    def pending_capture_pcm(self, reading_id: str) -> Optional[bytes]:
        with self.engine.connect() as conn:
            return conn.scalar(
                select(captures.c.pcm).where(
                    captures.c.project_id == self.project_id,
                    captures.c.reading_id == reading_id,
                    captures.c.pending.is_(True),
                )
            )

    def saved_capture_header(self, reading_id: str) -> Optional[Dict[str, Any]]:
        with self.engine.connect() as conn:
            saved = conn.scalar(
                select(captures.c.header).where(
                    captures.c.project_id == self.project_id,
                    captures.c.reading_id == reading_id,
                )
            )
        return json.loads(saved) if saved else None

    def pending_capture_headers(self) -> List[Dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.scalars(
                select(captures.c.header).where(
                    captures.c.project_id == self.project_id,
                    captures.c.pending.is_(True),
                )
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
                    project_id=self.project_id,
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
                    project_id=self.project_id,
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
                .where(
                    captures.c.project_id == self.project_id,
                    captures.c.reading_id == reading_id,
                )
                .values(pending=False)
            )

    @property
    def path(self) -> str:
        return str(self.database_url)

    def _create_schema(self) -> None:
        metadata.create_all(self.engine)

    # ------------------------------------------------------------------ base
    def seed(self) -> None:
        if self.capture_scope or self.project_id != LEGACY_PROJECT_ID:
            raise ValueError("siembra deshabilitada")
        pid = self.project_id
        with self._lock, self.engine.begin() as conn:
            for asset in fixtures.ASSETS:
                values = {
                    "project_id": pid,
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
                        assets_table.c.project_id == pid,
                        assets_table.c.asset_id == asset.asset_id,
                    )
                ).first()
                if existing:
                    conn.execute(
                        update(assets_table)
                        .where(
                            assets_table.c.project_id == pid,
                            assets_table.c.asset_id == asset.asset_id,
                        )
                        .values(**values)
                    )
                else:
                    conn.execute(insert(assets_table).values(**values))
            for asset in fixtures.ASSETS:
                for sensor in fixtures.sensors_for_asset(asset):
                    values = {
                        "project_id": pid,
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
                            sensors_table.c.project_id == pid,
                            sensors_table.c.sensor_id == sensor.sensor_id,
                        )
                    ).first()
                    if existing:
                        conn.execute(
                            update(sensors_table)
                            .where(
                                sensors_table.c.project_id == pid,
                                sensors_table.c.sensor_id == sensor.sensor_id,
                            )
                            .values(**values)
                        )
                    else:
                        conn.execute(insert(sensors_table).values(**values))
            readings = [
                {
                    "project_id": pid,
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
                        select(readings_table.c.reading_id).where(
                            readings_table.c.project_id == pid
                        )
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
            target = mapping[table]
            return int(
                conn.execute(
                    select(func.count()).select_from(target).where(
                        target.c.project_id == self.project_id
                    )
                ).scalar()
                or 0
            )

    def provenance_counts(self) -> Dict[str, int]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(
                    readings_table.c.provenance,
                    func.count().label("n"),
                )
                .where(readings_table.c.project_id == self.project_id)
                .group_by(readings_table.c.provenance)
            ).fetchall()
        counts = {str(row[0]): int(row[1]) for row in rows}
        for value in PROVENANCES:
            counts.setdefault(value, 0)
        return counts

    def close(self) -> None:
        if self._owns_engine:
            with self._lock:
                self.engine.dispose()

    # --------------------------------------------------------------- catalogo
    def assets(self) -> List[Dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(assets_table)
                .where(assets_table.c.project_id == self.project_id)
                .order_by(assets_table.c.zone, assets_table.c.name)
            ).fetchall()
        return [self._asset_dict(row._mapping) for row in rows]

    @staticmethod
    def _asset_dict(mapping) -> Dict[str, Any]:
        item = dict(mapping)
        item.pop("project_id", None)
        return item

    def get_asset(self, asset_id: str) -> Optional[Dict[str, Any]]:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(assets_table).where(
                    assets_table.c.project_id == self.project_id,
                    assets_table.c.asset_id == asset_id,
                )
            ).first()
        return self._asset_dict(row._mapping) if row else None

    def sensors(self, asset_id: Optional[str] = None) -> List[Dict[str, Any]]:
        statement = select(sensors_table).where(
            sensors_table.c.project_id == self.project_id
        )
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
            item.pop("project_id", None)
            item["unit"] = "amplitud digital (FS=1.0)"
            item["not_spl"] = True
            result.append(item)
        return result

    def get_sensor(self, sensor_id: str) -> Optional[Dict[str, Any]]:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(sensors_table).where(
                    sensors_table.c.project_id == self.project_id,
                    sensors_table.c.sensor_id == sensor_id,
                )
            ).first()
        if not row:
            return None
        item = dict(row._mapping)
        item.pop("project_id", None)
        return item

    # -------------------------------------------------------------- lecturas
    @staticmethod
    def _reading(row) -> Dict[str, Any]:
        item = dict(row._mapping)
        item.pop("project_id", None)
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
        if isinstance(page, bool) or isinstance(per_page, bool):
            raise ValueError("page y per_page deben ser enteros")
        try:
            page_int, per_page_int = int(page), int(per_page)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("page y per_page deben ser enteros") from exc
        if page_int < 1:
            raise ValueError("page debe ser >= 1")
        if not 1 <= per_page_int <= 200:
            raise ValueError("per_page debe estar en [1, 200]")
        if order not in ORDERINGS:
            raise ValueError("order debe ser 'asc' o 'desc'")
        if condition is not None and not isinstance(condition, str):
            raise ValueError("condition debe ser texto")
        if asset_id:
            if self.get_asset(asset_id) is None:
                raise LookupError(f"activo no encontrado: {asset_id}")
        if sensor_id:
            sensor = self.get_sensor(sensor_id)
            if sensor is None:
                raise LookupError(f"sensor no encontrado: {sensor_id}")
            if asset_id and sensor["asset_id"] != asset_id:
                raise ValueError(
                    f"el sensor {sensor_id} no pertenece al activo {asset_id}"
                )
        start = parse_timestamp(from_ts)
        end = parse_timestamp(to_ts)
        if start and end and start > end:
            raise ValueError("from no puede superar a to")
        provenance = validate_provenance(provenance)

        clauses = [readings_table.c.project_id == self.project_id]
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
        where = and_(*clauses)
        count_statement = select(func.count()).select_from(readings_table).where(where)
        statement = select(readings_table).where(where)
        with self.engine.connect() as conn:
            total = int(conn.execute(count_statement).scalar() or 0)
            pages = math.ceil(total / per_page_int) if total else 0
            if total and page_int <= pages:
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
                    .offset((page_int - 1) * per_page_int)
                    .limit(per_page_int)
                )
                rows = conn.execute(statement).fetchall()
            else:
                rows = []
        items = [self._reading(row) for row in rows]
        return {
            "items": items,
            "page": page_int,
            "per_page": per_page_int,
            "total": total,
            "pages": pages,
            "has_next": page_int < pages,
            "has_prev": page_int > 1,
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
                    readings_table.c.project_id == self.project_id,
                    readings_table.c.reading_id == reading_id,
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
            .where(readings_table.c.project_id == self.project_id)
            .group_by(readings_table.c.asset_id, readings_table.c.sensor_id)
            .subquery()
        )
        statement = select(readings_table).join(
            latest,
            and_(
                readings_table.c.project_id == self.project_id,
                readings_table.c.asset_id == latest.c.asset_id,
                readings_table.c.sensor_id == latest.c.sensor_id,
                readings_table.c.recorded_at == latest.c.recorded_at,
            ),
        ).where(readings_table.c.project_id == self.project_id)
        if asset_id:
            statement = statement.where(readings_table.c.asset_id == asset_id)
        statement = statement.order_by(
            readings_table.c.asset_id, readings_table.c.sensor_id
        )
        with self.engine.connect() as conn:
            rows = conn.execute(statement).fetchall()
        return [self._reading(row) for row in rows]

    # ------------------------------------------------------------------ plan
    def project_revision(self) -> int:
        with self.engine.connect() as conn:
            revision = conn.execute(
                select(projects_table.c.revision).where(
                    projects_table.c.project_id == self.project_id
                )
            ).scalar()
        if revision is None:
            raise LookupError(f"proyecto no encontrado: {self.project_id}")
        return int(revision)

    def move_asset(
        self,
        asset_id: str,
        x: float,
        y: float,
        *,
        bounds: Tuple[float, float],
        expected_revision: Optional[int] = None,
    ) -> Dict[str, Any]:
        coords = []
        for value in (x, y):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("coordenadas deben ser numeros finitos")
            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("coordenadas deben ser numeros finitos") from exc
            if not math.isfinite(number):
                raise ValueError("coordenadas deben ser numeros finitos")
            coords.append(number)
        x, y = coords
        if expected_revision is not None:
            if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                raise ValueError("revision invalida")
        elif self.project_id != LEGACY_PROJECT_ID:
            raise ValueError("revision requerida para mover activos del proyecto")
        with self.engine.begin() as conn:
            project_stmt = select(projects_table.c.revision, projects_table.c.updated_at).where(
                projects_table.c.project_id == self.project_id
            )
            if conn.dialect.name == "postgresql":
                project_stmt = project_stmt.with_for_update()
            project_row = conn.execute(project_stmt).mappings().first()
            if project_row is None:
                raise LookupError(f"proyecto no encontrado: {self.project_id}")
            current_revision = int(project_row["revision"])
            if expected_revision is not None and expected_revision != current_revision:
                raise ProjectRevisionConflict(
                    f"conflicto de revision del plano: esperada {expected_revision}, actual {current_revision}"
                )
            statement = select(assets_table).where(
                assets_table.c.project_id == self.project_id,
                assets_table.c.asset_id == asset_id,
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
                .where(
                    assets_table.c.project_id == self.project_id,
                    assets_table.c.asset_id == asset_id,
                )
                .values(x=float(x), y=float(y))
            )
            updated_project = conn.execute(
                update(projects_table)
                .where(
                    projects_table.c.project_id == self.project_id,
                    projects_table.c.revision == current_revision,
                )
                .values(revision=current_revision + 1, updated_at=_now_iso())
            )
            if updated_project.rowcount != 1:
                raise ProjectRevisionConflict(
                    f"conflicto de revision del plano: actual {current_revision}"
                )
            updated = conn.execute(
                select(assets_table).where(
                    assets_table.c.project_id == self.project_id,
                    assets_table.c.asset_id == asset_id,
                )
            ).first()
        return self._asset_dict(updated._mapping)  # type: ignore[union-attr]

    # --------------------------------------------------------------- informes
    def save_report(
        self, *, report_id: str, content_sha256: str, created_at: str,
        payload: Dict[str, Any],
    ) -> Tuple[Dict[str, Any], bool]:
        try:
            with self.engine.begin() as conn:
                existing = conn.execute(
                    select(reports_table.c.payload).where(
                        reports_table.c.project_id == self.project_id,
                        reports_table.c.content_sha256 == content_sha256,
                    )
                ).first()
                if existing:
                    return json.loads(existing[0]), False
                conn.execute(
                    insert(reports_table).values(
                        project_id=self.project_id,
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
                        reports_table.c.project_id == self.project_id,
                        reports_table.c.content_sha256 == content_sha256,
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
                    reports_table.c.project_id == self.project_id,
                    reports_table.c.report_id == report_id,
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
                )
                .where(reports_table.c.project_id == self.project_id)
                .order_by(reports_table.c.created_at.desc())
            ).fetchall()
        return [dict(row._mapping) for row in rows]

    # --------------------------------------------------------------- resumen
    def summary(self) -> Dict[str, Any]:
        return {
            "project_id": self.project_id,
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
