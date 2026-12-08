"""UI strings in every language, and the active language of this process.

English is the source and the default; a missing key in another table falls back
to it. To add a language, add its module, then a line here and in LANGUAGES.
"""

from ..config import LANGUAGE
from .de import DE
from .en import EN
from .es import ES
from .fr import FR
from .pl import PL
from .ru import RU
from .uk import UK

STRINGS: dict[str, dict[str, str]] = {
    "en": EN,
    "de": DE,
    "es": ES,
    "fr": FR,
    "pl": PL,
    "ru": RU,
    "uk": UK,
}

# The language menu, in its order, each language named in itself.
LANGUAGES: dict[str, str] = {
    "en": "English",
    "de": "Deutsch",
    "es": "Español",
    "fr": "Français",
    "pl": "Polski",
    "ru": "Русский",
    "uk": "Українська",
}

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
