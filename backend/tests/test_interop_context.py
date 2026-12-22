import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.routers.interop import Context, consult, receive


def test_private_context(tmp_path):
    source = "ma://controlcore/local/00000000-0000-4000-8000-000000000003"
    scope = tmp_path, source
    row = dict(asset_id="motor", observation_id="n1", source=source,
               observed_at="2026-01-01T00:00:00Z", kind="rms_dbfs", value=-10, unit="dBFS")
    item = Context(**row)
    for key, value in (("unit", "Pa"), ("observed_at", 0), ("observed_at", "2026-01-01T10:00:00")):
        with pytest.raises(ValidationError):
            Context(**{**row, key: value})
    assert receive(item, scope) == receive(item, scope)
    assert consult("n1", scope) == item
    with pytest.raises(HTTPException) as error:
        receive(Context(**dict(row, value=-11)), scope)
    assert error.value.status_code == 409


def test_authenticated_ingest_idempotent_and_calibrated(tmp_path):
    from app.routers.interop import Ingest, ingest

    source = "ma://mecatria/local/00000000-0000-4000-8000-000000000004"
    payload = Ingest(
        operating_states=[{"asset_id": "a1", "time_s": 0.0, "state": "running"}],
        acoustic_indicators=[{"asset_id": "a1", "time_s": 0.0, "indicator": "rms_pressure", "value": 0.02, "unit": "Pa"}],
        events=[], diagnostic_results=[],
    )
    first = ingest(payload, (tmp_path, source))
    second = ingest(payload, (tmp_path, source))
    assert first["sha256"] == second["sha256"] and first["created_at"] == second["created_at"]
    with pytest.raises(ValidationError):
        Ingest(operating_states=[], events=[], diagnostic_results=[],
               acoustic_indicators=[{"asset_id": "a1", "time_s": 0.0, "indicator": "rms_pressure", "value": -24.5, "unit": "dBFS"}])
