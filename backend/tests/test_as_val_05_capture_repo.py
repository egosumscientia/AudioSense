"""AS-VAL-05: fachada de persistencia usada por la captura industrial."""

from __future__ import annotations

from app.industrial.repository import PlatformRepository


def test_fachada_de_captura_persiste_y_reanuda(tmp_path):
    url = f"sqlite+pysqlite:///{tmp_path / 'capture.db'}"
    repo = PlatformRepository(
        url=url,
        seed=False,
        capture_scope={
            "company": "ACME",
            "provenance": "synthetic",
            "devices": {"dev1": "asset1"},
        },
    )
    try:
        header = {"sequence": 1, "device_id": "dev1", "complete": True}
        repo.insert_capture_block(
            reading_id="r1",
            session_key="s1",
            sequence=1,
            header=header,
            pcm=b"abc",
        )
        assert repo.latest_capture_header("s1") == header
        assert repo.saved_capture_header("r1") == header
        assert repo.pending_capture_pcm("r1") == b"abc"
        assert repo.pending_capture_headers() == [header]

        repo.insert_capture_reading(
            reading_id="r1",
            asset_id="asset1",
            sensor_id="asset1-mic",
            recorded_at="2026-12-13T00:00:00+00:00",
            provenance="synthetic",
            signal_sha256="0" * 64,
            indicators={"rms_dbfs": -20.0},
            health={"status": "online"},
            metadata=header,
        )
        assert repo.get_reading("r1")["indicators"]["rms_dbfs"] == -20.0

        repo.mark_capture_published("r1")
        assert repo.pending_capture_pcm("r1") is None
        assert repo.pending_capture_headers() == []
    finally:
        repo.close()
