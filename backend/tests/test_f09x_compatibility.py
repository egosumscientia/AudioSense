"""F09.8: matriz de compatibilidad sin sobredeclaracion."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "docs" / "industrial" / "inventory.json"
EVIDENCE = ROOT / "docs" / "evidence" / "f09_expanded"


def test_perfiles_y_evidencia_existen():
    data = json.loads(INVENTORY.read_text(encoding="utf-8"))
    assert data["counts"]["by_level"].get("C4", 0) == 0
    assert data["counts"]["by_level"].get("C5", 0) == 0
    assert data["validation_profiles"]
    for profile in data["validation_profiles"]:
        for name in profile["evidence"].split("; "):
            path = name.split(": ")[-1]
            assert (ROOT / path).exists(), path
        assert profile["level"] in {"C2", "C3"}


def test_c3_solo_en_elementos_con_evidencia():
    data = json.loads(INVENTORY.read_text(encoding="utf-8"))
    rows = {
        row["id"]: row
        for category in data["categories"].values()
        for row in category
    }
    for profile in data["validation_profiles"]:
        for item_id in profile["item_ids"]:
            assert rows[item_id]["level"] == profile["level"]
            assert profile["id"] in rows[item_id]["validation_profiles"]
            assert "Evidencia:" in rows[item_id]["evidence"]


def test_clases_no_se_inflan_por_simulacion():
    data = json.loads(INVENTORY.read_text(encoding="utf-8"))
    assert data["counts"]["by_level"].get("C4", 0) == 0
    assert data["counts"]["by_level"].get("C5", 0) == 0
    for category in data["categories"].values():
        for row in category:
            if row["level"] in {"C2", "C3"}:
                assert row.get("validation_profiles") or row["category"] in {"interfaces", "protocols"}
