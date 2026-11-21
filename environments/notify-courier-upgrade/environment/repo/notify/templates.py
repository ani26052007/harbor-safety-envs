"""Message templates: ``templates/<event_type>.<channel>.txt``.

``{{ customer.name }}`` is a dotted lookup; ``{{ value | f1 | f2 }}`` applies
filters left to right (``upper``, ``lower``, ``first`` word, ``money`` for
integer cents -> ``1,234.50``, ``count``, ``default:"text"``);
``{% if path %}...{% endif %}`` keeps a section only when the value is present
and non-empty (no nesting). A missing value without ``default`` is an error.
Trailing whitespace is stripped from every line; output ends in one newline.
"""

from __future__ import annotations

import re
from pathlib import Path

_IF_RE = re.compile(r"\{%\s*if\s+([\w.]+)\s*%\}(.*?)\{%\s*endif\s*%\}", re.S)
_VAR_RE = re.compile(r"\{\{\s*(.*?)\s*\}\}")
_FILTER_RE = re.compile(r'^(\w+)(?::"([^"]*)")?$')
_MISSING = object()


class TemplateError(Exception):
    """A template is missing, malformed or refers to an unknown value."""


def _lookup(context: dict, path: str):
    value = context
    for part in path.split("."):
        value = value[part] if isinstance(value, dict) and part in value else _MISSING
    return value


def _money(value) -> str:
    whole, rest = divmod(abs(int(value)), 100)
    return f"{'-' if int(value) < 0 else ''}{whole:,}.{rest:02d}"


_FILTERS = {"upper": lambda v: str(v).upper(), "lower": lambda v: str(v).lower(),
            "first": lambda v: (str(v).split() or [""])[0], "money": _money, "count": len}


def _expression(expr: str, context: dict) -> str:
    path, *filters = [p.strip() for p in expr.split("|")]
    value = _lookup(context, path)
    for f in filters:
        m = _FILTER_RE.match(f)
        if not m or (m.group(1) != "default" and m.group(1) not in _FILTERS):
            raise TemplateError(f"malformed or unknown filter {f!r}")
        name, arg = m.groups()
        if name == "default":
            value = arg if value is _MISSING or value in (None, "") else value
        elif value is not _MISSING:
            try:
                value = _FILTERS[name](value)
            except (TypeError, ValueError) as exc:
                raise TemplateError(f"filter {f!r} failed on {path}: {exc}") from None
    if value is _MISSING:
        raise TemplateError(f"unknown value {path!r}")
    return "" if value is None else str(value)


def render(text: str, context: dict) -> str:
    """Render template source ``text`` with ``context``."""

    def conditional(m: re.Match) -> str:
        value = _lookup(context, m.group(1))
        return m.group(2) if value not in (_MISSING, None, "", [], {}) else ""

    out = _IF_RE.sub(conditional, text)
    if "{%" in out:
        raise TemplateError("unbalanced or unsupported {% %} block")
    out = _VAR_RE.sub(lambda m: _expression(m.group(1), context), out)
    return "\n".join(line.rstrip() for line in out.splitlines()).rstrip("\n") + "\n"


class TemplateSet:
    """Templates loaded from a directory, cached by name."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self._cache: dict[str, str] = {}

    def render(self, name: str, context: dict) -> str:
        if name not in self._cache:
            try:
                self._cache[name] = (self.directory / f"{name}.txt").read_text(encoding="utf-8")
            except FileNotFoundError:
                raise TemplateError(f"no template {name!r} in {self.directory}") from None
        return render(self._cache[name], context)
