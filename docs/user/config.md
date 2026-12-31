# Configuration Reference

> **Applies to:** both. Sections marked *(daemon)* only affect hotkeys; the CLI
> uses its own flags for the same options.

**Location:** `%APPDATA%\press\config.toml`

If the file does not exist, all defaults apply. No configuration is required to start using `press`.

```bash
press config path       # where the file is (printed even if it does not exist yet)
press config list       # the settings in effect: defaults + your file, as TOML (alias: ls)
press config validate   # check the file; a missing default file is fine
press config reset      # back to defaults, with a .toml.bak backup; asks first
```

`reset` takes `--section hotkeys | sql_in | trim | dictionary | ui | hold | type | pipelines`
to reset one section, and `-y/--yes` to skip the question (required in a script,
where stdin is not a terminal). `list`, `validate` and `reset` also take
`--file PATH`; for `list` and `validate` the file must exist.

### Invalid values

A value of the wrong type or outside its allowed range (`wrap = "no"`,
`chunk_size = 0`, `notify_level = "loud"`) is never used:

| Where | What happens |
|---|---|
| `press config validate` | Lists every invalid value, exits 1 |
| Other CLI commands that read the file (`config list`, `dict`, `chain` with a pipeline) | Stop with the same message, exit 1 |
| Daemon | Starts with the default for that setting, writes a warning to `daemon.log` and shows a tray notification |

A file that is not valid TOML stops the daemon too. Sections and keys that press
does not know are ignored.

`press config reset --section NAME` repairs a section with an invalid value. It
refuses while *another* section has one, because rewriting the file would lose it.

## Full example

```toml
schema_version = 1

[hotkeys]
prefix = "ctrl+alt+k"

[hotkeys.bindings]
"shift+d" = "dict-reverse"
"shift+m" = "notify-off"
"shift+z" = "undo"

[sql_in]
quote_char = "'"
wrap       = false

[trim]
trailing = false

[dictionary]
files = ["%APPDATA%/press/dict/default.tsv"]

[ui]
startup_notification = true
hold_icon            = true
notify_level         = "error"

[hold]
monitor_clipboard    = true
intercept_paste_keys = true

[type]
max_chars      = 2000
chunk_size     = 200
chunk_delay_ms = 5
newline        = "enter"

[pipelines]
cleanup = ["trim", "dedupe", "lf"]
```

## Keys reference

### `[hotkeys]` *(daemon)*

| Key | Type | Default | Description |
|---|---|---|---|
| `prefix` | string | `"ctrl+alt+k"` | Prefix key in pynput notation |

### `[hotkeys.bindings]` *(daemon)*

Map a **single keystroke** after the prefix to a command name. Keys are
case-insensitive; use `"shift+x"` syntax for shifted keys. User-defined entries
are **merged with** the defaults — only specify what you want to add or change.

Bindings are optional. After the prefix you can always **type a command name or
alias** instead (`Ctrl+Alt+K`, then `t`, `m` runs trim, exactly like
`press tm`), so only three bindings ship by default: `shift+d` for `dict-reverse`
(no CLI name to type), `shift+m` for `notify-off` (a screen share can start
without warning) and `shift+z` for `undo` (a panic key).

```{warning}
A **single-character** binding fires on the first keypress and therefore hides
every typed sequence starting with that letter — `k = "trim"` makes `kata`,
`kb`, and every other `k…` name unreachable. `shift+<key>` chords never
collide. `press config validate` reports the shadowing as a warning (the config
is still valid, and validation still exits 0).
```

See {doc}`hotkeys` for how sequences resolve.

### `[sql_in]` *(daemon)*

Options applied when `sql-in` is dispatched via hotkey (the CLI uses its own flags).

| Key | Type | Default | Description |
|---|---|---|---|
| `quote_char` | string | `"'"` | Character used to quote each value |
| `wrap` | bool | `false` | Wrap result in `( )` |

### `[trim]` *(daemon)*

Options applied when `trim` is dispatched via hotkey (the CLI uses `--trailing`).
The default matches the CLI, so `press tm` and `Ctrl+Alt+K`, `t`,`m` give
the same result.

| Key | Type | Default | Description |
|---|---|---|---|
| `trailing` | bool | `false` | `false`: strip leading and trailing whitespace; `true`: trailing only, keeping indentation (same as CLI `trim --trailing`) |

### `[dictionary]` *(both)*

| Key | Type | Default | Description |
|---|---|---|---|
| `files` | list of strings | `["%APPDATA%/press/dict/default.tsv"]` | Dictionary file used by `press dict` and the daemon hotkeys (`dict` / `dict-reverse`). Only the **first** entry is read today; further entries are ignored. `%APPDATA%` is expanded; other variables and `~` are not |

> The CLI and the daemon always look up the same file. `press dict --file PATH`
> overrides it for one command. With an empty `files = []`, both fall back to
> `%APPDATA%\press\dict\default.tsv` (Windows) / `~/.config/press/dict/default.tsv`
> (elsewhere).

### `[ui]` *(daemon)*

| Key | Type | Default | Description |
|---|---|---|---|
| `startup_notification` | bool | `true` | Show tray notification on daemon start |
| `hold_icon` | bool | `true` | Change tray icon when HOLD is active |
| `notify_level` | string | `"error"` | Tray notification verbosity: `"off"`, `"success"`, `"error"`, or `"all"`. Errors include a hotkey sequence that ran nothing. To mute temporarily (screen sharing) use `press notify off` instead — see {doc}`hotkeys` |

### `[hold]` *(daemon)*

| Key | Type | Default | Description |
|---|---|---|---|
| `monitor_clipboard` | bool | `true` | Layer 1: watch `WM_CLIPBOARDUPDATE` and restore held text |
| `intercept_paste_keys` | bool | `true` | Layer 2: hook `Ctrl+V` / `Shift+Insert` while HOLD is active |

### `[type]` *(daemon)*

Options for the `type` command, which pastes by synthesizing keystrokes
instead of by `Ctrl+V` (hotkey-only — see {doc}`hotkeys`).

| Key | Type | Default | Description |
|---|---|---|---|
| `max_chars` | int, 0 or more | `2000` | Refuse longer clipboards. Typing is visible and interruptible, so this is a guard rail |
| `chunk_size` | int, 1 or more | `200` | Key events per `SendInput` call. Lower it if a slow application drops characters |
| `chunk_delay_ms` | int, 0 or more | `5` | Pause between chunks, giving the target's message queue time to drain |
| `newline` | string | `"enter"` | What a line break becomes: `"enter"` an Enter press, `"unicode"` a literal `U+000A`, `"skip"` nothing |

```{note}
Set `newline = "unicode"` or `"skip"` if you mostly paste into a chat client —
with `"enter"`, a multi-line clipboard **sends** each line.
```

### `[pipelines]` *(both)*

Named transform chains. Each key maps a pipeline name to an ordered array of
registry command names or aliases. Run with `press chain <name>`, or type the
name after the hotkey prefix like any built-in command.

| Rule | Behaviour |
|---|---|
| Steps | Must be transform commands or aliases (`dict`, `clear`, `hold` are not allowed) |
| Name collision | A pipeline cannot shadow a command name — the command wins; `press config validate` reports it |
| Nesting | A pipeline cannot reference another pipeline |
| Parametric steps | Run with defaults on the CLI; hotkey dispatch applies `[sql_in]` / `[trim]` config values |

```toml
[pipelines]
cleanup = ["trim", "dedupe", "lf"]

[hotkeys.bindings]
"shift+x" = "cleanup"   # optional — the name is typeable anyway
```

> **Note:** a parametric step such as `trim` uses its defaults from the CLI
> (`press chain cleanup`) but your `[trim]` / `[sql_in]` values from a hotkey.
> Per-step flags inside a pipeline are not supported.
