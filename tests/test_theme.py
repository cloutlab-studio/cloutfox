"""The window background before the page paints, and the theme behind it."""

import pathlib
import re

from src.ui import appearance

TOKENS = pathlib.Path(__file__).resolve().parents[1] / "frontend" / "src" / "styles" / "tokens.css"
ROOT_BLOCK = re.compile(r":root\s*\{([^}]*)\}", re.IGNORECASE)
DARK_BLOCK = re.compile(r':root\[data-theme="dark"\]\s*\{([^}]*)\}', re.IGNORECASE)
BG = re.compile(r"--t-bg\s*:\s*(#[0-9a-f]{6})", re.IGNORECASE)


def _bg(css: str, block: re.Pattern[str]) -> str:
    found = block.search(css)
    assert found is not None, f"{block.pattern} is missing from tokens.css"
    value = BG.search(found.group(1))
    assert value is not None, f"--t-bg is missing from {block.pattern}"
    return value.group(1).lower()


def test_constants_match_the_panel_tokens():
    css = TOKENS.read_text(encoding="utf-8")
    assert _bg(css, ROOT_BLOCK) == appearance.LIGHT.lower()
    assert _bg(css, DARK_BLOCK) == appearance.DARK.lower()


def test_background_for_fixed_themes(monkeypatch):
    monkeypatch.setattr(appearance, "_system_dark", False)
    assert appearance.background_for("light") == appearance.LIGHT
    assert appearance.background_for("dark") == appearance.DARK
    assert appearance.background_for("sepia") == appearance.LIGHT
    assert appearance.background_for("") == appearance.LIGHT


def test_background_for_system_follows_the_os(monkeypatch):
    monkeypatch.setattr(appearance, "_system_dark", False)
    assert appearance.system_theme() == "light"
    assert appearance.background_for("system") == appearance.LIGHT
    assert appearance.background_for("dark") == appearance.DARK

    monkeypatch.setattr(appearance, "_system_dark", True)
    assert appearance.system_theme() == "dark"
    assert appearance.background_for("system") == appearance.DARK
    assert appearance.background_for("light") == appearance.LIGHT
    assert appearance.background_for("sepia") == appearance.DARK
