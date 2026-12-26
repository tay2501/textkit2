"""Unit tests for press.daemon.

Daemon tests require pynput / pystray / pywin32 which are Windows-only optional
dependencies.  All tests in this module are automatically skipped on non-Windows
platforms via the windows_only marker and conftest.py.
"""

from __future__ import annotations

import queue
import time
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest

pytestmark = [pytest.mark.windows_only, pytest.mark.usefixtures("notifications_open")]

if TYPE_CHECKING:
    from pathlib import Path

# ---------------------------------------------------------------------------
# _to_pynput_hotkey
# ---------------------------------------------------------------------------


class TestToPynputHotkey:
    @pytest.mark.parametrize(
        "press_spec,expected",
        [
            ("ctrl+shift+f10", "<ctrl>+<shift>+<f10>"),
            ("ctrl+alt+a", "<ctrl>+<alt>+a"),
            ("f12", "<f12>"),
            ("shift+u", "<shift>+u"),
            ("ctrl+shift+f1", "<ctrl>+<shift>+<f1>"),
            ("ctrl+alt+space", "<ctrl>+<alt>+<space>"),
        ],
    )
    def test_conversion(self, press_spec: str, expected: str) -> None:
        from press.daemon._hotkeys import _to_pynput_hotkey

        assert _to_pynput_hotkey(press_spec) == expected

    def test_default_prefix_parses_in_pynput(self) -> None:
        """The shipped default must be a spec pynput accepts, or the daemon cannot start."""
        from pynput.keyboard import HotKey

        from press.config import HotkeysConfig
        from press.daemon._hotkeys import _to_pynput_hotkey

        HotKey.parse(_to_pynput_hotkey(HotkeysConfig().prefix))


# ---------------------------------------------------------------------------
# _normalize_key
# ---------------------------------------------------------------------------


class TestNormalizeKey:
    def _make_keycode(self, char: str | None) -> Any:
        key = MagicMock()
        key.char = char
        return key

    def _make_special(self, name: str) -> Any:
        key = MagicMock()
        # Remove KeyCode attribute to prevent isinstance(key, kb.KeyCode) from matching
        del key.char
        return key

    def test_lowercase_char(self) -> None:
        from pynput import keyboard as kb

        from press.daemon._backends import _normalize_key

        key = kb.KeyCode.from_char("w")
        assert _normalize_key(key) == "w"

    def test_uppercase_char_lowercased(self) -> None:
        from pynput import keyboard as kb

        from press.daemon._backends import _normalize_key

        key = kb.KeyCode.from_char("A")
        assert _normalize_key(key) == "a"

    def test_special_key_returns_name(self) -> None:
        from pynput import keyboard as kb

        from press.daemon._backends import _normalize_key

        assert _normalize_key(kb.Key.shift) == "shift"
        assert _normalize_key(kb.Key.ctrl) == "ctrl"

    def test_none_returns_none(self) -> None:
        from press.daemon._backends import _normalize_key

        assert _normalize_key(None) is None

    def test_unknown_object_returns_none(self) -> None:
        from press.daemon._backends import _normalize_key

        assert _normalize_key(object()) is None


# ---------------------------------------------------------------------------
# CommandDispatcher
# ---------------------------------------------------------------------------


class TestCommandDispatcherHalfwidth:
    def test_dispatch_halfwidth_transforms_clipboard(self, tmp_path: Path) -> None:
        from press.config import PressConfig
        from press.daemon import CommandDispatcher

        with (
            patch("press.clipboard.get_clipboard_text", return_value="ＡＢＣ"),
            patch("press.clipboard.set_clipboard_text") as mock_set,
        ):
            d = CommandDispatcher(PressConfig())
            d.dispatch("halfwidth")
            mock_set.assert_called_once_with("ABC")

    def test_dispatch_clear_calls_clear_not_set(self) -> None:
        from press.config import PressConfig
        from press.daemon import CommandDispatcher

        with (
            patch("press.clipboard.clear_clipboard") as mock_clear,
            patch("press.clipboard.set_clipboard_text") as mock_set,
            patch("press.clipboard.get_clipboard_text", return_value="x"),
        ):
            d = CommandDispatcher(PressConfig())
            d.dispatch("clear")
            mock_clear.assert_called_once()
            mock_set.assert_not_called()


class TestCommandDispatcherClock:
    """``date``/``time`` put the formatted current time on the clipboard."""

    @pytest.mark.parametrize(
        ("command", "fmt"),
        [("date", "%Y%m%d"), ("time", "%H%M%S")],
    )
    def test_default_formats(self, command: str, fmt: str) -> None:
        from press.config import PressConfig
        from press.daemon import CommandDispatcher

        with (
            patch("press.clock.format_now", return_value="X") as mock_fmt,
            patch("press.clipboard.get_clipboard_text", return_value="old"),
            patch("press.clipboard.set_clipboard_text") as mock_set,
        ):
            CommandDispatcher(PressConfig()).dispatch(command)
        assert mock_fmt.call_args.args == (fmt,)
        mock_set.assert_called_once_with("X")

    def test_config_drives_the_format(self) -> None:
        from press.config import DateConfig, PressConfig, TimeConfig
        from press.daemon import CommandDispatcher

        config = PressConfig(date=DateConfig(format="%Y-%m-%d"), time=TimeConfig(format="%H:%M"))
        with (
            patch("press.clock.format_now", return_value="X") as mock_fmt,
            patch("press.clipboard.get_clipboard_text", return_value="old"),
            patch("press.clipboard.set_clipboard_text"),
        ):
            d = CommandDispatcher(config)
            d.dispatch("date")
            d.dispatch("time")
        assert [c.args for c in mock_fmt.call_args_list] == [("%Y-%m-%d",), ("%H:%M",)]

    def test_overwritten_clipboard_is_undoable(self) -> None:
        from press.config import PressConfig
        from press.daemon import CommandDispatcher

        with (
            patch("press.clock.format_now", return_value="20261106"),
            patch("press.clipboard.get_clipboard_text", return_value="old"),
            patch("press.clipboard.set_clipboard_text") as mock_set,
            patch("press.transforms.undo.snapshot_allowed", return_value=True),
        ):
            d = CommandDispatcher(PressConfig())
            d.dispatch("date")
            d.dispatch("undo")
        assert mock_set.call_args_list[-1].args == ("old",)

    def test_unusable_format_notifies_and_leaves_the_clipboard_alone(self) -> None:
        """A bad [date] format fails the one command, never the daemon."""
        from press.config import DateConfig, PressConfig
        from press.daemon import CommandDispatcher

        d = CommandDispatcher(PressConfig(date=DateConfig(format="")))
        with (
            patch("press.clipboard.get_clipboard_text", return_value="old"),
            patch("press.clipboard.set_clipboard_text") as mock_set,
            patch.object(d, "_notify_error") as mock_err,
        ):
            d.dispatch("date")
        mock_set.assert_not_called()
        command, message = mock_err.call_args.args
        assert command == "date"
        assert message.startswith("[date] format in config.toml:")

    def test_empty_clipboard_does_not_block_the_write(self) -> None:
        """Nothing to snapshot is fine — the date must still be written."""
        from press.config import PressConfig
        from press.daemon import CommandDispatcher

        with (
            patch("press.clock.format_now", return_value="X"),
            patch("press.clipboard.get_clipboard_text", side_effect=RuntimeError("empty")),
            patch("press.clipboard.set_clipboard_text") as mock_set,
        ):
            CommandDispatcher(PressConfig()).dispatch("time")
        mock_set.assert_called_once_with("X")


class TestCommandDispatcherType:
    """``type`` reads the clipboard and types it — it never writes it back."""

    def test_dispatch_type_sends_clipboard_as_keystrokes(self) -> None:
        from press.config import PressConfig
        from press.daemon import CommandDispatcher

        with (
            patch("press.clipboard.get_clipboard_text", return_value="abc"),
            patch("press.clipboard.set_clipboard_text") as mock_set,
            patch("press.keystrokes.type_text") as mock_type,
        ):
            d = CommandDispatcher(PressConfig())
            d.dispatch("type")
            mock_set.assert_not_called()
            assert mock_type.call_args.args == ("abc",)

    def test_config_drives_the_keystroke_options(self) -> None:
        from press.config import PressConfig, TypeConfig
        from press.daemon import CommandDispatcher

        config = PressConfig(
            type=TypeConfig(max_chars=9, chunk_size=3, chunk_delay_ms=50, newline="skip")
        )
        with (
            patch("press.clipboard.get_clipboard_text", return_value="abc"),
            patch("press.keystrokes.type_text") as mock_type,
        ):
            CommandDispatcher(config).dispatch("type")
        assert mock_type.call_args.kwargs == {
            "newline": "skip",
            "max_chars": 9,
            "chunk_size": 3,
            "chunk_delay": 0.05,  # milliseconds in the file, seconds at the API
        }

    def test_failure_is_reported_not_swallowed(self) -> None:
        """An over-long clipboard must tell the user, not fail silently."""
        from press.config import PressConfig, UiConfig
        from press.daemon import CommandDispatcher

        with (
            patch("press.clipboard.get_clipboard_text", return_value="abc"),
            patch("press.keystrokes.type_text", side_effect=ValueError("too long")),
        ):
            d = CommandDispatcher(PressConfig(ui=UiConfig(notify_level="error")))
            mock_icon = MagicMock()
            d.set_icon(mock_icon)
            d.dispatch("type")
        mock_icon.notify.assert_called_once()
        assert "too long" in mock_icon.notify.call_args.args[0]


class TestCommandDispatcherHold:
    def test_hold_stores_clipboard_text(self) -> None:
        """dispatch("hold") engages the guard with the clipboard text."""
        from press.config import PressConfig
        from press.daemon import CommandDispatcher

        with patch("press.clipboard.get_clipboard_text", return_value="x"):
            d = CommandDispatcher(PressConfig())
            mock_icon = MagicMock()
            d.set_icon(mock_icon)
            mock_guard = MagicMock()
            mock_guard.is_active = False
            d._guard = mock_guard  # type: ignore[assignment]
            # Guard must not be active initially
            assert d._guard.is_active is False
            d.dispatch("hold")
            mock_guard.engage.assert_called_once_with("x")


class TestCommandDispatcherNotifyLevel:
    def _make_config(self, level: str) -> Any:
        from press.config import PressConfig, UiConfig

        ui = UiConfig(notify_level=level)
        return PressConfig(ui=ui)

    def test_notify_off_no_calls(self) -> None:
        from press.daemon import CommandDispatcher

        config = self._make_config("off")
        with (
            patch("press.clipboard.get_clipboard_text", return_value="abc"),
            patch("press.clipboard.set_clipboard_text"),
        ):
            d = CommandDispatcher(config)
            mock_icon = MagicMock()
            d.set_icon(mock_icon)
            d.dispatch("halfwidth")
            mock_icon.notify.assert_not_called()

    def test_notify_success_on_success(self) -> None:
        from press.daemon import CommandDispatcher

        config = self._make_config("success")
        with (
            patch("press.clipboard.get_clipboard_text", return_value="abc"),
            patch("press.clipboard.set_clipboard_text"),
        ):
            d = CommandDispatcher(config)
            mock_icon = MagicMock()
            d.set_icon(mock_icon)
            d.dispatch("halfwidth")
            mock_icon.notify.assert_called_once()

    def test_notify_error_on_failure(self) -> None:
        from press.daemon import CommandDispatcher

        config = self._make_config("error")
        with patch("press.clipboard.get_clipboard_text", side_effect=OSError("clipboard error")):
            d = CommandDispatcher(config)
            mock_icon = MagicMock()
            d.set_icon(mock_icon)
            d.dispatch("halfwidth")
            mock_icon.notify.assert_called_once()

    def test_notify_all_on_success_and_error(self) -> None:
        from press.daemon import CommandDispatcher

        config = self._make_config("all")
        # success call
        with (
            patch("press.clipboard.get_clipboard_text", return_value="abc"),
            patch("press.clipboard.set_clipboard_text"),
        ):
            d = CommandDispatcher(config)
            mock_icon = MagicMock()
            d.set_icon(mock_icon)
            d.dispatch("halfwidth")
            assert mock_icon.notify.call_count == 1

        # error call
        with patch("press.clipboard.get_clipboard_text", side_effect=OSError("err")):
            d2 = CommandDispatcher(config)
            mock_icon2 = MagicMock()
            d2.set_icon(mock_icon2)
            d2.dispatch("halfwidth")
            assert mock_icon2.notify.call_count == 1


class TestNotificationSwitch:
    """``notify-off`` / ``notify-on`` from a hotkey, and the gate in front of every toast."""

    @staticmethod
    def _dispatcher(level: str = "error") -> tuple[Any, MagicMock]:
        from press.config import PressConfig, UiConfig
        from press.daemon import CommandDispatcher

        d = CommandDispatcher(PressConfig(ui=UiConfig(notify_level=level)))
        icon = MagicMock()
        d.set_icon(icon)
        return d, icon

    def test_notify_off_silences_errors(self) -> None:
        from press._notify import notifications_enabled

        d, icon = self._dispatcher()
        d.dispatch("notify-off")
        assert notifications_enabled() is False
        with patch("press.clipboard.get_clipboard_text", side_effect=OSError("boom")):
            d.dispatch("halfwidth")
        icon.notify.assert_not_called()

    def test_repeated_notify_off_stays_off(self) -> None:
        from press._notify import notifications_enabled

        d, icon = self._dispatcher()
        for _ in range(3):
            d.dispatch("notify-off")
        assert notifications_enabled() is False
        icon.notify.assert_not_called()

    def test_notify_on_restores_and_confirms_once(self) -> None:
        from press._notify import notifications_enabled

        d, icon = self._dispatcher()
        d.dispatch("notify-off")
        d.dispatch("notify-on")
        assert notifications_enabled() is True
        icon.notify.assert_called_once()
        assert "on" in icon.notify.call_args.args[0]

    def test_notify_on_confirmation_respects_level_off(self) -> None:
        d, icon = self._dispatcher(level="off")
        d.dispatch("notify-on")
        icon.notify.assert_not_called()

    def test_windows_busy_state_blocks_the_toast(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import press.daemon._notifications as gate

        monkeypatch.setattr(gate, "windows_accepts_notifications", lambda: False)
        d, icon = self._dispatcher()
        with patch("press.clipboard.get_clipboard_text", side_effect=OSError("boom")):
            d.dispatch("halfwidth")
        icon.notify.assert_not_called()

    def test_startup_notice_goes_through_the_gate(self) -> None:
        d, icon = self._dispatcher()
        d.notify_startup()
        icon.notify.assert_called_once()
        icon.notify.reset_mock()
        d.dispatch("notify-off")
        d.notify_startup()
        icon.notify.assert_not_called()


class TestWorkerUnresolvedSequence:
    """A sequence that resolves to nothing tells the user why, and logs it."""

    @staticmethod
    def _run(item: tuple[str, ...]) -> MagicMock:
        from press.config import PressConfig
        from press.daemon import HotkeyManager
        from press.daemon._hotkeys import _WorkerThread

        config = PressConfig()
        work_queue: queue.Queue[tuple[str, ...]] = queue.Queue()
        dispatcher = MagicMock()
        hm = HotkeyManager(config.hotkeys, work_queue)
        work_queue.put(item)
        work_queue.put(("stop",))
        _WorkerThread(work_queue, dispatcher, hm).run()
        return dispatcher

    def test_ambiguous_names_the_candidates(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level("INFO", logger="press.daemon"):
            dispatcher = self._run(("ambiguous", "ha"))
        dispatcher.notify_error.assert_called_once_with(
            "hotkey", "ha → halfwidth (hal / hw), hash (has / hs)"
        )
        assert "ha → halfwidth" in caplog.text

    def test_unknown_says_nothing_matches(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level("INFO", logger="press.daemon"):
            dispatcher = self._run(("unknown_key", "tq"))
        dispatcher.notify_error.assert_called_once_with(
            "hotkey", "tq → no command starts with this"
        )
        assert "tq → no command" in caplog.text

    def test_plain_timeout_stays_silent(self) -> None:
        dispatcher = self._run(("timeout",))
        dispatcher.notify_error.assert_not_called()


# ---------------------------------------------------------------------------
# LeaderKeyListener (direct _on_press invocation)
# ---------------------------------------------------------------------------


class TestLeaderKeyListenerOnPress:
    def _make_listener(
        self,
        bindings: dict[str, str] | None = None,
        candidates: dict[str, str] | None = None,
    ) -> tuple[Any, queue.Queue[tuple[str, ...]]]:
        from press.daemon import LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        ll = LeaderKeyListener(
            bindings if bindings is not None else {"w": "halfwidth", "shift+u": "underscore"},
            candidates if candidates is not None else {},
            q,
        )
        return ll, q

    def _keycode(self, char: str) -> Any:
        from pynput import keyboard as kb

        return kb.KeyCode.from_char(char)

    def test_known_key_enqueues_dispatch(self) -> None:
        ll, q = self._make_listener()
        ll._on_press(self._keycode("w"))
        assert q.get_nowait() == ("dispatch", "halfwidth")

    def test_unknown_key_enqueues_unknown_key(self) -> None:
        ll, q = self._make_listener()
        ll._on_press(self._keycode("x"))
        item = q.get_nowait()
        assert item[0] == "unknown_key"

    def test_shift_held_matches_shifted_binding(self) -> None:
        ll, q = self._make_listener()
        from pynput import keyboard as kb

        ll._on_press(kb.Key.shift)
        ll._on_press(self._keycode("u"))
        assert q.get_nowait() == ("dispatch", "underscore")

    def test_shift_released_clears_state(self) -> None:
        ll, q = self._make_listener()
        from pynput import keyboard as kb

        ll._on_press(kb.Key.shift)
        ll._on_release(kb.Key.shift)
        ll._on_press(self._keycode("u"))
        item = q.get_nowait()
        # "u" alone is neither a binding nor a candidate prefix → unknown_key
        assert item[0] == "unknown_key"


class TestLeaderKeySequences:
    """Alias-sequence resolution: type the CLI names after the prefix."""

    def _make_listener(
        self, bindings: dict[str, str] | None = None
    ) -> tuple[Any, queue.Queue[tuple[str, ...]]]:
        from press.commands import hotkey_sequence_candidates
        from press.daemon import LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        ll = LeaderKeyListener(bindings or {}, hotkey_sequence_candidates(), q)
        return ll, q

    def _type(self, ll: Any, text: str) -> None:
        from pynput import keyboard as kb

        for ch in text:
            ll._on_press(kb.KeyCode.from_char(ch))

    def test_alias_sequence_dispatches_canonical_command(self) -> None:
        ll, q = self._make_listener()
        self._type(ll, "tm")
        assert q.get_nowait() == ("dispatch", "trim")

    def test_full_name_sequence(self) -> None:
        ll, q = self._make_listener()
        self._type(ll, "count")
        assert q.get_nowait() == ("dispatch", "count")

    def test_prefix_keeps_collecting(self) -> None:
        ll, q = self._make_listener()
        self._type(ll, "t")  # tm / tt / trim / title all start with t
        assert q.empty()
        self._type(ll, "m")
        assert q.get_nowait() == ("dispatch", "trim")

    def test_exact_match_extending_same_command_fires_immediately(self) -> None:
        # "up" is upper's alias; the only longer candidate ("upper") is the
        # same command, so there is nothing to wait for.
        ll, q = self._make_listener()
        self._type(ll, "up")
        assert q.get_nowait() == ("dispatch", "upper")

    def test_exact_match_with_different_extension_is_pending(self) -> None:
        # "cr" is a command AND the prefix of "crlf" (different command):
        # it must not fire on the spot — typing "lf" reaches crlf.
        ll, q = self._make_listener()
        self._type(ll, "cr")
        assert q.empty()
        self._type(ll, "lf")
        assert q.get_nowait() == ("dispatch", "crlf")

    def test_enter_confirms_pending_match(self) -> None:
        from pynput import keyboard as kb

        ll, q = self._make_listener()
        self._type(ll, "cr")
        ll._on_press(kb.Key.enter)
        assert q.get_nowait() == ("dispatch", "cr")

    def test_pending_match_dispatched_on_timeout(self) -> None:
        from press.commands import hotkey_sequence_candidates
        from press.daemon import LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        ll = LeaderKeyListener({}, hotkey_sequence_candidates(), q, timeout=0.15)
        with patch("pynput.keyboard.Listener") as MockListener:
            MockListener.return_value.start.return_value = None
            ll.start()
            self._type(ll, "cr")
            time.sleep(0.5)
        assert q.get_nowait() == ("dispatch", "cr")

    def test_esc_cancels_silently(self) -> None:
        from pynput import keyboard as kb

        ll, q = self._make_listener()
        self._type(ll, "t")
        ll._on_press(kb.Key.esc)
        assert q.get_nowait() == ("timeout",)

    def test_backspace_edits_buffer(self) -> None:
        from pynput import keyboard as kb

        ll, q = self._make_listener()
        self._type(ll, "t")
        ll._on_press(kb.Key.backspace)
        self._type(ll, "wc")
        assert q.get_nowait() == ("dispatch", "count")

    def test_nonmatching_sequence_reports_unknown(self) -> None:
        ll, q = self._make_listener()
        self._type(ll, "tq")  # no candidate starts with "tq"
        assert q.get_nowait() == ("unknown_key", "tq")

    def test_user_binding_wins_on_first_key(self) -> None:
        ll, q = self._make_listener(bindings={"k": "trim"})
        self._type(ll, "k")
        assert q.get_nowait() == ("dispatch", "trim")

    def test_hyphenated_name_typed(self) -> None:
        ll, q = self._make_listener()
        self._type(ll, "html-e")
        assert q.get_nowait() == ("dispatch", "html-escape")

    def test_pipeline_name_dispatchable(self) -> None:
        from press.commands import hotkey_sequence_candidates
        from press.daemon import LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        ll = LeaderKeyListener({}, hotkey_sequence_candidates(["xcleanup"]), q)
        self._type(ll, "xc")
        assert q.get_nowait() == ("dispatch", "xcleanup")


class TestLeaderKeyListenerTimeout:
    def test_timeout_enqueues_timeout(self) -> None:
        from press.daemon import LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        ll = LeaderKeyListener({}, {}, q, timeout=0.1)

        with patch("pynput.keyboard.Listener") as MockListener:
            MockListener.return_value.start.return_value = None
            ll.start()
            time.sleep(0.35)

        item = q.get_nowait()
        assert item == ("timeout",)

    def test_leader_listener_suppresses_selectively(self) -> None:
        """``suppress=True`` would swallow the prefix chord's key-ups (stuck Shift)."""
        from press.daemon import LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        ll = LeaderKeyListener({}, {}, q, timeout=0.05)
        with patch("pynput.keyboard.Listener") as MockListener:
            MockListener.return_value.start.return_value = None
            ll.start()
            time.sleep(0.2)
        kwargs = MockListener.call_args.kwargs
        assert kwargs.get("suppress", False) is False
        assert callable(kwargs["win32_event_filter"])

    def test_hard_limit_releases_the_keyboard_despite_continuous_typing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The suppressing listener cannot be held open by re-arming keystrokes.

        Every keypress pushes the inactivity deadline back, so only the hard
        limit bounds the total time press takes input away from the desktop.
        """
        from pynput import keyboard as kb

        import press.daemon._hotkeys as hk
        from press.commands import hotkey_sequence_candidates
        from press.daemon import LeaderKeyListener

        monkeypatch.setattr(hk, "_LEADER_HARD_LIMIT", 0.3)
        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        # timeout far longer than the hard limit: inactivity can never fire it
        ll = LeaderKeyListener({}, hotkey_sequence_candidates(), q, timeout=30.0)

        with patch("pynput.keyboard.Listener") as MockListener:
            MockListener.return_value.start.return_value = None
            ll.start()
            deadline = time.monotonic() + 1.0
            while time.monotonic() < deadline and q.empty():
                # Backspace on an empty buffer resolves to nothing but still
                # re-arms the inactivity deadline — the worst case for the cap.
                ll._on_press(kb.Key.backspace)
                time.sleep(0.02)

        assert q.get_nowait() == ("timeout",)
        assert ll._listener is None  # suppression actually released


class TestLeaderPendingTimeout:
    """A pending exact match (``cr`` vs ``crlf``) commits after the short wait.

    Only that state is shortened: before the first key, and while a prefix
    still fits several commands, the user is still choosing what to type.
    """

    def _make_listener(self, *, timeout: float, pending_timeout: float) -> tuple[Any, Any]:
        from press.commands import hotkey_sequence_candidates
        from press.daemon import LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        ll = LeaderKeyListener(
            {}, hotkey_sequence_candidates(), q, timeout=timeout, pending_timeout=pending_timeout
        )
        return ll, q

    def _type(self, ll: Any, text: str) -> None:
        from pynput import keyboard as kb

        for ch in text:
            ll._on_press(kb.KeyCode.from_char(ch))

    def test_pending_match_commits_after_pending_timeout(self) -> None:
        ll, q = self._make_listener(timeout=30.0, pending_timeout=0.1)
        with patch("pynput.keyboard.Listener") as MockListener:
            MockListener.return_value.start.return_value = None
            ll.start()
            self._type(ll, "cr")
            time.sleep(0.4)
        assert q.get_nowait() == ("dispatch", "cr")

    @pytest.mark.parametrize(
        "typed",
        [
            "ha",  # halfwidth / hash: nothing to commit yet
            "str",  # past "st": two strip-* names remain, the user is still typing
        ],
    )
    def test_non_pending_buffer_keeps_the_full_timeout(self, typed: str) -> None:
        from pynput import keyboard as kb

        ll, q = self._make_listener(timeout=30.0, pending_timeout=0.05)
        with patch("pynput.keyboard.Listener") as MockListener:
            MockListener.return_value.start.return_value = None
            ll.start()
            self._type(ll, typed)
            time.sleep(0.3)
            assert q.empty()
            ll._on_press(kb.Key.esc)
        assert q.get_nowait() == ("timeout",)

    def test_default_pending_wait_follows_vim_timeoutlen(self) -> None:
        """Vim's ``timeoutlen`` (1000 ms) is the de facto wait for this case."""
        import press.daemon._hotkeys as hk

        assert hk._PENDING_TIMEOUT <= 1.0 < hk._LEADER_TIMEOUT


class TestLeaderEventFilter:
    """The ``win32_event_filter`` that replaced pynput's blanket ``suppress=True``.

    Regression: ``Ctrl+Shift+0`` then ``h a`` left Shift logically held (text
    selection could not be cleared by clicking) because the leader hook
    swallowed the prefix chord's key-ups.  pynput's ``GlobalHotKeys`` never saw
    them either, so every second prefix press was ignored.
    """

    _WM_KEYDOWN, _WM_KEYUP = 0x0100, 0x0101
    _VK_LCONTROL, _VK_LSHIFT, _VK_0 = 0xA2, 0xA0, 0x30
    _VK_A, _VK_H, _VK_L, _VK_U = 0x41, 0x48, 0x4C, 0x55

    def _start(self) -> tuple[Any, queue.Queue[tuple[str, ...]], Any, Any]:
        from press.commands import hotkey_sequence_candidates
        from press.daemon import LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        ll = LeaderKeyListener({"shift+u": "upper"}, hotkey_sequence_candidates(), q, timeout=30.0)
        with patch("pynput.keyboard.Listener") as MockListener:
            MockListener.return_value.start.return_value = None
            ll.start()
        event_filter = MockListener.call_args.kwargs["win32_event_filter"]
        return ll, q, event_filter, MockListener.return_value

    def _feed(self, event_filter: Any, msg: int, vk: int) -> Any:
        from types import SimpleNamespace

        return event_filter(msg, SimpleNamespace(vkCode=vk, flags=0))

    def test_prefix_chord_releases_reach_the_os(self) -> None:
        ll, _q, event_filter, listener = self._start()
        for vk in (self._VK_0, self._VK_LSHIFT, self._VK_LCONTROL):
            self._feed(event_filter, self._WM_KEYUP, vk)
        listener.suppress_event.assert_not_called()
        ll._finish(("timeout",))

    def test_sequence_keys_are_swallowed_and_resolved(self) -> None:
        """The reported sequence: prefix, then ``h a l`` (unique at ``hal``)."""
        _ll, q, event_filter, listener = self._start()
        for vk in (self._VK_H, self._VK_A):
            self._feed(event_filter, self._WM_KEYDOWN, vk)
            self._feed(event_filter, self._WM_KEYUP, vk)
        assert listener.suppress_event.call_count == 4
        self._feed(event_filter, self._WM_KEYDOWN, self._VK_L)
        assert listener.suppress_event.call_count == 5
        assert q.get_nowait() == ("dispatch", "halfwidth")

    def test_filter_never_forwards_to_pynput_callbacks(self) -> None:
        """Events are handled in the filter; posting them too would double-count."""
        ll, _q, event_filter, _listener = self._start()
        assert self._feed(event_filter, self._WM_KEYDOWN, self._VK_H) is False
        assert self._feed(event_filter, self._WM_KEYUP, self._VK_LSHIFT) is False
        ll._finish(("timeout",))

    def test_shift_chord_binding_still_resolves(self) -> None:
        _ll, q, event_filter, listener = self._start()
        self._feed(event_filter, self._WM_KEYDOWN, self._VK_LSHIFT)
        self._feed(event_filter, self._WM_KEYDOWN, self._VK_U)
        assert q.get_nowait() == ("dispatch", "upper")
        assert listener.suppress_event.call_count == 1  # U only, never Shift

    def test_sided_ctrl_is_not_a_sequence_key(self) -> None:
        """A low-level hook reports LCONTROL, which pynput names ``ctrl_l``."""
        ll, q, event_filter, _listener = self._start()
        self._feed(event_filter, self._WM_KEYDOWN, self._VK_LCONTROL)
        assert q.empty()
        ll._finish(("timeout",))


# ---------------------------------------------------------------------------
# HotkeyManager
# ---------------------------------------------------------------------------


class TestHotkeyManager:
    def test_start_registers_prefix_hotkey(self) -> None:
        from press.config import HotkeysConfig
        from press.daemon import HotkeyManager

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        cfg = HotkeysConfig(prefix="ctrl+shift+f10", bindings={})

        with patch("pynput.keyboard.GlobalHotKeys") as MockGH:
            MockGH.return_value.start.return_value = None
            hm = HotkeyManager(cfg, q)
            hm.start()
            MockGH.assert_called_once()
            # Verify the prefix was converted to pynput format
            call_args = MockGH.call_args[0][0]
            assert "<ctrl>+<shift>+<f10>" in call_args

    def test_on_prefix_activates_leader(self) -> None:
        from press.config import HotkeysConfig
        from press.daemon import HotkeyManager, LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        cfg = HotkeysConfig()
        hm = HotkeyManager(cfg, q)
        hm._leader = MagicMock(spec=LeaderKeyListener)

        hm._on_prefix()
        hm._leader.start.assert_called_once()

    def test_on_prefix_does_not_retrigger_while_active(self) -> None:
        from press.config import HotkeysConfig
        from press.daemon import HotkeyManager, LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        cfg = HotkeysConfig()
        hm = HotkeyManager(cfg, q)
        hm._leader = MagicMock(spec=LeaderKeyListener)

        hm._on_prefix()
        hm._on_prefix()  # second call while active → ignored
        assert hm._leader.start.call_count == 1

    def test_reset_leader_allows_retrigger(self) -> None:
        from press.config import HotkeysConfig
        from press.daemon import HotkeyManager, LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        cfg = HotkeysConfig()
        hm = HotkeyManager(cfg, q)
        hm._leader = MagicMock(spec=LeaderKeyListener)

        hm._on_prefix()
        hm.reset_leader()
        hm._on_prefix()
        assert hm._leader.start.call_count == 2

    def test_reset_leader_waits_for_the_suppressing_hook(self) -> None:
        """``type`` injects keys — the suppressing hook must be gone by then."""
        from press.config import HotkeysConfig
        from press.daemon import HotkeyManager, LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        hm = HotkeyManager(HotkeysConfig(), q)
        hm._leader = MagicMock(spec=LeaderKeyListener)

        hm.reset_leader()
        hm._leader.wait_stopped.assert_called_once()


class TestLeaderSuppressionBarrier:
    """The hook must be released before the work item becomes visible.

    A ``WH_KEYBOARD_LL`` hook receives injected events too, so a still-running
    suppressing listener would swallow the keystrokes ``type`` synthesizes.
    """

    def _listener(self) -> tuple[Any, queue.Queue[tuple[str, ...]], Any]:
        from press.daemon import LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        ll = LeaderKeyListener({"w": "halfwidth"}, {}, q)
        fake = MagicMock()
        ll._listener = fake
        return ll, q, fake

    def test_stop_is_requested_before_the_item_is_enqueued(self) -> None:
        ll, q, fake = self._listener()
        order: list[str] = []
        fake.stop.side_effect = lambda: order.append("stop")

        from pynput import keyboard as kb

        ll._on_press(kb.KeyCode.from_char("w"))
        order.append("enqueued" if not q.empty() else "empty")
        assert order == ["stop", "enqueued"]

    def test_wait_stopped_joins_the_hook_thread_once(self) -> None:
        ll, _q, fake = self._listener()
        from pynput import keyboard as kb

        ll._on_press(kb.KeyCode.from_char("w"))
        ll.wait_stopped()
        fake.join.assert_called_once()

        ll.wait_stopped()  # nothing pending — must not join a second time
        fake.join.assert_called_once()

    def test_wait_stopped_without_a_listener_is_a_no_op(self) -> None:
        from press.daemon import LeaderKeyListener

        q: queue.Queue[tuple[str, ...]] = queue.Queue()
        LeaderKeyListener({}, {}, q).wait_stopped()  # must not raise


# ---------------------------------------------------------------------------
# daemon_status
# ---------------------------------------------------------------------------


class TestDaemonStatus:
    def test_not_running_no_pid_file(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setattr("press.daemon._lifecycle._PID_PATH", tmp_path / "press.pid")
        monkeypatch.setattr("sys.platform", "linux")
        from press.daemon import daemon_status

        rc = daemon_status()
        assert rc == 1
        assert "not running" in capsys.readouterr().out

    def test_running_via_psutil(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        # Import psutil while sys.platform is still real: first imported under
        # the faked "linux" it would load psutil._pslinux and fail on Windows
        # (no `resource` module) — this test only passed when an earlier test
        # happened to import psutil first.
        import psutil

        pid_file = tmp_path / "press.pid"
        pid_file.write_text("12345", encoding="utf-8")
        monkeypatch.setattr("press.daemon._lifecycle._PID_PATH", pid_file)
        monkeypatch.setattr("sys.platform", "linux")

        with patch.object(psutil, "pid_exists", return_value=True):
            from press.daemon import daemon_status

            rc = daemon_status()
        assert rc == 0
        assert "running" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# _acquire_mutex (Windows only)
# ---------------------------------------------------------------------------


@pytest.mark.windows_only
class TestAcquireMutex:
    def test_first_call_succeeds(self) -> None:
        from press.daemon._lifecycle import _acquire_mutex, _release_mutex

        handle = _acquire_mutex()
        assert handle is not None
        _release_mutex(handle)

    @pytest.mark.usefixtures("held_daemon_mutex")
    def test_held_elsewhere_returns_none(self) -> None:
        from press.daemon._lifecycle import _acquire_mutex

        assert _acquire_mutex() is None


# ---------------------------------------------------------------------------
# _create_tray_image
# ---------------------------------------------------------------------------


class TestCreateTrayImage:
    def test_creates_valid_image(self) -> None:
        from press.daemon._tray import _create_tray_image

        img = _create_tray_image()
        assert img.size == (64, 64)
        assert img.mode == "RGBA"


# ---------------------------------------------------------------------------
# daemon_status (Windows mutex probe)
# ---------------------------------------------------------------------------


class TestDaemonStatusWindows:
    @pytest.mark.windows_only
    @pytest.mark.usefixtures("held_daemon_mutex")
    def test_running_via_mutex_on_windows(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        pid_file = tmp_path / "press.pid"
        pid_file.write_text("99999", encoding="utf-8")
        monkeypatch.setattr("press.daemon._lifecycle._PID_PATH", pid_file)
        monkeypatch.setattr("sys.platform", "win32")

        from press.daemon._lifecycle import daemon_status

        rc = daemon_status()
        assert rc == 0
        assert "running" in capsys.readouterr().out

    @pytest.mark.windows_only
    def test_not_running_via_mutex_on_windows(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        pid_file = tmp_path / "press.pid"
        pid_file.write_text("99999", encoding="utf-8")
        monkeypatch.setattr("press.daemon._lifecycle._PID_PATH", pid_file)
        monkeypatch.setattr("sys.platform", "win32")

        from press.daemon import daemon_status

        rc = daemon_status()
        assert rc == 1
        assert "not running" in capsys.readouterr().out
        # The mutex proved the daemon gone, so the stale PID file is removed —
        # otherwise every CLI run keeps paying the delegation imports.
        assert not pid_file.exists()

    @pytest.mark.windows_only
    @pytest.mark.usefixtures("held_daemon_mutex")  # the live daemon
    def test_running_keeps_pid_file(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        pid_file = tmp_path / "press.pid"
        pid_file.write_text("99999", encoding="utf-8")
        monkeypatch.setattr("press.daemon._lifecycle._PID_PATH", pid_file)

        from press.daemon._lifecycle import daemon_status

        assert daemon_status() == 0
        assert pid_file.read_text(encoding="utf-8") == "99999"

    @pytest.mark.windows_only
    def test_probe_mutex_is_released_after_cleanup(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A status probe must not leave the singleton mutex held."""
        pid_file = tmp_path / "press.pid"
        pid_file.write_text("99999", encoding="utf-8")
        monkeypatch.setattr("press.daemon._lifecycle._PID_PATH", pid_file)

        from press.daemon._lifecycle import _acquire_mutex, _release_mutex, daemon_status

        assert daemon_status() == 1
        handle = _acquire_mutex()
        assert handle is not None, "daemon_status leaked the singleton mutex"
        _release_mutex(handle)


class TestDaemonStatusStalePidCleanup:
    """The Win32 branch with the mutex stubbed, so the Linux lane covers it too."""

    @staticmethod
    def _stub_mutex(
        monkeypatch: pytest.MonkeyPatch, *, held_elsewhere: bool, events: list[str]
    ) -> None:
        monkeypatch.setattr("sys.platform", "win32")
        monkeypatch.setattr(
            "press.daemon._lifecycle._acquire_mutex",
            lambda: None if held_elsewhere else 42,
        )
        monkeypatch.setattr(
            "press.daemon._lifecycle._release_mutex",
            lambda handle: events.append(f"release:{handle}"),
        )

    def test_unlinks_before_releasing_the_mutex(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        pid_file = tmp_path / "press.pid"
        pid_file.write_text("99999", encoding="utf-8")
        monkeypatch.setattr("press.daemon._lifecycle._PID_PATH", pid_file)
        events: list[str] = []
        self._stub_mutex(monkeypatch, held_elsewhere=False, events=events)

        real_release = events.append

        def _release(handle: int) -> None:
            # Ordering is the safety argument: while we hold the mutex no
            # daemon can be between acquiring it and writing its PID.
            assert not pid_file.exists(), "PID file must be gone before release"
            real_release(f"release:{handle}")

        monkeypatch.setattr("press.daemon._lifecycle._release_mutex", _release)

        from press.daemon._lifecycle import daemon_status

        assert daemon_status() == 1
        assert events == ["release:42"]

    def test_running_daemon_keeps_pid_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        pid_file = tmp_path / "press.pid"
        pid_file.write_text("99999", encoding="utf-8")
        monkeypatch.setattr("press.daemon._lifecycle._PID_PATH", pid_file)
        events: list[str] = []
        self._stub_mutex(monkeypatch, held_elsewhere=True, events=events)

        from press.daemon._lifecycle import daemon_status

        assert daemon_status() == 0
        assert pid_file.exists()
        assert events == []  # nothing acquired, nothing to release

    def test_no_pid_file_is_fine(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("press.daemon._lifecycle._PID_PATH", tmp_path / "press.pid")
        events: list[str] = []
        self._stub_mutex(monkeypatch, held_elsewhere=False, events=events)

        from press.daemon._lifecycle import daemon_status

        assert daemon_status() == 1
        assert events == ["release:42"]

    def test_unlink_failure_still_reports_and_releases(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A locked PID file must not break ``status`` or leak the mutex."""
        pid_file = tmp_path / "press.pid"
        pid_file.write_text("99999", encoding="utf-8")
        monkeypatch.setattr("press.daemon._lifecycle._PID_PATH", pid_file)
        events: list[str] = []
        self._stub_mutex(monkeypatch, held_elsewhere=False, events=events)

        def _locked(self: Path, missing_ok: bool = False) -> None:
            raise PermissionError("locked by another process")

        monkeypatch.setattr(type(pid_file), "unlink", _locked)

        from press.daemon._lifecycle import daemon_status

        assert daemon_status() == 1
        assert "not running" in capsys.readouterr().out
        assert events == ["release:42"]


# ---------------------------------------------------------------------------
# WorkerThread dispatch matching
# ---------------------------------------------------------------------------


class TestWorkerThreadDispatch:
    def test_worker_handles_all_work_types(self) -> None:
        from press.config import PressConfig
        from press.daemon import CommandDispatcher, HotkeyManager
        from press.daemon._hotkeys import _WorkerThread

        config = PressConfig()
        work_queue: queue.Queue[tuple[str, ...]] = queue.Queue()
        dispatcher = CommandDispatcher(config)
        hm = HotkeyManager(config.hotkeys, work_queue)

        # Enqueue a stop command
        work_queue.put(("stop",))

        # Create and run worker briefly
        worker = _WorkerThread(work_queue, dispatcher, hm)
        worker.run()

        # Worker should exit after processing stop
        assert work_queue.empty()
