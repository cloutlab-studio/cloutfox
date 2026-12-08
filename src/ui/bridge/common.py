"""Constants and helpers the bridge mixins share."""

from __future__ import annotations

from dataclasses import asdict

from ...core.config import API_PORT
from ...core.logging import get_logger
from ...core.strings import STRINGS, current_language
from ...services.proxy.geo_check import GeoCheckResult

logger = get_logger("ui.bridge")

API_URL = f"http://127.0.0.1:{API_PORT}"
MCP_URL = f"{API_URL}/mcp"

WARMUP_COUNTS = (3, 5, 10, 15, 20, 30)
BACKUP_HOURS = (0, 6, 12, 24, 72, 168)
BACKUP_KEEP = (3, 7, 14, 30)
MOTIONS = ("system", "full", "reduced")
THEMES = ("system", "light", "dark")
# Settings the page may change, with their types; the rest go through their own methods.
_UI_SETTINGS = {
    "geo_guard": bool,
    "search_page": bool,
    "search_engine": str,
    "warmup_sites": list,
    "warmup_count": int,
    "backup_hours": int,
    "backup_keep": int,
    "language": str,
    "sound": bool,
    "sound_volume": int,
    "motion": str,
    "theme": str,
    "cursor": bool,
    "folders_closed": list,
    "auto_update_check": bool,
    "update_asked": bool,
    "update_skipped": str,
}
_COOKIE_EXT = {"json": "json", "netscape": "txt"}
# A renderer above this heap leaks: the panel draws frames all day (see window.py).
HEAP_WARN = 300 * 1024 * 1024


def strings_table() -> dict[str, str]:
    """The active language over English, as the page's dictionary."""
    return {**STRINGS["en"], **STRINGS[current_language()]}


def _error(message: object) -> dict:
    return {"error": str(message)}


def _geo_report(result: GeoCheckResult) -> dict:
    return {
        "exit_ip": result.exit_ip,
        "country": result.country,
        "timezone": result.timezone,
        "timezone_pinned": result.timezone_pinned,
        "locale": result.locale,
        "locale_pinned": result.locale_pinned,
        "suggested_locale": result.suggested_locale,
        "sources": [asdict(s) for s in result.sources],
        "warnings": [w.message for w in result.warnings],
        "error": result.error,
    }
