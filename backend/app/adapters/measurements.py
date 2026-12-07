"""Adaptador SQLAlchemy para el puerto ``MeasurementSource``."""

from __future__ import annotations

from typing import Dict, List

from sqlalchemy import text
from sqlalchemy.orm import Session


class SqlMeasurementSource:
    """Lee mediciones desde la tabla ``measurements`` sin exponer SQL al nucleo."""

    def __init__(self, session: Session):
        self.session = session

    def fetch_all(self) -> List[Dict]:
        rows = (
            self.session.execute(
                text(
                    "SELECT timestamp, value, frequency, status, source "
                    "FROM measurements ORDER BY timestamp"
                )
            )
            .mappings()
            .all()
        )
        return [dict(r) for r in rows]

    def fetch_recent(self, limit: int) -> List[Dict]:
        if limit < 1:
            raise ValueError(f"limit debe ser >= 1 (recibido {limit})")
        rows = (
            self.session.execute(
                text(
                    "SELECT timestamp, value, frequency, status, source "
                    "FROM measurements ORDER BY timestamp DESC LIMIT :n"
                ),
                {"n": limit},
            )
            .mappings()
            .all()
        )
        # Devolver en orden cronologico ascendente.
        return list(reversed([dict(r) for r in rows]))
