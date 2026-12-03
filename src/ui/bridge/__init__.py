"""The panel's only way into Python: pywebview exposes every public method of
`Bridge` to the page as `window.pywebview.api.<method>`.

Each call runs in its own thread, so a slow one (a cookie export, a backup) just
blocks until it is done and the page awaits its Promise. Methods return plain
JSON: data, or `{"error": message}` for something the person should read.

The page shows text written by agents and websites (profile names, notes, the
agent activity log) and this object can unlock the vault, so keep every
attribute private (`_name`): pywebview walks public attributes too.
"""

from .common import strings_table
from .core import Bridge

__all__ = ["Bridge", "strings_table"]
