"""Shorter views of Playwright's AI snapshot for agents.

Everything here works on the text that `aria_snapshot(mode="ai")` returns, in
Python: the page never runs anything new, so compact snapshots are as invisible
to a site as the full one.

compact      every element and text, without layout wrappers, URLs and noise
interactive  what can be clicked or typed into, with headings and sections around it
"""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field

MODES = ("full", "compact", "interactive")

_LINE = re.compile(r"^( *)- (.*)$")
_KEY = re.compile(r'^([A-Za-z][\w-]*)(?: "((?:[^"\\]|\\.)*)")?((?: \[[^\]]*\])*)$')
_ATTR = re.compile(r"\[([^\]=]+)(?:=([^\]]*))?\]")
_HEAD = re.compile(r'^[A-Za-z][\w-]*(?: "(?:[^"\\]|\\.)*")?(?: \[[^\]]*\])*')

INTERACTIVE = frozenset(
    {
        "button",
        "checkbox",
        "combobox",
        "link",
        "listbox",
        "menuitem",
        "menuitemcheckbox",
        "menuitemradio",
        "option",
        "radio",
        "scrollbar",
        "searchbox",
        "slider",
        "spinbutton",
        "switch",
        "tab",
        "textbox",
        "treeitem",
    }
)
# Kept as section headers: their children are indented under them.
SECTIONS = frozenset(
    {
        "alert",
        "alertdialog",
        "banner",
        "complementary",
        "contentinfo",
        "dialog",
        "form",
        "main",
        "menu",
        "menubar",
        "navigation",
        "region",
        "search",
        "status",
        "table",
        "tablist",
        "toolbar",
        "tree",
    }
)
# Never shown in compact output when they carry no name: pure layout.
WRAPPERS = frozenset(
    {
        "article",
        "blockquote",
        "caption",
        "cell",
        "code",
        "columnheader",
        "definition",
        "deletion",
        "directory",
        "document",
        "emphasis",
        "figure",
        "generic",
        "group",
        "insertion",
        "list",
        "listitem",
        "mark",
        "none",
        "note",
        "paragraph",
        "presentation",
        "row",
        "rowgroup",
        "rowheader",
        "strong",
        "subscript",
        "superscript",
        "term",
        "time",
    }
)
MESSAGES = frozenset({"alert", "alertdialog", "status"})
IMAGES = frozenset({"img", "image"})
PROSE = frozenset({"paragraph", "listitem", "cell", "blockquote", "caption", "definition", "term"})
# Never merged into the line of a wrapper around them.
BLOCKS = frozenset(
    {"list", "listitem", "row", "rowgroup", "table", "article", "figure", "paragraph"}
)
STATES = ("checked", "disabled", "expanded", "pressed", "selected", "active", "required")
INLINE_MAX = 240
NAME_MAX = 100


@dataclass
class Node:
    role: str
    name: str = ""
    ref: str = ""
    attrs: dict[str, str] = field(default_factory=dict)
    value: str = ""
    props: dict[str, str] = field(default_factory=dict)
    children: list[Node] = field(default_factory=list)


def _unquote_single(text: str) -> tuple[str, str]:
    """A YAML single-quoted scalar at the start of text, and what follows it."""
    out = []
    i = 1
    while i < len(text):
        if text[i] == "'":
            if text[i + 1 : i + 2] == "'":
                out.append("'")
                i += 2
                continue
            return "".join(out), text[i + 1 :]
        out.append(text[i])
        i += 1
    return "".join(out), ""


def _scalar(text: str) -> str:
    text = text.strip()
    if text.startswith('"'):
        try:
            return str(json.loads(text))
        except ValueError:
            return text.strip('"')
    if text.startswith("'"):
        return _unquote_single(text)[0]
    return text


def _split(rest: str) -> tuple[str, str]:
    """Key and value of one list item: `key`, `key:` or `key: value`."""
    if rest.startswith("'"):
        key, tail = _unquote_single(rest)
        return key, tail[1:].strip() if tail.startswith(":") else ""
    if rest.startswith(("/", "text:")):
        key, _, value = rest.partition(":")
        return key, value.strip()
    head = _HEAD.match(rest)
    if head and rest[head.end() :].startswith(":"):
        return head.group(0), rest[head.end() + 1 :].strip()
    return rest, ""


def parse(aria: str) -> list[Node]:
    root = Node("root")
    stack: list[tuple[int, Node]] = [(-1, root)]
    for line in aria.splitlines():
        found = _LINE.match(line)
        if not found:
            continue
        indent = len(found.group(1))
        key, value = _split(found.group(2))
        while stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if key.startswith("/"):
            parent.props[key[1:]] = _scalar(value)
            continue
        if key == "text":
            parent.children.append(Node("text", value=_scalar(value)))
            continue
        match = _KEY.match(key)
        if not match:
            parent.children.append(Node("text", value=key))
            continue
        role, name, attr_text = match.groups()
        node = Node(role, name=_scalar(f'"{name}"') if name else "", value=_scalar(value))
        for attr, attr_value in _ATTR.findall(attr_text or ""):
            if attr == "ref":
                node.ref = attr_value
            else:
                node.attrs[attr] = attr_value
        parent.children.append(node)
        stack.append((indent, node))
    return root.children


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _label(node: Node, interactive_only: bool, name: str | None = None) -> str:
    role = node.role
    if role == "heading":
        role = f"h{node.attrs.get('level', '')}"
    elif node.attrs.get("cursor") == "pointer" and role not in INTERACTIVE:
        role = "clickable" if role == "generic" else role
    name = node.name if name is None else name
    shown_value = node.value
    if not name and node.role not in INTERACTIVE:
        name, shown_value = node.value, ""
    if interactive_only:
        name = _clip(name, NAME_MAX)
    if node.role == "link":
        parts = [f"[{name}]({node.ref})" if node.ref else f"[{name}]"]
    else:
        parts = [role]
        if name:
            parts.append(json.dumps(name, ensure_ascii=False))
    for state in STATES:
        if state in node.attrs:
            value = node.attrs[state]
            parts.append(f"[{state}]" if value in ("", "true") else f"[{state}={value}]")
    placeholder = node.props.get("placeholder")
    if placeholder and placeholder != node.name:
        parts.append(f"placeholder={json.dumps(placeholder, ensure_ascii=False)}")
    if shown_value and node.role != "text":
        value = _clip(shown_value, NAME_MAX) if interactive_only else shown_value
        parts.append(
            f"= {json.dumps(value, ensure_ascii=False)}"
            if node.role in INTERACTIVE
            else f": {value}"
        )
    if (
        node.ref
        and node.role != "link"
        and (
            node.role == "heading"
            or node.role in INTERACTIVE
            or node.role in SECTIONS
            or node.attrs.get("cursor") == "pointer"
        )
    ):
        parts.append(f"[{node.ref}]")
    return " ".join(parts)


def _kept(node: Node) -> bool:
    """Whether a node gets a line of its own in compact output."""
    if node.role == "text":
        return False
    if node.role in INTERACTIVE or node.role in SECTIONS or node.role == "heading":
        return True
    if node.attrs.get("cursor") == "pointer":
        return True
    if node.role in WRAPPERS:
        return False
    return bool(node.name or node.value)


def _own_text(node: Node) -> str:
    """What a wrapper shows itself; a name repeating its children's text is skipped."""
    text = node.value or (
        node.name if not node.children and node.role not in ("generic", "group") else ""
    )
    return " ".join(text.split())


def _leaf_label(node: Node) -> str | None:
    """A kept element as one inline piece, or None when it holds other elements."""
    if _has_kept(node):
        return None
    texts = _texts(node)
    if not node.name:
        return _label(node, False, " ".join(texts) if texts else None)
    folded = node.name.casefold()
    if all(text.casefold() in folded for text in _texts(node, images=False)):
        return _label(node, False)
    return None


def _inline(node: Node) -> str | None:
    """A wrapper whose content is text and simple elements fits on one line.

    Prose (paragraphs, list items, cells) stays whole however long it is;
    other wrappers join only while the line is short."""
    pieces: list[str] = []
    limit = None if node.role in PROSE else INLINE_MAX

    def walk(n: Node) -> bool:
        for child in n.children:
            if child.role == "text":
                pieces.append(" ".join(child.value.split()))
            elif _kept(child):
                if child.role == "heading" or child.role in SECTIONS:
                    return False
                piece = _leaf_label(child)
                if piece is None:
                    return False
                pieces.append(piece)
            elif child.role in BLOCKS and child.children:
                return False
            else:
                own = _own_text(child)
                if own:
                    pieces.append(own)
                if not walk(child):
                    return False
            if limit is not None and sum(len(p) + 1 for p in pieces) > limit:
                return False
        return True

    if node.value:
        pieces.append(" ".join(node.value.split()))
    if not walk(node) or len(pieces) < 2:
        return None
    return _join(pieces)


def _join(pieces: list[str]) -> str:
    """Pieces with spaces between them, none before punctuation."""
    out = ""
    for piece in pieces:
        if not piece:
            continue
        out += piece if not out or piece[0] in ",.;:!?)" else " " + piece
    return out


def _has_kept(node: Node) -> bool:
    """Whether elements other than images sit inside a node."""
    return any(
        (_kept(child) and child.role not in IMAGES) or _has_kept(child) for child in node.children
    )


def _texts(node: Node, images: bool = True) -> list[str]:
    """Words a node shows through its descendants; image names only with images."""
    found: list[str] = []
    for child in node.children:
        if child.role in IMAGES and not images:
            continue
        named = child.role != "text" and not child.children
        for piece in (child.value, child.name if named else ""):
            found.extend(piece.split())
        found.extend(_texts(child, images))
    return found


def _render(
    nodes: list[Node], depth: int, out: list[tuple[int, str]], interactive_only: bool
) -> None:
    for node in nodes:
        if node.role == "text":
            if not interactive_only and node.value.strip():
                out.append((depth, " ".join(node.value.split())))
            continue
        if _kept(node):
            if interactive_only and not (
                node.role in INTERACTIVE
                or node.role in SECTIONS
                or node.role == "heading"
                or node.attrs.get("cursor") == "pointer"
            ):
                _render(node.children, depth, out, interactive_only)
                continue
            if node.children and node.role not in SECTIONS:
                piece = _leaf_label(node)
                if piece is not None:
                    out.append((depth, _clip(piece, NAME_MAX * 2) if interactive_only else piece))
                    continue
            out.append((depth, _label(node, interactive_only)))
            # Error messages and notices stay readable in the interactive view.
            controls_only = interactive_only and node.role not in MESSAGES
            _render(node.children, depth + 1, out, controls_only)
            continue
        if not interactive_only:
            line = _inline(node)
            if line is not None:
                out.append((depth, line))
                continue
            own = _own_text(node)
            if own:
                out.append((depth, own))
        _render(node.children, depth, out, interactive_only)


def render_lines(aria: str, mode: str) -> list[str]:
    if mode == "full":
        return aria.splitlines()
    out: list[tuple[int, str]] = []
    _render(parse(aria), 0, out, mode == "interactive")
    return [" " * depth + text for depth, text in out]


def _level(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _context(lines: list[str], picked: set[int]) -> set[int]:
    """Picked line indexes plus the lines of the sections each one sits under."""
    keep = set(picked)
    for index in picked:
        level = _level(lines[index])
        cursor = index - 1
        while level > 0 and cursor >= 0:
            if _level(lines[cursor]) < level:
                level = _level(lines[cursor])
                keep.add(cursor)
            cursor -= 1
    return keep


def find(lines: list[str], query: str) -> list[str]:
    needle = query.casefold()
    picked = {i for i, line in enumerate(lines) if needle in line.casefold()}
    return [lines[i] for i in sorted(_context(lines, picked))]


def changes(old: list[str], new: list[str]) -> tuple[list[str], int, int]:
    """Lines that appeared (+) or went away (-), new ones under their section lines.

    Returns the lines and how many were added and removed."""
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    added: set[int] = set()
    gone: dict[int, list[str]] = {}
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "insert"):
            added.update(range(j1, j2))
        if tag in ("replace", "delete"):
            gone.setdefault(j1, []).extend(old[i1:i2])
    shown = _context(new, added)
    out: list[str] = []
    for index in range(len(new) + 1):
        out.extend("- " + line for line in gone.get(index, ()))
        if index in shown:
            out.append(("+ " if index in added else "  ") + new[index])
    return out, len(added), sum(len(lines) for lines in gone.values())


def page(lines: list[str], offset: int, max_chars: int) -> tuple[str, int | None]:
    """Lines from `offset` that fit in max_chars, and where the next page starts."""
    size = 0
    end = offset
    while end < len(lines) and size + len(lines[end]) + 1 <= max_chars:
        size += len(lines[end]) + 1
        end += 1
    if end == offset and end < len(lines):
        return lines[end][:max_chars], end + 1 if end + 1 < len(lines) else None
    return "\n".join(lines[offset:end]), end if end < len(lines) else None
