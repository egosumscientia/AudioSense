"""AS-VAL-01.3. Ejecutar exclusivamente desde as_val_013.sh."""
import csv
import hashlib
import io
import json
import math
import os
import struct
import subprocess as sp
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import Barrier

import httpx
import numpy as np
import psycopg

from app.industrial.capture import run_capture
from app.industrial.export import extract_pdf_text
from app.industrial.repository import PlatformRepository
from app.lab.acquisition import AcquiredFrame

env = os.environ
root = Path(env["WORK"])
scope = json.loads(env["AUDIOSENSE_CAPTURE_SCOPE"])
start = datetime(2026, 1, 1, tzinfo=timezone.utc)
stage = "inicio"
errors = []
sources = [(1000, .5), (1000, .25), (2000, .125)]
url = env["DATABASE_URL"]
assert url.startswith("postgresql+psycopg:") and env["PGHOST"] == str(root)
base = "/v3/platform/"


def generate():
    # Intérprete externo aislado, sin imports del proyecto.
    sp.run([sys.executable, "-I", "-c", """
import math, struct
for i,(f,a) in enumerate([(1000,.5),(1000,.25),(2000,.125)]):
    with open(str(i)+'.pcm','wb') as file:
        file.write(struct.pack('<2048d',*(a*math.sin(2*math.pi*f*k/16000) for k in range(2048))))
"""], check=True, cwd=root)


class PCM:
    """Lector de flujo PCM externo. Una entrega cada 64 ms."""
    def __init__(self, index, barrier=None):
        self.index = index
        self.barrier = barrier
        self.times = []

    def open(self):
        self.file = (root/f"{self.index}.pcm").open("rb")
        self.seq = 0
        return dict(sample_rate_hz=16000, channels=1, provenance="synthetic",
                    calibration_status="uncalibrated_simulation")

    def read(self, n):
        raw = self.file.read(n*8)
        if not raw:
            return None
        if not self.seq:
            if self.barrier:
                self.barrier.wait(timeout=10)
            self.clock = time.monotonic()
        time.sleep(max(0, self.clock+(self.seq+1)*.064-time.monotonic()))
        self.times.append(time.monotonic())
        k = self.seq
        self.seq += 1
        return AcquiredFrame(np.frombuffer(raw, dtype="<f8")[:, None], 16000, 1, k,
                             k*n, (np.arange(n)+k*n)/16000, {})

    def close(self):
        self.file.close()


def feed(repo, device, source, epoch):
    run_capture(repo, root/"edge", device, source, every=2,
                started_at=start+timedelta(seconds=epoch))


def pair(repo, epoch):
    barrier = Barrier(2)
    streams = [PCM(epoch, barrier), PCM(2, barrier)]
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(feed, repo, f"D{i+1}", src, epoch) for i, src in enumerate(streams)]
        for job in jobs:
            job.result()
    assert max(s.times[0] for s in streams) < min(s.times[1] for s in streams)


def check(x, y):
    errors.append(abs(x-y))
    assert errors[-1] <= 1e-8


def db_repo(name, config):
    return PlatformRepository(url.replace("/plant?", f"/{name}?"), capture_scope=config)


def pg(name="plant"):
    return psycopg.connect(dbname=name, host=str(root), user="val", autocommit=True)


def scalar(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()[0]


def ready(endpoint):
    with httpx.Client(trust_env=False, timeout=30) as c:
        for _ in range(60):
            try:
                response = c.get(endpoint)
                assert response.status_code == 200, response.status_code
                return
            except httpx.ConnectError:
                time.sleep(.25)
    raise RuntimeError("servicio")


def transaction(conn):
    with pg() as observer:
        try:
            with conn.transaction():
                conn.execute("UPDATE f10_readings SET condition='invalid' WHERE asset_id='M1'")
                assert scalar(observer, "SELECT count(*) FROM f10_readings WHERE condition='invalid'") == 0
                conn.execute("INSERT INTO f10_readings SELECT * FROM f10_readings LIMIT 1")
        except psycopg.errors.UniqueViolation:
            pass
        else:
            raise AssertionError
        assert scalar(observer, "SELECT count(*) FROM f10_readings WHERE condition='capture'") == 8


def interruption(repo):
    # Un bloqueo real detiene save_report después de confirmar la segunda lectura.
    with pg("second") as conn:
        with conn.transaction():
            conn.execute("LOCK TABLE f10_reports IN ACCESS EXCLUSIVE MODE")
            with sp.Popen([sys.executable, __file__, "worker"], stdout=sp.DEVNULL) as child:
                try:
                    for _ in range(150):
                        if scalar(conn, """SELECT count(*) FROM pg_locks WHERE NOT granted
                                          AND relation='f10_reports'::regclass"""):
                            break
                        assert child.poll() is None
                        time.sleep(.1)
                    else:
                        raise TimeoutError
                    assert scalar(conn, "SELECT count(*) FROM f10_capture WHERE pending") == 1
                    assert scalar(conn, "SELECT count(*) FROM f10_readings") == 2
                finally:
                    if child.poll() is None:
                        child.kill()
        assert repo.count("reports") == 0
        feed(repo, "D1", PCM(0), 0)
        assert repo.count("reports") == 1 and repo.count("readings") == 2
        assert scalar(conn, "SELECT count(*) FROM f10_capture WHERE pending") == 0
        raw = b"".join(bytes(r[0]) for r in conn.execute("SELECT pcm FROM f10_capture ORDER BY sequence"))
        assert raw == (root/"0.pcm").read_bytes()
        print("C2 interrupcion: 1 pendiente -> 0, 2048 muestras exactas, 2 lecturas, 1 informe")


def verify(conn, api):
    records = conn.execute("""SELECT r.reading_id, r.asset_id, r.recorded_at, r.signal_sha256,
        r.indicators, r.metadata, c.pcm, c.pending FROM f10_readings r JOIN f10_capture c USING(reading_id)
        ORDER BY r.asset_id, r.recorded_at""").fetchall()
    assert len(records) == 8
    levels = {}
    batches = {}
    for key, asset, ts, digest, values, header, pcm, pending in records:
        h = json.loads(header)
        epoch = int((datetime.fromisoformat(h["started_at"])-start).total_seconds())
        n = h["sequence"]
        index = epoch if asset == "M1" else 2
        f, a = sources[index]
        assert not pending and h["provenance"] == "synthetic" and h["device_id"] == "D"+asset[-1]
        assert ts == (start+timedelta(seconds=epoch, milliseconds=64*n)).isoformat()
        assert h["start_sample"] == n*1024 and h["complete"]
        expected = (root/f"{index}.pcm").read_bytes()[8192*n:8192*(n+1)]
        assert bytes(pcm) == expected and digest == hashlib.sha256(expected).hexdigest()
        signal = api.get(base+"signals", params=dict(asset_id=asset, reading_id=key)).raise_for_status().json()
        assert signal["signal_sha256"] == digest and signal["reading"]["indicators"] == json.loads(values)
        assert signal["waveform"]["amplitude"] == list(struct.unpack("<1024d", expected)[::2])
        assert signal["reading"]["indicator_meta"]["rms_dbfs"]["unit"] == "dBFS"
        spectrum = signal["spectrum"]
        check(spectrum["peak_hz"], f)
        check(spectrum["amplitude"][spectrum["freqs_hz"].index(f)], a)
        levels[key] = 20*math.log10(a/math.sqrt(2))
        for metric, y in dict(rms_amplitude=a/math.sqrt(2), peak_amplitude=a,
                              crest_factor=math.sqrt(2), dominant_hz=f, rms_dbfs=levels[key]).items():
            check(json.loads(values)[metric], y)
        batches.setdefault((asset, epoch), []).append(key)
    assert len(batches) == 4 and all(len(ids) == 2 for ids in batches.values())
    assert api.get(base+"signals", params=dict(asset_id="M2", reading_id=records[0][0])).status_code == 400
    assert api.get(base+"history", params={"provenance":"real"}).json()["items"] == []
    def reports():
        return [json.loads(r[0]) for r in conn.execute("SELECT payload FROM f10_reports")]
    auto = reports()
    assert len(auto) == 4
    assert sorted(r["evidence"]["reading_ids"] for r in auto) == sorted(batches.values())
    def validate(r):
        path = base+"reports/"+r["report_id"]
        assert api.get(path).raise_for_status().json() == r
        ids = r["evidence"]["reading_ids"]
        level = sum(levels[i] for i in ids)/len(ids)
        check(next(m["mean"] for m in r["metrics"] if m["metric"] == "rms_dbfs"), level)
        table = csv.reader(io.StringIO(api.get(path+"/csv").raise_for_status().text))
        check(float(next(line[5] for line in table if line[1:2] == ["rms_dbfs"])), level)
        pdf = api.get(path+"/pdf").raise_for_status().content
        assert pdf.startswith(b"%PDF") and f"media={level:.6g}" in extract_pdf_text(pdf)
    for report in auto:
        validate(report)
    ids = batches["M1",1]
    rid = next(r["report_id"] for r in auto if r["evidence"]["reading_ids"] == ids)
    print("PG/API: 8192 muestras, 8 hashes exactos, 4 lotes, max_error", max(errors))
    yield {"id":ids[-1], "report":rid}
    manual, = [r for r in reports() if r["author"] != "AudioSense"]
    assert manual["evidence"]["reading_ids"] == batches["M1",0]+ids
    validate(manual)
    print("Manual M1: 4 lecturas. CSV/PDF: 5 pares conformes. Max_error",max(errors))


def main():
    global stage
    if sys.argv[1:] == ["worker"]:
        feed(db_repo("second", dict(scope, company="C2")), "D1", PCM(0), 0)
        return
    generate()
    repo = PlatformRepository.configured()
    assert repo.engine.dialect.name == "postgresql" and repo.count("readings") == 0
    stage = "API"
    ready(env["NEXT_PUBLIC_API_URL"]+"/")
    with httpx.Client(base_url=env["NEXT_PUBLIC_API_URL"], trust_env=False) as api, pg() as conn:
        assert api.get(base+"dashboard").status_code == 401
        api.post("/auth/login", json=dict(username="val", password=env["AUDIOSENSE_BOOTSTRAP_ADMIN_PASSWORD"])).raise_for_status()
        stage = "concurrencia 1"
        pair(repo, 0)
        stage = "Next"
        ready(env["AUDIOSENSE_CORS_ORIGINS"])
        stage = "navegador"
        with sp.Popen(["node","scripts/as_val_013_browser.cjs"], stdin=sp.PIPE, stdout=sp.PIPE,
                      stderr=sp.DEVNULL, text=True) as browser:
            try:
                initial = browser.stdout.readline().strip()
                print("DOM",initial)
                assert initial == "before"
                stage = "concurrencia 2"
                pair(repo, 1)
                feed(repo, "D1", PCM(1), 1)
                try:
                    feed(repo, "D1", PCM(0), 1)
                except ValueError as exc:
                    assert "conflictivo" in str(exc)
                else:
                    raise AssertionError
                stage = "rollback"
                transaction(conn)
                stage = "correspondencia"
                checks = verify(conn, api)
                browser.stdin.write(json.dumps(next(checks))+"\n")
                browser.stdin.flush()
                stage = "aislamiento"
                second = db_repo("second", dict(scope, company="C2"))
                field = db_repo("field", dict(scope, provenance="real"))
                for configuration in [dict(scope, company="C2"), dict(scope, provenance="real"),
                                      dict(scope, devices={"D1":"M2"})]:
                    try:
                        db_repo("plant", configuration)
                    except ValueError as exc:
                        assert "alcance" in str(exc)
                    else:
                        raise AssertionError
                try:
                    feed(field, "D1", PCM(0), 0)
                except ValueError as exc:
                    assert "incompatible" in str(exc)
                else:
                    raise AssertionError
                assert field.count("readings") == field.count("reports") == 0
                stage = "interrupcion"
                interruption(second)
                key = second.query_readings()["items"][0]["reading_id"]
                assert repo.get_reading(key) is None and api.get(base+"history/"+key).status_code == 404
                assert api.get(base+"reports/"+second.reports()[0]["report_id"]).status_code == 404
                second.close()
                field.close()
                stage = "DOM"
                final = browser.stdout.readline().strip()
                print("DOM",final)
                assert final == "after"
                stage = "informe manual"
                assert next(checks, None) is None
            finally:
                if browser.poll() is None:
                    browser.stdin.close()
                    browser.wait(timeout=8)
    repo.close()
    print("EXP-01 OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        import traceback
        print("FALLO", stage, type(exc).__name__, [(Path(t.filename).name,t.lineno)
              for t in traceback.extract_tb(exc.__traceback__) if Path(t.filename).name in
              {"as_val_013.py","capture.py","repository.py","reports.py"}], file=sys.stderr)
        sys.exit(1)
