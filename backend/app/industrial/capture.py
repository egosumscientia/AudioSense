"""Publicación continua F09 → F10. Un productor por dispositivo y sesión."""
from __future__ import annotations

import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from app.acquisition.adapters.usb_audio import (
    SoundDeviceUsbAudioDevice, UsbAudioAdapter, UsbAudioConfig, VirtualUsbAudioDevice,
)
from app.acquisition.contracts import ChannelQuality, ChannelSpec, DeviceSpec, SampledSignal
from app.acquisition.ingestion import IngestionService
from app.acquisition.registry import DeviceRegistry
from app.industrial.fixtures import indicators_for_signal
from app.industrial.reports import build_report
from app.industrial.repository import PlatformRepository, digest_items

UNIT = "amplitud digital (FS=1.0)"
RATE = 16000
BLOCK = 1024


class CaptureSession:
    """Una ventana por bloque mono. El origen UTC corresponde a la muestra cero."""

    def __init__(self, repo, root, device, started_at, every=0):
        scope = repo.capture_scope
        if not scope or not isinstance(scope.get("devices"), dict) or device not in scope["devices"]:
            raise ValueError("dispositivo sin asignacion")
        if (
            not isinstance(started_at, datetime)
            or started_at.utcoffset() is None
            or type(every) is not int
            or not 0 <= every <= 1000
        ):
            raise ValueError("se requiere origen UTC y periodo de 0 a 1000 bloques")
        self.repo = repo
        self.device = device
        self.asset = scope["devices"][device]
        self.origin = scope["provenance"]
        self.calibration = "unknown" if self.origin == "real" else "uncalibrated_simulation"
        self.started = started_at.astimezone(timezone.utc)
        self.every = every
        self.key = digest_items([scope["company"], self.origin, device, self.asset, self.started.isoformat()])
        self.session_id = int(self.key[:15], 16)
        registry = DeviceRegistry()
        registry.register(DeviceSpec(
            device, "audio", "mono", "usb_audio", "USB", "UAC", provenance=self.origin,
            channels=(ChannelSpec("ch0", device, "Audio", "audio", UNIT, sample_rate_hz=RATE),)))
        self.ingestion = IngestionService(registry, Path(root) / self.key, fsync_each=True)

    def _id(self, sequence):
        return digest_items([self.key, sequence])

    def __enter__(self):
        self.ingestion.open()
        try:
            self.last = self.repo.latest_capture_header(self.key)
            if self.last and self.last["every"] != self.every:
                raise ValueError("periodo incompatible con la sesion")
            if self.last:
                self._resume()
            return self
        except BaseException:
            self.ingestion.close()
            raise

    def __exit__(self, *args):
        self.ingestion.close()

    def _resume(self):
        # La escritura es síncrona. Solo puede quedar pendiente el último bloque.
        key = self._id(self.last["sequence"])
        pcm = self.repo.pending_capture_pcm(key)
        if pcm is not None:
            h = self.last
            signal = SampledSignal(
                device_id=self.device, stream_id="audio", sequence=h["sequence"],
                start_sample=h["start_sample"], sample_rate_hz=RATE, channel_ids=("ch0",),
                acquired_monotonic_ns=h["acquired_monotonic_ns"], device_time_ns=h["device_time_ns"],
                payload=np.frombuffer(pcm, dtype="<f8"), units=(UNIT,),
                quality=tuple(ChannelQuality(**q) for q in h["quality"]),
                provenance=self.origin, calibration_status=self.calibration, session_id=self.session_id)
            if signal.sidecar()["payload_sha256"] != h["payload_sha256"]:
                raise RuntimeError("PCM pendiente corrupto")
            self._publish(signal, h)

    def accept(self, signal):
        if not hasattr(signal, "device_id"):
            raise ValueError("captura ajena o formato incompatible")
        if (signal.device_id != self.device or signal.stream_id != "audio"
                or signal.channel_ids != ("ch0",) or signal.units != (UNIT,)
                or signal.provenance != self.origin or signal.calibration_status != self.calibration
                or signal.session_id not in (None, self.session_id)
                or signal.sample_rate_hz != RATE or signal.n_samples < 8
                or signal.n_samples > BLOCK or signal.sequence != int(signal.sequence)
                or signal.start_sample != int(signal.start_sample)):
            raise ValueError("captura ajena o formato incompatible")
        signal = replace(signal, session_id=self.session_id, payload=signal.payload.copy())
        header = dict(signal.sidecar(), samples=signal.n_samples, session_key=self.key,
                      every=self.every, started_at=self.started.isoformat(), capture=True,
                      data_class="field_measurement" if self.origin == "real" else "synthetic",
                      not_spl=True)
        seq = header["sequence"]
        key = self._id(seq)
        if self.last and seq <= self.last["sequence"]:
            saved = self.repo.saved_capture_header(key)
            if not saved or any(saved[k] != v for k, v in header.items()
                                if k != "acquired_monotonic_ns"):
                raise ValueError("reenvio conflictivo o fuera de orden")
            self._resume()
            return key
        expected = self.last["start_sample"] + self.last["samples"] if self.last else 0
        missing = signal.start_sample - expected
        if missing < 0:
            raise ValueError("muestras solapadas")
        header["missing_samples"] = int(missing)
        header["missing_blocks"] = seq - (self.last["sequence"] + 1 if self.last else 0)
        header["complete"] = (not missing and not header["missing_blocks"]
                              and signal.n_samples == BLOCK and not signal.quality[0].flags
                              and signal.quality[0].status.value == "good")
        self.repo.insert_capture_block(
            reading_id=key,
            session_key=self.key,
            sequence=seq,
            header=header,
            pcm=signal.payload.astype("<f8", copy=False).tobytes(),
        )
        self.last = header
        self._publish(signal, header)
        return key

    def _publish(self, signal, header):
        seq = header["sequence"]
        key = self._id(seq)
        outcome = self.ingestion.ingest_signal(signal)
        if not (outcome.written or outcome.duplicate):
            raise RuntimeError("bloque no confirmado por F09")
        if outcome.duplicate:
            self.ingestion.stores.quality.append(signal.block_id, signal.sidecar())
        timestamp = self.started + timedelta(seconds=header["start_sample"] / RATE)
        if self.repo.get_reading(key) is None:
            indicators = indicators_for_signal(signal.payload, RATE)
            health = {"status": "online" if header["complete"] else "degraded",
                      "lost_samples": header["missing_samples"], "gap_blocks": header["missing_blocks"]}
            self.repo.insert_capture_reading(
                reading_id=key,
                asset_id=self.asset,
                sensor_id=self.asset + "-mic",
                recorded_at=timestamp.isoformat(),
                provenance=self.origin,
                signal_sha256=header["payload_sha256"],
                indicators=indicators,
                health=health,
                metadata=header,
            )
        if self.every and (seq+1) % self.every == 0:
            ids = [self._id(n) for n in range(seq+1-self.every, seq+1)]
            batch = [self.repo.get_reading(i) for i in ids]
            if all(row and row["metadata"]["complete"] for row in batch):
                build_report(self.repo, title=f"Captura {self.asset} · {seq+1-self.every}-{seq}",
                             author="AudioSense", asset_ids=[self.asset], capture_ids=ids)
        self.repo.mark_capture_published(key)


def run_capture(repo, root, device, source, *, every=0, started_at=None):
    """Lee hasta fin de fuente. Ningún dato del dispositivo local se copia al informe."""
    scope = repo.capture_scope
    if not scope or device not in scope["devices"]:
        raise ValueError("fuente no configurada")
    # Reanudar publicaciones interrumpidas antes de abrir una nueva sesión física.
    for header in repo.pending_capture_headers():
        if header["device_id"] == device:
            with CaptureSession(repo, root, device, datetime.fromisoformat(header["started_at"]), header["every"]):
                pass
    adapter = UsbAudioAdapter(source, device_id=device, stream_id="audio",
                              channel_ids=("ch0",), units=(UNIT,), provenance=scope["provenance"])
    try:
        info = adapter.open()
        if info["provenance"] != scope["provenance"] or info["sample_rate_hz"] != RATE or info["channels"] != 1:
            raise ValueError("fuente incompatible con el alcance")
        adapter.calibration_status = info["calibration_status"]
        with CaptureSession(repo, root, device, started_at or datetime.now(timezone.utc), every) as session:
            while signals := adapter.read_signals(BLOCK):
                for signal in signals:
                    session.accept(signal)
    finally:
        adapter.close()


def main():
    repo = PlatformRepository.configured()
    try:
        real = repo.capture_scope["provenance"] == "real"
        config = UsbAudioConfig(channels=1, sample_rate_hz=RATE, block_samples=BLOCK,
                                bandwidth_hz=7000, anti_alias_hz=8000,
                                device=os.getenv("AUDIOSENSE_AUDIO_INPUT"))
        if real and not config.device:
            raise ValueError("se requiere una entrada de audio explicita")
        source = SoundDeviceUsbAudioDevice(config) if real else VirtualUsbAudioDevice(config)
        run_capture(repo, os.environ["AUDIOSENSE_CAPTURE_ROOT"], os.environ["AUDIOSENSE_CAPTURE_DEVICE"],
                    source, every=int(os.getenv("AUDIOSENSE_REPORT_BLOCKS", "0")))
    finally:
        repo.close()


if __name__ == "__main__":
    main()
