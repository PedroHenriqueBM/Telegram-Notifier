"""Visual identity: colors, fonts and appearance handling."""
from __future__ import annotations

import customtkinter as ctk

ACCENT = ("#2563eb", "#3b82f6")
ACCENT_HOVER = ("#1d4ed8", "#2563eb")
SUCCESS = ("#16a34a", "#22c55e")
WARNING = ("#d97706", "#f59e0b")
DANGER = ("#dc2626", "#ef4444")
MUTED = ("#6b7280", "#9ca3af")
CARD = ("#ffffff", "#1f2937")
SURFACE = ("#f3f4f6", "#111827")
SIDEBAR = ("#e5e7eb", "#0b1220")
BORDER = ("#e5e7eb", "#374151")

SEVERITY = {  # (background, text)
    "critical": (("#fee2e2", "#7f1d1d"), ("#991b1b", "#fecaca")),
    "high": (("#ffedd5", "#7c2d12"), ("#9a3412", "#fed7aa")),
    "medium": (("#fef3c7", "#78350f"), ("#92400e", "#fde68a")),
    "low": (("#dcfce7", "#14532d"), ("#166534", "#bbf7d0")),
    "info": (("#dbeafe", "#1e3a8a"), ("#1e40af", "#bfdbfe")),
}


def apply_appearance(mode: str) -> None:
    ctk.set_appearance_mode(mode if mode in ("light", "dark", "system") else "system")
    ctk.set_default_color_theme("blue")


_FONTS: dict[tuple[int, str], ctk.CTkFont] = {}


def font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    """Shared font instances (creating one per widget produced lots of Tk garbage)."""
    key = (size, weight)
    if key not in _FONTS:
        _FONTS[key] = ctk.CTkFont(size=size, weight=weight)
    return _FONTS[key]
