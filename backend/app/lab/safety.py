"""Guardas de seguridad del laboratorio.

Las operaciones experimentales deben:
- estar habilitadas explicitamente via ``ALLOW_LAB_OPERATIONS``;
- afectar unicamente filas con ``source = 'synthetic'``.
"""

from __future__ import annotations

import os

from sqlalchemy import text

LAB_ENV_VAR = "ALLOW_LAB_OPERATIONS"
SYNTHETIC_SOURCE = "synthetic"


class LabOperationDisabled(RuntimeError):
    """La operacion experimental no esta habilitada."""


def lab_enabled() -> bool:
    return os.getenv(LAB_ENV_VAR, "").strip().lower() in {"1", "true", "yes", "on"}


def require_lab_enabled() -> None:
    if not lab_enabled():
        raise LabOperationDisabled(
            "Operacion de laboratorio deshabilitada. "
            f"Define {LAB_ENV_VAR}=1 para habilitarla."
        )


def delete_synthetic_measurements(db, *, commit: bool = True) -> int:
    """Borra solo filas sinteticas; nunca datos reales o desconocidos.

    ``commit=False`` permite agrupar borrado e insercion en una unica
    transaccion; el llamador decide el commit o rollback.
    """
    result = db.execute(
        text("DELETE FROM measurements WHERE source = :source"),
        {"source": SYNTHETIC_SOURCE},
    )
    if commit:
        db.commit()
    else:
        db.flush()
    return int(result.rowcount or 0)


def count_synthetic_measurements(db) -> int:
    return int(
        db.execute(
            text("SELECT COUNT(*) FROM measurements WHERE source = :source"),
            {"source": SYNTHETIC_SOURCE},
        ).scalar()
        or 0
    )
