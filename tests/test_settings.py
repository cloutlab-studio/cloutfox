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


def test_theme_defaults_to_system_for_new_installs(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    assert store.current.theme == "system"


def test_old_settings_without_theme_follow_the_system(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"sound": False, "motion": "full"}), encoding="utf-8")

    store = SettingsStore(path)
    assert store.current.theme == "system"
    assert store.current.sound is False
    assert store.current.motion == "full"


def test_theme_choice_survives_a_settings_save(tmp_path):
    path = tmp_path / "settings.json"
    store = SettingsStore(path)
    store.update(theme="dark")
    again = SettingsStore(path)
    assert again.current.theme == "dark"


def test_search_page_defaults_to_on_and_duckduckgo(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    assert store.current.search_page is True
    assert store.current.search_engine == "duckduckgo"


def test_search_engine_choice_survives_and_unknown_values_fall_back(tmp_path):
    path = tmp_path / "settings.json"
    store = SettingsStore(path)
    store.update(search_page=False, search_engine="google")
    again = SettingsStore(path)
    assert again.current.search_page is False
    assert again.current.search_engine == "google"

    path.write_text(json.dumps({"search_page": True, "search_engine": "bing"}), encoding="utf-8")
    fallback = SettingsStore(path)
    assert fallback.current.search_page is True
    assert fallback.current.search_engine == "duckduckgo"
