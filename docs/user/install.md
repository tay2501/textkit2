# Installation

> **Applies to:** both.

## Requirements

- Windows 11 (Windows 10 may work but is not tested)
- Python 3.13, 3.14 or 3.15 and [uv](https://docs.astral.sh/uv/) — or no Python with the release `.exe` (Option B)

```{warning}
press is **not published on PyPI**. `pip install press` and `uv tool install press`
install an unrelated project that happens to share the name.
```

## Option A — from source with uv

```bash
git clone https://github.com/tay2501/textkit2.git
cd textkit2
uv tool install .              # CLI only
uv tool install '.[daemon]'    # CLI + daemon (pystray, pynput)
```

`press` and `px` are then on `PATH` without activating a virtual environment.

## Option B — release executable

```{note}
No release with an executable has been published yet; use Option A until one
appears on [GitHub Releases](https://github.com/tay2501/textkit2/releases).
```

Download `press-windows-x64.zip` from [GitHub Releases](https://github.com/tay2501/textkit2/releases),
verify it against `SHA256SUMS.txt`, unpack it, and add the `press` folder to `PATH`.
The executable includes the daemon. It is not signed yet; see the
[code signing policy](../dev/code-signing.md).

To upgrade or uninstall, first stop the daemon (`press daemon stop`). Then replace
the folder, or delete it together with its `PATH` entry — and `%APPDATA%\press\`,
if you do not want to keep your settings.

With the [GitHub CLI](https://cli.github.com/) you can also prove that the file was
built by this repository's release workflow:

```bash
gh attestation verify press-windows-x64.zip --repo tay2501/textkit2 --signer-workflow tay2501/textkit2/.github/workflows/release.yml
```

## Verify

```bash
press --version
```

## Upgrade / uninstall (Option A)

```bash
git pull && uv tool install --reinstall '.[daemon]'
uv tool uninstall press
```
