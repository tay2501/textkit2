"""Tests for dictionary file management (press/dictionary.py)."""

import sys
from pathlib import Path

import pytest

from press.dictionary import add_entry, default_dict_path, list_entries, remove_entry


class TestDefaultDictPath:
    def test_returns_path_instance(self) -> None:
        result = default_dict_path()
        assert isinstance(result, Path)

    def test_filename_is_default_tsv(self) -> None:
        result = default_dict_path()
        assert result.name == "default.tsv"

    def test_parent_dir_is_dict(self) -> None:
        result = default_dict_path()
        assert result.parent.name == "dict"

    def test_windows_uses_appdata(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(sys, "platform", "win32")
        monkeypatch.setenv("APPDATA", "C:/Users/test/AppData/Roaming")
        result = default_dict_path()
        assert "press" in str(result)

    def test_non_windows_uses_config_home(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.delenv("APPDATA", raising=False)
        result = default_dict_path()
        assert "press" in str(result)


class TestListEntries:
    def test_basic_list(self, tmp_path: Path) -> None:
        tsv = tmp_path / "dict.tsv"
        tsv.write_text("a\t1\nb\t2\n", encoding="utf-8")
        result = list_entries(tsv)
        assert result == [("a", "1"), ("b", "2")]

    def test_ignores_comments_and_blanks(self, tmp_path: Path) -> None:
        tsv = tmp_path / "dict.tsv"
        tsv.write_text("# comment\na\t1\n\nb\t2\n", encoding="utf-8")
        result = list_entries(tsv)
        assert result == [("a", "1"), ("b", "2")]

    def test_empty_file_returns_empty_list(self, tmp_path: Path) -> None:
        tsv = tmp_path / "dict.tsv"
        tsv.write_text("", encoding="utf-8")
        result = list_entries(tsv)
        assert result == []

    def test_file_not_found_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            list_entries(tmp_path / "nonexistent.tsv")


class TestAddEntry:
    def test_add_to_new_file(self, tmp_path: Path) -> None:
        tsv = tmp_path / "sub" / "dict.tsv"
        add_entry("hello", "world", tsv)
        assert tsv.exists()
        content = tsv.read_text(encoding="utf-8")
        assert "hello\tworld\n" in content

    def test_add_to_existing_file(self, tmp_path: Path) -> None:
        tsv = tmp_path / "dict.tsv"
        tsv.write_text("a\t1\n", encoding="utf-8")
        add_entry("b", "2", tsv)
        content = tsv.read_text(encoding="utf-8")
        assert "a\t1\n" in content
        assert "b\t2\n" in content

    def test_creates_parent_dirs(self, tmp_path: Path) -> None:
        tsv = tmp_path / "deep" / "nested" / "dict.tsv"
        add_entry("key", "value", tsv)
        assert tsv.exists()

    def test_multiple_adds(self, tmp_path: Path) -> None:
        tsv = tmp_path / "dict.tsv"
        add_entry("a", "1", tsv)
        add_entry("b", "2", tsv)
        add_entry("c", "3", tsv)
        result = list_entries(tsv)
        assert result == [("a", "1"), ("b", "2"), ("c", "3")]

    def test_writes_canonical_utf8_crlf_no_bom(self, tmp_path: Path) -> None:
        # Canonical dictionary format: UTF-8 without BOM, CRLF — on every platform
        tsv = tmp_path / "dict.tsv"
        add_entry("テーブル", "TABLE", tsv)
        raw = tsv.read_bytes()
        assert raw == "テーブル\tTABLE\r\n".encode()
        assert not raw.startswith(b"\xef\xbb\xbf")

    @pytest.mark.parametrize("tail", [b"", b"\n", b"\r\n"])
    def test_file_without_a_final_newline(self, tmp_path: Path, tail: bytes) -> None:
        """Appending used to join the new entry onto a hand-edited last line."""
        tsv = tmp_path / "dict.tsv"
        tsv.write_bytes(b"a\t1" + tail)
        add_entry("b", "2", tsv)
        assert list_entries(tsv) == [("a", "1"), ("b", "2")]
        assert b"\n\r\n" not in tsv.read_bytes()

    @pytest.mark.parametrize(
        ("key", "value"),
        [
            ("#k", "v"),
            ("", "v"),
            ("k", ""),
            (" k", "v"),
            ("k", "v "),
            ("a\tb", "v"),
            ("k", "v\tw"),
            ("k", "v\nw"),
            ("k\u2028l", "v"),
        ],
    )
    def test_entry_that_would_not_read_back_is_refused(
        self, tmp_path: Path, key: str, value: str
    ) -> None:
        tsv = tmp_path / "sub" / "dict.tsv"
        with pytest.raises(ValueError, match="must be non-empty"):
            add_entry(key, value, tsv)
        assert not tsv.parent.exists()


class TestRemoveEntry:
    def test_removes_every_entry_of_a_repeated_key(self, tmp_path: Path) -> None:
        """The last entry wins, so removing only the first left the key alive."""
        tsv = tmp_path / "dict.tsv"
        for key, value in (("k", "1"), ("a", "x"), ("k", "2")):
            add_entry(key, value, tsv)
        assert remove_entry("k", tsv) is True
        assert list_entries(tsv) == [("a", "x")]

    def test_removes_a_key_padded_with_spaces(self, tmp_path: Path) -> None:
        tsv = tmp_path / "dict.tsv"
        tsv.write_text("k \t 1\n", encoding="utf-8")
        assert list_entries(tsv) == [("k", "1")]
        assert remove_entry("k", tsv) is True

    def test_remove_existing_key(self, tmp_path: Path) -> None:
        tsv = tmp_path / "dict.tsv"
        tsv.write_text("a\t1\nb\t2\nc\t3\n", encoding="utf-8")
        result = remove_entry("b", tsv)
        assert result is True
        remaining = list_entries(tsv)
        assert ("b", "2") not in remaining
        assert ("a", "1") in remaining
        assert ("c", "3") in remaining

    def test_remove_nonexistent_key_returns_false(self, tmp_path: Path) -> None:
        tsv = tmp_path / "dict.tsv"
        tsv.write_text("a\t1\n", encoding="utf-8")
        result = remove_entry("z", tsv)
        assert result is False

    def test_remove_file_not_found_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            remove_entry("key", tmp_path / "nonexistent.tsv")

    def test_remove_preserves_comments(self, tmp_path: Path) -> None:
        tsv = tmp_path / "dict.tsv"
        tsv.write_text("# comment\na\t1\nb\t2\n", encoding="utf-8")
        remove_entry("a", tsv)
        content = tsv.read_text(encoding="utf-8")
        assert "# comment\n" in content
        assert "b\t2\n" in content

    def test_remove_normalizes_to_utf8_crlf_no_bom(self, tmp_path: Path) -> None:
        # A BOM-prefixed, LF-ended file is rewritten in the canonical format
        tsv = tmp_path / "dict.tsv"
        tsv.write_bytes(b"\xef\xbb\xbfa\t1\nb\t2\nc\t3\n")
        assert remove_entry("b", tsv) is True
        raw = tsv.read_bytes()
        assert raw == b"a\t1\r\nc\t3\r\n"

    def test_remove_keeps_crlf_endings(self, tmp_path: Path) -> None:
        tsv = tmp_path / "dict.tsv"
        tsv.write_bytes(b"a\t1\r\nb\t2\r\n")
        assert remove_entry("a", tsv) is True
        assert tsv.read_bytes() == b"b\t2\r\n"
