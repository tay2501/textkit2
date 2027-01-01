"""Tests for press/config.py — typed config loader with TOML support."""

import textwrap
import tomllib
from dataclasses import fields
from pathlib import Path

import pytest

from press.config import (
    CURRENT_SCHEMA_VERSION,
    SECTION_NAMES,
    DictionaryConfig,
    HoldConfig,
    HotkeysConfig,
    PressConfig,
    SqlInConfig,
    TrimConfig,
    UiConfig,
    _config_to_toml,
    config_reset,
    config_validate,
    default_config_path,
    load_config,
)


class TestDefaultConfigWhenFileNotFound:
    """load_config returns PressConfig defaults when the file does not exist."""

    def test_default_config_when_file_not_found(self, tmp_path: Path) -> None:
        missing = tmp_path / "nonexistent" / "config.toml"
        config = load_config(missing)

        assert isinstance(config, PressConfig)
        assert isinstance(config.hotkeys, HotkeysConfig)
        assert isinstance(config.sql_in, SqlInConfig)
        assert isinstance(config.trim, TrimConfig)
        assert isinstance(config.dictionary, DictionaryConfig)
        assert isinstance(config.ui, UiConfig)

        # Spot-check defaults
        assert config.hotkeys.prefix == "ctrl+alt+k"
        assert config.sql_in.quote_char == "'"
        assert config.sql_in.wrap is False
        assert config.trim.trailing is False
        assert config.ui.startup_notification is True
        assert config.ui.hold_icon is True
        # Errors only: a mistyped hotkey sequence must say so, a success stays quiet.
        assert config.ui.notify_level == "error"
        # One-stroke mute for an unexpected screen share.
        assert config.hotkeys.bindings["shift+m"] == "notify-off"


class TestFullConfig:
    """All TOML sections are present — every field must be loaded correctly."""

    def test_full_config(self, tmp_path: Path) -> None:
        toml_content = textwrap.dedent("""\
            [hotkeys]
            prefix = "ctrl+alt+f9"

            [hotkeys.bindings]
            w = "halfwidth"
            f = "fullwidth"

            [sql_in]
            quote_char = '"'
            wrap = true

            [trim]
            both = true

            [dictionary]
            files = ["%APPDATA%/press/dict/custom.tsv"]

            [ui]
            startup_notification = false
            hold_icon = false
        """)
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(toml_content, encoding="utf-8")

        config = load_config(cfg_file)

        assert config.hotkeys.prefix == "ctrl+alt+f9"
        # partial bindings merge with defaults — only overridden keys differ
        assert config.hotkeys.bindings["w"] == "halfwidth"
        assert config.hotkeys.bindings["f"] == "fullwidth"
        assert "shift+z" in config.hotkeys.bindings  # default key preserved
        assert config.sql_in.quote_char == '"'
        assert config.sql_in.wrap is True
        assert config.trim.trailing is False
        assert config.dictionary.files == ("%APPDATA%/press/dict/custom.tsv",)
        assert config.ui.startup_notification is False
        assert config.ui.hold_icon is False


class TestPartialConfigSqlInOnly:
    """Only [sql_in] present — other sections must keep their defaults."""

    def test_partial_config_sql_in_only(self, tmp_path: Path) -> None:
        toml_content = textwrap.dedent("""\
            [sql_in]
            quote_char = '"'
            wrap = true
        """)
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(toml_content, encoding="utf-8")

        config = load_config(cfg_file)

        # Overridden section
        assert config.sql_in.quote_char == '"'
        assert config.sql_in.wrap is True

        # Sections not in file remain at defaults
        assert config.hotkeys.prefix == "ctrl+alt+k"
        assert config.ui.startup_notification is True


class TestInvalidTomlRaisesValueError:
    """Malformed TOML must raise ValueError (not TOMLDecodeError)."""

    def test_invalid_toml_raises_value_error(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("this is not valid toml ][", encoding="utf-8")

        with pytest.raises(ValueError):
            load_config(cfg_file)


class TestCustomPath:
    """path= argument allows loading from an arbitrary location."""

    def test_custom_path(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "myconfig.toml"
        cfg_file.write_text("[sql_in]\nwrap = true\n", encoding="utf-8")

        config = load_config(path=cfg_file)
        assert config.sql_in.wrap is True


class TestBindingsKeysPreserved:
    """Binding keys are stored verbatim — no normalization applied."""

    def test_bindings_keys_preserved(self, tmp_path: Path) -> None:
        toml_content = textwrap.dedent("""\
            [hotkeys.bindings]
            "shift+u" = "underscore"
            w = "halfwidth"
        """)
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(toml_content, encoding="utf-8")

        config = load_config(cfg_file)

        assert "shift+u" in config.hotkeys.bindings
        assert config.hotkeys.bindings["shift+u"] == "underscore"
        assert config.hotkeys.bindings["w"] == "halfwidth"


class TestHotkeyPrefix:
    """Custom prefix is loaded correctly without affecting bindings default."""

    def test_hotkeys_prefix(self, tmp_path: Path) -> None:
        toml_content = textwrap.dedent("""\
            [hotkeys]
            prefix = "ctrl+alt+space"
        """)
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(toml_content, encoding="utf-8")

        config = load_config(cfg_file)

        assert config.hotkeys.prefix == "ctrl+alt+space"
        # bindings not specified in TOML — default must be preserved
        assert "shift+z" in config.hotkeys.bindings
        assert config.hotkeys.bindings["shift+z"] == "undo"


class TestDictionaryConfigResolvedPaths:
    """DictionaryConfig.resolved_paths() expands %APPDATA% correctly."""

    def test_resolved_paths_with_appdata(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("APPDATA", "C:/fake/AppData/Roaming")
        cfg = DictionaryConfig(files=("%APPDATA%/press/dict/default.tsv",))
        paths = cfg.resolved_paths()
        assert paths == (Path("C:/fake/AppData/Roaming/press/dict/default.tsv"),)

    def test_resolved_paths_fallback_to_home_when_appdata_missing(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.delenv("APPDATA", raising=False)
        monkeypatch.setenv("HOME", str(tmp_path))
        cfg = DictionaryConfig(files=("%APPDATA%/press/dict/default.tsv",))
        paths = cfg.resolved_paths()
        assert len(paths) == 1
        assert paths[0].name == "default.tsv"


class TestLoadConfigDefaultPath:
    """load_config(path=None) resolves path from APPDATA and returns defaults when missing."""

    def test_default_path_uses_appdata_returns_defaults(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake_appdata = tmp_path / "AppData" / "Roaming"
        fake_appdata.mkdir(parents=True)
        monkeypatch.setenv("APPDATA", str(fake_appdata))
        config = load_config(path=None)
        assert isinstance(config, PressConfig)
        assert config.hotkeys.prefix == "ctrl+alt+k"


class TestBindingsMerge:
    """Partial bindings in TOML are merged with defaults, not fully replaced."""

    def test_partial_bindings_merge_with_defaults(self, tmp_path: Path) -> None:
        toml_content = textwrap.dedent("""\
            [hotkeys.bindings]
            j = "sort"
        """)
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(toml_content, encoding="utf-8")

        config = load_config(cfg_file)

        assert config.hotkeys.bindings["j"] == "sort"
        assert config.hotkeys.bindings["shift+z"] == "undo"  # default preserved
        assert config.hotkeys.bindings["shift+d"] == "dict-reverse"  # default preserved
        assert len(config.hotkeys.bindings) > 1

    def test_partial_bindings_override_default_key(self, tmp_path: Path) -> None:
        toml_content = textwrap.dedent("""\
            [hotkeys.bindings]
            w = "nfc"
        """)
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(toml_content, encoding="utf-8")

        config = load_config(cfg_file)

        assert config.hotkeys.bindings["w"] == "nfc"  # user-defined key added
        assert config.hotkeys.bindings["shift+z"] == "undo"  # unchanged default

    def test_empty_bindings_table_keeps_defaults(self, tmp_path: Path) -> None:
        toml_content = textwrap.dedent("""\
            [hotkeys.bindings]
        """)
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(toml_content, encoding="utf-8")

        config = load_config(cfg_file)

        assert config.hotkeys.bindings["shift+z"] == "undo"
        assert config.hotkeys.bindings["shift+d"] == "dict-reverse"


class TestUnusableValues:
    """A value of the wrong type or range is reported, never used."""

    CASES = (
        ('[sql_in]\nwrap = "no"\n', "[sql_in] wrap must be true or false, got 'no'"),
        ("[sql_in]\nquote_char = 1\n", "[sql_in] quote_char must be a string, got 1"),
        ('[trim]\ntrailing = "false"\n', "[trim] trailing must be true or false, got 'false'"),
        ("[hold]\nmonitor_clipboard = 1\n", "[hold] monitor_clipboard must be true or false"),
        ("[hotkeys]\nprefix = 5\n", "[hotkeys] prefix must be a string, got 5"),
        ("[hotkeys]\nbindings = 5\n", "[hotkeys.bindings] must be a table, got 5"),
        ("[hotkeys.bindings]\nw = 5\n", "[hotkeys.bindings] 'w' must be a string, got 5"),
        ('[dictionary]\nfiles = "a.tsv"\n', "[dictionary] 'files' must be an array of strings"),
        ("[dictionary]\nfiles = [1]\n", "[dictionary] 'files' must be an array of strings"),
        ('[ui]\nnotify_level = "loud"\n', "[ui] notify_level must be one of 'off', 'success'"),
        ("[type]\nmax_chars = [1]\n", "[type] max_chars must be an integer, got [1]"),
        ("[type]\nmax_chars = true\n", "[type] max_chars must be an integer, got True"),
        ("[type]\nmax_chars = 1.5\n", "[type] max_chars must be an integer, got 1.5"),
        ("[type]\nchunk_size = 0\n", "[type] chunk_size must be 1 or more, got 0"),
        ("[type]\nchunk_delay_ms = -1\n", "[type] chunk_delay_ms must be 0 or more, got -1"),
        ('[type]\nnewline = "paste"\n', "[type] newline must be one of 'enter'"),
        ('[pipelines]\np = "trim"\n', "[pipelines] 'p' must be an array of strings"),
        ("trim = 1\n", "[trim] must be a table, got 1"),
    )

    @pytest.mark.parametrize(("toml", "message"), CASES)
    def test_raises_without_a_problem_handler(
        self, tmp_path: Path, toml: str, message: str
    ) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(toml, encoding="utf-8")
        with pytest.raises(ValueError) as info:
            load_config(cfg_file)
        assert message in str(info.value)
        assert str(cfg_file) in str(info.value)

    @pytest.mark.parametrize(("toml", "message"), CASES)
    def test_handler_gets_the_problem_and_the_default_is_kept(
        self, tmp_path: Path, toml: str, message: str
    ) -> None:
        """The daemon's path: a cosmetic typo must not stop it from starting."""
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(toml, encoding="utf-8")
        problems: list[str] = []
        assert load_config(cfg_file, on_problem=problems.append) == PressConfig()
        assert len(problems) == 1
        assert message in problems[0]

    @pytest.mark.parametrize(("toml", "message"), CASES)
    def test_validate_fails(self, tmp_path: Path, toml: str, message: str) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(toml, encoding="utf-8")
        ok, msg, warnings = config_validate(cfg_file)
        assert ok is False
        assert message in msg
        assert warnings == []

    def test_every_problem_is_reported_and_good_values_are_kept(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(
            '[sql_in]\nwrap = "x"\nquote_char = "`"\n[trim]\ntrailing = 1\n', encoding="utf-8"
        )
        problems: list[str] = []
        config = load_config(cfg_file, on_problem=problems.append)
        assert len(problems) == 2
        assert config.sql_in == SqlInConfig(quote_char="`", wrap=False)

    def test_section_reset_repairs_its_own_section(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text('[trim]\ntrailing = "x"\n[sql_in]\nwrap = true\n', encoding="utf-8")
        config_reset(cfg_file, key="trim")
        assert load_config(cfg_file) == PressConfig(sql_in=SqlInConfig(wrap=True))

    def test_section_reset_does_not_drop_a_bad_value_elsewhere(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        original = '[trim]\ntrailing = "x"\n'
        cfg_file.write_text(original, encoding="utf-8")
        with pytest.raises(ValueError, match="trailing"):
            config_reset(cfg_file, key="ui")
        assert cfg_file.read_text(encoding="utf-8") == original

    def test_file_that_is_not_utf8(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_bytes('[pipelines]\n"整形" = ["trim"]\n'.encode("cp932"))
        assert config_validate(cfg_file)[0] is False
        with pytest.raises(ValueError, match="Invalid TOML"):
            load_config(cfg_file)


# ---------------------------------------------------------------------------
# schema_version
# ---------------------------------------------------------------------------


class TestSchemaVersion:
    """schema_version is loaded from TOML and stored in PressConfig."""

    def test_default_schema_version(self, tmp_path: Path) -> None:
        cfg = load_config(tmp_path / "missing.toml")
        assert cfg.schema_version == CURRENT_SCHEMA_VERSION

    def test_schema_version_loaded_from_toml(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("schema_version = 1\n", encoding="utf-8")
        cfg = load_config(cfg_file)
        assert cfg.schema_version == 1

    def test_schema_version_missing_uses_default(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("[sql_in]\nwrap = true\n", encoding="utf-8")
        cfg = load_config(cfg_file)
        assert cfg.schema_version == CURRENT_SCHEMA_VERSION


# ---------------------------------------------------------------------------
# default_config_path
# ---------------------------------------------------------------------------


class TestDefaultConfigPath:
    def test_uses_appdata_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("APPDATA", "C:/fake/AppData")
        p = default_config_path()
        assert p == Path("C:/fake/AppData/press/config.toml")

    def test_falls_back_to_home_when_appdata_missing(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.delenv("APPDATA", raising=False)
        monkeypatch.setenv("HOME", str(tmp_path))
        p = default_config_path()
        assert p.name == "config.toml"
        assert "press" in p.parts


# ---------------------------------------------------------------------------
# config_validate
# ---------------------------------------------------------------------------


class TestConfigValidate:
    def test_missing_file_is_ok(self, tmp_path: Path) -> None:
        ok, msg, warnings = config_validate(tmp_path / "missing.toml")
        assert ok is True
        assert "defaults" in msg
        assert warnings == []

    def test_valid_file_passes(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("[sql_in]\nwrap = true\n", encoding="utf-8")
        ok, msg, warnings = config_validate(cfg_file)
        assert ok is True
        assert "valid" in msg
        assert warnings == []

    def test_invalid_toml_fails(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("not valid ][", encoding="utf-8")
        ok, msg, warnings = config_validate(cfg_file)
        assert ok is False
        assert "Invalid TOML" in msg
        assert warnings == []

    def test_future_schema_version_fails(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(f"schema_version = {CURRENT_SCHEMA_VERSION + 99}\n", encoding="utf-8")
        ok, msg, warnings = config_validate(cfg_file)
        assert ok is False
        assert "schema_version" in msg
        assert warnings == []

    def test_warnings_are_separate_from_the_success_message(self, tmp_path: Path) -> None:
        """Shadow warnings ride their own channel, not the success string.

        Pins the R6 contract: a caller can act on ``warnings`` without parsing
        *msg*, and a valid config stays "valid" in the message it prints.
        """
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text('[hotkeys.bindings]\nk = "trim"\n', encoding="utf-8")
        ok, msg, warnings = config_validate(cfg_file)
        assert ok is True
        assert "valid" in msg
        assert "WARNING" not in msg
        assert len(warnings) == 1
        assert "'k'" in warnings[0]

    def test_failed_validation_reports_no_warnings(self, tmp_path: Path) -> None:
        """A config that fails is not additionally warned about."""
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(
            '[hotkeys.bindings]\nk = "trim"\n\n[pipelines]\nbad = ["nosuchcommand"]\n',
            encoding="utf-8",
        )
        ok, _msg, warnings = config_validate(cfg_file)
        assert ok is False
        assert warnings == []


# ---------------------------------------------------------------------------
# _config_to_toml
# ---------------------------------------------------------------------------


class TestConfigToToml:
    def test_roundtrip_defaults(self, tmp_path: Path) -> None:
        original = PressConfig()
        toml_str = _config_to_toml(original)
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(toml_str, encoding="utf-8")
        reloaded = load_config(cfg_file)

        assert reloaded.hotkeys.prefix == original.hotkeys.prefix
        assert reloaded.hotkeys.bindings == original.hotkeys.bindings
        assert reloaded.sql_in == original.sql_in
        assert reloaded.trim == original.trim
        assert reloaded.ui == original.ui
        assert reloaded.hold == original.hold
        assert reloaded.type == original.type

    def test_schema_version_in_output(self) -> None:
        toml_str = _config_to_toml(PressConfig())
        assert f"schema_version = {CURRENT_SCHEMA_VERSION}" in toml_str

    def test_quoted_key_for_shift_modifier(self) -> None:
        toml_str = _config_to_toml(PressConfig())
        assert '"shift+z"' in toml_str

    def test_pipelines_roundtrip(self, tmp_path: Path) -> None:
        original = PressConfig(pipelines={"cleanup": ("trim", "dedupe", "lf")})
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(_config_to_toml(original), encoding="utf-8")
        reloaded = load_config(cfg_file)
        assert reloaded.pipelines == {"cleanup": ("trim", "dedupe", "lf")}

    def test_quote_char_double_quote_survives_a_roundtrip(self, tmp_path: Path) -> None:
        """A ``"`` quote_char used to be written raw, producing unreadable TOML."""
        original = PressConfig(sql_in=SqlInConfig(quote_char='"'))
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(_config_to_toml(original), encoding="utf-8")
        assert load_config(cfg_file).sql_in.quote_char == '"'

    def test_backslash_paths_survive_a_roundtrip(self, tmp_path: Path) -> None:
        r"""Windows dictionary paths carry ``\`` — a TOML escape character."""
        original = PressConfig(dictionary=DictionaryConfig(files=(r"C:\Users\t\dict.tsv",)))
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(_config_to_toml(original), encoding="utf-8")
        assert load_config(cfg_file).dictionary.files == (r"C:\Users\t\dict.tsv",)

    def test_control_characters_survive_a_roundtrip(self, tmp_path: Path) -> None:
        """Every character TOML 1.0 forbids unescaped, including U+007F (DEL)."""
        raw = "".join(chr(c) for c in (*range(0x20), 0x7F))
        original = PressConfig(dictionary=DictionaryConfig(files=(raw,)))
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(_config_to_toml(original), encoding="utf-8")
        assert load_config(cfg_file).dictionary.files == (raw,)


# ---------------------------------------------------------------------------
# Section registry — the table load/reset/serialize all derive from
# ---------------------------------------------------------------------------


class TestSectionRegistry:
    """The registry must stay in step with PressConfig and with the CLI."""

    def test_covers_every_pressconfig_section_field(self) -> None:
        """A section added to PressConfig but not to _SECTIONS would never load."""
        config_fields = {f.name for f in fields(PressConfig)} - {"schema_version"}
        assert set(SECTION_NAMES) == config_fields

    def test_matches_the_reset_choices_offered_by_the_cli(self) -> None:
        """``press config reset --section`` must offer exactly the resettable sections.

        The CLI spells the list out literally instead of importing this module:
        ``_register_config_commands`` runs on *every* press invocation, and
        importing ``press.config`` there would put tomllib and pathlib on the
        startup path.  This test is what keeps the two in step.
        """
        import argparse

        from press._cli_config import _register_config_commands

        def subparsers_of(parser: argparse.ArgumentParser) -> argparse._SubParsersAction:  # type: ignore[type-arg]
            return next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))

        root = argparse.ArgumentParser()
        _register_config_commands(root.add_subparsers())
        reset_parser = subparsers_of(subparsers_of(root).choices["config"]).choices["reset"]
        section_option = next(a for a in reset_parser._actions if a.dest == "section")

        assert section_option.option_strings == ["--section"]
        assert section_option.choices is not None
        assert tuple(section_option.choices) == SECTION_NAMES

    def test_every_section_is_individually_resettable(self, tmp_path: Path) -> None:
        """Each registry row must round-trip through config_reset(key=...)."""
        cfg_file = tmp_path / "config.toml"
        for name in SECTION_NAMES:
            cfg_file.write_text(_config_to_toml(PressConfig()), encoding="utf-8")
            config_reset(cfg_file, key=name)
            reloaded = load_config(cfg_file)
            assert getattr(reloaded, name) == getattr(PressConfig(), name)

    @pytest.mark.parametrize("name", ["整形", "", '"', "\\", "a.b", "tab\t", "é", "²"])
    def test_any_key_survives_a_roundtrip(self, tmp_path: Path, name: str) -> None:
        """A bare key is ASCII only (TOML 1.1.0); one bad key broke the whole file."""
        original = PressConfig(
            hotkeys=HotkeysConfig(bindings=PressConfig().hotkeys.bindings | {name: "trim"}),
            pipelines={name: ("trim",)},
        )
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(_config_to_toml(original), encoding="utf-8")
        config_reset(cfg_file, key="ui")
        assert load_config(cfg_file) == original

    def test_serialized_output_is_always_valid_toml(self) -> None:
        """Every section must survive the writer → tomllib round trip."""
        awkward = PressConfig(
            hotkeys=HotkeysConfig(prefix="ctrl+alt+f9", bindings={"shift+z": "undo"}),
            sql_in=SqlInConfig(quote_char='"', wrap=True),
            dictionary=DictionaryConfig(files=(r"C:\dict\a.tsv", 'quote"d.tsv')),
            pipelines={"we ird": ("trim", "lf")},
        )
        parsed = tomllib.loads(_config_to_toml(awkward))
        assert parsed["sql_in"]["quote_char"] == '"'
        assert parsed["pipelines"]["we ird"] == ["trim", "lf"]


# ---------------------------------------------------------------------------
# [type]
# ---------------------------------------------------------------------------


class TestTypeConfig:
    def test_defaults_match_the_keystrokes_module(self) -> None:
        """One set of defaults, so tuning config.toml is the only knob."""
        from press.config import TypeConfig
        from press.keystrokes import (
            DEFAULT_CHUNK_DELAY,
            DEFAULT_CHUNK_SIZE,
            DEFAULT_MAX_CHARS,
        )

        cfg = TypeConfig()
        assert cfg.max_chars == DEFAULT_MAX_CHARS
        assert cfg.chunk_size == DEFAULT_CHUNK_SIZE
        assert cfg.chunk_delay_ms / 1000 == DEFAULT_CHUNK_DELAY

    def test_values_are_read_from_the_file(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(
            "[type]\nmax_chars = 50\nchunk_size = 8\nchunk_delay_ms = 20\nnewline = 'skip'\n",
            encoding="utf-8",
        )
        cfg = load_config(cfg_file).type
        assert (cfg.max_chars, cfg.chunk_size, cfg.chunk_delay_ms, cfg.newline) == (
            50,
            8,
            20,
            "skip",
        )

    def test_partial_reset(self, tmp_path: Path) -> None:
        from press.config import config_reset

        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("[type]\nmax_chars = 5\n", encoding="utf-8")
        config_reset(cfg_file, key="type")
        assert load_config(cfg_file).type == PressConfig().type


# ---------------------------------------------------------------------------
# binding_shadow_warnings
# ---------------------------------------------------------------------------


class TestBindingShadowWarnings:
    def test_single_letter_binding_warns(self) -> None:
        from press.config import HotkeysConfig, binding_shadow_warnings

        config = PressConfig(hotkeys=HotkeysConfig(bindings={"k": "trim"}))
        warnings = binding_shadow_warnings(config)
        assert len(warnings) == 1
        assert "'k'" in warnings[0]
        assert "kata" in warnings[0]  # a hidden sequence is named

    def test_default_config_has_no_warnings(self) -> None:
        from press.config import binding_shadow_warnings

        assert binding_shadow_warnings(PressConfig()) == []

    def test_letter_with_no_candidates_is_silent(self) -> None:
        from press.config import HotkeysConfig, binding_shadow_warnings

        # No command or alias starts with "z" — the binding hides nothing
        config = PressConfig(hotkeys=HotkeysConfig(bindings={"z": "clear"}))
        assert binding_shadow_warnings(config) == []

    def test_shift_chord_never_warns(self) -> None:
        from press.config import HotkeysConfig, binding_shadow_warnings

        config = PressConfig(hotkeys=HotkeysConfig(bindings={"shift+h": "hold"}))
        assert binding_shadow_warnings(config) == []

    def test_empty_pipelines_emits_commented_example(self) -> None:
        toml_str = _config_to_toml(PressConfig())
        assert "[pipelines]" in toml_str
        assert '# cleanup = ["trim", "dedupe", "lf"]' in toml_str


# ---------------------------------------------------------------------------
# [pipelines] parsing and validation
# ---------------------------------------------------------------------------


class TestPipelinesConfig:
    def test_parse_pipelines_table(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(
            '[pipelines]\ncleanup = ["trim", "dedupe", "lf"]\n',
            encoding="utf-8",
        )
        cfg = load_config(cfg_file)
        assert cfg.pipelines == {"cleanup": ("trim", "dedupe", "lf")}

    def test_default_is_empty(self, tmp_path: Path) -> None:
        assert load_config(tmp_path / "missing.toml").pipelines == {}

    def test_non_array_value_raises(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text('[pipelines]\ncleanup = "trim"\n', encoding="utf-8")
        with pytest.raises(ValueError, match="array of strings"):
            load_config(cfg_file)

    def test_non_string_step_raises(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("[pipelines]\ncleanup = [1, 2]\n", encoding="utf-8")
        with pytest.raises(ValueError, match="array of strings"):
            load_config(cfg_file)

    def test_validate_reports_unknown_step(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text('[pipelines]\nbad = ["nope"]\n', encoding="utf-8")
        ok, msg, _warnings = config_validate(cfg_file)
        assert ok is False
        assert "unknown step 'nope'" in msg

    def test_validate_passes_valid_pipeline(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text('[pipelines]\ncleanup = ["trim", "lf"]\n', encoding="utf-8")
        ok, _msg, _warnings = config_validate(cfg_file)
        assert ok is True

    def test_reset_key_pipelines_clears_section(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(
            '[sql_in]\nwrap = true\n\n[pipelines]\ncleanup = ["trim"]\n',
            encoding="utf-8",
        )
        config_reset(cfg_file, key="pipelines")
        cfg = load_config(cfg_file)
        assert cfg.pipelines == {}
        assert cfg.sql_in.wrap is True  # other sections preserved


# ---------------------------------------------------------------------------
# config_reset
# ---------------------------------------------------------------------------


class TestConfigReset:
    def test_full_reset_creates_file_when_missing(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "press" / "config.toml"
        backed_up = config_reset(cfg_file)
        assert backed_up is False
        assert cfg_file.exists()

    def test_full_reset_creates_backup_when_file_exists(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("[sql_in]\nwrap = true\n", encoding="utf-8")
        backed_up = config_reset(cfg_file)
        assert backed_up is True
        assert cfg_file.with_suffix(".toml.bak").exists()

    def test_full_reset_writes_defaults(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("[sql_in]\nwrap = true\n", encoding="utf-8")
        config_reset(cfg_file)
        reloaded = load_config(cfg_file)
        assert reloaded.sql_in.wrap is False  # back to default

    def test_partial_reset_key_hotkeys(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(
            '[hotkeys]\nprefix = "ctrl+alt+f9"\n[sql_in]\nwrap = true\n',
            encoding="utf-8",
        )
        config_reset(cfg_file, key="hotkeys")
        reloaded = load_config(cfg_file)
        assert reloaded.hotkeys.prefix == "ctrl+alt+k"  # reset
        assert reloaded.sql_in.wrap is True  # other section untouched

    def test_partial_reset_key_sql_in(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("[sql_in]\nwrap = true\nquote_char = '\"'\n", encoding="utf-8")
        config_reset(cfg_file, key="sql_in")
        reloaded = load_config(cfg_file)
        assert reloaded.sql_in.wrap is False
        assert reloaded.sql_in.quote_char == "'"

    def test_partial_reset_key_trim(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("[trim]\ntrailing = true\n[sql_in]\nwrap = true\n", encoding="utf-8")
        config_reset(cfg_file, key="trim")
        reloaded = load_config(cfg_file)
        assert reloaded.trim.trailing is False  # reset
        assert reloaded.sql_in.wrap is True  # other section untouched

    def test_partial_reset_key_ui(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("[ui]\nstartup_notification = false\n", encoding="utf-8")
        config_reset(cfg_file, key="ui")
        reloaded = load_config(cfg_file)
        assert reloaded.ui.startup_notification is True

    def test_partial_reset_key_hold(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("[hold]\nmonitor_clipboard = false\n", encoding="utf-8")
        config_reset(cfg_file, key="hold")
        reloaded = load_config(cfg_file)
        assert reloaded.hold.monitor_clipboard is True

    def test_partial_reset_key_dictionary(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(
            '[dictionary]\nfiles = ["%APPDATA%/press/dict/custom.tsv"]\n', encoding="utf-8"
        )
        config_reset(cfg_file, key="dictionary")
        reloaded = load_config(cfg_file)
        assert reloaded.dictionary == DictionaryConfig()

    def test_section_reset_of_an_invalid_file_raises(self, tmp_path: Path) -> None:
        """Resetting one section must not wipe the others it could not read."""
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("not valid ][", encoding="utf-8")
        with pytest.raises(ValueError, match="Invalid TOML"):
            config_reset(cfg_file, key="ui")
        assert cfg_file.read_text(encoding="utf-8") == "not valid ]["
        assert not cfg_file.with_suffix(".toml.bak").exists()

    def test_full_reset_of_an_invalid_file_succeeds(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("not valid ][", encoding="utf-8")
        assert config_reset(cfg_file) is True
        assert load_config(cfg_file).ui == UiConfig()

    def test_hold_config_imported(self) -> None:
        assert HoldConfig().monitor_clipboard is True

    def test_unknown_key_leaves_config_unchanged(self, tmp_path: Path) -> None:
        """Passing an unrecognised key (bypassing argparse) leaves the config intact."""
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text("[sql_in]\nwrap = true\n", encoding="utf-8")
        # Directly invoke with an invalid key to exercise the `case _` branch
        config_reset(cfg_file, key="__invalid__")  # type: ignore[arg-type]
        reloaded = load_config(cfg_file)
        assert reloaded.sql_in.wrap is True  # unchanged
