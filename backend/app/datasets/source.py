"""Adaptador del banco de senales hacia el nucleo DSP.

El banco vive en ``app.datasets`` y depende del nucleo, nunca al reves. Este
adaptador satisface ``app.core.ports.SignalSource`` y ofrece la unica via de
lectura de audio del banco.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import soundfile as sf

from app.core import audio as core_audio
from app.datasets.manifest import ManifestError, load_manifest, sha256_file


class SignalBankError(ValueError):
    """Senal inexistente, corrupta o incoherente con el manifiesto."""


class ManifestSignalBank:
    """Fuente de senales respaldada por un manifiesto y una raiz local."""

    def __init__(
        self,
        root: Path,
        manifest: Dict[str, Any],
        *,
        verify_hash: bool = True,
    ) -> None:
        self.root = Path(root).resolve()
        self.manifest = manifest
        self.verify_hash = bool(verify_hash)
        self._entries: Dict[str, Dict[str, Any]] = {}
        for entry in manifest.get("entries", []):
            signal_id = entry.get("signal_id")
            if not signal_id or signal_id in self._entries:
                raise SignalBankError(f"signal_id ausente o duplicado: {signal_id!r}")
            self._entries[signal_id] = dict(entry)

    @classmethod
    def from_files(
        cls, root: Path, manifest_path: Path, *, verify_hash: bool = True
    ) -> "ManifestSignalBank":
        return cls(root, load_manifest(manifest_path), verify_hash=verify_hash)

    def fetch_signals(self) -> List[Dict[str, Any]]:
        return [dict(entry) for entry in self._entries.values()]

    def get_signal(self, signal_id: str) -> Dict[str, Any]:
        try:
            return dict(self._entries[signal_id])
        except KeyError as exc:
            raise SignalBankError(f"senal no catalogada: {signal_id}") from exc

    def signal_path(self, signal_id: str) -> Path:
        entry = self.get_signal(signal_id)
        relative = Path(str(entry.get("relative_path", "")))
        if relative.is_absolute() or ".." in relative.parts:
            raise SignalBankError(f"ruta insegura en {signal_id}")
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise SignalBankError(f"ruta fuera de la raiz en {signal_id}")
        if not path.is_file():
            raise SignalBankError(f"archivo inexistente para {signal_id}: {relative}")
        return path

    def load_signal(
        self, signal_id: str, *, channel: Optional[int] = None
    ) -> Tuple[np.ndarray, int]:
        """Decodifica una senal y selecciona un canal explicito.

        Los archivos mono no requieren ``channel``. Los archivos multicanal
        (MIMII: 8 canales) exigen elegir un canal para no mezclar canales de
        forma silenciosa.
        """
        entry = self.get_signal(signal_id)
        path = self.signal_path(signal_id)
        if self.verify_hash:
            digest = sha256_file(path)
            if digest != entry.get("sha256"):
                raise SignalBankError(f"SHA-256 no coincide para {signal_id}")
        try:
            data, sr = sf.read(str(path), dtype="float32", always_2d=True)
        except Exception as exc:
            raise SignalBankError(f"audio ilegible para {signal_id}: {exc}") from exc
        data = np.asarray(data, dtype=float)
        if data.ndim != 2 or data.shape[0] == 0:
            raise SignalBankError(f"audio vacio o mal formado: {signal_id}")
        recorded_channels = int(entry.get("channels", 0))
        if data.shape[1] != recorded_channels:
            raise SignalBankError(
                f"canales reales {data.shape[1]} distintos del manifiesto "
                f"{recorded_channels} para {signal_id}"
            )
        if channel is None:
            if data.shape[1] != 1:
                raise SignalBankError(
                    f"{signal_id} tiene {data.shape[1]} canales; indique channel"
                )
            channel = 0
        if not 0 <= int(channel) < data.shape[1]:
            raise SignalBankError(
                f"canal {channel} fuera de rango para {signal_id}"
            )
        y = data[:, int(channel)]
        if not np.all(np.isfinite(y)):
            raise SignalBankError(f"audio no finito: {signal_id}")
        if int(sr) != int(entry.get("sample_rate_hz", 0)):
            raise SignalBankError(
                f"frecuencia {sr} Hz distinta del manifiesto para {signal_id}"
            )
        return y, int(sr)

    def analyze(
        self,
        signal_id: str,
        *,
        machine_type: str = "generic",
        channel: int = 0,
    ) -> Dict[str, Any]:
        """Delega en el nucleo DSP; no duplica logica acustica."""
        y, sr = self.load_signal(signal_id, channel=channel)
        entry = self.get_signal(signal_id)
        result = core_audio.analyze_signal(
            y,
            sr,
            machine_type=machine_type,
            filename=Path(str(entry["relative_path"])).name,
            data_source=f"dataset:{entry.get('dataset_id')}/{entry.get('provenance')}",
        )
        result["channel_index"] = int(channel)
        result["channel_policy"] = "explicit_single_channel"
        return result


__all__ = ["ManifestSignalBank", "SignalBankError", "ManifestError"]
