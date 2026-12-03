"""UI strings in English and Russian, and the active language of this process."""

from ..config import LANGUAGE
from .en import EN
from .ru import RU

STRINGS: dict[str, dict[str, str]] = {"en": EN, "ru": RU}

_ACTIVE = STRINGS.get(LANGUAGE, STRINGS["en"])


def current_language() -> str:
    return next(code for code, table in STRINGS.items() if table is _ACTIVE)


def set_language(code: str) -> None:
    """Switch the UI language for this process; callers rebuild their controls."""
    global _ACTIVE
    _ACTIVE = STRINGS.get(code, _ACTIVE)


def get_string(key: str, **kwargs: object) -> str:
    text = _ACTIVE.get(key) or STRINGS["en"].get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except KeyError:
            return text
    return text
