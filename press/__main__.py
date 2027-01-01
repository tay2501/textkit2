"""Command-line entry point for press."""

from __future__ import annotations

import argparse
import contextlib
import locale
import os
import sys
from functools import partial
from typing import TYPE_CHECKING, Any, cast, override

from press._cli_helpers import (
    _add_io_args,
    _run_transform,
    _SubParsers,
    bounded_int,
    report_error,
    write_clipboard_or_warn,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from press.commands import CliArg, ParametricCommand, SimpleCommand

# category -> the commands in it, each as [name, *aliases]
type CommandCatalog = dict[str, list[list[str]]]


class _Parser(argparse.ArgumentParser):
    """ArgumentParser that rejects abbreviated long options.

    ``allow_abbrev`` is a constructor argument that ``add_parser`` does not
    inherit, but ``add_subparsers`` builds every subparser with
    ``type(self)`` — so setting the default here reaches every subcommand.
    Without it ``press trim --trail`` meant ``--trailing``, and adding any
    option sharing that prefix would silently change what old scripts do.
    """

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("allow_abbrev", False)
        kwargs.setdefault("formatter_class", _HelpFormatter)
        super().__init__(**kwargs)


def _terminal_columns() -> int:
    """Return the terminal width exactly as ``shutil.get_terminal_size()`` does.

    Re-derived from ``os`` because importing ``shutil`` costs 9 file opens
    (fnmatch, bz2, lzma, compression.*) on every CLI run, each one a scan for
    an endpoint security agent.  ``test_cli_help_format.py`` pins the two
    derivations together.
    """
    try:
        columns = int(os.environ["COLUMNS"])
    except (KeyError, ValueError):
        columns = 0
    stdout = sys.__stdout__  # None under pythonw / a windowless launcher
    if columns <= 0 and stdout is not None:
        try:
            columns = os.get_terminal_size(stdout.fileno()).columns
        except (ValueError, OSError):
            # stdout is closed or not a terminal (pipe, redirect).
            columns = 0
    return columns if columns > 0 else 80


class _HelpFormatter(argparse.HelpFormatter):
    """HelpFormatter that is handed its width instead of looking it up.

    ``argparse.HelpFormatter`` imports ``shutil`` only when *width* is
    ``None``, and argparse builds a formatter while registering every option
    (to validate it), so the import happened on each run rather than only
    for ``--help``.  The width is the one argparse computes itself.
    """

    def __init__(self, prog: str, **kwargs: Any) -> None:
        kwargs.setdefault("width", _terminal_columns() - 2)
        super().__init__(prog, **kwargs)


class _LazyVersionAction(argparse.Action):
    """``--version`` action that defers the version lookup to invocation time.

    argparse's built-in ``version`` action needs the version string while the
    parser is being *built*, which would import ``importlib.metadata`` (and
    its email/urllib dependency chain, plus a site-packages dist-info scan)
    on every CLI startup.  Endpoint security agents amplify that file I/O,
    so the lookup runs only when ``--version`` is actually requested.
    """

    @override
    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: str | Sequence[Any] | None,
        option_string: str | None = None,
    ) -> None:
        from press._version import press_version

        print(f"press {press_version()}")
        parser.exit()


# ---------------------------------------------------------------------------
# Transform command registration (simple and parametric)
# ---------------------------------------------------------------------------


def _register_transform_command(sub: _SubParsers, cmd: SimpleCommand | ParametricCommand) -> None:
    """Register one transform command from the central registry.

    Simple commands take no options beyond the standard I/O flags; parametric
    commands additionally get options generated from ``cmd.cli_args``, where
    each option's ``kwarg`` is both the argparse dest and the keyword argument
    forwarded to the transform function.
    """
    from press.commands import ParametricCommand

    cli_args = cmd.cli_args if isinstance(cmd, ParametricCommand) else ()
    p = sub.add_parser(cmd.name, aliases=list(cmd.aliases), help=cmd.help)
    _add_io_args(p)
    for arg in cli_args:
        kwargs: dict[str, Any] = {"dest": arg.kwarg, "help": arg.help}
        if arg.required:
            kwargs["required"] = True
        if arg.action == "append":
            kwargs["action"] = arg.action
            if arg.metavar is not None:
                kwargs["metavar"] = arg.metavar
        elif arg.action is not None:
            kwargs["action"] = arg.action
        else:
            kwargs["default"] = arg.default
            if arg.type is not None:
                kwargs["type"] = arg.type
            if arg.metavar is not None:
                kwargs["metavar"] = arg.metavar
        p.add_argument(*arg.flags, **kwargs)

    # Bind cmd/cli_args as default arguments to avoid the loop late-binding pitfall.
    def _handler(
        a: argparse.Namespace,
        _cmd: SimpleCommand | ParametricCommand = cmd,
        _cli_args: tuple[CliArg, ...] = cli_args,
    ) -> int:
        # A stat, not an import: press._pipe's import budget forbids pathlib,
        # so this checks the marker the same way daemon_pid_path() does.
        from press._pipe import trace_marker_path

        # -q promises no stderr at all, so it skips the timing as well.
        tracing = not a.quiet and os.path.exists(trace_marker_path())  # noqa: PTH110
        phases: dict[str, float] = {}

        def _apply(text: str, **kw: Any) -> str:
            # A running daemon already has the transform module in memory.
            # Delegating skips importing it here — the file opens that
            # endpoint security agents make expensive.  The pipe client opens
            # files too, so only the commands that save more than that do it.
            if _cmd.delegate:
                from press._pipe import try_delegate

                if tracing:
                    import time

                    t0 = time.perf_counter()
                    delegated = try_delegate(_cmd.name, text, kw)
                    phases["delegate"] = time.perf_counter() - t0
                else:
                    delegated = try_delegate(_cmd.name, text, kw)
                if delegated is not None:
                    return delegated
            from press.commands import run_command

            if tracing:
                import time

                t1 = time.perf_counter()
                result = run_command(_cmd.name, text, cli_kwargs=kw)
                phases["transform"] = time.perf_counter() - t1
                return result
            return run_command(_cmd.name, text, cli_kwargs=kw)

        extras = {arg.kwarg: getattr(a, arg.kwarg) for arg in _cli_args}
        if not tracing:
            return _run_transform(_apply, a, **extras)

        code = _run_transform(_apply, a, trace=phases, **extras)
        _print_trace(phases)
        return code

    p.set_defaults(func=_handler)


def _print_trace(phases: dict[str, float]) -> None:
    """Print a ``press trace on`` diagnostic line: one phase per stderr word.

    Only phases the handler actually ran appear — ``delegate=`` only for a
    command whose registry row sets ``delegate``, and ``transform=`` is absent
    when delegation to a running daemon succeeded, since the daemon already
    logged that timing itself (see ``press.daemon._logs.timed``).
    """
    parts = [
        f"{name}={phases[name] * 1000:.1f}ms"
        for name in ("read", "delegate", "transform", "write")
        if name in phases
    ]
    print("press: trace " + " ".join(parts), file=sys.stderr)


def _genpass_clear_after(seconds: int, *, quiet: bool) -> None:
    """Wait *seconds*, then clear the clipboard unless another app overwrote it.

    KeePassXC-cli style conditional auto-clear: the sequence number is
    captured now (right after the password write) and the clipboard is only
    wiped if it is still unchanged after the delay.
    """
    import time

    from press.clipboard import clear_clipboard_if_unchanged, get_clipboard_sequence_number

    try:
        sequence = get_clipboard_sequence_number()
        if not quiet:
            print(f"press genpass: clearing clipboard in {seconds}s ...", file=sys.stderr)
        time.sleep(seconds)
        if not clear_clipboard_if_unchanged(sequence):
            if not quiet:
                print(
                    "press genpass: clipboard changed by another app — not cleared",
                    file=sys.stderr,
                )
        elif not quiet:
            print("press genpass: clipboard cleared", file=sys.stderr)
    except (RuntimeError, OSError) as exc:
        if not quiet:
            print(f"press genpass: warning: clipboard clear failed: {exc}", file=sys.stderr)


def _register_genpass_command(sub: _SubParsers) -> None:
    from press.commands import special_aliases

    p = sub.add_parser(
        "genpass",
        aliases=special_aliases("genpass"),
        help="Generate a secure random password",
    )
    # -L/--length as in keepassxc-cli generate; -y/--symbols as in pwgen, whose
    # meaning ("also include") matches — keepassxc-cli's -s means "only".
    p.add_argument(
        "-L",
        "--length",
        type=bounded_int(1, "length"),
        default=20,
        metavar="N",
        help="Password length (default: 20)",
    )
    p.add_argument(
        "-y",
        "--symbols",
        action="store_true",
        help="Also include ASCII punctuation characters",
    )
    # None = automatic: copy when stdout is a terminal.
    p.add_argument(
        "-C",
        "--copy",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Copy the password to the clipboard (default: only when stdout is a terminal)",
    )
    p.add_argument("-q", "--quiet", action="store_true", help="Suppress all stderr output")
    p.add_argument(
        "--clear-after",
        type=bounded_int(0, "seconds"),
        default=0,
        metavar="SEC",
        help=(
            "Clear the clipboard after SEC seconds if it still holds the "
            "password (0 = disabled; KeePassXC defaults to 12)"
        ),
    )

    def _gp(a: argparse.Namespace) -> int:
        from press.genpass import generate_password

        password = generate_password(length=a.length, symbols=a.symbols)
        sys.stdout.write(password)
        sys.stdout.flush()
        # On a TTY, auto-copy so the password is immediately pasteable;
        # --no-copy keeps an existing clipboard value.
        wrote_clipboard = False
        copy = sys.stdout.isatty() if a.copy is None else a.copy
        if copy:
            # sensitive=True keeps the password out of the Win+V clipboard
            # history and Cloud Clipboard sync (KeePassXC-style exclusion).
            wrote_clipboard = write_clipboard_or_warn(
                password, cmd="genpass", quiet=a.quiet, sensitive=True
            )
        if a.clear_after:
            if wrote_clipboard:
                _genpass_clear_after(a.clear_after, quiet=a.quiet)
            elif not a.quiet:
                print(
                    "press genpass: warning: --clear-after ignored (no clipboard write)",
                    file=sys.stderr,
                )
        return 0

    p.set_defaults(func=_gp)


def _register_uuid_command(sub: _SubParsers) -> None:
    p = sub.add_parser("uuid", help="Generate random UUIDs (version 4)")
    # Long-only: uuidgen spells the count -C/--count, but -C is --copy here.
    p.add_argument(
        "--count",
        type=bounded_int(1, "count"),
        default=1,
        metavar="N",
        help="Number of UUIDs to generate, one per line (default: 1)",
    )
    p.add_argument("--upper", action="store_true", help="Uppercase output")
    p.add_argument(
        "-C",
        "--copy",
        action="store_true",
        help="Also copy the output to the clipboard",
    )
    p.add_argument("-q", "--quiet", action="store_true", help="Suppress all stderr output")

    def _uuid(a: argparse.Namespace) -> int:
        import uuid

        values = "\n".join(str(uuid.uuid4()) for _ in range(a.count))
        if a.upper:
            values = values.upper()
        sys.stdout.write(values + "\n")
        sys.stdout.flush()
        if a.copy:
            # Mirrors genpass: stdout already delivered the value, so a
            # clipboard failure is a warning, not a command failure.
            write_clipboard_or_warn(values, cmd="uuid", quiet=a.quiet)
        return 0

    p.set_defaults(func=_uuid)


def _register_clear_command(sub: _SubParsers) -> None:
    from press.commands import special_aliases

    p = sub.add_parser("clear", aliases=special_aliases("clear"), help="Clear the clipboard")
    p.add_argument("-q", "--quiet", action="store_true", help="Suppress all stderr output")

    def _cl(a: argparse.Namespace) -> int:
        from press._cli_helpers import _snapshot_clipboard_for_undo
        from press.clipboard import clear_clipboard

        _snapshot_clipboard_for_undo()  # an accidental clear is undoable
        try:
            clear_clipboard()
        # Everything clipboard.py raises: OSError off Windows, RuntimeError
        # for a failed Win32 call.  Anything else is a bug, not a user error.
        except (OSError, RuntimeError) as exc:
            return report_error("clear", exc, quiet=a.quiet)
        return 0

    p.set_defaults(func=_cl)


def _register_undo_command(sub: _SubParsers) -> None:
    p = sub.add_parser(
        "undo",
        help="Restore the clipboard text the last press command overwrote",
        description=(
            "Swap the clipboard with the snapshot taken before the last "
            "clipboard-writing press command (-C transform, clear, or stash pop). "
            "Running undo again swaps back (redo)."
        ),
    )
    p.add_argument("-q", "--quiet", action="store_true", help="Suppress all stderr output")

    def _undo(a: argparse.Namespace) -> int:
        from press.clipboard import get_clipboard_text, set_clipboard_text
        from press.transforms.undo import swap_undo

        try:
            swap_undo(get_clipboard_text, set_clipboard_text)
        except FileNotFoundError:
            if not a.quiet:
                print("press undo: nothing to undo", file=sys.stderr)
            return 1
        except (OSError, RuntimeError) as exc:
            return report_error("undo", exc, quiet=a.quiet)
        return 0

    p.set_defaults(func=_undo)


# ---------------------------------------------------------------------------
# Argument parser construction
# ---------------------------------------------------------------------------


def make_parser() -> argparse.ArgumentParser:
    """Build and return the top-level argument parser."""
    return _build_parser()[0]


def _new_parser() -> tuple[argparse.ArgumentParser, _SubParsers]:
    """Return the top-level parser and its (still empty) COMMAND subparsers."""
    parser = _Parser(
        prog="press",
        description="Clipboard text transformation tool",
    )
    parser.add_argument(
        "--version",
        action=_LazyVersionAction,
        nargs=0,
        help="show program's version number and exit",
    )
    # The action builds _Parser instances; the registration helpers only need
    # ArgumentParser, and _SubParsersAction is invariant in its parser type.
    sub = cast("_SubParsers", parser.add_subparsers(dest="command", metavar="COMMAND"))
    return parser, sub


def _transform_parser(argv: Sequence[str]) -> argparse.ArgumentParser | None:
    """Return a parser that knows only the transform named by ``argv[0]``.

    ``press upper`` needs one subparser, not all of them: building the full
    tree creates 87 parsers and imports every ``_cli_*`` module before a
    single character is transformed.  Anything that is not a registry
    transform — an option, a command group, an unknown name — returns
    ``None`` and takes the full parser, which is also the only one that can
    list every command (``--help``, the unknown-command listing, completion).

    The subparser is registered by the same function as in the full parser,
    so its options, help and errors are identical.
    """
    if not argv or "_ARGCOMPLETE" in os.environ:
        return None
    from press.commands import resolve_spec

    spec = resolve_spec(argv[0])
    if spec is None:
        return None
    parser, sub = _new_parser()
    _register_transform_command(sub, spec)
    return parser


def _build_parser() -> tuple[argparse.ArgumentParser, CommandCatalog]:
    """Build the top-level parser and the category listing of its commands.

    Commands are registered sorted by (category, name), so ``press --help``
    lists them in the same order as the unknown-command listing.  The catalog
    is read back from ``sub.choices`` after each registration step, so it
    cannot drift from what argparse actually accepts.
    """
    from press._cli_chain import _register_chain_commands
    from press._cli_config import _register_config_commands
    from press._cli_daemon import _register_daemon_commands
    from press._cli_dict import _register_dict_commands
    from press._cli_notify import _register_notify_commands
    from press._cli_stash import _register_stash_commands
    from press._cli_trace import _register_trace_commands
    from press.commands import PARAMETRIC_COMMANDS, SIMPLE_COMMANDS, TRANSFORM_CATEGORIES

    parser, sub = _new_parser()

    # (category, first command name, registration step).  Transform parsers
    # and handlers are generated from the registry; each special-purpose
    # step registers one command or command group.
    all_commands: tuple[SimpleCommand | ParametricCommand, ...] = (
        *SIMPLE_COMMANDS,
        *PARAMETRIC_COMMANDS,
    )
    steps: list[tuple[str, str, Callable[[], None]]] = [
        (TRANSFORM_CATEGORIES[cmd.module], cmd.name, partial(_register_transform_command, sub, cmd))
        for cmd in all_commands
    ]
    steps += [
        ("Clipboard", "clear", partial(_register_clear_command, sub)),
        ("Clipboard", "stash", partial(_register_stash_commands, sub)),
        ("Clipboard", "undo", partial(_register_undo_command, sub)),
        ("Dictionary", "dict", partial(_register_dict_commands, sub)),
        ("Generators", "genpass", partial(_register_genpass_command, sub)),
        ("Generators", "uuid", partial(_register_uuid_command, sub)),
        ("Management", "config", partial(_register_config_commands, sub)),
        ("Management", "daemon", partial(_register_daemon_commands, sub)),
        ("Management", "notify", partial(_register_notify_commands, sub)),
        ("Management", "trace", partial(_register_trace_commands, sub)),
        ("Pipeline", "chain", partial(_register_chain_commands, sub)),
    ]

    catalog: CommandCatalog = {}
    seen: dict[int, list[str]] = {}  # id(subparser) -> its names, alias order kept
    for category, _name, register in sorted(steps, key=lambda s: s[:2]):
        before = len(sub.choices)
        register()
        for name, subparser in list(sub.choices.items())[before:]:
            if id(subparser) in seen:
                seen[id(subparser)].append(name)
            else:
                seen[id(subparser)] = names = [name]
                catalog.setdefault(category, []).append(names)

    return parser, catalog


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def _full_parser() -> argparse.ArgumentParser:
    """Build the parser for every command, handling completion and unknown names."""
    parser, catalog = _build_parser()
    # argcomplete is only needed when the shell-completion hook invokes us,
    # which it signals via _ARGCOMPLETE; skip the import on normal startup.
    if "_ARGCOMPLETE" in os.environ:
        import argcomplete

        argcomplete.autocomplete(parser)
    # argparse's own "invalid choice" error lists every name and alias in
    # registration order on one line; replace it with the grouped listing.
    names = {name for group in catalog.values() for cmd in group for name in cmd}
    match sys.argv[1:]:
        case [first, *_] if not first.startswith("-") and first not in names:
            from press._cli_catalog import exit_unknown_command

            exit_unknown_command(parser, first, catalog)
    return parser


def main() -> None:
    """Parse arguments and dispatch to the appropriate handler."""
    # Ensure UTF-8 I/O; disable newline translation on output (preserves CR/CRLF transforms)
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    # Set locale once at startup so sort_lines / locale.strxfrm use the user's environment locale.
    # Falls back silently to codepoint order if the user's locale is unavailable (e.g. broken
    # Windows "Region for non-Unicode programs" setting).
    with contextlib.suppress(locale.Error):
        locale.setlocale(locale.LC_COLLATE, "")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = _transform_parser(sys.argv[1:])
    if parser is None:
        parser = _full_parser()
    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
