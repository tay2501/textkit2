# Running press under endpoint security agents

> **Applies to:** both (CLI and daemon).

Corporate PCs run monitoring agents — EDR (CrowdStrike Falcon, Microsoft
Defender for Endpoint, SentinelOne), endpoint DLP (Digital Guardian,
Forcepoint, Symantec DLP), and asset-management/activity-logging tools
(SKYSEA Client View, LanScope, AssetView). These agents intercept **process
launches, file opens, and clipboard operations** — exactly what a
clipboard-transformation CLI does — so press can feel noticeably slower on
some machines than others.

This page helps you identify which agent affects you and configure press to
minimize the impact.

## Step 1 — Find out what is running

```console
$ press daemon status --json
{
  ...
  "monitoring_agents": ["Digital Guardian", "Microsoft Defender AV"]
}
```

`monitoring_agents` lists well-known security agents detected on this
machine (best effort; requires the `daemon` extra). An empty list means
none of the known agents were found — not necessarily that none exist.

## Step 2 — Match your symptom

| Symptom | Likely cause | What helps |
|---|---|---|
| Every CLI call is slow | EDR/DLP scans each process launch + every file the interpreter opens | **Start the daemon and use hotkeys** (below): they skip process startup entirely. A CLI call still starts a process, with or without the daemon |
| `fix-encoding` is much slower than other commands | It imports `charset_normalizer` — about twice the file opens of `press upper` | Start the daemon: delegation makes every command cost the same |
| Only the *first* call is slow, later calls are fast | Antivirus on-access scan cache (normal) | Nothing needed; avoid `--onefile` builds, which re-extract and re-scan every run |
| Transforms themselves feel delayed | DLP evaluates every clipboard read/write | Ask IT whether press can be trusted; keep transforms via daemon (one process = one trust decision) |
| Hold/ClipboardGuard misbehaves, or security alerts appear | DLP also hooks paste keys and the clipboard — same hooks press uses | Set `intercept_paste_keys = false` (below); verify hold behavior on a monitored machine before relying on it |

## Step 3 — Recommended configuration

**Start the daemon and use hotkeys.** Monitoring agents charge a toll per
process launch and per file open; the daemon pays it once:

```console
$ press daemon start
press daemon: started (pid=12345)
```

On a heavily monitored PC the first start can take several seconds while the
agent inspects every imported file; `start` waits up to 15 s.

Then use hotkeys (`Ctrl+Alt+K`, then type the command name) for transforms.

While the daemon runs, `press <command>` hands the text to it over a local named
pipe instead of importing the transform module. Nothing changes in what you type
or what you get back, and if the daemon is not running the CLI transforms the
text itself. Whether this is faster depends on the command, because the pipe
client has imports of its own (Python 3.15.3, 2027-01-01, no EDR agent):

| Command | File opens, delegated | File opens, in-process |
|---|---|---|
| `upper` | 37 | 28 |
| `halfwidth` | 37 | 37 |
| `fix-encoding` | 37 | 57 |

The counts vary by install and Python version, so compare the columns, not the
absolute values. If you mostly run light commands from a terminal, time both on
your PC. To
turn delegation off, set `PRESS_NO_DAEMON=1`:

```console
$ $env:PRESS_NO_DAEMON = "1"     # PowerShell
$ press halfwidth                # always transforms in-process
```

**Under DLP (Digital Guardian, Forcepoint, …), disable the paste-key
hook.** DLP products intercept Ctrl+V at the same low level as press's
ClipboardGuard Layer 2; running both can conflict or trigger alerts.
Layer 1 (clipboard-monitor restore) still protects held text:

```toml
# %APPDATA%\press\config.toml
[hold]
intercept_paste_keys = false
```

**If your IT department allows exclusions**, the effective request is to
register the press executable (or `python.exe` running press) as a *trusted
application / process exclusion* in the endpoint agent — process-level
trust is the mechanism security vendors themselves recommend for tool
interoperability. press only reads/writes `%APPDATA%\press\`, a local
named pipe between its own processes, and the clipboard; it makes no
network connections. Each release will carry SHA-256 checksums
(`SHA256SUMS.txt`) and have its build provenance recorded as a GitHub
attestation, so you can verify the artifact you were given ({doc}`install`);
no release is published yet. Code signing via
SignPath Foundation is prepared but not active — see the
[code signing policy](../dev/code-signing.md).

**On Defender-only machines (developers):** placing your repositories and
virtual environments on a [Dev Drive](https://learn.microsoft.com/en-us/defender-endpoint/microsoft-defender-endpoint-antivirus-performance-mode)
switches Defender to asynchronous scanning for those volumes — safer than
folder exclusions and noticeably faster for interpreter startup.

## Step 4 — Still slow? Get a detailed trace

If Step 3's recommendations don't fully resolve the slowdown, turn on
diagnostic tracing to see exactly which stage is costing time on this
specific machine:

```console
$ press trace on
press trace: ON — daemon logs: C:\Users\you\AppData\Roaming\press\daemon.log
press trace: CLI-standalone runs will also print timing to stderr

# reproduce the slow operation, e.g. via a hotkey or `press <command>`

$ press daemon logs --level debug
2026-08-05T10:15:03 DEBUG    hotkey.wait_stopped elapsed_ms=812.40
2026-08-05T10:15:03 DEBUG    clipboard.get elapsed_ms=2.10
2026-08-05T10:15:03 DEBUG    transform.run elapsed_ms=0.85 cmd=upper chars=340
2026-08-05T10:15:03 DEBUG    clipboard.set elapsed_ms=2.01

$ press trace off
```

Each line's `elapsed_ms=` value is the time spent in that stage — compare
them to see where the delay actually is (e.g. `hotkey.wait_stopped` well
above a few milliseconds usually means the leader-key listener is being
held up, which is consistent with an EDR hook on keyboard input).

When the daemon is not running, `press <command>` prints its own
breakdown straight to the console instead of the log file:

```console
$ press trace on
$ press upper
PRESSED
press: trace read=1.2ms delegate=0.0ms transform=0.8ms write=0.5ms
```

Turn tracing off (`press trace off`) once you're done — it adds a
negligible per-action file check while on, but there's no reason to leave
it running. No clipboard contents are ever written to these logs, only
character counts and command names.

If you need to see *import*-level detail (which specific file opens are
slow), the official CPython diagnostic is:

```console
$ python -X importtime -m press upper
```

Developers working on a speed-up: [Performance profiling](../dev/performance-profiling.md)
covers the full measurement procedure for the CLI and the daemon, including
sampling profilers and system-level tracing.

## Why press is built this way

press keeps the CLI's dependencies few (`jaconv`, `charset-normalizer`,
`argcomplete`, each imported only by the command or shell hook that needs it)
and imports transform modules lazily —
each file open is one scan opportunity for a monitoring agent, so fewer
opens means less added latency. When a daemon is available the CLI skips
the transform import altogether, so every command costs the same (the CLI's
own startup plus the pipe client's imports), whatever it would have imported. Release builds use PyInstaller `--onedir`
specifically so antivirus scan caches stay valid between runs. A startup
performance test suite (`test/perf/`) guards these properties.
