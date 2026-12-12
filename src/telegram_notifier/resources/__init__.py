"""Bundled resources; works from source and from a PyInstaller bundle."""
import sys
from pathlib import Path


def resource_path(relative: str) -> Path:
    if hasattr(sys, "_MEIPASS"):  # PyInstaller bundle
        return Path(sys._MEIPASS) / "telegram_notifier" / "resources" / relative
    return Path(__file__).parent / relative
