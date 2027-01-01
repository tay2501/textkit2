# Code Signing

## Code signing policy

**Status (2027-01-01): not active.** No signed build has been released.

Once the application is approved, free code signing is provided by
[SignPath.io](https://about.signpath.io/), certificate by
[SignPath Foundation](https://signpath.org/).

- **Committers and reviewers**: [Repository collaborators](https://github.com/tay2501/textkit2/graphs/contributors)
- **Approvers**: Repository owner ([tay2501](https://github.com/tay2501))
- **Signed artifacts**: `press.exe` inside `press-windows-x64.zip` attached to
  [GitHub Releases](https://github.com/tay2501/textkit2/releases)

### Privacy policy

This program will not transfer any information to other networked systems
unless specifically requested by the user or the person installing or
operating it.
press performs **no network I/O** — all transforms run locally on clipboard,
stdin, or file input. The only files it writes are under `%APPDATA%\press\`
(unless the user names another path with `--file`): its configuration (and
the `.toml.bak` that `config reset` leaves), dictionary, daemon log/PID/status files, the DPAPI-encrypted
`stash.txt` / `undo.txt` slots, and the `trace` / `notify-off` marker files.

---

## Release signing pipeline (maintainer notes)

The release workflow (`.github/workflows/release.yml`) contains a
`sign-windows-exe` job that submits the built executable to SignPath via
[`signpath/github-action-submit-signing-request`](https://github.com/SignPath/github-action-submit-signing-request)
(v3, pinned by commit SHA; see SignPath's
[GitHub documentation](https://docs.signpath.io/trusted-build-systems/github)).

The job is **skipped automatically** until the SignPath Foundation
application is approved and the repository is configured. Three workflow changes
are still needed before activation (see *Before applying* below).

### Activation checklist (after SignPath approval)

1. **Repository variables** (`Settings → Secrets and variables → Actions → Variables`):

   | Variable | Value |
   |---|---|
   | `SIGNPATH_ORGANIZATION_ID` | SignPath organization ID (from the SignPath dashboard URL) |
   | `SIGNPATH_PROJECT_SLUG` | SignPath project slug (e.g. `textkit2`) |
   | `SIGNPATH_SIGNING_POLICY_SLUG` | `release-signing` (or the policy slug configured in SignPath) |

2. **Repository secret**:

   | Secret | Value |
   |---|---|
   | `SIGNPATH_API_TOKEN` | API token of the SignPath CI user |

3. **SignPath project setup** — add the predefined trusted build system
   *GitHub.com* to the organization, link it to the project, and create an artifact configuration matching the
   uploaded GitHub artifact (a ZIP produced by `actions/upload-artifact`
   containing `press-windows-x64.zip`):

   ```xml
   <?xml version="1.0" encoding="utf-8"?>
   <artifact-configuration xmlns="http://signpath.io/artifact-configuration/v1">
     <zip-file>
       <zip-file path="press-windows-x64.zip">
         <directory path="press">
           <pe-file path="press.exe">
             <authenticode-sign/>
           </pe-file>
         </directory>
       </zip-file>
     </zip-file>
   </artifact-configuration>
   ```

4. Push a release tag and **approve the signing request in SignPath**: the
   Foundation requires a manual approval for every release. The
   `sign-windows-exe` job then finishes, and `create-release` attaches the **signed** `press-windows-x64.zip`
   (checksums in `SHA256SUMS.txt` are computed from the signed artifact).

### Before applying — SignPath Foundation conditions

Checked against [signpath.org/terms](https://signpath.org/terms.html) on 2027-01-01.

| Condition | State |
|---|---|
| Already released in the form that should be signed | **Open** — no GitHub Release exists yet; publish an unsigned `press-windows-x64.zip` first |
| OSI-approved license | **Open** — `pyproject.toml` and the README say MIT, but the `LICENSE` file is the AGPL-3.0 text. Both are OSI-approved; the project must state one |
| Product name and version set on every signed binary, and enforced | **Open** — `press.exe` is built without a version resource. Pass one with PyInstaller's [`--version-file`](https://pyinstaller.org/en/stable/usage.html) and add the metadata restrictions to the artifact configuration above |
| Manual approval of every release | **Open** — the action waits 600 s by default and then fails the job, which also blocks `create-release`; raise `wait-for-completion-timeout-in-seconds` |
| MFA for every team member, on GitHub **and** SignPath | To confirm when applying |
| "Code signing policy" on the home page and the download/release pages | **Open** — the README, the install page and this page have it; `release.yml` must add a link to the release notes it generates. Switch the README and this page to SignPath's prescribed sentence on activation |
| Verifiable reputation (required for executables) | **Open** — SignPath decides; there is no published release to show yet |
| Actively maintained, functionality documented | Done |
