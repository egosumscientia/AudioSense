"""Gestion de proyectos industriales con autorizacion por proyecto.

Toda operacion se ejecuta en transacciones SQLAlchemy y filtra por project_id.
La autorizacion efectiva exige pertenencia al proyecto y permisos globales; las
politicas RLS de PostgreSQL se anaden como defensa en profundidad.
"""
from __future__ import annotations

import json
import math
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import and_, delete, func, insert, literal, select, text, update
from sqlalchemy.exc import IntegrityError

from app.industrial.domain import PROVENANCES
from app.industrial.repository import (
    LEGACY_PROJECT_ID,
    active_projects_table,
    assets_table,
    captures,
    metadata,
    project_members_table,
    projects_table,
    readings_table,
    reports_table,
    sensors_table,
)

ENVIRONMENTS = ("experimental", "physical_acquisition")
PROJECT_ROLES = ("viewer", "operator", "admin")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
SENSOR_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
COMPANY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")
PLAN_BOUNDS = (640.0, 420.0)
SENSITIVE_KEYS = {
    "password", "password_hash", "token", "token_hash", "secret", "secrets",
    "authorization", "cookie", "cookies", "api_key", "apikey", "access_token",
    "refresh_token", "credentials", "session_token",
}


class ProjectNotFound(LookupError):
    pass


class ProjectForbidden(PermissionError):
    pass


class ProjectConflict(RuntimeError):
    pass


class ProjectValidationError(ValueError):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def permissions(user: Optional[dict]) -> List[str]:
    if not isinstance(user, dict):
        return []
    perms = user.get("permissions")
    return list(perms) if isinstance(perms, list) else []


def require_global(user: Optional[dict], permission: str) -> None:
    if not isinstance(user, dict) or user.get("user_id") is None:
        raise ProjectForbidden("autenticacion requerida")
    perms = permissions(user)
    if permission not in perms:
        raise ProjectForbidden(f"permiso global requerido: {permission}")


def validate_environment(value: Any) -> str:
    if value not in ENVIRONMENTS:
        raise ProjectValidationError("entorno no valido")
    return str(value)


def validate_capture_scope(scope: Any) -> Optional[dict]:
    if scope is None:
        return None
    if not isinstance(scope, dict) or set(scope) != {"company", "provenance", "devices"}:
        raise ProjectValidationError("alcance de captura invalido")
    if scope.get("provenance") not in ("real", "synthetic"):
        raise ProjectValidationError("procedencia de captura invalida")
    devices = scope.get("devices")
    if not isinstance(devices, dict) or not devices:
        raise ProjectValidationError("asignacion dispositivo-activo invalida")
    if not isinstance(scope.get("company"), str) or not COMPANY_RE.fullmatch(scope["company"]):
        raise ProjectValidationError("codigo de empresa invalido")
    for device, asset in devices.items():
        if not isinstance(device, str) or not COMPANY_RE.fullmatch(device):
            raise ProjectValidationError("codigo de dispositivo invalido")
        if not isinstance(asset, str) or not COMPANY_RE.fullmatch(asset):
            raise ProjectValidationError("codigo de activo de captura invalido")
    if len(set(devices.values())) != len(devices):
        raise ProjectValidationError("asignacion dispositivo-activo no univoca")
    return {
        "company": scope["company"],
        "provenance": scope["provenance"],
        "devices": dict(sorted(devices.items())),
    }


def _text(value: Any, *, field: str, max_len: int, required: bool = False, default: str = "") -> str:
    if value is None:
        value = default
    if not isinstance(value, str):
        raise ProjectValidationError(f"{field} debe ser texto")
    text = value.strip()
    if required and not text:
        raise ProjectValidationError(f"{field} es obligatorio")
    if len(text) > max_len:
        raise ProjectValidationError(f"{field} demasiado largo")
    return text


def _finite(value: Any, *, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProjectValidationError(f"{field} debe ser numerico")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ProjectValidationError(f"{field} debe ser numerico") from exc
    if not math.isfinite(number):
        raise ProjectValidationError(f"{field} debe ser finito")
    return number


ASSET_FIELDS = {
    "asset_id", "name", "family", "zone", "x", "y", "width", "height",
    "description",
}
SENSOR_FIELDS = {
    "sensor_id", "asset_id", "kind", "sample_rate_hz", "channels",
    "bandwidth_hz", "calibration_status", "provenance",
}


def validate_asset(item: Any, *, project_id: str = "") -> Dict[str, Any]:
    if not isinstance(item, dict):
        raise ProjectValidationError("activo invalido")
    extra = set(item) - ASSET_FIELDS
    if extra:
        raise ProjectValidationError(f"campos no permitidos en activo: {', '.join(sorted(map(str, extra)))}")
    asset_id = _text(item.get("asset_id"), field="asset_id", max_len=64, required=True)
    if not ID_RE.fullmatch(asset_id):
        raise ProjectValidationError("asset_id invalido")
    name = _text(item.get("name"), field="name", max_len=200, required=True)
    family = _text(item.get("family", "custom"), field="family", max_len=64, default="custom") or "custom"
    zone = _text(item.get("zone", ""), field="zone", max_len=64)
    description = _text(item.get("description", ""), field="description", max_len=2000)
    x = _finite(item.get("x", 0), field="x")
    y = _finite(item.get("y", 0), field="y")
    width = _finite(item.get("width", 96), field="width")
    height = _finite(item.get("height", 64), field="height")
    if width <= 0 or height <= 0:
        raise ProjectValidationError("dimensiones del activo invalidas")
    if x < 0 or y < 0 or x + width > PLAN_BOUNDS[0] or y + height > PLAN_BOUNDS[1]:
        raise ProjectValidationError("activo fuera de los limites del plano (640x420)")
    return {
        "project_id": project_id,
        "asset_id": asset_id,
        "name": name,
        "family": family,
        "zone": zone,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "description": description,
    }


def validate_sensor(item: Any, *, asset_ids: Iterable[str], project_id: str = "") -> Dict[str, Any]:
    if not isinstance(item, dict):
        raise ProjectValidationError("sensor invalido")
    extra = set(item) - SENSOR_FIELDS
    if extra:
        raise ProjectValidationError(f"campos no permitidos en sensor: {', '.join(sorted(map(str, extra)))}")
    sensor_id = _text(item.get("sensor_id"), field="sensor_id", max_len=96, required=True)
    if not SENSOR_ID_RE.fullmatch(sensor_id):
        raise ProjectValidationError("sensor_id invalido")
    asset_id = _text(item.get("asset_id"), field="asset_id", max_len=64, required=True)
    if asset_id not in set(asset_ids):
        raise ProjectValidationError(f"sensor {sensor_id} referencia activo inexistente: {asset_id}")
    kind = _text(item.get("kind"), field="kind", max_len=32, required=True)
    sample_rate = _finite(item.get("sample_rate_hz", 16000), field="sample_rate_hz")
    bandwidth = _finite(item.get("bandwidth_hz", sample_rate / 2.0), field="bandwidth_hz")
    if sample_rate <= 0 or bandwidth <= 0:
        raise ProjectValidationError("frecuencias del sensor invalidas")
    if bandwidth > sample_rate / 2.0:
        raise ProjectValidationError("bandwidth_hz supera Nyquist (sample_rate_hz/2)")
    channels_value = item.get("channels", 1)
    if isinstance(channels_value, bool) or not isinstance(channels_value, int) or channels_value < 1 or channels_value > 1024:
        raise ProjectValidationError("channels invalido")
    provenance = item.get("provenance", "unknown")
    if provenance not in PROVENANCES:
        raise ProjectValidationError("procedencia de sensor invalida")
    calibration = _text(
        item.get("calibration_status", "uncalibrated"),
        field="calibration_status", max_len=64, default="uncalibrated",
    ) or "uncalibrated"
    return {
        "project_id": project_id,
        "sensor_id": sensor_id,
        "asset_id": asset_id,
        "kind": kind,
        "sample_rate_hz": sample_rate,
        "channels": channels_value,
        "bandwidth_hz": bandwidth,
        "calibration_status": calibration,
        "provenance": provenance,
    }


def validate_project_metadata(payload: Dict[str, Any], *, partial: bool = False) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise ProjectValidationError("datos de proyecto invalidos")
    clean: Dict[str, Any] = {}
    if not partial or "name" in payload:
        clean["name"] = _text(payload.get("name"), field="name", max_len=200, required=True)
    for field, max_len in (("company", 200), ("plant", 200), ("description", 4000)):
        if not partial or field in payload:
            clean[field] = _text(payload.get(field, ""), field=field, max_len=max_len)
    if not partial or "environment" in payload:
        clean["environment"] = validate_environment(payload.get("environment", "experimental"))
    if "capture_scope" in payload:
        clean["capture_scope"] = validate_capture_scope(payload.get("capture_scope"))
    return clean


def clean_row(row) -> Dict[str, Any]:
    item = dict(row)
    item.pop("project_id", None)
    item.pop("owner_user_id", None)
    return item


def project_counts(conn, project_id: str) -> Dict[str, int]:
    return {
        "assets": int(conn.execute(select(func.count()).select_from(assets_table).where(assets_table.c.project_id == project_id)).scalar() or 0),
        "sensors": int(conn.execute(select(func.count()).select_from(sensors_table).where(sensors_table.c.project_id == project_id)).scalar() or 0),
        "readings": int(conn.execute(select(func.count()).select_from(readings_table).where(readings_table.c.project_id == project_id)).scalar() or 0),
        "reports": int(conn.execute(select(func.count()).select_from(reports_table).where(reports_table.c.project_id == project_id)).scalar() or 0),
        "captures": int(conn.execute(select(func.count()).select_from(captures).where(captures.c.project_id == project_id)).scalar() or 0),
    }


def member_role(conn, project_id: str, user_id: int) -> Optional[str]:
    return conn.execute(
        select(project_members_table.c.role).where(
            project_members_table.c.project_id == project_id,
            project_members_table.c.user_id == user_id,
        )
    ).scalar()


def _project_row(conn, project_id: str):
    return conn.execute(
        select(projects_table).where(projects_table.c.project_id == project_id)
    ).mappings().first()


def require_project_access(
    conn, user: Optional[dict], project_id: str, *, write: bool = False, admin: bool = False,
):
    require_global(user, "write" if write else "read")
    row = _project_row(conn, project_id)
    if row is None:
        raise ProjectNotFound(f"proyecto no encontrado: {project_id}")
    role = member_role(conn, project_id, int(user["user_id"]))
    if role is None:
        raise ProjectNotFound(f"proyecto no encontrado: {project_id}")
    if admin and role != "admin":
        raise ProjectForbidden("se requiere rol admin del proyecto")
    if write and role not in ("operator", "admin"):
        raise ProjectForbidden("se requiere rol operador o admin del proyecto")
    return row, role


def _serialize_project(row, *, assets=None, sensors=None, counts=None, active=None, role=None) -> Dict[str, Any]:
    scope = json.loads(row["capture_scope"]) if row.get("capture_scope") else None
    return {
        "role": role,
        "project_id": row["project_id"],
        "name": row["name"],
        "company": row["company"],
        "plant": row["plant"],
        "description": row["description"],
        "environment": row["environment"],
        "capture_scope": scope,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "revision": int(row["revision"]),
        "assets": assets if assets is not None else [],
        "sensors": sensors if sensors is not None else [],
        "counts": counts or {},
        "active": active,
    }


def _active_project_id(conn, user_id: int) -> Optional[str]:
    return conn.execute(
        select(active_projects_table.c.project_id).where(active_projects_table.c.user_id == user_id)
    ).scalar()


def _project_detail(conn, row, *, user_id: Optional[int] = None, role: Optional[str] = None) -> Dict[str, Any]:
    pid = row["project_id"]
    if role is None and user_id is not None:
        role = member_role(conn, pid, user_id)
    assets = [clean_row(r) for r in conn.execute(
        select(assets_table).where(assets_table.c.project_id == pid).order_by(assets_table.c.asset_id)
    ).mappings().all()]
    sensors = [clean_row(r) for r in conn.execute(
        select(sensors_table).where(sensors_table.c.project_id == pid).order_by(sensors_table.c.sensor_id)
    ).mappings().all()]
    active = False
    if user_id is not None:
        active = _active_project_id(conn, user_id) == pid
    return _serialize_project(
        row, assets=assets, sensors=sensors, counts=project_counts(conn, pid),
        active=active, role=role,
    )


def list_projects(engine, user: Optional[dict]) -> Dict[str, Any]:
    require_global(user, "read")
    uid = int(user["user_id"])
    with engine.connect() as conn:
        rows = conn.execute(
            select(projects_table, project_members_table.c.role.label("_member_role"))
            .join(project_members_table, project_members_table.c.project_id == projects_table.c.project_id)
            .where(project_members_table.c.user_id == uid)
            .order_by(projects_table.c.updated_at.desc(), projects_table.c.name)
        ).mappings().all()
        active = _active_project_id(conn, uid)
        items = []
        for row in rows:
            counts = project_counts(conn, row["project_id"])
            scope = json.loads(row["capture_scope"]) if row["capture_scope"] else None
            items.append({
                "project_id": row["project_id"],
                "name": row["name"],
                "company": row["company"],
                "plant": row["plant"],
                "description": row["description"],
                "environment": row["environment"],
                "capture_scope": scope,
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "revision": int(row["revision"]),
                "counts": counts,
                "active": active == row["project_id"],
                "role": row["_member_role"],
            })
    return {"projects": items, "active_project_id": active}


def get_project(engine, user: Optional[dict], project_id: str) -> Dict[str, Any]:
    require_global(user, "read")
    with engine.connect() as conn:
        row, role = require_project_access(conn, user, project_id)
        return _project_detail(conn, row, user_id=int(user["user_id"]), role=role)


def _new_project_id(conn) -> str:
    for _ in range(5):
        candidate = f"PRJ-{uuid.uuid4().hex[:12].upper()}"
        if _project_row(conn, candidate) is None:
            return candidate
    raise ProjectConflict("no se pudo generar identidad unica")


def _insert_assets_sensors(conn, project_id: str, assets: Optional[List[dict]], sensors: Optional[List[dict]]) -> Tuple[List[dict], List[dict]]:
    validated_assets = [validate_asset(item, project_id=project_id) for item in (assets or [])]
    asset_ids = [item["asset_id"] for item in validated_assets]
    if len(set(asset_ids)) != len(asset_ids):
        raise ProjectValidationError("asset_id duplicado")
    validated_sensors = [
        validate_sensor(item, asset_ids=asset_ids, project_id=project_id)
        for item in (sensors or [])
    ]
    sensor_ids = [item["sensor_id"] for item in validated_sensors]
    if len(set(sensor_ids)) != len(sensor_ids):
        raise ProjectValidationError("sensor_id duplicado")
    if validated_assets:
        conn.execute(insert(assets_table), validated_assets)
    if validated_sensors:
        conn.execute(insert(sensors_table), validated_sensors)
    return validated_assets, validated_sensors


def register_project_owner(conn, project_id: str, user_id: int, now: str) -> None:
    if conn.dialect.name == "postgresql":
        ok = conn.execute(
            text("SELECT f10_register_project_owner(:p, :u)"),
            {"p": project_id, "u": user_id},
        ).scalar()
        if not ok:
            raise ProjectValidationError("no se pudo registrar el administrador del proyecto")
    else:
        conn.execute(insert(project_members_table).values(
            project_id=project_id, user_id=user_id, role="admin", created_at=now
        ))


def create_project(engine, user: Optional[dict], payload: Dict[str, Any]) -> Dict[str, Any]:
    require_global(user, "write")
    if not isinstance(payload, dict):
        raise ProjectValidationError("datos de proyecto invalidos")
    allowed = {"name", "company", "plant", "description", "environment", "capture_scope", "assets", "sensors"}
    extra = set(payload) - allowed
    if extra:
        raise ProjectValidationError(f"campos no permitidos: {', '.join(sorted(extra))}")
    metadata_clean = validate_project_metadata(payload)
    environment = metadata_clean["environment"]
    scope = metadata_clean.get("capture_scope")
    if scope is not None and environment != "physical_acquisition":
        raise ProjectValidationError("capture_scope solo se admite en entorno physical_acquisition")
    uid = int(user["user_id"])
    now = now_iso()
    assets = payload.get("assets")
    sensors = payload.get("sensors")
    if assets is None:
        assets = []
    if sensors is None:
        sensors = []
    if not isinstance(assets, list):
        raise ProjectValidationError("assets debe ser una lista")
    if not isinstance(sensors, list):
        raise ProjectValidationError("sensors debe ser una lista")
    with engine.begin() as conn:
        project_id = _new_project_id(conn)
        validated_assets = [validate_asset(item, project_id=project_id) for item in assets]
        asset_ids = [item["asset_id"] for item in validated_assets]
        if len(set(asset_ids)) != len(asset_ids):
            raise ProjectValidationError("asset_id duplicado")
        validated_sensors = [
            validate_sensor(item, asset_ids=asset_ids, project_id=project_id)
            for item in (sensors or [])
        ]
        sensor_ids = [item["sensor_id"] for item in validated_sensors]
        if len(set(sensor_ids)) != len(sensor_ids):
            raise ProjectValidationError("sensor_id duplicado")
        conn.execute(insert(projects_table).values(
            project_id=project_id,
            name=metadata_clean["name"],
            company=metadata_clean["company"],
            plant=metadata_clean["plant"],
            description=metadata_clean["description"],
            environment=environment,
            owner_user_id=uid,
            capture_scope=json.dumps(scope, sort_keys=True, separators=(",", ":"), ensure_ascii=False) if scope else None,
            created_at=now,
            updated_at=now,
            revision=1,
        ))
        register_project_owner(conn, project_id, uid, now)
        if validated_assets:
            conn.execute(insert(assets_table), validated_assets)
        if validated_sensors:
            conn.execute(insert(sensors_table), validated_sensors)
        row = _project_row(conn, project_id)
        return _project_detail(conn, row, user_id=uid, role="admin")


def _sync_children(conn, project_id: str, payload: Dict[str, Any]) -> None:
    assets_given = "assets" in payload
    sensors_given = "sensors" in payload

    existing_assets = {
        r["asset_id"] for r in conn.execute(
            select(assets_table.c.asset_id).where(assets_table.c.project_id == project_id)
        ).mappings().all()
    }
    existing_sensors = {
        r["sensor_id"]: r["asset_id"] for r in conn.execute(
            select(sensors_table.c.sensor_id, sensors_table.c.asset_id).where(
                sensors_table.c.project_id == project_id
            )
        ).mappings().all()
    }

    if assets_given:
        raw_assets = payload.get("assets")
        if not isinstance(raw_assets, list):
            raise ProjectValidationError("assets debe ser una lista")
        new_assets = [validate_asset(item, project_id=project_id) for item in raw_assets]
        new_asset_ids = [item["asset_id"] for item in new_assets]
        if len(set(new_asset_ids)) != len(new_asset_ids):
            raise ProjectValidationError("asset_id duplicado")
    else:
        new_asset_ids = list(existing_assets)

    if sensors_given:
        raw_sensors = payload.get("sensors")
        if not isinstance(raw_sensors, list):
            raise ProjectValidationError("sensors debe ser una lista")
        new_asset_set = set(new_asset_ids) | existing_assets
        new_sensors = [validate_sensor(item, asset_ids=new_asset_set, project_id=project_id) for item in raw_sensors]
        new_sensor_ids = [item["sensor_id"] for item in new_sensors]
        if len(set(new_sensor_ids)) != len(new_sensor_ids):
            raise ProjectValidationError("sensor_id duplicado")
    else:
        new_sensors = None
        new_sensor_ids = None

    # Altas y modificaciones de activos antes que sus sensores (integridad FK).
    if assets_given:
        for item in new_assets:
            exists = item["asset_id"] in existing_assets
            values = {k: v for k, v in item.items() if k not in ("project_id", "asset_id")}
            if exists:
                conn.execute(update(assets_table).where(
                    assets_table.c.project_id == project_id,
                    assets_table.c.asset_id == item["asset_id"],
                ).values(**values))
            else:
                conn.execute(insert(assets_table).values(**item))

    if sensors_given:
        removed_sensor_ids = [sid for sid in existing_sensors if sid not in set(new_sensor_ids)]
        if removed_sensor_ids:
            referenced = conn.execute(
                select(readings_table.c.reading_id).where(
                    readings_table.c.project_id == project_id,
                    readings_table.c.sensor_id.in_(removed_sensor_ids),
                ).limit(1)
            ).first()
            if referenced:
                raise ProjectValidationError(
                    f"no se puede eliminar sensor con lecturas: {referenced[0]} pertenece a {removed_sensor_ids[0]}"
                )
            conn.execute(delete(sensors_table).where(
                sensors_table.c.project_id == project_id,
                sensors_table.c.sensor_id.in_(removed_sensor_ids),
            ))
        for item in new_sensors:
            exists = item["sensor_id"] in existing_sensors
            values = {k: v for k, v in item.items() if k not in ("project_id", "sensor_id")}
            if exists:
                previous_asset = existing_sensors[item["sensor_id"]]
                if previous_asset != item["asset_id"]:
                    has_readings = conn.execute(
                        select(readings_table.c.reading_id).where(
                            readings_table.c.project_id == project_id,
                            readings_table.c.sensor_id == item["sensor_id"],
                        ).limit(1)
                    ).first()
                    if has_readings:
                        raise ProjectValidationError(
                            f"no se puede reasignar el sensor {item['sensor_id']} a otro activo: "
                            "tiene lecturas historicas existentes"
                        )
                conn.execute(update(sensors_table).where(
                    sensors_table.c.project_id == project_id,
                    sensors_table.c.sensor_id == item["sensor_id"],
                ).values(**values))
            else:
                conn.execute(insert(sensors_table).values(**item))

    if assets_given:
        removed_asset_ids = [aid for aid in existing_assets if aid not in set(new_asset_ids)]
        if removed_asset_ids:
            referenced_reading = conn.execute(
                select(readings_table.c.reading_id).where(
                    readings_table.c.project_id == project_id,
                    readings_table.c.asset_id.in_(removed_asset_ids),
                ).limit(1)
            ).first()
            if referenced_reading:
                raise ProjectValidationError("no se puede eliminar activo con lecturas")
            referenced_sensor = conn.execute(
                select(sensors_table.c.sensor_id).where(
                    sensors_table.c.project_id == project_id,
                    sensors_table.c.asset_id.in_(removed_asset_ids),
                ).limit(1)
            ).first()
            if referenced_sensor:
                raise ProjectValidationError(
                    f"no se puede eliminar activo con sensores asociados: {referenced_sensor[0]}"
                )
            conn.execute(delete(assets_table).where(
                assets_table.c.project_id == project_id,
                assets_table.c.asset_id.in_(removed_asset_ids),
            ))


def update_project(engine, user: Optional[dict], project_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    require_global(user, "write")
    if not isinstance(payload, dict):
        raise ProjectValidationError("datos de proyecto invalidos")
    allowed = {
        "name", "company", "plant", "description", "environment", "capture_scope",
        "assets", "sensors", "revision",
    }
    extra = set(payload) - allowed
    if extra:
        raise ProjectValidationError(f"campos no permitidos: {', '.join(sorted(extra))}")
    metadata_payload = {k: v for k, v in payload.items() if k in {"name", "company", "plant", "description", "environment", "capture_scope"}}
    clean = validate_project_metadata(metadata_payload, partial=True)
    expected_revision = payload.get("revision")
    if expected_revision is None:
        raise ProjectValidationError("revision requerida para guardar configuracion")
    if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
        raise ProjectValidationError("revision invalida")
    has_changes = bool(clean) or "assets" in payload or "sensors" in payload
    if not has_changes:
        raise ProjectValidationError("sin cambios que guardar")
    uid = int(user["user_id"])
    with engine.begin() as conn:
        row, _role = require_project_access(conn, user, project_id, write=True)
        if conn.dialect.name == "postgresql":
            row = conn.execute(
                select(projects_table)
                .where(projects_table.c.project_id == project_id)
                .with_for_update()
            ).mappings().first()
        current_revision = int(row["revision"])
        if expected_revision != current_revision:
            raise ProjectConflict(
                f"conflicto de revision: esperada {expected_revision}, actual {current_revision}"
            )
        readings_count = int(conn.execute(
            select(func.count()).select_from(readings_table).where(readings_table.c.project_id == project_id)
        ).scalar() or 0)
        captures_count = int(conn.execute(
            select(func.count()).select_from(captures).where(captures.c.project_id == project_id)
        ).scalar() or 0)
        values: Dict[str, Any] = {}
        for field in ("name", "company", "plant", "description"):
            if field in clean:
                values[field] = clean[field]
        new_environment = clean.get("environment", row["environment"])
        old_scope_raw = row["capture_scope"]
        old_scope = json.loads(old_scope_raw) if old_scope_raw else None
        if "capture_scope" in clean:
            new_scope = clean["capture_scope"]
        else:
            new_scope = old_scope
        if new_scope is not None and new_environment != "physical_acquisition":
            raise ProjectValidationError("capture_scope solo se admite en entorno physical_acquisition")
        if new_environment != row["environment"] and (readings_count or captures_count):
            raise ProjectValidationError("no se puede cambiar el entorno de un proyecto con datos")
        if new_scope != old_scope and (readings_count or captures_count):
            raise ProjectValidationError("no se puede cambiar el alcance de captura con datos existentes")
        if "environment" in clean:
            values["environment"] = new_environment
        if "capture_scope" in clean:
            values["capture_scope"] = (
                json.dumps(new_scope, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                if new_scope is not None else None
            )
        _sync_children(conn, project_id, payload)
        values["updated_at"] = now_iso()
        values["revision"] = current_revision + 1
        updated = conn.execute(
            update(projects_table)
            .where(
                projects_table.c.project_id == project_id,
                projects_table.c.revision == current_revision,
            )
            .values(**values)
        )
        if updated.rowcount != 1:
            raise ProjectConflict("conflicto de actualizacion concurrente")
        new_row = _project_row(conn, project_id)
        return _project_detail(conn, new_row, user_id=uid, role=_role)


def duplicate_project(engine, user: Optional[dict], project_id: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    require_global(user, "write")
    payload = payload or {}
    if not isinstance(payload, dict) or set(payload) - {"name"}:
        raise ProjectValidationError("campos no permitidos en duplicacion")
    uid = int(user["user_id"])
    now = now_iso()
    with engine.begin() as conn:
        source, _role = require_project_access(conn, user, project_id)
        project_id_new = _new_project_id(conn)
        raw_name = (
            payload["name"]
            if "name" in payload and payload["name"] is not None
            else f"{source['name']} (copia)"[:200]
        )
        name = _text(
            raw_name,
            field="name", max_len=200, required=True,
        )
        conn.execute(insert(projects_table).values(
            project_id=project_id_new,
            name=name,
            company=source["company"],
            plant=source["plant"],
            description=source["description"],
            environment=source["environment"],
            owner_user_id=uid,
            capture_scope=source["capture_scope"],
            created_at=now,
            updated_at=now,
            revision=1,
        ))
        register_project_owner(conn, project_id_new, uid, now)
        _copy_project_rows(conn, project_id, project_id_new)
        row = _project_row(conn, project_id_new)
        return _project_detail(conn, row, user_id=uid, role="admin")


def _copy_project_rows(conn, source_id: str, target_id: str) -> None:
    # Se construye explicitamente para evitar ambiguedad de columnas.
    for table, cols in (
        (assets_table, ["asset_id", "name", "family", "zone", "x", "y", "width", "height", "description"]),
        (sensors_table, ["sensor_id", "asset_id", "kind", "sample_rate_hz", "channels", "bandwidth_hz", "calibration_status", "provenance"]),
        (readings_table, ["reading_id", "asset_id", "sensor_id", "recorded_at", "condition", "provenance", "signal_seed", "signal_sha256", "indicators", "acquisition_health", "metadata"]),
        (captures, ["reading_id", "session_key", "sequence", "header", "pcm", "pending"]),
        (reports_table, ["report_id", "content_sha256", "created_at", "payload"]),
    ):
        select_list = [literal(target_id).label("project_id")] + [table.c[col] for col in cols]
        stmt = insert(table).from_select(["project_id"] + cols, select(*select_list).where(table.c.project_id == source_id))
        conn.execute(stmt)


def delete_project(engine, user: Optional[dict], project_id: str, *, confirm: bool = False) -> Dict[str, Any]:
    require_global(user, "write")
    if confirm is not True:
        raise ProjectValidationError("confirmacion explicita requerida para eliminar el proyecto")
    with engine.begin() as conn:
        row, _role = require_project_access(conn, user, project_id, admin=True)
        if row is None:
            raise ProjectNotFound(f"proyecto no encontrado: {project_id}")
        for table in (captures, reports_table, readings_table, sensors_table, assets_table):
            conn.execute(delete(table).where(table.c.project_id == project_id))
        conn.execute(delete(active_projects_table).where(active_projects_table.c.project_id == project_id))
        conn.execute(delete(project_members_table).where(project_members_table.c.project_id == project_id))
        conn.execute(delete(projects_table).where(projects_table.c.project_id == project_id))
        return {"deleted": True, "project_id": project_id}


def activate_project(engine, user: Optional[dict], project_id: str) -> Dict[str, Any]:
    require_global(user, "read")
    uid = int(user["user_id"])
    with engine.begin() as conn:
        require_project_access(conn, user, project_id)
        existing = conn.execute(
            select(active_projects_table.c.user_id).where(active_projects_table.c.user_id == uid)
        ).first()
        values = {"project_id": project_id, "updated_at": now_iso()}
        if existing:
            conn.execute(update(active_projects_table).where(
                active_projects_table.c.user_id == uid
            ).values(**values))
        else:
            conn.execute(insert(active_projects_table).values(user_id=uid, **values))
    return {"active_project_id": project_id}


def deactivate_project(engine, user: Optional[dict]) -> Dict[str, Any]:
    require_global(user, "read")
    uid = int(user["user_id"])
    with engine.begin() as conn:
        conn.execute(delete(active_projects_table).where(active_projects_table.c.user_id == uid))
    return {"active_project_id": None}


def resolve_active_project(engine, user: Optional[dict]) -> Optional[str]:
    if not isinstance(user, dict) or user.get("user_id") is None:
        return None
    uid = int(user["user_id"])
    with engine.connect() as conn:
        pid = _active_project_id(conn, uid)
        if not pid:
            return None
        if member_role(conn, pid, uid) is None:
            return None
        if _project_row(conn, pid) is None:
            return None
        return pid


def assign_legacy_project(
    engine,
    user: Optional[dict],
    target_user_id: int,
    role: str = "admin",
    *,
    ip: Optional[str] = None,
) -> Dict[str, Any]:
    """Asignacion administrativa explicita y auditada del proyecto heredado.

    Solo un administrador global puede ejecutarla y solo afecta a legacy-f10;
    no concede acceso indiscriminado ni altera datos, hashes o alcance.
    """
    require_global(user, "admin")
    if role not in PROJECT_ROLES:
        raise ProjectValidationError("rol de proyecto invalido")
    if isinstance(target_user_id, bool) or not isinstance(target_user_id, int) or not 1 <= target_user_id <= 2**31 - 1:
        raise ProjectValidationError("user_id invalido")
    admin_id = int(user["user_id"])
    now = now_iso()
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            ok = conn.execute(
                text("SELECT f10_assign_legacy_project(:pid, :uid, :role)"),
                {"pid": LEGACY_PROJECT_ID, "uid": target_user_id, "role": role},
            ).scalar()
        else:
            exists = conn.execute(
                select(projects_table.c.project_id).where(
                    projects_table.c.project_id == LEGACY_PROJECT_ID
                )
            ).scalar()
            ok = bool(exists)
            if ok:
                existing = conn.execute(
                    select(project_members_table.c.role).where(
                        project_members_table.c.project_id == LEGACY_PROJECT_ID,
                        project_members_table.c.user_id == target_user_id,
                    )
                ).scalar()
                if existing:
                    conn.execute(update(project_members_table).where(
                        project_members_table.c.project_id == LEGACY_PROJECT_ID,
                        project_members_table.c.user_id == target_user_id,
                    ).values(role=role))
                else:
                    conn.execute(insert(project_members_table).values(
                        project_id=LEGACY_PROJECT_ID, user_id=target_user_id,
                        role=role, created_at=now,
                    ))
        if not ok:
            raise ProjectNotFound("proyecto heredado no disponible")
        try:
            from sqlalchemy.orm import Session
            from app.security.service import SecurityService
            security = SecurityService(engine)
            with Session(bind=conn) as session:
                security.append_audit(
                    session,
                    "LEGACY_PROJECT_ASSIGNED",
                    actor_user_id=admin_id,
                    session_id=user.get("session_id") if isinstance(user, dict) else None,
                    ip=ip,
                    detail={
                        "project_id": LEGACY_PROJECT_ID,
                        "target_user_id": target_user_id,
                        "role": role,
                    },
                )
        except Exception as exc:  # la asignacion y su auditoria son atomicas
            raise ProjectValidationError(
                "no se pudo registrar la auditoria de la asignacion; operacion revertida"
            ) from exc
    return {
        "project_id": LEGACY_PROJECT_ID,
        "user_id": target_user_id,
        "role": role,
        "audit_event": "LEGACY_PROJECT_ASSIGNED",
    }


def list_members(engine, user: Optional[dict], project_id: str) -> Dict[str, Any]:
    require_global(user, "read")
    with engine.connect() as conn:
        require_project_access(conn, user, project_id)
        rows = conn.execute(
            select(project_members_table)
            .where(project_members_table.c.project_id == project_id)
            .order_by(project_members_table.c.user_id)
        ).mappings().all()
    return {"members": [dict(row) for row in rows]}


def set_member(engine, user: Optional[dict], project_id: str, target_user_id: int, role: str) -> Dict[str, Any]:
    require_global(user, "write")
    if role not in PROJECT_ROLES:
        raise ProjectValidationError("rol de proyecto invalido")
    if isinstance(target_user_id, bool) or not isinstance(target_user_id, int) or not 1 <= target_user_id <= 2**31 - 1:
        raise ProjectValidationError("user_id invalido")
    now = now_iso()
    with engine.begin() as conn:
        require_project_access(conn, user, project_id, admin=True)
        existing = conn.execute(
            select(project_members_table.c.role).where(
                project_members_table.c.project_id == project_id,
                project_members_table.c.user_id == target_user_id,
            )
        ).scalar()
        if existing:
            if existing == "admin" and role != "admin":
                admins = int(conn.execute(
                    select(func.count()).select_from(project_members_table).where(
                        project_members_table.c.project_id == project_id,
                        project_members_table.c.role == "admin",
                    )
                ).scalar() or 0)
                if admins <= 1:
                    raise ProjectValidationError("el proyecto debe conservar al menos un administrador")
            conn.execute(update(project_members_table).where(
                project_members_table.c.project_id == project_id,
                project_members_table.c.user_id == target_user_id,
            ).values(role=role))
        else:
            conn.execute(insert(project_members_table).values(
                project_id=project_id, user_id=target_user_id, role=role, created_at=now
            ))
        return {"project_id": project_id, "user_id": target_user_id, "role": role}


def remove_member(engine, user: Optional[dict], project_id: str, target_user_id: int) -> Dict[str, Any]:
    require_global(user, "write")
    if isinstance(target_user_id, bool) or not isinstance(target_user_id, int) or not 1 <= target_user_id <= 2**31 - 1:
        raise ProjectValidationError("user_id invalido")
    with engine.begin() as conn:
        require_project_access(conn, user, project_id, admin=True)
        existing = conn.execute(
            select(project_members_table.c.role).where(
                project_members_table.c.project_id == project_id,
                project_members_table.c.user_id == target_user_id,
            )
        ).scalar()
        if existing is None:
            raise ProjectNotFound("miembro no encontrado")
        if existing == "admin":
            admins = int(conn.execute(
                select(func.count()).select_from(project_members_table).where(
                    project_members_table.c.project_id == project_id,
                    project_members_table.c.role == "admin",
                )
            ).scalar() or 0)
            if admins <= 1:
                raise ProjectValidationError("el proyecto debe conservar al menos un administrador")
        conn.execute(delete(project_members_table).where(
            project_members_table.c.project_id == project_id,
            project_members_table.c.user_id == target_user_id,
        ))
        conn.execute(delete(active_projects_table).where(
            active_projects_table.c.user_id == target_user_id,
            active_projects_table.c.project_id == project_id,
        ))
    return {"removed": True, "project_id": project_id, "user_id": target_user_id}
