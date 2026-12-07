"""Plataforma industrial F10: dashboard, historicos, analisis e informes."""

from app.industrial.dashboard import build_dashboard, build_signal
from app.industrial.domain import PLATFORM_VERSION
from app.industrial.repository import PlatformRepository

__all__ = ["build_dashboard", "build_signal", "PLATFORM_VERSION", "PlatformRepository"]
