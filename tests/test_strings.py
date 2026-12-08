import pathlib
import re

import pytest

from src.core import config
from src.core.strings import LANGUAGES, STRINGS

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"


OTHERS = [code for code in STRINGS if code != "en"]


def test_every_language_is_in_the_menu():
    assert list(LANGUAGES) == list(STRINGS)
    assert next(iter(LANGUAGES)) == "en"


@pytest.mark.parametrize("code", OTHERS)
def test_languages_have_same_keys(code):
    assert set(STRINGS[code]) == set(STRINGS["en"])


@pytest.mark.parametrize("code", OTHERS)
def test_placeholders_match_between_languages(code):
    field = re.compile(r"{(\w+)}")
    for key, en in STRINGS["en"].items():
        assert set(field.findall(en)) == set(field.findall(STRINGS[code][key])), key


def test_every_used_key_exists():
    used = set()
    for path in SRC.rglob("*.py"):
        used |= set(re.findall(r'get_string\(\s*"(\w+)"', path.read_text(encoding="utf-8")))
    missing = used - set(STRINGS["en"])
    assert not missing, f"get_string keys missing from STRINGS: {sorted(missing)}"


def test_every_key_the_panel_uses_exists():
    # The panel (frontend/) reads the same table through the bridge: t("key").
    used = set()
    panel = SRC.parent / "frontend" / "src"
    for path in [*panel.rglob("*.svelte"), *panel.rglob("*.ts")]:
        text = path.read_text(encoding="utf-8")
        used |= set(re.findall(r'\bt\(\s*"(\w+)"', text))
        # t(cond ? "a" : "b")
        for pair in re.findall(r'\bt\(\s*[\w.!]+\s*\?\s*"(\w+)"\s*:\s*"(\w+)"', text):
            used |= set(pair)
    missing = used - set(STRINGS["en"])
    assert not missing, f"panel keys missing from STRINGS: {sorted(missing)}"


def test_english_by_default(monkeypatch):
    import importlib

    monkeypatch.delenv("CLOUTFOX_LANG", raising=False)
    monkeypatch.setenv("LANG", "ru_RU.UTF-8")
    try:
        assert importlib.reload(config).LANGUAGE == "en"
    finally:
        importlib.reload(config)
