"""Compatibilidad: reexporta el nucleo DSP puro desde ``app.core.dsp``."""

from app.core.dsp import (  # noqa: F401
    amplitude_to_dbfs,
    as_signal,
    band_power_levels_dbfs,
    crest_factor,
    dominant_frequency,
    estimate_snr_db,
    peak_amplitude,
    power_to_dbfs,
    rms_amplitude,
    rms_to_dbfs_aes17,
    spectral_flatness,
    validate_sample_rate,
)
