# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Added
- **Developer guide: performance profiling** (`docs/dev/performance-profiling.md`): how to measure before optimising, separately for the CLI and the daemon — the `press trace on` stage breakdown and what it leaves out, hyperfine for end-to-end time, `-X importtime` and the audit-hook file-open count, `cProfile` / Python 3.15 `profiling.tracing` (and `profiling.sampling` for loops and daemon attach), the daemon's `elapsed_ms=` labels and how they nest, attaching py-spy or `profiling.sampling` to the daemon PID, and Process Monitor / WPR when the time is outside Python. Commands checked against the official documentation as of 2026-11-20
- **Tray notifications can be muted for screen sharing**: `press notify off` / `on` / `status`, and from the daemon `Ctrl+Alt+K`, then `Shift+M` (new default binding) or the typed `notify-off` / `notify-on` (aliases `mute` = `m`,`u` and `unmute` = `u`,`n`,`m`). Off and on are separate commands, never a toggle — pressing off two or three times in a hurry before a call turns into a screen share keeps notifications off, the way `dunstctl set-paused true|false` and Slack's `/dnd off` work. Stored as the marker file `%APPDATA%\press\notify-off` (the `press trace` pattern), so the running daemon applies it to the very next notification without a restart. Every notification — including the startup notice — now goes through one gate, `press.daemon._notifications.notifications_allowed()`, which also asks Windows `SHQueryUserNotificationState` and stays quiet during a slideshow, a full-screen application or Windows presentation settings (Microsoft's guidance for notification-area balloons). Sharing a window in Teams or Zoom does not usually set that state, which is why the explicit switch exists
- **A hotkey sequence that runs nothing now says why**: when the typed keys still fit several commands at the timeout or `Enter` (`h`,`a` = halfwidth or hash), the notification lists each with how to reach it — `ha → halfwidth (hal / hw), hash (has / hs)` — instead of the sequence silently ending. Names that match nothing read `tq → no command starts with this`. Both are logged to `daemon.log` at INFO (keys typed after the prefix and command names only, no clipboard text). `Enter` straight after the prefix now cancels silently like `Esc` instead of reporting an empty sequence
- **`strip-newlines` / `nn`**: remove every line ending (`\r\n`, `\r`, `\n`) so the text lands on a single line — the fix for a URL wrapped by a mail client or a column copied out of Excel. Nothing is inserted where a break was, so Japanese text joins cleanly (`研究\n開発` → `研究開発`) and Latin words run together by design; `press replace -e '\r?\n' -r ' '` is the substitution variant. Context-aware joining (the CSS Text segment-break rules, which drop the break between two East Asian Wide characters and substitute a space otherwise) was evaluated and rejected — output that depends on the script of the surrounding characters is not predictable from the command name. Reachable from the daemon as `Ctrl+Alt+K`, then `n`,`n`; alias chosen so that `s`,`n` keeps firing `snake` in two keystrokes. Design record: `internal note design-strip-newlines-2026-07-31.md (unpublished)`
- **`type` / `ty` hotkey**: paste the clipboard by *typing* it into the focused window (`Ctrl+Alt+K`, then `t`,`y`) instead of by `Ctrl+V`. A paste makes the foreground application read the clipboard and parse every rich format on it, so a slow read freezes the window you are looking at; typing moves the read into the press daemon and hands the target nothing but characters. Implemented over Win32 `SendInput` with `KEYEVENTF_UNICODE`: CRLF collapses to one Enter, Tab is sent as `U+0009` (never `VK_TAB`, which would move focus), non-BMP characters split into surrogate pairs, and the send waits for physical modifiers to release rather than turning Enter into Ctrl+Enter. Chunked with a pause between batches — one burst can overrun the target's 10,000-message queue and lose characters silently. Hotkey-only by nature (from a shell it would type into that shell), capped at 2000 characters, and tunable via the new `[type]` config section. **Not** a lossless `Ctrl+V` substitute: newlines are Enter presses, so in a chat client each line *sends* (`newline = "unicode"` / `"skip"` exist for that), and editor autocomplete or a live Japanese IME can alter the result — documented in `docs/user/hotkeys.md`
- **`press undo`**: restore the clipboard text the last clipboard-writing press command (`-C` transform or `clear`) overwrote; running it again swaps back (redo). Single-slot snapshot, DPAPI-encrypted at `%APPDATA%\press\undo.txt`; content carrying the sensitive-exclusion formats (genpass passwords, KeePassXC/Bitwarden copies) is never captured; `PRESS_NO_UNDO=1` disables the snapshot write. The daemon keeps its own in-memory slot for hotkey transforms (default binding `Shift+Z`) — the same dual-layer design as hold. Decision record: `internal note clipboard-history-decision-2026-07-17.md (unpublished)` §7
- **`unix-to-date` / `ut` and `date-to-unix`**: Unix time ⇔ ISO 8601 conversion applied per line; seconds vs. milliseconds auto-detected by magnitude, naive dates read as local time, `-u/--utc` / `--ms` output switches
- **`slug` / `sl`**: Django-style URL slug (lowercase, hyphens, NFKD ASCII folding); `-u/--unicode` keeps non-ASCII word characters for Japanese slugs
- **`press uuid`**: random UUID v4 generator (`--count`, `--upper`, `-C/--copy`), completing the generator pair with `genpass`
- **`katakana` / `kata` and `hiragana` / `hira`**: hiragana ⇔ katakana conversion via the already-bundled jaconv (`ひらがな` → `ヒラガナ`), closing the most-requested Japanese gap against Clibor-style tools
- **`hash` / `hs`**: hex digest of the text over its UTF-8 bytes (`-a/--algorithm sha256|sha1|sha512|md5|…`, default SHA-256); line endings are hashed as-is, matching `sha256sum` semantics
- **`replace` / `rp`**: regex search & replace with `\1` group references (`-e/--regexp` (repeatable), `-r/--replace`, `--ignore-case`); `-F/--fixed-strings` switches to literal-string mode for users who don't speak regex — the press equivalent of Clibor's 整形 replacement
- **`count` / `wc`**: character / word / line / UTF-8 byte report; `non-space` count excludes all whitespace for Japanese manuscript counting
- **`html-escape` / `he`**: escape `& < > " '` to HTML entities — the missing inverse of the existing decoder, now `html-unescape` / `hu`
- **`markdown-table` / `mdt`**: TSV/CSV → Markdown table with auto-detected delimiter (tab wins, so an Excel-copied range converts directly); quoted CSV fields and `|` escaping handled
- **`number-lines` / `nl`** (`--starting-line-number`, `-s/--number-separator`) and **`reverse-lines` / `tac`, `rl`**: line numbering and line-order reversal, rounding out the line-operations group
- Competitive gap analysis behind the above: `internal note feature-gap-analysis-2026-07-17.md (unpublished)` (PowerToys Advanced Paste, DevToys 2.0, CopyQ, Clibor, Boop surveyed; rejected candidates documented with reasons)
- **`press chain` / `ch`**: apply multiple transforms in one invocation (`press chain trim dedupe lf`) — one input read, one output write, one process launch instead of one per step. Aliases resolve; any unknown or failing step aborts before anything is written
- **`[pipelines]` config section**: named step lists (`cleanup = ["trim", "dedupe", "lf"]`) runnable via `press chain cleanup`, discoverable via `press chain --list`, and bindable to daemon hotkeys like any built-in command. `press config validate` reports unknown steps, command-name collisions, empty pipelines, and nesting; `press config reset --section pipelines` clears the section. Closes the workflow gap against CopyQ scripting / PowerToys Advanced Paste custom actions with plain TOML instead of a scripting language
- **Daemon delegation**: while `press daemon` is running, `press <command>` sends the text to it over a per-user named pipe instead of importing the transform module. On EDR/DLP machines this caps every command at the same file-open cost (`fix-encoding`: 155 → 55 opens, 151 ms → 100 ms, measured on CPython 3.13 at the time). Later limited to `fix-encoding`, see Changed. Falls back to the in-process transform when no daemon answers; `PRESS_NO_DAEMON=1` opts out
- **Code signing pipeline**: `release.yml` submits the Windows executable to SignPath, dormant until the SignPath Foundation application is approved and the `SIGNPATH_*` repository variables are set. Code signing policy published in `docs/dev/code-signing.md`
- **Python 3.15 pre-release CI lane** (3.15.0 final followed on 2026-10-09; see Changed) to catch pystray/pynput breakage early; `requires-python` widened to `>=3.13,<3.16`
- **`digits-only` / `dg`**: keep only digit characters — removes currency symbols, commas, periods, spaces, and any other non-digit content; retains both half-width `0-9` and full-width `０-９` as-is (`¥1,234` → `1234`, `€1.234` → `1234`, `１２３円` → `１２３`); handles international amount formats where comma and period roles are swapped
- **`strip-commas` / `scm`**: remove comma characters from text — both ASCII `,` (U+002C) and full-width `，` (U+FF0C); designed for cleaning numbers copied from the web before pasting into Excel (`1,234,567` → `1234567`)
- **`press config validate`**: parse `config.toml` and report TOML errors or future schema versions without starting the daemon; a missing default file is not an error (defaults apply), a missing `--file PATH` is (exit 1, as `git config --file` fails)
- **`press config reset [--section SECTION] [-y]`**: overwrite config with built-in defaults; creates a `.toml.bak` backup; `--section` limits reset to one section. Asks `[y/N]` on a terminal; `-y/--yes` skips the question and is required when stdin is not a terminal (exit 2 without it), like `gh repo delete --yes`. Resetting one section of a file that does not parse fails instead of wiping every other section
- **`press config path`** prints the config file path, and **`press config list` / `ls`** prints the effective configuration (defaults merged with `config.toml`) as TOML — `gh config list`'s verb, with TOML because `[hotkeys.bindings]` and `[pipelines]` do not flatten to `key=value`
- **`press dict list` alias `ls`** (gh, docker)
- **`schema_version`**: new field in `PressConfig` and generated config files (current: `1`); `config validate` rejects files with a schema version newer than the installed press
- **ClipboardGuard auto-release on clipboard wars**: the WM_CLIPBOARDUPDATE monitor now counts restores — a 15th within 3 seconds means another resident tool (clipboard history manager, sync agent) is rewriting the clipboard, so the guard stands down and notifies via the tray instead of making it
- **FAQ page (`docs/user/faq.md`)**: step-by-step measurements for a `press` command that occasionally takes 2–3 seconds (`press trace on`, `Measure-Command` totals, `PRESS_NO_DAEMON` / `PRESS_NO_UNDO` comparisons, daemon debug log) and what to include in a bug report, so slow-PC reports arrive with the data needed to tell daemon-timeout, process-startup, undo-snapshot and clipboard delays apart
- **`press trace on` / `off` / `status`**: a diagnostic switch stored as the marker file `%APPDATA%\press\trace`. While it exists the CLI prints a `press: trace read=… delegate=… transform=… write=…` stage breakdown to stderr and the daemon logs `elapsed_ms=` timings at DEBUG, both taking effect on the next call without a daemon restart. Timings carry only counts and command names, never clipboard text
- **`press genpass` / `gp`**: cryptographically random password generator (`secrets`; `-L/--length`, default 20; `-y/--symbols`), copied to the clipboard with the sensitive-content marks when stdout is a terminal (`-C/--copy`, `--no-copy`)
- **`press daemon status --json` reports `monitoring_agents`**: known endpoint security agents detected on the machine, so a slow-PC report shows whether EDR/DLP is in play; the new user guide `docs/user/edr-environments.md` explains what those agents cost press and how to measure it
- **Performance test suite (`test/perf/`)**: startup wall time, the audit-hook file-open budget for a transform run, and per-transform throughput budgets derived from the command registry

### Fixed
- **Docs corrected against measurements and official sources (2027-01-01).** The docs said a running daemon always speeds up the CLI; it only ever helped `fix-encoding` (see Changed), so the EDR guide now recommends hotkeys. The transform throughput table was labelled "per 1 000 calls" although its figures were per call. The PowerShell UTF-8 setup lacked `$OutputEncoding`, without which Windows PowerShell 5.1 still sends Japanese as `?`. The install pages offered a release `.exe` that has not been published yet, and the code signing page listed SignPath Foundation conditions as met that are still open
- **`press config reset --section` could make the config unreadable.** Pipeline and binding names were written as bare TOML keys whenever Python called them alphanumeric, so a name such as `整形` produced a file `tomllib` rejects; names containing `"` or `\` were quoted without escaping, and an empty name was written as nothing. Keys now follow the TOML rule (ASCII letters, digits, `_`, `-`, otherwise an escaped quoted key)
- **`press config validate` crashed on, or accepted, values of the wrong type.** `trim = 1` and `max_chars = [1]` ended in a traceback, and `trailing = "false"` passed as valid and then behaved as true. A file not saved as UTF-8 is reported as invalid too
- **`press chain --list` reports an invalid config** instead of a traceback
- **`press dict add` could corrupt the last entry.** On a file without a final line break the new entry was joined to the previous line
- **`press dict remove` left a key that was added twice.** Only the first line was removed, and the last one is the one lookups use; every line with the key is removed now
- **Dictionary entries with spaces around the tab never matched.** Lookups strip the text but the key kept its trailing space. One parser (`parse_entry`) now serves lookups, `list`, `add` and `remove`
- **`press dict --file X list` ignored X.** The subcommand's own `--file` default overwrote the value given before the action (argparse copies a subparser's defaults over the parent's), so `list`/`add`/`remove` used the default dictionary. The actions' `--file` now defaults to `argparse.SUPPRESS`
- **Help texts that contradicted the behaviour.** `press daemon --help` said the ClipboardGuard releases on paste (it stays on until `h`,`o` again), and `press trace --help` called on/off/status a toggle
- **`press stash/notify/trace --help` ran their descriptions together.** argparse's default formatter re-flows a description into one paragraph, so the per-action lines of `press stash --help` printed as a single run-on sentence. These groups now use `RawDescriptionHelpFormatter`, as `daemon` and `chain` already did; a test checks every parser whose description has line breaks
- **`config validate` printed `WindowsPath('…')`** instead of the path; a non-integer `schema_version` now reports an error instead of a traceback
- **`-q` now silences the trace line too.** With `press trace on`, `press <command> -q` still printed `press: trace read=… write=…` to stderr, although `-q` promises to suppress all stderr output. A quiet run now skips the timing entirely
- **Daemon hold released itself after the first copy or paste.** `WM_CLIPBOARDUPDATE` is *posted* for every clipboard change, the guard's own restores included (Microsoft Learn, `AddClipboardFormatListener`), so the notification for a restore arrived after the `_restoring` flag had already been cleared and the monitor restored its own restore — 14 times in 6 ms on real hardware after a single external copy — until the 15-in-3-seconds storm limit auto-released the hold. Each `Ctrl+V` (Layer 2 rewrites the clipboard before the paste) fed the same loop, which is why the release looked random. Both layers now write with the monitor window as clipboard owner (`OpenClipboard(hwnd)`) and Layer 1 ignores updates while `GetClipboardOwner()` is that window; the flag is gone. Verified on hardware: one restore per external copy, none per paste, the guard stays on until `h`,`o` is pressed again. `docs/user/daemon.md` wrongly described the guard as releasing itself on paste; it is a toggle, as SPEC F-14 specifies
- **Daemon hold intermittently let another copy through.** The ClipboardGuard monitor restores the held text on `WM_CLIPBOARDUPDATE`, but at that moment the writer — or another listener such as Win+V history — may still have the clipboard open, and `OpenClipboard` fails while another window holds it (Microsoft Learn). The single attempt raised inside the WNDPROC, so the restore was skipped and `Exception ignored while calling ctypes callback function` was printed to the console. Every clipboard open now retries up to 10 times at 10 ms (the same remedy as .NET's `Clipboard.SetDataObject`, which retries 10 × 100 ms), the error message carries the Win32 error code, and a restore that still fails is logged to `daemon.log` instead of escaping the callback
- **`press trace on` did not reach CLI calls delegated to a running daemon.** The pipe server never re-read the trace marker, so `pipe.transform` timings appeared only after a daemon restart. It now refreshes the log level per request, as `docs/user/edr-environments.md` describes
- **Docs installed the wrong package.** `install.md` and `quickstart.md` said `uv tool install press` / `pip install press`, which fetch an unrelated PyPI project; they now point to a source install. Stale daemon docs (tray menu items, `Prefix + H`, multi-file dictionary lookup, `sql-in --quote`) and `press daemon --help` (`then h` → `then h,o`) were corrected
- **The hotkey prefix left Ctrl/Shift stuck down.** After `Ctrl+Shift+0` and a sequence, clicking could not clear a text selection (Shift was still logically held) and every second prefix press was ignored. The leader listener used pynput's `suppress=True`, which also swallowed the key-ups of the chord the user was still holding; a `WH_KEYBOARD_LL` hook runs before Windows updates the key state, so those keys never came back up — for the desktop or for pynput's `GlobalHotKeys`. The listener now suppresses selectively through pynput's documented `win32_event_filter` + `suppress_event()`: only the keys it consumes and their releases, never modifiers or keys held before it started. Also stops a sided Ctrl/Alt pressed mid-sequence from ending it as an unknown key
- **The daemon's tray icon was never shown.** pystray's `Icon.run()` documents that a custom `setup` callback "must explicitly set" `visible`; press passed one and never did, so the Win32 backend never sent `NIM_ADD` — no icon, no reachable *Quit* menu, and every notification (`NIM_MODIFY`) silently failed. `run_tray_icon` now sets `visible = True` before handing the icon to the caller's setup
- **Engaging the daemon hold a second time ran a freed callback.** Each `_ClipboardMonitorWindow.start()` built a new ctypes WNDPROC and dropped the old one, but the window class — which stays registered until the process exits — kept pointing at the first, now-freed thunk (measured: from the second start the class `GCLP_WNDPROC` no longer matched the live callback). One process-lifetime WNDPROC now routes messages to the owning monitor by `hwnd`, `RegisterClassExW` / `CreateWindowExW` / `AddClipboardFormatListener` failures raise instead of being ignored, and a guard that fails to arm reports itself inactive
- **`press undo` could persist a sensitive clipboard as the redo slot.** Undoing over a genpass password (or a KeePassXC/Bitwarden copy) wrote it to `undo.txt`, bypassing the rule every other snapshot follows; the daemon's `Shift+Z` kept it in memory the same way. Both now ask `snapshot_allowed()` first and drop the redo slot when it says no (also under `PRESS_NO_UNDO=1`)
- **`-C` no longer ends in a traceback when the clipboard is busy.** A failed clipboard write after a transform (another application holding the clipboard open, an RDP session) escaped `_run_transform` uncaught; it is now reported as `press <cmd>: error: …` with exit status 1, like `clear` / `stash` / `undo`
- **A stash or undo file that is not valid UTF-8 now reports an error instead of a traceback.** The legacy-plaintext branch of the slot-file reader let a `UnicodeDecodeError` escape, which neither `press stash pop` nor `press undo` catches; it is now re-raised as `RuntimeError`, the class those handlers already report
- **`press --version` could crash on Python 3.15, and printed `press None` before it.** The lookup caught only `PackageNotFoundError`, but a distribution folder with no `METADATA` file fails differently per interpreter: 3.13/3.14 return `None` from `importlib.metadata.version()` (so the version line read `press None`), while 3.15 raises `MetadataNotFound` — a `FileNotFoundError` subclass, *not* a `PackageNotFoundError` — which escaped as a traceback. Both shapes now resolve to `unknown` in the new `press/_version.py`, which the daemon's status file also uses instead of its own `suppress(Exception)` copy that could record `"version": null`
- **`press config reset` could write a config file it could not read back.** `_config_to_toml` interpolated string values straight into `"{value}"` with no TOML escaping, so a `[sql_in] quote_char = '"'` was written as `quote_char = """` (an unterminated multi-line string) and a Windows dictionary path emitted raw `\` escapes. Reloading then failed with `TOMLDecodeError`, and since `config reset --section` rewrites the *whole* file from the parsed config, one partial reset could corrupt every section. String values now go through a TOML 1.0 basic-string escaper (`\`, `"`, the C0 controls, and `U+007F` DEL — which the spec forbids unescaped even though it sorts above the space character); `test_config.TestSectionRegistry` asserts the writer's output always parses back
- **Leader-key suppression is now released before a command runs.** `LeaderKeyListener` enqueued the work item before asking the pynput hook thread to stop, so a command could execute while the suppressing `WH_KEYBOARD_LL` hook was still installed. Since that hook also receives injected events (`LLKHF_INJECTED`), the new `type` command would have swallowed its own keystrokes. The stop request now precedes the enqueue, and `HotkeyManager.reset_leader()` waits (bounded `join`) for the hook thread to exit before dispatch
- **Linux mypy CI lane repaired** (red since the pipe-delegation hardening on 2026-07-12): Win32-only helpers (`_load_kernel32`, `_read_message`) gained platform guards so the Ubuntu lane prunes their `ctypes.WinDLL` / `get_last_error` references; the duplicate mutex kernel32 block in `daemon/_lifecycle.py` was consolidated into the shared `press._pipe._load_kernel32` loader; a now-unused `type: ignore[no-redef]` was removed; the `warn_unreachable` opt-out was extended from `press.daemon.*` to the other platform-gated modules (`press._pipe`, `press.clipboard`, `press._dpapi`)
- **Clipboard writes no longer fail silently**: `EmptyClipboard` / `SetClipboardData` return values are now checked — on failure the command reports an error (exit 1) instead of claiming success while the old clipboard content is still in place, and the `GlobalAlloc` buffer is freed (its ownership only passes to the system when `SetClipboardData` succeeds)
- **Correct LRESULT width on x64**: the clipboard-monitor window procedure and `DefWindowProcW` / `DispatchMessageW` declarations use pointer-sized `c_ssize_t` instead of 32-bit `c_long`, which truncated pointer-valued results
- **Clipboard-monitor message loop exits on `GetMessageW` error** (return value `-1`) instead of busy-looping on a persistent error
- **Pipe client timeout no longer leaks the worker's pipe handle**: when the daemon fails to answer within the deadline, the blocked synchronous I/O is cancelled (`CancelSynchronousIo`) so the worker thread releases its handle instead of holding it for the process lifetime

- **`press daemon status --json` could report a daemon that was gone.** State and PID now come from the live probe instead of the PID file, and a stale PID file is removed once `status` proves the daemon gone
- **Group help no longer re-executes the program.** `press config` / `daemon` / `trace` without an action printed their help by re-running `sys.argv[0]`, which crashed under `python -m press` on Windows (argv[0] is `__main__.py`) and cost a second process launch; the help is now printed in-process
- **`base64-decode` accepts a trailing newline and line-wrapped input** (RFC 2045 style): whitespace is stripped before strict decoding, so any other invalid character is still rejected
- **`snake` / `camel` / `pascal` / `kebab` and `title` keep the CR of CRLF input** instead of silently dropping it, matching `upper` / `lower` / `swapcase`

### Security
- **CVE-2026-137940 (Pillow `ImageMath` crash) is excepted until 2027-01-09.** No fixed Pillow release exists yet (13.1.0 is planned for 2027-01-02) and neither press, pystray nor pynput uses `ImageMath`. pip-audit and OSV-Scanner skip this one ID only; the entry in `osv-scanner.toml` expires, so CI turns red if the exception outlives its reason
- **Releases carry signed build provenance.** `release.yml` attests the wheel, the sdist and the Windows zip with `actions/attest` (SLSA provenance, signed through Sigstore), so `gh attestation verify <file> --repo tay2501/textkit2 --signer-workflow tay2501/textkit2/.github/workflows/release.yml` proves that a download was built by this repository's release workflow. `SHA256SUMS.txt` alone only shows that a file matches the release page
- **uv older than 0.13.4 is refused** (`[tool.uv] required-version`). 0.13.4 drops the compromised emSign root certificate from uv's bundled CAs (GHSA-hq85-5cpj-mr62). Run `uv self update` if uv reports the version mismatch
- **A failed Semgrep scan fails its job.** `|| true` hid every failure, although `semgrep scan` already exits 0 when it has findings; and because a failed scan still writes a SARIF file with no results, the `hashFiles` guard would have uploaded that and closed the open alerts. Both are gone; findings stay advisory
- **Bandit scans again.** `-f sarif` needs the `bandit[sarif]` extra; without it Bandit exited with "invalid choice: 'sarif'" before scanning, while `|| true` and a `hashFiles` guard on the upload kept the job green. The extra is installed, the version pinned, and `--exit-zero` replaces `|| true`, so findings stay advisory but a scanner that cannot run fails the job
- **`security.yml` least privilege and pinned Semgrep image.** `security-events: write` moves from the workflow to the jobs that upload SARIF, and the Semgrep container is pinned by digest (1.189.0, the image `latest` resolved to)
- **Workflow supply chain hardened.** `release.yml` sets `cache-mode: none`, so no release job can restore the Actions cache, which other workflows can write to, and GitHub enforces it through the job's cache token rather than relying on each action's own switch. Every `actions/checkout` sets `persist-credentials: false` (no step pushes with git; `create-release` only reads local history). A new `zizmor.yml` audits the workflows on each push and pull request and reports to the Security tab. zizmor's `cache-poisoning` (3) and `artipacked` (10) findings are gone
- **Release workflow no longer expands the `workflow_dispatch` tag input into shell code.** `release.yml` interpolated `${{ github.event.inputs.tag }}` (and the derived tag output) directly into `run:` scripts, a script-injection vector per GitHub's security-hardening guidance. Values now reach the shell only through `env:`, and the tag is validated as a whole string (`v1.2.3`, optionally `-rc.1`-style suffixes) before it is written to `$GITHUB_OUTPUT` or passed to `git` — so a newline cannot inject extra output keys and a leading `-` cannot become a git option. zizmor's `template-injection` findings (1 error, 4 info) are gone
- **Workflow token permissions reduced to what each job uses.** `ci.yml` dropped the unused `pull-requests: write` / `checks: write`; `release.yml` is read-only by default, with `contents: write` only on the job that creates the release and the never-used `packages: write` removed. The dormant SignPath job now declares the `actions: read` + `contents: read` its token needs per SignPath's documentation — under the previous explicit permission block `actions` was `none`, so signing would have failed the day it was activated. zizmor's two `excessive-permissions` findings are gone
- **`genpass --clear-after SEC`**: KeePassXC-style conditional auto-clear — the clipboard is wiped after SEC seconds *only if it still holds the password* (checked via `GetClipboardSequenceNumber` while the clipboard is held open, so the check-and-clear is atomic); content copied by another app in the meantime is left untouched. New `clipboard.get_clipboard_sequence_number()` / `clear_clipboard_if_unchanged()` APIs
- **Secrets now also set the `Clipboard Viewer Ignore` format**: the classic cooperative opt-out honoured by Ditto / ClipboardFusion-era clipboard managers, complementing the Win+V-era exclusion formats below
- **`genpass` passwords are excluded from Win+V history and Cloud Clipboard sync**: clipboard writes gained `sensitive=True`, which sets the `ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory` (0) and `CanUploadToCloudClipboard` (0) formats — the same exclusion password managers use. If the marking fails, the clipboard is wiped and the command errors rather than leaving the secret unmarked
- **The stash and undo slot files are DPAPI-encrypted**: `press stash push` and the undo snapshot store clipboard text encrypted for the current Windows user (`CryptProtectData`, ctypes-only — no pywin32 dependency for the base CLI) instead of plaintext under `%APPDATA%`, keeping saved text out of backups and profile sync. Legacy plaintext files are still read; the fallback will be removed after one release
- **Security CI now gates**: pip-audit and OSV-Scanner fail the build on known vulnerabilities in the locked dependency set (previously all scanners were advisory-only via `|| true`); Bandit and Semgrep stay advisory by design (SAST false-positive rate) with findings in the Security tab. All GitHub Actions across every workflow are now pinned to full commit SHAs (previously first-party actions used mutable tags)
- **Lockfile refresh clears all pip-audit and OSV findings**: pip 26.1.2, urllib3 2.7.0, Pillow 12.3.0, idna 3.18, msgpack 1.2.1, click 8.4.2, setuptools 83.0.0, soupsieve 2.8.4, starlette 1.3.1 (OSV scans the full `uv.lock` including the docs/build dependency groups, wider than pip-audit's synced-environment audit)
- **Later lockfile security bumps**: filelock 4.2.4 (CVE-2026-112940, -112913, -112907), setuptools 84.2.1 (GHSA-xmj3-9gf7-h52w), Pillow 13.0.0 and certifi 2026.10.19, soupsieve 4.1.1
- **Daemon singleton mutex is now per-user** (`Global\press_daemon_singleton_<user>`), matching the per-user pipe name and PID file. Previously the machine-wide name meant one user's daemon — or a deliberately squatted mutex — blocked every other user's daemon on a shared machine, and `daemon status` misreported another user's daemon as running. **Upgrade note**: run `press daemon stop` *before* upgrading; a daemon started under the old name cannot prevent a new one from double-starting
- **Named-pipe delegation hardened against local pipe-squatting**: the daemon's pipe now carries an explicit owner-only DACL (`D:P(A;;GA;;;OW)`) instead of Windows' default descriptor, which grants `Everyone`/anonymous read access; the first pipe instance sets `FILE_FLAG_FIRST_PIPE_INSTANCE` so a name already owned by another process is detected (logged, delegation disabled) rather than silently shared; the CLI verifies the pipe server's PID against the daemon PID file (`GetNamedPipeServerProcessId`) before sending any clipboard text and opens the pipe with `SECURITY_SQOS_PRESENT` at anonymous impersonation level so a rogue server cannot impersonate the caller's token
- **`press daemon stop` guards against PID recycling**: a stale PID file whose PID now belongs to an unrelated process (name not `python*`/`press*`) is treated as stale and removed instead of terminating that process
- **Reliable `GetLastError` via ctypes**: Win32 helpers now load kernel32 with `WinDLL(use_last_error=True)` and read `ctypes.get_last_error()` per the official ctypes guidance, and declare `CreateMutexW`/HANDLE return types as `c_void_p` so 64-bit handles are not truncated

### Changed
- **Only `fix-encoding` is delegated to a running daemon now.** Since the CLI start-up was trimmed, the pipe client's own imports (`ctypes`, `threading`, `json`) cost more than every other transform's: with a daemon running, `press upper` opened 40 files instead of 31 (Python 3.15.3; 54 instead of 43 on 3.14.11) and took 95 ms instead of 78 ms. Those commands now always run in the CLI process, so a daemon never makes one open more files; `fix-encoding` keeps its gain (40 opens instead of 52). Output, hotkeys, the pipe protocol and its security checks are unchanged. The registry field is `delegate`; the `press trace on` line shows `delegate=` only for a command that sets it
- **BREAKING — invalid `config.toml` values are errors.** `press config validate`, and every CLI command that reads the file, stop at a value of the wrong type or range, including an unknown `notify_level` or `newline` and `chunk_size = 0`, which used to be replaced silently. The daemon still starts: it uses the default for that setting, logs a warning and shows a notification. `config reset --section` refuses while another section holds an invalid value, because rewriting the file would lose it
- **BREAKING — `press dict add` refuses entries the file cannot hold** (empty key or value, tab, line break, outer spaces, key starting with `#`). They used to be written and then never found
- **`press <transform>` starts faster: it builds one subparser instead of all 86.** A transform run no longer imports the seven `_cli_*` command-group modules, and argparse's help formatter is handed the terminal width instead of importing `shutil` (fnmatch, bz2, lzma, compression.*) to look it up. File opens for `press upper`, each one a scan for an endpoint security agent: 54 → 36 on CPython 3.13, 58 → 43 on 3.14, 56 → 34 on 3.15; wall-clock 132 → 108 ms on 3.14 and 118 → 87 ms on 3.15 (Windows 11, no daemon). Options, `--help` and error messages are unchanged — the subparser is registered by the same function — and anything that is not a registry transform (`--help`, `--version`, command groups, an unknown name, shell completion) still builds the full parser.
- **Hotkey names that a longer name extends run after 1 s, not 2 s**: `cr` (vs `crlf`), `dict` (vs `dict-reverse`) and `st` (vs `strip-…`) used to wait the full 2 s inactivity timeout unless `Enter` was pressed. A complete name now commits after 1 s without a key — the default of Vim's `timeoutlen`, which resolves the same ambiguity — while an unfinished prefix and the first key keep the 2 s. Measured on an EDR-monitored PC, the rest of the hotkey path takes about 1 ms, so this wait was the only perceptible delay left on it
- **BREAKING — command names, aliases and flags follow de facto tools.** press has no production users yet, so the old spellings are removed rather than deprecated. Every name now borrows the spelling of the widely used tool that does the same job, and an alias that equals a well-known tool's name must mean what that tool does. Review record: `internal note 20261021_232556_コマンド設計レビュー.md (unpublished)`.
  - **Renamed commands:**
    - `normalize`/`norm` → `collapse-whitespace`.
    - `json-compress` → `json-compact` (jq `-c/--compact-output`; alias `jc` kept).
    - `html-encode`/`html-decode` → `html-escape`/`html-unescape`, aliases `he`/`hu` (Python `html.escape`/`unescape`).
    - `unicode-encode`/`unicode-decode` → `unicode-escape`/`unicode-unescape`, aliases `ue`/`uu` (Python's `unicode_escape` codec).
    - The daemon-only `dict_reverse` → `dict-reverse` (the `shift+d` default binding follows).
  - **Removed aliases:**
    - `hd`: util-linux `hexdump -C`.
    - `sc`: Windows `sc.exe`; strip-commas is now `scm`.
    - `u2d`/`d2u`: cygutils' unix2dos/dos2unix; unix-to-date is now `ut`.
    - `dq` and `underbar`/`ub`.
    - `dedupe` deliberately gets no `uniq` alias, because GNU uniq removes only adjacent repeats. `lf`/`crlf` get no `dos2unix`/`unix2dos` alias, because dos2unix also strips a BOM and leaves a lone CR. `reverse-lines` gains `tac`.
  - **Clipboard I/O flags:**
    - `-c/--clip-in` → `--from-clipboard` (no short flag; a terminal already reads the clipboard by default).
    - `-C/--clip-out` → `-C/--copy` (pbcopy/wl-copy wording, and no more `-c`/`-C` pair that differs only by case).
  - **`replace`** (grep/ripgrep):
    - `-p/--pattern` → `-e/--regexp`, required and repeatable; several patterns replace any of them.
    - `--repl` → `-r/--replace`.
    - `--fixed` → `-F/--fixed-strings`.
    - A missing pattern now fails on every path: the CLI exits 2, and the hotkey and a `chain`/pipeline step report an error. Before, it silently returned the text unchanged.
  - **`sort`** (GNU sort): `--numeric` → `-n/--numeric-sort`, and `-i` → `-f/--ignore-case`. `-n` now behaves like GNU `sort -n`: it compares each line's leading number, a line without one counts as 0 instead of going last, there are no exponents or `inf`, and ties compare the whole line.
  - **Other flags:**
    - `dedupe`: `-a/--adjacent` → `--adjacent`.
    - `number-lines`: `--start`/`--sep` → `--starting-line-number`/`-s/--number-separator` (GNU nl; nl's `-v` is left out because press uses it for `--verbose`).
    - `hash`: `--algo` → `-a/--algorithm` (GNU cksum).
    - `unix-to-date`: gains `-u` for `--utc` (GNU date).
    - `json-format --indent` accepts 0-7, as jq does.
    - `trim`: `--both/-b` is removed (it was the default), and the `[trim]` config key `both = true` becomes `trailing = false` to match `--trailing`.
    - `genpass`: `-n/--length` → `-L/--length` (keepassxc-cli). `-s/--symbols` → `-y/--symbols` (pwgen; keepassxc-cli's `-s` means *only* special characters). `-N/--no-clip` → `--no-copy`, beside `-C/--copy`.
    - `uuid`: `-n/--count` and `-U/--upper` become long-only, because uuidgen's `-C/--count` collides with `--copy`.
  - **Abbreviated long options are rejected everywhere** (`allow_abbrev=False` on every subparser), so `--trail` no longer means `--trailing`.
  - **Pipe protocol version 2.** A CLI from this release never delegates to a daemon started from an older install; it transforms locally until the daemon is restarted.
  - **Pipeline names can now collide with new aliases.** A `[pipelines]` entry named `tac`, `scm`, `hu`, `uu`, `ut` or `json-compact` now shadows a command, and `press config validate` reports it.
- **BREAKING — `press hold` becomes `press stash push|pop|drop|list`** (`git stash`'s verbs). The CLI hold was a save/restore slot, not protection, yet shared its name with the daemon's ClipboardGuard (`Ctrl+Alt+K`, then `h`,`o`), which does block overwrites; `hold` now names only that guard, which stays a toggle (pressing it twice leaves the held text on the clipboard, and the tray icon shows the state — unlike `notify off`, where a second press would leak toasts onto a shared screen).
  - `push` saves the clipboard text and fails (exit 1) when a text is already stashed — one slot, so it never silently replaces the saved text. `pop` restores and deletes it, `drop` deletes it without restoring; both exit 1 when nothing is stashed, as `git stash pop`/`drop` and `press undo` do. `list` prints the length (never the text) on stdout, or nothing, and exits 0. A bare `press stash` prints help rather than pushing.
  - `pop` now takes an undo snapshot first, as every other clipboard-overwriting command does, and restores a stashed genpass password with its Win+V history / Cloud Clipboard exclusion (the old `hold` restored it unmarked).
  - The file is `%APPDATA%\press\stash.txt`; an old `hold.txt` is no longer read — restore it with the previous release first, or delete it. `press clear --hold` is gone (use `press stash drop`).
- **BREAKING — `dict` exit codes.** A missing dictionary file is a runtime failure (exit 1, was 2), and `press dict list` with no dictionary yet prints nothing and exits 0; `--file PATH` that does not exist still exits 1. `press dict` without `--file` now reads `[dictionary] files[0]` from `config.toml`, the file the daemon's `dict` hotkeys already read (it used the platform default regardless).
- **BREAKING — `press daemon start` runs the daemon in the background and returns** (`systemctl start` / `docker start`). The old foreground behaviour is the new `press daemon run`, for debugging and for Task Scheduler or service wrappers.
  - **`start`** returns once the tray icon and hotkeys are up, waiting up to 15 s for EDR-slow machines. It exits 0 when a daemon is already running, including when another `start` won the race. It exits 1 with the daemon's stderr when it fails during start-up. The daemon's stderr goes to `%APPDATA%\press\daemon-stderr.log`, so a crash before logging starts still leaves a traceback.
  - **How the background process is created.** `start` spawns `python -P -m press daemon run` (or `press.exe daemon run`) with `CREATE_NO_WINDOW`, not `DETACHED_PROCESS`, because under a venv/uv launcher the interpreter would otherwise get a visible console. `-P` stops a `press/` folder in the current directory from being imported instead of the installed package. The working directory is fixed to `%APPDATA%\press`. `start` checks for the `daemon` extra before spawning.
  - **`stop`** exits 0 when no daemon is running. It exits 1 when a daemon holds the singleton mutex but cannot be stopped: one still starting, a PID file pointing elsewhere, or a refused termination. `restart` aborts in those cases instead of reporting a restart that did not happen. `stop` now also waits after a forced kill and reports access-denied instead of a traceback.
  - **Start-up readiness and the mutex.**
    - The daemon writes its PID file only after the tray and hotkeys are up, and that file is the readiness signal.
    - A daemon starting while `status` or `stop` briefly holds the singleton mutex now waits for it, instead of exiting with "another instance is already running".
    - Releasing the mutex now calls `ReleaseMutex` before closing it.
- **`[ui] notify_level` defaults to `"error"`** (was `"off"`), so a failed transform or a mistyped hotkey sequence is reported while successes stay quiet. An unknown `notify_level` value now falls back to this default instead of `"off"`. Set `notify_level = "off"` to restore the old silence permanently, or `press notify off` to mute temporarily
- **The default hotkey prefix is now `Ctrl+Alt+K`** (breaking), replacing `Ctrl+Shift+0`, which Windows can claim as an input-language switch key. Checked against PowerToys v0.101, VS Code's default keybindings and Sakura Editor's defaults: none bind it. `Ctrl+Alt+Space` was tried first and rejected — Claude Desktop opens its quick-entry box on it (observed on real hardware, both fired) and the VS Code extension Continue binds it; `Ctrl+Alt+P` opens Sakura Editor's page-setup dialog. The prefix chord is not suppressed and still reaches the focused application, so these collisions matter; see `docs/user/hotkeys.md`. `_to_pynput_hotkey` now wraps every multi-character key name in `<>` (`space` → `<space>`, also `tab`, `enter`, …) — pynput's `HotKey.parse` raised `ValueError` on a bare `space`, so no Space-based prefix could start the daemon before. **Who is affected:** anyone relying on the default. A `config.toml` that sets `prefix` keeps its value — including one written by `press config reset`, which spells out `ctrl+shift+0`; edit it to adopt the new chord, or set `prefix = "ctrl+shift+0"` to keep the old one
- **Python 3.15 is fully supported, and the release `.exe` is built on it.** The 3.15 CI lane is no longer allow-failure: 3.15.0 final (2026-10-09) passed ruff, mypy and the full suite on Ubuntu and Windows, every daemon dependency ships a 3.15 Windows wheel (pywin32 312 and Pillow 12.3.0 `cp315`, psutil `abi3`, pystray/pynput pure Python), PyInstaller supports 3.15 since 6.21.0, and a 3.15 `--onedir` build was checked on real hardware (CLI transforms, daemon start/quit, a hotkey transform, pipe delegation). `release.yml` now installs 3.15 instead of 3.13; 3.13 and 3.14 stay supported
- **`trim` / `tm` now strips both ends of each line by default** (breaking): `  a  ` → `a` instead of `  a`, on the CLI, from the hotkey, and in `press chain` / `[pipelines]` alike — a copied value with a stray leading space is the common case, and the CLI and the daemon must give the same result for the same command. The old behaviour is `press trim --trailing` / `-t` (keeps indentation, e.g. for code), or `[trim] trailing = true` for the hotkey
- **Unknown command listing**: `press <typo>` now prints `unknown command 'uper', maybe you meant 'upper'?` followed by every command grouped by category, categories and commands in alphabetical order with aliases in parentheses — instead of argparse's one-line `invalid choice` dump of ~110 names and aliases in registration order. `press --help` lists commands in the same order. The suggestion uses the same `difflib` call as argparse's `suggest_on_error` (3.14+), so 3.13 behaves identically
- **Docs reorganised into Common / CLI / Daemon.** The README is cut from ~630 to ~140 lines, the user guide gains a CLI page (`docs/user/cli.md`), every page states what it applies to, and `transforms.md` becomes one table per category
- **Hotkeys: type the command name instead of memorising a key table.** After the prefix chord (`Ctrl+Alt+K`), the daemon now accepts any CLI command name or alias typed out — `Ctrl+Alt+K`, then `t`,`m` runs trim exactly like `press tm` — plus any `[pipelines]` name. Dispatch fires as soon as the keystrokes can only mean one command; an exact match that a longer name extends (`cr` vs `crlf`) waits for `Enter` or the timeout. `Backspace` edits, `Esc` cancels. Consequently `[hotkeys.bindings]` ships only three defaults, all `shift+` chords: `shift+d` → `dict-reverse` (no CLI name to type), `shift+m` → `notify-off` and `shift+z` → `undo`. **Existing single-letter bindings keep working**, but they shadow every sequence starting with that letter; `press config validate` now reports this as a warning. `genpass`, `uuid`, `chain` and `stash` remain CLI-only
- **`config_validate()` returns `(ok, message, warnings)`** instead of encoding warnings into the success string, so callers can act on warnings without parsing text. `press config validate` prints them on stderr as `warning: …` lines and still exits 0
- **Dictionary TSV format specified as UTF-8 / CRLF / no BOM**: `press dict add` / `remove` now write this canonical format on every platform (previously line endings were platform-dependent); the reader leniently strips a UTF-8 BOM (Notepad/Excel save artifact) and accepts LF, so the first key no longer silently fails to match in BOM-prefixed files
- **License stated consistently as AGPL-3.0-only**: `pyproject.toml` and the README said MIT, while `LICENSE` has been the AGPL-3.0 text since the first commit
- **PEP 639 license metadata**: `license` SPDX expression + `license-files`, deprecated `License ::` classifier removed; wheels now carry `License-Expression` (Metadata-Version 2.4) with `LICENSE` bundled under `dist-info/licenses/`; hatchling pinned to `>=1.27`
- **CI**: dependency review allows the MIT-CMU license (used by Pillow)
- **CI/CD hardening**: third-party actions (setup-uv, codecov, action-gh-release, osv-scanner) pinned to full commit SHAs per GitHub secure-use guidance; `uv sync --frozen` → `--locked` so CI fails on a stale lockfile; security workflow now audits the same locked, all-extras dependency set as CI; codecov deprecated `file:` input → `files:`
- **ruff `target-version` removed**: inferred from `requires-python` (single source of truth)
- **CLI hot path trimmed**: `dataclasses` and an eager `json` import were dropped from the transform path, and the version lookup and `argcomplete` import are deferred until `--version` or shell completion needs them
- **Lint floor raised to ruff 0.16 / mypy 2.3**, with the rule selection audited. The `ignore = ["TRY003", "ERA001"]` line was removed: with an explicit `select`, ignoring an unselected rule is a no-op, and neither `TRY` nor `ERA` was ever selected — the line only implied a tuning decision that had never been made. `DTZ`, `RSE`, `SLOT` and `ISC` were added after measuring **zero** violations across `press/`, so they cost nothing today and only fire on a regression (`DTZ` pins `transforms/timestamp.py` to tz-aware datetimes). Rules deliberately *not* selected — `PLC0415` (379 hits; the lazy-import startup strategy is intentional), `D`, `TRY003`, `EM`, `SLF001`, `PLR2004` — are recorded with reasons in `internal note refactoring-plan-2026-07-26.md (unpublished)`
- **Markdown excluded from `ruff format`**: ruff 0.16 formats fenced ` ```python ` blocks inside `.md` files by default. `docs/dev/code-style.md` teaches by contrast and its "Bad" examples are badly formatted *on purpose*, so `[tool.ruff.format] exclude = ["*.md"]` keeps the formatter off prose
- **Coverage denominator widened**: `_cli_*.py`, `clipboard.py`, `daemon/_lifecycle.py` and `daemon/_pipe.py` are now measured (previously omitted along with all I/O code); platform-gated `if sys.platform == "win32":` blocks are excluded on both CI lanes for a comparable percentage, with their internals unit-tested through fakes. The gate was interim-set to 74% — the binding Ubuntu lane measured 74.80% (79 `windows_only` tests skip there; Windows measured 81.65%) — and has since been ratcheted to 76%; the previous 80% was measured against a denominator that omitted all I/O code

### Removed
- **PyPI publish job**: the name `press` is occupied on PyPI by an unrelated package, so the job only ever skipped silently; distribution is via GitHub Releases (wheel + sdist + Windows zip + SHA-256 checksums)

### Refactored
- **The test suite no longer collides with a running daemon**: the daemon singleton mutex name was an import-time constant, and `%APPDATA%` isolation does not separate machine-wide kernel objects, so with the developer's daemon running 11 mutex tests failed (and could have probed the live daemon's mutex). The name is now resolved per call (`_lifecycle._mutex_name()`, like `pipe_name()`), and `test/conftest.py` sets `USERNAME` per test process before collection, scoping both the mutex and the pipe name away from the real daemon
- **One definition of when an undo snapshot may be kept**: the CLI's file snapshot and the daemon's in-memory slot each re-implemented the same three-part rule (`PRESS_NO_UNDO=1`, the sensitive-exclusion formats, and an unreadable clipboard). Both now ask `transforms.undo.snapshot_allowed()`; behaviour is unchanged, but a future suppression rule is a one-place edit rather than two that can drift
- **One wording for a bad `[pipelines]` step**: `press config validate` reported `unknown step 'x'` while the daemon raised `step 'x' is not a transform command` for the very same defect. Both now call `commands.unknown_step_error()`
- **`press <cmd>: error: …` is emitted from one helper** (`_cli_helpers.report_error`), and the `clear` / `stash` handlers no longer catch bare `Exception`: `clipboard.py` and `_dpapi.py` raise only `OSError` / `RuntimeError`, which is what those handlers now catch — matching `undo`, which always did
- **`config.py` section registry**: `[hotkeys]`, `[sql_in]`, `[trim]`, `[dictionary]`, `[ui]`, `[hold]`, `[type]` and `[pipelines]` now declare their parser, default factory, and serializer in one `_SECTIONS` table. `load_config`, `config_reset`, and `_config_to_toml` all iterate it, replacing three control structures that each spelled every section name out again — adding `[type]` had required six edits. The hand-written `_parse_*` functions are untouched (each has real logic: `_parse_ui`'s allow-list, `_parse_type`'s fallback, `_parse_hotkeys`'s default merge); only the mechanical dispatch around them is derived. `_config_to_toml`'s 40 hand-written f-strings became a generic field walker plus two custom emitters for the nested `[hotkeys.bindings]` and `[pipelines]` tables, and output is byte-identical to before apart from the escaping fix above. New `SECTION_NAMES` export; `press config reset --section` still spells its `choices` out literally (importing `press.config` during parser construction would put tomllib and pathlib on every CLI startup) with `test_config.TestSectionRegistry` pinning the two together
- **Line-ending normalisation has one definition again**: `transforms/lines.py` and `transforms/timestamp.py` each re-implemented `text.replace("\r\n", "\n").replace("\r", "\n")` instead of calling `lineending.to_lf`, so "what counts as a line ending" lived in three places. Both now route through `to_lf`. In the process `lineending._normalize_to_lf` was switched from `re.sub(r"\r\n|\r|\n", ...)` to the two-`str.replace` form — **measured 6.5-7.5x faster** on mixed and long-line inputs, and it is the hottest helper in the package since every line-oriented transform starts there
- **`CommandDispatcher.dispatch()` uses `match`**: four sequential `if command == "…": return` blocks became a `match` statement with the transform path as `case _`, matching both the project's own code standard and the `match` already used in `transform()` next to it. The `clear` branch moved into a `_clear_clipboard()` helper so every case is one call
- **`SPECIAL_COMMANDS` registry for non-transform commands**: `clear`/`cl`, `hold`, `undo`, `dict`, `dict-reverse`, `type`/`ty`, `notify-off`/`mute`, `notify-on`/`unmute`, `genpass`/`gp`, `uuid`, `chain`/`ch`, `stash` now declare their names, aliases, and hotkey eligibility in one table in `commands.py`. `DAEMON_SPECIAL_COMMANDS`, the hotkey sequence candidates, and the argparse `aliases=` of the CLI parsers all derive from it, replacing four hand-synchronised spellings of the same names
- **Hotkey sequence candidates derived from the existing indexes** (`SIMPLE_COMMAND_INDEX` / `PARAMETRIC_COMMAND_INDEX`) rather than re-deriving the name→command map from the command tuples a third time
- **`SequenceResolver` extracted to `press/daemon/_sequence.py`**: the leader-key resolution rules are now a pure, stdlib-only class with no threads, queue, or pynput, testable as a plain keystroke table; `LeaderKeyListener` keeps only the listener lifecycle, shift tracking, and timeout watcher. The extraction also removed an unreachable branch in the Enter path
- **Hard cap on keyboard suppression**: the leader listener suppresses the keys it consumes, and every keystroke re-armed the inactivity timeout, so nothing bounded the total time press could hold the keyboard. A non-re-armable 10-second limit now releases it regardless of typing, and the watcher waits on the remaining time instead of polling every 50 ms
- **`binding_shadow_warnings` moved to `commands.py`** (as `hotkey_binding_shadow_warnings`), where the candidate map lives; `config.py` keeps a thin lazy-importing wrapper, matching how `pipeline_errors` delegates to `validate_pipelines`
- **`daemon.py` split into a package** (863 lines → `press/daemon/` with `_backends`, `_tray`, `_hotkeys`, `_dispatch`, `_lifecycle`, `_logs`, `_pipe`, `_service`); public API (`run_daemon`, `stop_daemon`, `daemon_status`, `daemon_logs`) unchanged; `start_daemon` was added later with the background `press daemon start`
- **pystray/pynput confined to `daemon/_backends.py`** behind `TrayIcon` / `KeyListener` Protocols, so replacing the unmaintained pystray touches one module
- **`__main__.py` decomposed** into focused CLI modules: `_cli_helpers.py` (shared I/O), `_cli_dict.py` (dict commands), `_cli_config.py` (config commands), `_cli_daemon.py` (daemon commands) — `__main__.py` retains only parser construction and entry point
- **`sql-in` deduplication**: input values are deduplicated and sorted before building the `IN` clause
- **Bug fixes**: corrected `_LAZY` omissions in `transforms/__init__.py` (missing `strip_commas`, `digits_only`); removed duplicate `except` clause; trimmed redundant docstrings

### Dependencies
- Lock markupsafe 3.0.4 (docs group, via jinja2): 3.0.3 shipped no `cp315` Windows wheel, so `uv sync --group docs` on 3.15 had to build it from source
- Raise the ruff floor to `>=0.16.8` and mypy to `>=2.3.1` (since raised further, below). 0.16.3-0.16.8 fixed false positives and panics in five rule sets this project selects (`RET504` in `finally`, `DTZ901`, `ISC003`, `B031`, `SIM117`/`SIM109`); verified locally at 0.16.8 with no formatting diff and no new findings
- Bump pynput to `>=1.8.2`
- Bump pywin32 to `>=312`
- Bump pytest to `>=9.1.1`
- Bump hypothesis to `>=6.168.3`
- Bump ruff to `>=0.16.10`
- Bump mypy to `>=2.4.0`
- Bump pip-audit to `>=2.10.1`
- Bump myst-parser to `>=5.1.0`
- Bump pyinstaller to `>=6.22.3`
- Lockfile refresh (2026-11): raise the ruff floor to `>=0.17.6`, mypy `>=2.4.1`, pytest `>=9.2.0`, pytest-mock `>=3.17.0`, pytest-benchmark `>=5.3.1`, hypothesis `>=6.170.17`, argcomplete `>=3.8.0`, charset-normalizer `>=3.5.3`, sphinx `>=9.2`, myst-parser `>=5.2.0`. ruff 0.17's breaking changes do not reach this project: the new default rule set and default `target-version` are overridden by the explicit `select` and `requires-python`, and the pragma-aware line-length change produced no formatting diff. pytest 9.2 makes `parametrize(indirect=, ids=, scope=)` keyword-only and warns on `@classmethod` fixtures; the suite uses neither and passes with `-W error::DeprecationWarning`. argcomplete 3.8 only changes completion output and stays off the transform path (imported only under `_ARGCOMPLETE`). Transitive: evdev 2.0 (Linux-only pynput backend; the APIs pynput calls are unchanged), sphinxcontrib-jsmath 2.0, docutils 0.23, pyobjc 13 (macOS-only)
- `dependency-review` license check: `docutils` (docs group) and `pyinstaller-hooks-contrib` (build group) added to `allow-dependencies-licenses`. Both are classification artefacts like the existing `pyinstaller` exception — their declared licenses are unchanged, the check first saw them when the 2026-11 refresh changed their versions
- Bump the `osv-scanner-action` reusable workflow v2.6.0 → v2.7.1, pinned to the tag's commit (`32d3cd4`, verified to be on upstream `main` and signed). v2.8.0 is deliberately skipped for now: it was published the same day, inside the 7-day `cooldown` that `dependabot.yml` applies to version updates, so Dependabot will offer it once that window passes. The reusable workflow's inputs are unchanged (only its internal action pins and the scanner image moved), and the scanner 2.7.x deprecations (`--experimental-*` flags, `IgnoreUntil`) touch no configuration this project has

---

## [0.4.0] - 2026-05-16

### Added
- **`press daemon logs [-f] [-n N] [--level] [--json]`**: tail daemon log file; `--follow` streams new entries; `--json` outputs NDJSON
- **`press daemon status --json`**: machine-readable health check (snake_case keys, RFC 3339 timestamps, uptime in seconds)
- **Daemon logging infrastructure**: `RotatingFileHandler` (5 MB × 3 backups) writing to `%APPDATA%\press\daemon.log`; `status.json` written at daemon start
- **`check-norm` / `cn`**: inspect which Unicode normalization forms (NFC/NFD/NFKC/NFKD) the text already satisfies
- **`enlarge-kana` / `ek`**: expand small-form kana to normal size (ぁ→あ, ァ→ア) via `jaconv.enlarge_smallkana`
- **`ClipboardGuard` non-Windows stub**: allows mypy to type-check `daemon.py` on Linux

### Fixed
- **`[hotkeys.bindings]` merge**: partial bindings in `config.toml` now merge with defaults
- **`daemon_logs._passes()`**: removed redundant `lvl.upper().lower()` → `lvl.lower()`

### Changed
- **`press daemon` restructured to nested subparsers** (docker/gh style): `press daemon start|stop|status|restart|logs`
- **`press hold`**: improved `--help` text explaining CLI vs daemon dual modes
- **Dev dependencies**: bumped lower bounds — `ruff>=0.15.12`, `mypy>=2.0.0`, `pytest-mock>=3.15.1`
- **`url-encode` alias**: `ue2` → `urle` ⚠️ **breaking**
- **`url-decode` alias**: `ud2` → `urld` ⚠️ **breaking**

---

## [0.3.0] - 2026-04-25

### Added
- **Unicode normalization** (`press/transforms/unicode_norm.py`): four new commands
  - `nfc` — Normalize to NFC (canonical composition); fixes macOS NFD filenames on Windows/pCloud
  - `nfd` — Normalize to NFD (canonical decomposition)
  - `nfkc` — Normalize to NFKC (compatibility composition); collapses full-width, ligatures, etc.
  - `nfkd` — Normalize to NFKD (compatibility decomposition)
- **Line operations** (`press/transforms/lines.py`): three new parametric commands
  - `trim` / `tm` — strip trailing (and optionally leading) whitespace from each line (`--both`)
  - `dedupe` / `dq` — remove duplicate lines, insertion-order preserved (`--ignore-case`, `--adjacent`)
  - `sort` / `st` — locale-aware line sort (`--reverse`, `--numeric`, `--ignore-case`)
- **TTY clipboard default**: running `press <cmd>` in an interactive terminal without arguments
  now reads from the clipboard instead of blocking on stdin — matches the
  "copy → transform → paste" workflow
- **`-` stdin sentinel**: `press <cmd> -` forces stdin input when running interactively,
  following the Unix convention used by `cat`, `sort`, `grep`
- **Daemon hotkey bindings** for new commands: `k`=trim, `o`=dedupe, `p`=sort added to
  `_DEFAULT_BINDINGS`; `trim`/`dedupe`/`sort` registered in `CommandDispatcher._transform()`

### Changed
- `press/commands.py` added as the central command registry: `SimpleCommand` dataclass +
  `SIMPLE_COMMANDS` tuple + `SIMPLE_COMMAND_INDEX` dict shared by CLI and daemon
- `__main__.py`: removed 10 `_register_*()` boilerplate functions; replaced with
  `_register_simple_command()` factory + loop over `SIMPLE_COMMANDS` (−218 lines)
- `daemon.py`: `CommandDispatcher._transform()` match block collapsed from 32 lines to
  18 lines via `SIMPLE_COMMAND_INDEX` lookup; only parametric/special commands remain explicit
- `_add_io_args()`: unified with former `_add_dict_io_args()` via `positional: bool = True`
  parameter — eliminates duplicate argument definitions (DRY fix)
- `sort_lines()`: `locale.setlocale(LC_COLLATE, "")` moved to `main()` startup (pure function
  design principle); collation key changed from `cmp_to_key(strcoll)` to `strxfrm` (O(n) key
  generation vs O(n log n) comparisons — faster on large inputs)

### Refactored
- `mypy`: `strict_equality = true` — catches non-overlapping equality comparisons
- `ruff`: added `ARG`, `PIE`, `C4` rule categories; per-file ignore `RUF067` for
  `transforms/__init__.py` (PEP 562 lazy-loading is intentional); `ARG` suppressed for
  test files (pytest fixtures are intentionally unused)
- `_run_transform`: renamed `_cmd` → `cmd` (was misleadingly prefixed; variable is actively used)

### Dependencies
- `charset-normalizer` 3.4.6 → 3.4.7
- `Pillow` 12.1.1 → 12.2.0 (lazy plugin loading: open 2–15×, save 2–9× faster)
- `mypy` 1.19.1 → 1.20.1 (improved `match`-statement type narrowing)
- `ruff` 0.15.6 → 0.15.11 (bug fixes)
- `pytest` 9.0.2 → 9.0.3
- `pytest-cov` 7.0.0 → 7.1.0
- `hypothesis` 6.151.9 → 6.152.1

---

## [0.2.0] - 2026-04-04

### Added
- **Phase 4**: Clipboard HOLD/release (`press hold`)
  - CLI: file-based toggle at `%APPDATA%\press\hold` — persists across processes
  - Daemon: in-memory hold state with tray icon colour change (red = holding)
  - Default hotkey binding: `h` → hold toggle via `_DEFAULT_BINDINGS`
- **Phase 3**: System-tray daemon with global hotkey support (`press daemon start/stop/status/restart`)
  - Leader-key pattern: `Ctrl+Shift+F10` → binding key → transform applied to clipboard in-place
  - pystray 0.19.5 tray icon with right-click menu
  - pynput global keyboard listener with shift-state tracking
  - Singleton enforcement via Windows named mutex (`Global\press_daemon_singleton`)
  - PID file at `%APPDATA%\press\press.pid` for stop/status detection
  - Worker thread queue for non-blocking dispatch
  - Tray notifications controlled by `[ui] notify_level` config (`off`/`success`/`error`/`all`)
- `fix-encoding` (`fe`) subcommand — mojibake repair via charset-normalizer (F-15)
- `html-decode` (`hd`) subcommand — HTML entity decoding (`&amp;` → `&`)
- Typed TOML configuration loader (`press/config.py`) with frozen dataclasses and `slots=True`
- PEP 562 lazy loading in `transforms/__init__.py` for fast startup on HDD/EDR systems
- `argcomplete` shell completion support

### Changed
- mypy strict mode extended with `truthy-bool`, `redundant-expr`, `possibly-undefined` error codes
- Refactored core modules following Effective Python (3rd ed.) patterns: EAFP, generators, match statements

### Fixed
- Win32 API `argtypes`/`restype` explicit declarations for 64-bit compatibility in `clipboard.py`
- Subcommand-scoped error message format (`press <cmd>: error: ...`) for all CLI commands

### CI/CD
- Upgraded `codeql-action` to v4
- Upgraded `osv-scanner-action` to v2.3.5 with `fail-on-vuln: false`
- Added `@pytest.mark.windows_only` auto-skip in `test/conftest.py`
- Improved GitHub Actions security: pinned versions, added dependency-review workflow
- mypy target corrected to `press/` in all workflows
- Updated `astral-sh/setup-uv` to v8.0.0, `codecov/codecov-action` to v6
- Updated Semgrep container to `semgrep/semgrep`
- Fixed Windows exe build: added `--extra daemon` to include pystray/pynput/pywin32
- Added `--frozen` flag to release validation for deterministic builds

---

## [0.1.0] - 2025-12-01

### Added
- **Phase 1**: 20 CLI transform commands across 10 modules
  - `halfwidth` / `fullwidth` — full/half-width character conversion (jaconv)
  - `normalize` — whitespace normalization
  - `crlf` / `lf` / `cr` — line ending conversion
  - `underscore` / `hyphen` — separator conversion
  - `sql-in` — newline-separated values to SQL `IN` clause
  - `unicode-decode` / `unicode-encode` — `\uXXXX` escape sequences
  - `snake` / `camel` / `pascal` / `kebab` — identifier case conversion
  - `base64-encode` / `base64-decode` — Base64 codec
  - `url-encode` / `url-decode` — percent-encoding
  - `json-format` / `json-compress` — JSON pretty-print / minify
- **Phase 2**: Dictionary lookup (`press dict` — TSV-based find/replace, F-08/F-09)
- **Phase 2**: Clipboard utilities (`press clear` — clear clipboard contents)
- Common I/O flags for all transforms: `-c`/`--clip-in`, `-C`/`--clip-out`, `-v`/`--verbose`, `-q`/`--quiet`, `--fallback`
- Git-style UX: `press` with no subcommand prints help and exits 0
- Windows 11 clipboard I/O via Win32 ctypes (no third-party clipboard library)

[Unreleased]: https://github.com/tay2501/textkit2/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/tay2501/textkit2/tree/v0.3.0
