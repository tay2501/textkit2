"""Dictionary file management for press (F-08, F-09)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from press.transforms.dictionary import load_tsv, parse_entry

if TYPE_CHECKING:
    from press.config import DictionaryConfig

__all__ = [
    "add_entry",
    "configured_dict_path",
    "default_dict_path",
    "list_entries",
    "remove_entry",
]


def default_dict_path() -> Path:
    """Return the default dictionary file path.

    On Windows, returns ``%APPDATA%/press/dict/default.tsv``.
    On other platforms, returns ``~/.config/press/dict/default.tsv``.

    Unlike :mod:`press._paths` (which falls back to the home directory),
    this deliberately follows platform conventions (``AppData/Roaming`` /
    XDG) for the user-editable dictionary file.

    Returns:
        Absolute path to the default TSV dictionary file.
    """
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA", "")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME", "")
        base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "press" / "dict" / "default.tsv"


def configured_dict_path(config: DictionaryConfig) -> Path:
    """Return the dictionary file press reads: ``[dictionary] files[0]``.

    The single answer for the CLI (``press dict`` without ``--file``) and the
    daemon (``dict`` / ``dict-reverse`` hotkeys), so both look up the same
    file.  Falls back to :func:`default_dict_path` when ``files`` is empty.
    """
    paths = config.resolved_paths()
    return paths[0] if paths else default_dict_path()


def list_entries(path: Path) -> list[tuple[str, str]]:
    """Return all (key, value) pairs from the TSV file.

    Args:
        path: Path to the TSV file.

    Returns:
        List of (key, value) tuples in file order.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    table = load_tsv(path)
    return list(table.items())


def add_entry(key: str, value: str, path: Path) -> None:
    """Append a key/value entry to the TSV file.

    Creates the file (and any parent directories) if they do not exist.
    Writes the canonical dictionary format: UTF-8 without BOM, CRLF line
    endings — pinned on every platform so a file touched on both Linux
    and Windows stays consistent.

    Args:
        key: Dictionary key to add.
        value: Corresponding value.
        path: Path to the TSV file.

    Raises:
        ValueError: When the entry would not read back as written.
    """
    line = f"{key}\t{value}"
    if len(line.splitlines()) != 1 or parse_entry(line) != (key, value):
        raise ValueError(
            "key and value must be non-empty, without tabs, line breaks or outer spaces, "
            "and the key must not start with '#'"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        existing = path.read_bytes()
    except FileNotFoundError:
        existing = b""
    # A hand-edited file may lack the final newline; appending to that line
    # would corrupt its entry.
    separator = "" if not existing or existing.endswith((b"\n", b"\r")) else "\n"
    # newline="\r\n" pins CRLF regardless of platform (default is os.linesep)
    with path.open("a", encoding="utf-8", newline="\r\n") as fh:
        fh.write(f"{separator}{line}\n")


def remove_entry(key: str, path: Path) -> bool:
    """Remove every entry with the given key from the TSV file.

    A key added twice is stored twice (the last one wins), so removing only
    one of them would leave the key in the dictionary.  Lines that are not
    entries (comments, blank lines) are preserved.

    The rewritten file is normalized to the canonical dictionary format:
    UTF-8 without BOM, CRLF line endings (a BOM or LF endings in the
    original are dropped in the process).

    Args:
        key: Key to remove.
        path: Path to the TSV file.

    Returns:
        True if an entry was removed, False if the key was not found.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    # utf-8-sig tolerates a BOM; universal newlines normalize endings to "\n"
    lines = path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    kept = [line for line in lines if (entry := parse_entry(line)) is None or entry[0] != key]
    removed = len(kept) < len(lines)
    if removed:
        # newline="\r\n" re-expands the normalized "\n" endings to CRLF
        path.write_text("".join(kept), encoding="utf-8", newline="\r\n")

    return removed
