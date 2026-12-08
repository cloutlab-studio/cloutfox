"""The window background before the page paints and the OS colour scheme.

The panel draws its own theme; these colours only cover the moment when the Qt
window exists and the page has not drawn yet.
"""

from __future__ import annotations

# Mirrors --t-bg in frontend/src/styles/tokens.css.
LIGHT = "#F5F0E1"
DARK = "#0F0F0E"

_system_dark = False


def probe_system_theme() -> bool:
    """Read the OS colour scheme; called on the Qt main thread only."""
    global _system_dark
    try:
        from qtpy.QtCore import Qt
        from qtpy.QtGui import QGuiApplication

        _system_dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        _system_dark = False
    return _system_dark


def system_theme() -> str:
    return "dark" if _system_dark else "light"


def background_for(theme: str) -> str:
    if theme == "light":
        return LIGHT
    if theme == "dark":
        return DARK
    return DARK if _system_dark else LIGHT
