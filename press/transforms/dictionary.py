"""Dictionary-based text replacement transforms (F-08, F-09)."""

from pathlib import Path


def parse_entry(line: str) -> tuple[str, str] | None:
    """Return the ``(key, value)`` of one dictionary line, or ``None``.

    The single definition of a dictionary entry, shared by the reader below
    and by the file management in :mod:`press.dictionary`.  Blank lines, lines
    beginning with ``#`` and lines without a value are not entries.  Outer
    whitespace of both columns is dropped, because lookups strip the text too.
    """
    stripped = line.strip()
    if stripped.startswith("#"):
        return None
    match stripped.split("\t"):
        case [key, value, *_]:
            return key.strip(), value.strip()
        case _:
            return None


def load_tsv(path: Path | str) -> dict[str, str]:
    """Load a TSV dictionary file into a key/value mapping.

    Canonical file format: UTF-8 without BOM, CRLF line endings (what
    ``press dict add`` writes).  The reader is deliberately more lenient:
    a UTF-8 BOM is stripped if present (Notepad / Excel prepend one when
    saving "UTF-8"), and LF / CR line endings are accepted — otherwise the
    first key would silently never match.

    Lines that :func:`parse_entry` does not accept are ignored, as are columns
    after the second.  The last entry of a repeated key wins.
    Raises FileNotFoundError if *path* does not exist.
    """
    resolved = Path(path)
    try:
        # utf-8-sig strips a leading BOM if present and reads BOM-less files as-is
        raw = resolved.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Dictionary file not found: {resolved}") from exc

    return dict(entry for line in raw.splitlines() if (entry := parse_entry(line)) is not None)


def dict_forward(text: str, table: dict[str, str]) -> str:
    """Apply forward dictionary lookup: replace each line if it matches a key.

    Each line is stripped before lookup. If a stripped line matches a key in
    *table*, the entire line is replaced with the corresponding value. Lines
    that do not match are kept as-is (stripped).

    When *text* contains no newlines the whole string is stripped, looked up,
    and the value (or original stripped text) is returned directly.
    """
    if not text:
        return text

    if "\n" not in text:
        key = text.strip()
        return table.get(key, key)

    lines = text.splitlines(keepends=True)
    result: list[str] = []
    for line in lines:
        # Determine the trailing newline sequence (if any)
        if line.endswith("\r\n"):
            ending = "\r\n"
            stripped = line[:-2].strip()
        elif line.endswith(("\n", "\r")):
            ending = line[-1]
            stripped = line[:-1].strip()
        else:
            ending = ""
            stripped = line.strip()

        replacement = table.get(stripped, stripped)
        result.append(replacement + ending)

    return "".join(result)


def dict_reverse(text: str, table: dict[str, str]) -> str:
    """Apply reverse dictionary lookup: swap keys and values, then forward-lookup.

    Builds a reverse mapping ``{value: key}`` from *table* and delegates to
    :func:`dict_forward`.
    """
    reverse_table = {v: k for k, v in table.items()}
    return dict_forward(text, reverse_table)
