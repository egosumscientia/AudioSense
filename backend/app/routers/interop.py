"""Contexto externo privado por cuenta. No alimenta el motor acústico."""
import hashlib
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

router = APIRouter(prefix="/v3/platform/context")
ingest_router = APIRouter(prefix="/v3/platform/ingest")
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]


class Context(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(pattern=r"^ma://(controlcore|controltextile|smartenergy|mecatria|factorytwin)/[A-Za-z0-9_-]+/[a-f0-9-]{36}$")
    asset_id: Identifier
    observation_id: Identifier
    observed_at: AwareDatetime = Field(strict=False)
    kind: Literal["state", "speed", "active_power", "rms_dbfs"]
    value: Annotated[float, Field(strict=True, allow_inf_nan=False)] | Identifier
    unit: Literal["rpm", "W", "dBFS"] | None = None

    @field_validator("observed_at", mode="before")
    @classmethod
    def require_timestamp(cls, value):
        if not isinstance(value, str) or "T" not in value:
            raise ValueError("Se requiere fecha ISO con zona")
        return value

    @model_validator(mode="after")
    def check_quantity(self):
        units = {"speed": "rpm", "active_power": "W", "rms_dbfs": "dBFS"}
        if self.unit != units.get(self.kind) or isinstance(self.value, str) != (self.kind == "state"):
            raise ValueError("Magnitud, tipo o unidad incompatible")
        return self


class Ingest(BaseModel):
    """Sobre propuesto audiosense-proposed-v1 recibido de otra plataforma."""
    model_config = ConfigDict(extra="forbid")
    operating_states: list[dict[str, Any]]
    acoustic_indicators: list[dict[str, Any]]
    events: list[dict[str, Any]]
    diagnostic_results: list[dict[str, Any]]

    @staticmethod
    def _valid_number(value) -> bool:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            return False
        return math.isfinite(number)

    @classmethod
    def _valid_time_and_asset(cls, row):
        asset_id = row.get("asset_id")
        time_s = row.get("time_s")
        if (not isinstance(asset_id, str) or not asset_id
                or not cls._valid_number(time_s) or time_s < 0):
            return False
        return True

    @staticmethod
    def _finite_tree(value):
        if isinstance(value, float):
            return math.isfinite(value)
        if isinstance(value, bool) or value is None or isinstance(value, (int, str)):
            return True
        if isinstance(value, list):
            return all(Ingest._finite_tree(item) for item in value)
        if isinstance(value, dict):
            return all(
                isinstance(key, str) and Ingest._finite_tree(item)
                for key, item in value.items()
            )
        return False

    @model_validator(mode="after")
    def check_items(self):
        for row in self.operating_states:
            if not self._valid_time_and_asset(row) or (
                not isinstance(row.get("state"), str) or not row["state"]
            ):
                raise ValueError("Estado operativo inválido")
        for row in self.acoustic_indicators:
            value = row.get("value")
            if (not self._valid_time_and_asset(row)
                    or not self._valid_number(value)
                    or not isinstance(row.get("indicator"), str) or not row["indicator"]
                    or row.get("unit") not in {"Pa", "kPa", "dBFS"}):
                raise ValueError("Indicador acústico inválido")
            if row["indicator"] in {"rms_pressure", "peak_pressure"} and row["unit"] not in {"Pa", "kPa"}:
                raise ValueError("Presión acústica requiere unidad calibrada")
        for group in (self.events, self.diagnostic_results):
            for row in group:
                if not isinstance(row, dict):
                    raise ValueError("Registro inválido")
                if "asset_id" in row and (
                    not isinstance(row["asset_id"], str) or not row["asset_id"]
                ):
                    raise ValueError("Registro inválido")
                if "time_s" in row:
                    value = row["time_s"]
                    if not self._valid_number(value) or value < 0:
                        raise ValueError("Registro inválido")
                if not Ingest._finite_tree(row):
                    raise ValueError("Registro inválido")
        return self


def account(request: Request) -> tuple[Path, str]:
    actor = getattr(request.state, "user", None)
    if not actor or actor["role"] != "operator":
        raise HTTPException(403, "Se requiere cuenta operadora dedicada")
    source = json.loads(os.environ["AUDIOSENSE_CONTEXT_SOURCES"]).get(actor["username"])
    if not source:
        raise HTTPException(403, "Origen no habilitado")
    root = Path(os.environ["AUDIOSENSE_CONTEXT_DIR"])
    if not root.is_absolute() or not root.is_dir() or root.stat().st_mode & 0o077:
        raise HTTPException(503, "Se requiere directorio privado")
    namespace = hashlib.sha256(f'{actor["user_id"]}:{source}'.encode()).hexdigest()
    directory = root / namespace
    directory.mkdir(mode=0o700, exist_ok=True)
    return directory, source


@router.post("")
def receive(context: Context, scope=Depends(account)):
    directory, source = scope
    if context.source != source:
        raise HTTPException(403, "Origen no autorizado")
    data = context.model_dump_json().encode()
    digest = hashlib.sha256(data).hexdigest()
    target = directory / (context.observation_id + ".json")
    try:
        with NamedTemporaryFile(dir=directory) as tmp:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.link(tmp.name, target)
    except FileExistsError:
        if target.read_bytes() != data:
            raise HTTPException(409, "Identificador reutilizado con otros datos")
    return {"observation_id": context.observation_id, "sha256": digest}


@router.get("/{observation_id}", response_model=Context)
def consult(observation_id: Identifier, scope=Depends(account)):
    try:
        return Context.model_validate_json((scope[0] / (observation_id + ".json")).read_bytes())
    except FileNotFoundError:
        raise HTTPException(404, "Observación inexistente")
    except (ValidationError, ValueError, OSError) as exc:
        raise HTTPException(500, "Observación almacenada corrupta") from exc


@ingest_router.post("")
def ingest(payload: Ingest, scope=Depends(account)):
    """Ingesta periférica autenticada e idempotente por contenido (P-03)."""
    directory, source = scope
    storage = directory / "ingest"
    storage.mkdir(mode=0o700, exist_ok=True)
    canonical = json.dumps(payload.model_dump(), sort_keys=True, ensure_ascii=False,
                           separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(canonical).hexdigest()
    target = storage / (digest + ".json")
    try:
        with NamedTemporaryFile(dir=storage) as tmp:
            tmp.write(canonical)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.link(tmp.name, target)
    except FileExistsError:
        pass
    created_at = datetime.fromtimestamp(target.stat().st_mtime, timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "id": digest,
        "sha256": digest,
        "status": "accepted",
        "created_at": created_at,
        "source": source,
        "summary": {key: len(getattr(payload, key)) for key in (
            "operating_states", "acoustic_indicators", "events", "diagnostic_results")},
    }
