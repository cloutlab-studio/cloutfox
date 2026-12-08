from src.core import strings
from src.services import diagnostics


def test_report_names_the_active_language(monkeypatch):
    monkeypatch.setattr(strings, "current_language", lambda: "de")
    report = diagnostics.environment(object())
    assert report["system"]["language"] == "de"
