"""Compatibilidad: reexporta la extraccion de features desde ``app.core``."""

from app.core.features import (  # noqa: F401
    DEFAULT_WINDOW_SIZE,
    build_feature_matrix,
    compute_window_features,
    ensure_feature_vector,
)
