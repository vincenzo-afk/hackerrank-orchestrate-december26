"""Adapter registry and shared helpers.

An adapter is a function ``read(location, table, options) -> list[dict]``
registered under a source ``kind`` with :func:`register`. Every module in this
package is imported automatically, so adding a format means adding one file.

Adapters may return a :class:`Rows` list, which carries metadata the contract
check reports on (duplicate headers, physical line numbers).
"""
from __future__ import annotations

import gzip
import io
import zipfile
from pathlib import Path
from typing import Any, Callable

Reader = Callable[..., list[dict[str, Any]]]
REGISTRY: dict[str, Reader] = {}
BOMS = {b"\xef\xbb\xbf": "utf-8-sig", b"\xff\xfe": "utf-16", b"\xfe\xff": "utf-16"}


class SourceError(RuntimeError):
    """A source cannot be read, is malformed, or lacks a required option."""


class Rows(list):
    """A list of row dicts plus adapter metadata (``meta``)."""

    def __init__(self, rows: Any = (), meta: dict[str, Any] | None = None):
        super().__init__(rows)
        self.meta: dict[str, Any] = dict(meta or {})


def register(kind: str) -> Callable[[Reader], Reader]:
    """Decorator: register ``fn`` as the adapter for ``kind``."""
    def deco(fn: Reader) -> Reader:
        if kind in REGISTRY:
            raise SourceError(f"adapter kind '{kind}' registered twice")
        REGISTRY[kind] = fn
        return fn
    return deco


def quote_ident(name: str) -> str:
    """Quote an SQL identifier: double embedded quotes; refuse NUL and non-strings."""
    if not isinstance(name, str) or not name or "\x00" in name:
        raise SourceError(f"invalid SQL identifier {name!r}")
    return '"' + name.replace('"', '""') + '"'


def safe_member(name: str) -> bool:
    """True when an archive member name is relative and cannot climb out of its folder."""
    n = name.replace("\\", "/")
    return bool(n) and not n.startswith("/") and ":" not in n.split("/")[0] and ".." not in n.split("/")


def require_file(location: str) -> Path:
    """Return ``location`` as a Path, raising SourceError if it is not a file."""
    path = Path(location)
    if not path.is_file():
        raise SourceError(f"source file not found: {location}")
    return path


def require_option(options: dict[str, Any], key: str, kind: str) -> Any:
    """Fetch a required adapter option or fail with the config path to set."""
    if key not in options:
        raise SourceError(f"missing config: entities.<entity>.{key} (required by the '{kind}' adapter)")
    return options[key]


def read_bytes(location: str, options: dict[str, Any]) -> bytes:
    """Raw bytes of a source, honoring declared ``compression`` (gzip | zip) and zip ``member``."""
    path = require_file(location)
    comp = options.get("compression", "none")
    if comp == "none":
        return path.read_bytes()
    if comp == "gzip":
        try:
            return gzip.decompress(path.read_bytes())
        except (OSError, EOFError) as exc:
            raise SourceError(f"{path.name}: cannot decompress as gzip ({exc}); "
                              f"check entities.<entity>.compression") from exc
    if comp == "zip":
        member = require_option(options, "member", "zip compression")
        if not safe_member(str(member)):
            raise SourceError(f"{path.name}: zip member '{member}' is absolute or climbs with '..'; refused")
        try:
            with zipfile.ZipFile(path) as zf:
                if member not in zf.namelist():
                    raise SourceError(f"{path.name}: zip member '{member}' not found (have {zf.namelist()})")
                return zf.read(member)
        except zipfile.BadZipFile as exc:
            raise SourceError(f"{path.name}: not a zip archive ({exc})") from exc
    raise SourceError(f"{path.name}: unknown compression '{comp}' (use none, gzip or zip)")


def decode_text(data: bytes, encoding: str, location: str) -> str:
    """Decode bytes with the declared encoding; failures name the byte offset and suggest the fix."""
    name = Path(location).name
    try:
        text = data.decode(encoding)
    except (UnicodeDecodeError, LookupError) as exc:
        if isinstance(exc, LookupError):
            raise SourceError(f"{name}: unknown encoding '{encoding}'") from exc
        bad = data[exc.start:exc.start + 1].hex().upper()
        hint = next((f" (the file starts with a {enc} byte-order mark; set encoding = \"{enc}\")"
                     for bom, enc in BOMS.items() if data.startswith(bom)), "")
        raise SourceError(f"{name}: cannot decode as {encoding} at byte {exc.start} (0x{bad}); "
                          f"declared entities.<entity>.encoding = \"{encoding}\"{hint}") from exc
    if text.startswith("﻿"):
        raise SourceError(f"{name}: file has a UTF-8 byte-order mark but encoding is \"{encoding}\"; "
                          f"set encoding = \"utf-8-sig\"")
    return text


def read_text(location: str, options: dict[str, Any], default_encoding: str | None = None) -> str:
    """Bytes -> text using the declared encoding (required unless the format fixes one)."""
    enc = options.get("encoding", default_encoding)
    if enc is None:
        raise SourceError("missing config: entities.<entity>.encoding")
    return decode_text(read_bytes(location, options), str(enc), location)
