"""Simulador SINTETICO de laboratorio (no es ingesta industrial).

Genera una medicion sintetica cada INTERVAL_SECONDS y la marca con
``source = 'synthetic'``. Al alcanzar ``MAX_ROWS`` solo elimina filas
sinteticas: los datos reales nunca se borran ni modifican.
"""

import os
import random
import time
from datetime import datetime, timezone
from typing import Tuple

from sqlalchemy import text

from app.db import SessionLocal
from app.lab.safety import SYNTHETIC_SOURCE
from app.lab.synthetic import NORMAL_RANGES, ANOMALY_RANGES

MAX_ROWS = 10_000
INTERVAL_SECONDS = float(os.getenv("SIM_INTERVAL_SECONDS", "5"))
ANOMALY_RATE = float(os.getenv("SIM_ANOMALY_RATE", "0.05"))  # 5% anomalias
LOG_EVERY = int(os.getenv("SIM_LOG_EVERY", "1"))  # imprime cada N filas

def _sample_measurement() -> Tuple[float, float, str]:
    """Devuelve (value, frequency, status) simulados.

    ``value`` es amplitud lineal relativa (escala completa = 1.0) y
    ``frequency`` esta en Hz. No se generan SNR/flatness/bandas falsas: esas
    magnitudes deben calcularse desde audio real o marcarse como sinteticas.
    """
    is_anomaly = random.random() < ANOMALY_RATE
    ranges = ANOMALY_RANGES if is_anomaly else NORMAL_RANGES
    status = "Anomalo" if is_anomaly else "OK"

    # Usamos distribución gaussiana para mayor realismo
    mu_amp = sum(ranges["amplitude"]) / 2
    # Normal: sigma pequeña (estable), Anomalía: sigma mayor (inestabilidad)
    sigma_amp = (ranges["amplitude"][1] - ranges["amplitude"][0]) / (4 if is_anomaly else 8)

    mu_freq = sum(ranges["frequency"]) / 2
    sigma_freq = (ranges["frequency"][1] - ranges["frequency"][0]) / (4 if is_anomaly else 8)

    value = round(min(1.0, max(0.0, random.gauss(mu_amp, sigma_amp))), 4)
    freq = round(max(20, random.gauss(mu_freq, sigma_freq)), 1)
    return value, freq, status


def _ensure_space(db):
    """Si las filas SINTETICAS alcanzan MAX_ROWS, las limpia.

    Solo cuenta y elimina ``source = 'synthetic'``; las filas reales o de
    origen desconocido quedan intactas.
    """
    current = db.execute(
        text("SELECT COUNT(*) FROM measurements WHERE source = :source"),
        {"source": SYNTHETIC_SOURCE},
    ).scalar()
    if current and current >= MAX_ROWS:
        db.execute(
            text("DELETE FROM measurements WHERE source = :source"),
            {"source": SYNTHETIC_SOURCE},
        )
        db.commit()
        return True
    return False


def run_forever():
    """Bucle principal: genera y guarda una medición cada INTERVAL_SECONDS."""
    print(
        f"[sim] Iniciando simulador cada {INTERVAL_SECONDS}s, max filas {MAX_ROWS}, "
        f"anomaly rate {ANOMALY_RATE*100:.1f}%"
    )
    total_inserted = 0
    try:
        while True:
            with SessionLocal() as db:
                reset = _ensure_space(db)
                if reset:
                    print("[sim] Filas sinteticas alcanzaron el limite; solo se limpiaron datos sinteticos.")
                value, freq, status = _sample_measurement()
                db.execute(
                    text(
                        """
                        INSERT INTO measurements
                            (timestamp, value, frequency, status, source)
                        VALUES (:ts, :value, :freq, :status, :source)
                        """
                    ),
                    {
                        "ts": datetime.now(timezone.utc),
                        "value": value,
                        "freq": freq,
                        "status": status,
                        "source": SYNTHETIC_SOURCE,
                    },
                )
                db.commit()
                total_inserted += 1
                if total_inserted % LOG_EVERY == 0:
                    print(
                        f"[sim] +1 fila (total {total_inserted}): status={status}, "
                        f"value={value}, freq={freq} Hz"
                    )
            time.sleep(INTERVAL_SECONDS)
    except KeyboardInterrupt:
        print("\n[sim] Detenido por usuario.")


if __name__ == "__main__":
    run_forever()
