"""Typed configuration loader for press.

Reads ``%APPDATA%\\press\\config.toml`` using :mod:`tomllib` (Python 3.11+ stdlib)
and returns an immutable :class:`PressConfig` dataclass with typed defaults.
Missing files yield defaults; partial files merge with defaults.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

from press._paths import appdata_dir, press_dir

if TYPE_CHECKING:
    from collections.abc import Callable

    from press.keystrokes import NewlineMode

__all__ = [
    "CURRENT_SCHEMA_VERSION",
    "SECTION_NAMES",
    "DictionaryConfig",
    "HoldConfig",
    "HotkeysConfig",
    "PressConfig",
    "SqlInConfig",
    "TrimConfig",
    "TypeConfig",
    "UiConfig",
    "binding_shadow_warnings",
    "config_list",
    "config_reset",
    "config_validate",
    "default_config_path",
    "load_config",
    "pipeline_errors",
]

CURRENT_SCHEMA_VERSION: int = 1

# ---------------------------------------------------------------------------
# Default bindings table
# ---------------------------------------------------------------------------

# Since the alias-sequence redesign the daemon accepts any registry name or
# alias typed after the prefix (prefix + "t","m" = trim, same as `press tm`),
# so per-command default bindings are gone.  Only shift+<key> chords remain:
# they can never shadow a typed sequence (sequences are plain characters),
# and they cover the cases a sequence serves poorly — dict-reverse has no CLI
# alias to type, while undo and notify-off are panic keys (a bad transform,
# a call that suddenly turns into a screen share) that deserve one stroke.
# Single-letter user bindings still work but hide every sequence starting
# with that letter (checked first); `press config validate` warns about it.
_DEFAULT_BINDINGS: dict[str, str] = {
    "shift+d": "dict-reverse",
    "shift+m": "notify-off",
    "shift+z": "undo",
}


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class HotkeysConfig:
    """Hotkey prefix and key-to-command binding map."""

    prefix: str = "ctrl+alt+k"
    bindings: dict[str, str] = field(default_factory=lambda: dict(_DEFAULT_BINDINGS))


@dataclass(frozen=True, slots=True)
class SqlInConfig:
    """Options for the SQL IN-clause generator."""

    quote_char: str = "'"
    wrap: bool = False


@dataclass(frozen=True, slots=True)
class TrimConfig:
    """Options for the ``trim`` transform when dispatched by the daemon."""

    trailing: bool = False  # True: strip line ends only, keep indentation (CLI --trailing)


@dataclass(frozen=True, slots=True)
class DictionaryConfig:
    """Dictionary lookup configuration.

    Only ``files[0]`` is read — by the daemon's ``dict``/``dict-reverse`` and by
    ``press dict`` without ``--file`` alike (:func:`press.dictionary.configured_dict_path`).
    Documented as such in ``docs/user/config.md``.
    """

    files: tuple[str, ...] = ("%APPDATA%/press/dict/default.tsv",)

    def resolved_paths(self) -> tuple[Path, ...]:
        """Return ``files`` with ``%APPDATA%`` expanded to an absolute path."""
        appdata = str(appdata_dir())
        return tuple(Path(f.replace("%APPDATA%", appdata)) for f in self.files)


@dataclass(frozen=True, slots=True)
class UiConfig:
    """UI / tray notification settings."""

    startup_notification: bool = True
    hold_icon: bool = True
    # "off" | "success" | "error" | "all".  "error" so a mistyped hotkey
    # sequence says why nothing ran; successes stay quiet.  Muting for a
    # screen share is `press notify off`, not this setting.
    notify_level: str = "error"


@dataclass(frozen=True, slots=True)
class HoldConfig:
    """Options for the dual-layer clipboard hold protection."""

    monitor_clipboard: bool = True  # Layer 1: Win32 WM_CLIPBOARDUPDATE watcher
    intercept_paste_keys: bool = True  # Layer 2: pynput Ctrl+V / Shift+Insert hook


@dataclass(frozen=True, slots=True)
class TypeConfig:
    """Options for the ``type`` command (keystroke-by-keystroke pasting).

    The defaults mirror :mod:`press.keystrokes`; they live here so a user whose
    editor swallows fast input can slow it down, and so ``newline`` can be
    switched away from Enter in applications where Enter means "send".
    """

    max_chars: int = 2000
    chunk_size: int = 200
    chunk_delay_ms: int = 5
    # Spelled out rather than imported from press.keystrokes: config.py is on
    # the CLI's import path and must not pull in the keystroke module.
    newline: Literal["enter", "unicode", "skip"] = "enter"


@dataclass(frozen=True, slots=True)
class PressConfig:
    """Top-level configuration object for press."""

    hotkeys: HotkeysConfig = field(default_factory=HotkeysConfig)
    sql_in: SqlInConfig = field(default_factory=SqlInConfig)
    trim: TrimConfig = field(default_factory=TrimConfig)
    dictionary: DictionaryConfig = field(default_factory=DictionaryConfig)
    ui: UiConfig = field(default_factory=UiConfig)
    hold: HoldConfig = field(default_factory=HoldConfig)
    type: TypeConfig = field(default_factory=TypeConfig)
    # Named transform chains: name -> ordered registry command names.
    # Runnable via `press chain <name>` and bindable to daemon hotkeys.
    pipelines: dict[str, tuple[str, ...]] = field(default_factory=dict)
    schema_version: int = CURRENT_SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Section parsers
# ---------------------------------------------------------------------------


_TYPE_NAMES = {bool: "true or false", int: "an integer", str: "a string"}


class _Table:
    """One ``config.toml`` table being read, collecting what is wrong with it.

    A value press cannot use never reaches the config: the key keeps its
    default and *problems* says why.  Whether that is fatal is the caller's
    decision (:func:`load_config`).
    """

    def __init__(self, name: str, data: object, problems: list[str]) -> None:
        self.name = name
        self.problems = problems
        self.data: dict[str, Any] = {}
        if isinstance(data, dict):
            self.data = data
        else:
            problems.append(f"[{name}] must be a table, got {data!r}")

    def get[T: (bool, int, str)](
        self,
        key: str,
        default: T,
        *,
        choices: tuple[T, ...] | None = None,
    ) -> T:
        """Return *key*, or *default* when it is absent or unusable.

        The expected type is *default*'s.  Compared exactly, because ``bool``
        is a subclass of ``int`` and TOML tells the two apart.
        """
        value: Any = self.data.get(key, default)
        if type(value) is not type(default):
            expected = _TYPE_NAMES[type(default)]
        elif choices is not None and value not in choices:
            expected = "one of " + ", ".join(repr(choice) for choice in choices)
        else:
            return value
        self.problems.append(f"[{self.name}] {key} must be {expected}, got {value!r}")
        return default

    def get_int(self, key: str, default: int, *, minimum: int) -> int:
        """Return the integer at *key*, or *default* when it is unusable or below *minimum*."""
        value = self.get(key, default)
        if value >= minimum:
            return value
        self.problems.append(f"[{self.name}] {key} must be {minimum} or more, got {value!r}")
        return default

    def get_strings[D](self, key: str, default: D) -> tuple[str, ...] | D:
        """Return the array of strings at *key*, or *default*."""
        if key not in self.data:
            return default
        value = self.data[key]
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            return tuple(value)
        self.problems.append(f"[{self.name}] {key!r} must be an array of strings, got {value!r}")
        return default


def _parse_hotkeys(table: _Table) -> HotkeysConfig:
    default = HotkeysConfig()
    user = _Table("hotkeys.bindings", table.data.get("bindings", {}), table.problems)
    bindings = dict(_DEFAULT_BINDINGS)
    for key, command in user.data.items():
        if isinstance(command, str):
            bindings[key] = command
        else:
            user.problems.append(f"[{user.name}] {key!r} must be a string, got {command!r}")
    return HotkeysConfig(prefix=table.get("prefix", default.prefix), bindings=bindings)


def _parse_sql_in(table: _Table) -> SqlInConfig:
    default = SqlInConfig()
    return SqlInConfig(
        quote_char=table.get("quote_char", default.quote_char),
        wrap=table.get("wrap", default.wrap),
    )


def _parse_trim(table: _Table) -> TrimConfig:
    return TrimConfig(trailing=table.get("trailing", TrimConfig().trailing))


def _parse_dictionary(table: _Table) -> DictionaryConfig:
    return DictionaryConfig(files=table.get_strings("files", DictionaryConfig().files))


def _parse_hold(table: _Table) -> HoldConfig:
    default = HoldConfig()
    return HoldConfig(
        monitor_clipboard=table.get("monitor_clipboard", default.monitor_clipboard),
        intercept_paste_keys=table.get("intercept_paste_keys", default.intercept_paste_keys),
    )


def _parse_type(table: _Table) -> TypeConfig:
    default = TypeConfig()
    return TypeConfig(
        max_chars=table.get_int("max_chars", default.max_chars, minimum=0),
        # 0 would make the send loop step by zero.
        chunk_size=table.get_int("chunk_size", default.chunk_size, minimum=1),
        chunk_delay_ms=table.get_int("chunk_delay_ms", default.chunk_delay_ms, minimum=0),
        newline=cast(
            "NewlineMode",
            table.get("newline", str(default.newline), choices=("enter", "unicode", "skip")),
        ),
    )


def _parse_pipelines(table: _Table) -> dict[str, tuple[str, ...]]:
    """Parse the ``[pipelines]`` table; an entry that is not a step list is left out."""
    steps = ((name, table.get_strings(name, None)) for name in table.data)
    return {name: value for name, value in steps if value is not None}


def _parse_ui(table: _Table) -> UiConfig:
    default = UiConfig()
    return UiConfig(
        startup_notification=table.get("startup_notification", default.startup_notification),
        hold_icon=table.get("hold_icon", default.hold_icon),
        notify_level=table.get(
            "notify_level", default.notify_level, choices=("off", "success", "error", "all")
        ),
    )


# ---------------------------------------------------------------------------
# Section registry
#
# One row per ``config.toml`` table.  Loading, resetting and serializing all
# iterate this tuple, so adding a section means writing its dataclass and its
# parser and then adding one row here — not editing three control structures
# that each spell the section name out again.
#
# The per-section *parsers* deliberately stay hand-written: each has real logic
# (``_parse_ui``'s allow-list, ``_parse_type``'s minimums, ``_parse_hotkeys``'s
# default merge).  Checking a value's type is :class:`_Table`'s job.  What this
# table removes is the mechanical *dispatch* around them, not the parsing itself.
# ---------------------------------------------------------------------------


def _toml_string(value: str) -> str:
    """Return *value* as a TOML basic string, escaped per the TOML 1.0 spec.

    Needed because config values are not all tame: ``quote_char = '"'`` and
    Windows dictionary paths (``C:\\Users\\...``) both used to be written out
    raw, producing a file that ``tomllib`` then refused to read back.
    """
    escaped = value.translate(
        {
            0x08: "\\b",
            0x09: "\\t",
            0x0A: "\\n",
            0x0C: "\\f",
            0x0D: "\\r",
            0x22: '\\"',
            0x5C: "\\\\",
        }
    )
    # Remaining C0 controls have no short escape and must be \uXXXX.  U+007F
    # (DEL) is on that list too: TOML 1.0 forbids it unescaped in a basic
    # string even though it sorts above the space character.
    escaped = "".join(c if c >= " " and c != "\x7f" else f"\\u{ord(c):04X}" for c in escaped)
    return f'"{escaped}"'


def _toml_value(value: object) -> str:
    """Render a Python value as a TOML literal."""
    match value:
        case bool():  # before int(): bool is a subclass of int
            return "true" if value else "false"
        case int():
            return str(value)
        case str():
            return _toml_string(value)
        case tuple() | list():
            return "[" + ", ".join(_toml_value(item) for item in value) + "]"
        case _:
            raise TypeError(f"cannot serialize {type(value).__name__} to TOML")


def _emit_hotkeys(cfg: HotkeysConfig) -> list[str]:
    """``[hotkeys]`` carries a nested ``[hotkeys.bindings]`` table of its own."""
    return [
        "[hotkeys]",
        f"prefix = {_toml_string(cfg.prefix)}",
        "",
        "[hotkeys.bindings]",
        *(f"{_toml_key(key)} = {_toml_string(cmd)}" for key, cmd in cfg.bindings.items()),
    ]


def _emit_pipelines(pipelines: dict[str, tuple[str, ...]]) -> list[str]:
    """``[pipelines]`` is a bare table; an empty one keeps a worked example."""
    if not pipelines:
        return [
            "[pipelines]",
            '# cleanup = ["trim", "dedupe", "lf"]  # run via: press chain cleanup',
        ]
    return [
        "[pipelines]",
        *(f"{_toml_key(name)} = {_toml_value(steps)}" for name, steps in pipelines.items()),
    ]


@dataclass(frozen=True, slots=True)
class _Section:
    """One ``config.toml`` table and everything the three code paths need of it.

    Args:
        key: TOML table name; also the :class:`PressConfig` field name.
        parse: :class:`_Table` → the section's dataclass (the ``_parse_*``
            function above).
        default: Zero-argument factory for a pristine section.
        emit: Custom serializer.  ``None`` uses the generic one, which writes
            the dataclass fields in declaration order — correct for every
            section that is a flat table of scalars.
    """

    key: str
    parse: Callable[[_Table], Any]
    default: Callable[[], Any]
    emit: Callable[[Any], list[str]] | None = None

    def to_toml(self, value: Any) -> list[str]:
        """Return the TOML lines for *value*, header included."""
        if self.emit is not None:
            return self.emit(value)
        return [
            f"[{self.key}]",
            *(f"{f.name} = {_toml_value(getattr(value, f.name))}" for f in fields(value)),
        ]


# Order is the order sections appear in a written config.toml.
_SECTIONS: tuple[_Section, ...] = (
    _Section("hotkeys", _parse_hotkeys, HotkeysConfig, _emit_hotkeys),
    _Section("sql_in", _parse_sql_in, SqlInConfig),
    _Section("trim", _parse_trim, TrimConfig),
    _Section("dictionary", _parse_dictionary, DictionaryConfig),
    _Section("ui", _parse_ui, UiConfig),
    _Section("hold", _parse_hold, HoldConfig),
    _Section("type", _parse_type, TypeConfig),
    _Section("pipelines", _parse_pipelines, dict, _emit_pipelines),
)

_SECTION_INDEX: dict[str, _Section] = {section.key: section for section in _SECTIONS}

#: Resettable section names, in file order.  ``press config reset --section`` offers
#: exactly these; ``test_config.py`` pins the argparse ``choices`` list against
#: it rather than importing this module during parser construction, which would
#: put ``tomllib``/``pathlib`` on every CLI startup's import path.
SECTION_NAMES: tuple[str, ...] = tuple(section.key for section in _SECTIONS)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def default_config_path() -> Path:
    """Return the platform default config path (``%APPDATA%\\press\\config.toml``)."""
    return press_dir() / "config.toml"


def load_config(
    path: Path | None = None, *, on_problem: Callable[[str], None] | None = None
) -> PressConfig:
    """Load press configuration from a TOML file; missing file returns all defaults.

    Args:
        path: Config file; ``None`` means :func:`default_config_path`.
        on_problem: Called once per unusable value, which then keeps its
            default.  The daemon passes this so that one bad setting does not
            stop it from starting.  Without it such a value raises: a CLI
            command must not go on with, say, the wrong dictionary file.

    Raises:
        ValueError: When the file is not valid TOML, or holds an unusable
            value and *on_problem* is ``None``.
    """
    if path is None:
        path = default_config_path()
    try:
        raw = _read_toml(path)
    except FileNotFoundError:
        return PressConfig()
    config, problems = _parse_config(raw, path)
    messages = [message for section in problems.values() for message in section]
    if on_problem is None:
        if messages:
            raise ValueError(f"{path}: {'; '.join(messages)}")
    else:
        for message in messages:
            on_problem(message)
    return config


def _read_toml(path: Path) -> dict[str, Any]:
    """Return the parsed file, reporting any malformed content as ``ValueError``."""
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    # TOMLDecodeError, or UnicodeDecodeError for a file not saved as UTF-8.
    except ValueError as exc:
        raise ValueError(f"Invalid TOML in {path}: {exc}") from exc


def _parse_config(raw: dict[str, Any], path: Path) -> tuple[PressConfig, dict[str, list[str]]]:
    """Build the config from *raw*; return it with the problems of each section."""
    schema_version = _schema_version(raw, path)
    problems: dict[str, list[str]] = {s.key: [] for s in _SECTIONS}
    sections = {
        s.key: s.parse(_Table(s.key, raw.get(s.key, {}), problems[s.key])) for s in _SECTIONS
    }
    return PressConfig(schema_version=schema_version, **sections), problems


def _schema_version(raw: dict[str, Any], path: Path) -> int:
    """Read ``schema_version``, reporting a non-integer as ``ValueError``."""
    try:
        return int(raw.get("schema_version", CURRENT_SCHEMA_VERSION))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"schema_version in {path} must be an integer") from exc


def config_validate(path: Path) -> tuple[bool, str, list[str]]:
    """Validate a config file without starting the daemon.

    Warnings are returned separately from *message* rather than appended to it,
    so a caller can render them differently or act on their presence (an
    eventual ``--strict``) without parsing the success string.

    Returns:
        ``(ok, message, warnings)``.  *warnings* is non-empty only when *ok* is
        ``True`` — a config that failed validation is not warned about further.
        A missing file is *not* an error — defaults will be used.
    """
    if not path.exists():
        return True, f"no config file at {path} — defaults will be used", []
    try:
        raw = _read_toml(path)
        schema = _schema_version(raw, path)
    except ValueError as exc:
        return False, str(exc), []
    if schema > CURRENT_SCHEMA_VERSION:
        return (
            False,
            (
                f"schema_version {schema} is newer than this press version supports "
                f"(current: {CURRENT_SCHEMA_VERSION}) — upgrade press or reset the config"
            ),
            [],
        )
    config, problems = _parse_config(raw, path)
    errors = [message for section in problems.values() for message in section]
    errors += pipeline_errors(config)
    if errors:
        return False, "; ".join(errors), []
    return True, f"{path}: valid (schema_version={schema})", binding_shadow_warnings(config)


def binding_shadow_warnings(config: PressConfig) -> list[str]:
    """Warn about single-character bindings that hide typed hotkey sequences.

    Thin wrapper over :func:`press.commands.hotkey_binding_shadow_warnings` —
    the rule belongs to the leader-key resolver, not to the config format.  The
    import is lazy so config loading stays cheap for the delegating CLI path.
    """
    from press.commands import hotkey_binding_shadow_warnings

    return hotkey_binding_shadow_warnings(config.hotkeys.bindings, config.pipelines)


def pipeline_errors(config: PressConfig) -> list[str]:
    """Validate ``[pipelines]`` against the command registry.

    Thin wrapper over :func:`press.commands.validate_pipelines` — the rules and
    their wording live there, shared with the CLI ``chain`` command.  The import
    is lazy so config loading stays cheap for the delegating CLI path.
    """
    from press.commands import validate_pipelines

    return validate_pipelines(config.pipelines)


def _toml_key(key: str) -> str:
    """Return *key* as a bare or quoted TOML key as needed.

    A bare key is non-empty and holds only ASCII letters, ASCII digits, ``_``
    and ``-``; a quoted one follows the string rules (TOML 1.1.0, "Keys").
    """
    if key and all(c.isascii() and (c.isalnum() or c in "-_") for c in key):
        return key
    return _toml_string(key)


def _config_to_toml(config: PressConfig) -> str:
    """Serialize *config* to a TOML-formatted string.

    Sections are written in :data:`_SECTIONS` order, each preceded by a blank
    line, so the layout stays stable as sections are added.
    """
    lines: list[str] = [f"schema_version = {config.schema_version}"]
    for section in _SECTIONS:
        lines.append("")
        lines.extend(section.to_toml(getattr(config, section.key)))
    lines.append("")
    return "\n".join(lines)


def config_list(path: Path) -> str:
    """Return the effective configuration — defaults merged with *path* — as TOML.

    Keys press does not know are left out, exactly as press ignores them on load.

    Raises:
        ValueError: When the file is not valid TOML or holds invalid values.
    """
    return _config_to_toml(load_config(path))


def config_reset(path: Path, *, key: str | None = None) -> bool:
    """Reset config to defaults, creating a ``.toml.bak`` backup first.

    Args:
        path: Path to ``config.toml``.
        key: Section to reset — one of :data:`SECTION_NAMES`.  ``None`` resets
            the entire file; an unrecognised name leaves the config unchanged
            (it is still rewritten, normalising formatting).

    Returns:
        ``True`` if a backup was created, ``False`` if no previous file existed.

    Raises:
        ValueError: When *key* is given and the existing file, or a value in
            *another* section, cannot be read — rewriting the file would
            otherwise lose it.  Nothing is written in that case.
    """
    if key is None:
        config = PressConfig()
    else:
        try:
            raw = _read_toml(path)
        except FileNotFoundError:
            raw = {}
        existing, problems = _parse_config(raw, path)
        if lost := [
            message for name, found in problems.items() if name != key for message in found
        ]:
            raise ValueError(f"{path}: {'; '.join(lost)}")
        section = _SECTION_INDEX.get(key)
        config = existing if section is None else replace(existing, **{key: section.default()})

    backed_up = False
    if path.exists():
        path.with_suffix(".toml.bak").write_bytes(path.read_bytes())
        backed_up = True

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_config_to_toml(config), encoding="utf-8")
    return backed_up
