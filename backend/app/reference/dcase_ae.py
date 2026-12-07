"""Referencia DCASE 2022 Task 2: autoencoder denso log-mel.

Arquitectura y preprocesamiento tomados del baseline oficial:
128 mel, 5 frames concatenados (640), 4x128 -> 8 -> 4x128 -> 640,
BatchNorm+ReLU, Adam(1e-3), MSE. No se modifica la arquitectura.
"""

from __future__ import annotations

import math
from typing import Iterable, Optional

import librosa
import numpy as np
import scipy.stats

N_FFT = 1024
HOP_LENGTH = 512
N_MELS = 128
N_FRAMES = 5
POWER = 2.0
DEFAULT_INPUT_DIM = N_MELS * N_FRAMES


def log_mel_vectors(
    y: Iterable[float],
    sample_rate_hz: float,
    *,
    n_fft: int = N_FFT,
    hop_length: int = HOP_LENGTH,
    n_mels: int = N_MELS,
    n_frames: int = N_FRAMES,
    power: float = POWER,
) -> np.ndarray:
    """Vectores de 5 frames log-mel concatenados; canal 1D explicito."""
    arr = np.asarray(y, dtype=float)
    if arr.ndim != 1 or arr.size == 0 or not np.all(np.isfinite(arr)):
        raise ValueError("se requiere una senal 1D finita")
    sr = float(sample_rate_hz)
    if sr <= 0:
        raise ValueError("sample_rate_hz debe ser > 0")
    mel = librosa.feature.melspectrogram(
        y=arr, sr=sr, n_fft=n_fft, hop_length=hop_length,
        n_mels=n_mels, power=power,
    )
    logmel = 20.0 / power * np.log10(np.maximum(mel, np.finfo(float).eps))
    n_vectors = logmel.shape[1] - n_frames + 1
    if n_vectors < 1:
        return np.empty((0, n_mels * n_frames), dtype=float)
    vectors = np.zeros((n_vectors, n_mels * n_frames), dtype=float)
    for frame in range(n_frames):
        vectors[:, n_mels * frame : n_mels * (frame + 1)] = logmel[
            :, frame : frame + n_vectors
        ].T
    return vectors


def build_autoencoder(input_dim: int = DEFAULT_INPUT_DIM, *, learning_rate: float = 1e-3, seed: int = 42):
    """Autoencoder denso oficial: 4x128, 8, 4x128, salida lineal."""
    import tensorflow as tf

    tf.keras.utils.set_random_seed(int(seed))
    layers = [tf.keras.Input(shape=(int(input_dim),), name="logmel_5frames")]
    for index in range(4):
        layers.append(tf.keras.layers.Dense(128, name=f"enc_dense_{index}"))
        layers.append(tf.keras.layers.BatchNormalization(name=f"enc_bn_{index}"))
        layers.append(tf.keras.layers.ReLU(name=f"enc_relu_{index}"))
    layers.append(tf.keras.layers.Dense(8, name="bottleneck"))
    layers.append(tf.keras.layers.BatchNormalization(name="bottleneck_bn"))
    layers.append(tf.keras.layers.ReLU(name="bottleneck_relu"))
    for index in range(4):
        layers.append(tf.keras.layers.Dense(128, name=f"dec_dense_{index}"))
        layers.append(tf.keras.layers.BatchNormalization(name=f"dec_bn_{index}"))
        layers.append(tf.keras.layers.ReLU(name=f"dec_relu_{index}"))
    layers.append(tf.keras.layers.Dense(int(input_dim), name="output"))
    model = tf.keras.Sequential(layers)
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=float(learning_rate)),
        loss="mse",
    )
    return model


def file_score(model, vectors: np.ndarray) -> float:
    """Error cuadratico medio de reconstruccion por archivo."""
    if vectors.size == 0:
        raise ValueError("sin vectores para puntuar")
    prediction = model.predict(vectors, verbose=0)
    return float(np.mean(np.square(vectors - prediction)))


def gamma_threshold(normal_scores: Iterable[float], quantile: float = 0.90) -> dict:
    """Ajuste gamma oficial y umbral en el cuantil configurado."""
    scores = np.asarray(list(normal_scores), dtype=float)
    if scores.size == 0 or not np.all(np.isfinite(scores)):
        raise ValueError("puntuaciones normales invalidas")
    if not (0.0 < quantile < 1.0):
        raise ValueError("quantile debe estar en (0, 1)")
    try:
        shape, loc, scale = scipy.stats.gamma.fit(scores)
        threshold = float(scipy.stats.gamma.ppf(quantile, shape, loc=loc, scale=scale))
        method = "gamma_fit"
    except Exception:
        shape = loc = scale = None
        threshold = float(np.quantile(scores, quantile, method="higher"))
        method = "empirical_quantile_fallback"
    return {
        "threshold": threshold,
        "method": method,
        "shape": None if shape is None else float(shape),
        "loc": None if loc is None else float(loc),
        "scale": None if scale is None else float(scale),
        "quantile": float(quantile),
    }
