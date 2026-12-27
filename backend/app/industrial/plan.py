"""Plano industrial 2D propio F10.6, sin motores CAD.

La geometria es declarativa y acotada. El movimiento se valida en el servidor
para que una interfaz de teclado o puntero no pueda situar un activo fuera del
plano.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.industrial.dashboard import STATUS_PRIORITY
from app.industrial.repository import PlatformRepository

PLAN_BOUNDS = (640.0, 420.0)
ZONES: List[Dict[str, Any]] = [
    {"zone_id": "zona-a", "label": "Zona A - Extraccion y refrigeracion",
     "x": 24, "y": 24, "width": 592, "height": 150},
    {"zone_id": "zona-b", "label": "Zona B - Aire y accionamiento",
     "x": 24, "y": 236, "width": 592, "height": 150},
]


def _status(repo: PlatformRepository, asset_id: str) -> str:
    statuses = [
        str(reading["acquisition_health"].get("status", "unknown"))
        for reading in repo.latest_readings(asset_id)
    ]
    if not statuses:
        return "unknown"
    return max(statuses, key=lambda s: STATUS_PRIORITY.get(s, 0))


def build_plan(repo: PlatformRepository) -> Dict[str, Any]:
    assets = []
    for asset in repo.assets():
        assets.append(
            {
                **asset,
                "status": _status(repo, asset["asset_id"]),
                "href": f"#/history?asset={asset['asset_id']}",
                "aria_label": (
                    f"{asset['name']}, zona {asset['zone']}, "
                    f"estado {_status(repo, asset['asset_id'])}. "
                    "Use flechas para mover y Enter para seleccionar."
                ),
            }
        )
    return {
        "schema_version": "f10.6",
        "revision": repo.project_revision(),
        "bounds": {"width": PLAN_BOUNDS[0], "height": PLAN_BOUNDS[1]},
        "zones": ZONES,
        "assets": assets,
        "interaction": {
            "pointer": "arrastrar para mover y hacer clic para seleccionar",
            "keyboard": {
                "ArrowLeft": "mover 10 px a la izquierda",
                "ArrowRight": "mover 10 px a la derecha",
                "ArrowUp": "mover 10 px arriba",
                "ArrowDown": "mover 10 px abajo",
                "Enter": "seleccionar activo",
                "Escape": "cancelar seleccion",
            },
            "step_px": 10,
        },
        "textual_alternative": [
            {
                "asset_id": asset["asset_id"],
                "name": asset["name"],
                "zone": asset["zone"],
                "position": {"x": asset["x"], "y": asset["y"]},
                "status": asset["status"],
                "history_href": asset["href"],
            }
            for asset in assets
        ],
        "not_spl": True,
        "not_a_diagnosis": True,
    }


def move_asset(
    repo: PlatformRepository, asset_id: str, x: float, y: float,
    revision: Optional[int] = None,
) -> Dict[str, Any]:
    repo.move_asset(
        asset_id, x, y, bounds=PLAN_BOUNDS, expected_revision=revision
    )
    return build_plan(repo)
