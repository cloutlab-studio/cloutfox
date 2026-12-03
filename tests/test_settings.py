"""Operator settings: the defaults, and the one-time studio cursor reset."""

import json

from src.core.settings import Settings, SettingsStore


def test_studio_cursor_is_off_for_new_installs(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    assert store.current.cursor is False


def test_legacy_settings_lose_the_studio_cursor_once(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"cursor": True, "sound": False}), encoding="utf-8")

    store = SettingsStore(path)
    assert store.current.cursor is False
    assert store.current.sound is False

    store.update(cursor=True)
    again = SettingsStore(path)
    assert again.current.cursor is True


def test_cursor_choice_survives_a_settings_save(tmp_path):
    path = tmp_path / "settings.json"
    store = SettingsStore(path)
    store.update(sound=False)
    again = SettingsStore(path)
    assert again.current.cursor is False
    assert again.current.sound is False
    assert again.current == Settings(sound=False)
