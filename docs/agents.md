# Check the agent profile after login

Select individual CLIs with `-p codex`, `-p claude` or `-p agy`. Use
`./cosmikase verify --health` after setup to check only the chosen commands.
The separate `agent-check` command checks all three.

The optional `agents` profile adds the three native CLIs to base. Node and the
graphical apps are optional. This recipe targets Pop!_OS 26.04 on x86-64.

```bash
./cosmikase plan -p agents
./cosmikase install -p agents
./cosmikase verify -p agents
```

Sign out and back in to the desktop. In a fresh interactive Bash terminal, enter
the checkout and check the commands the new login actually sees.

```bash
type -t codex claude agy
./cosmikase agent-check
./cosmikase agent-check --desktop chatgpt --desktop antigravity --json
```

Use the last command only for selected desktop apps. Omit either flag for a
CLI-only provider. If `type -t` shows an alias or function, review it privately.
A subprocess sees only the inherited PATH.

For an existing installation, pass the same reviewed `--external-tools FILE`
as for plan and verify. A path alone cannot establish which binary will run.
Multiple distinct targets, missing commands, unapproved wrappers or changed
files require review. Cosmikase never moves or replaces them. A verified
wrapper is labeled separately. Only the reviewed native binary underneath it
receives `--version`, using a temporary home and working directory with a
minimal environment. Untrusted wrappers and graphical launchers never run
during this check. No account files, login commands or raw command output
are part of the report.

An exit status of 0 means all selected installation checks passed. Status 1
means something is missing, conflicting, failed to start, or outside the
supported target. Status 2 indicates a usage or provider error. Sign-in stays
`manual-unchecked` even when every package is healthy. A trusted user must
choose an account or provider for Codex, Claude Code and agy separately.
The desktop apps may prompt again. Never copy login state or record account
contents as evidence.

## CLI sources and updates

| Command | Reviewed Linux source | Verification and update owner |
|---|---|---|
| `codex` | [OpenAI CLI](https://github.com/openai/codex) · [0.179.0 Linux x64](https://registry.npmjs.org/@openai/codex/0.179.0-linux-x64) | Expect `codex-cli 0.179.0`. Cosmikase checks its launcher and the complete pinned musl helper tree. |
| `claude` | [Anthropic setup](https://code.claude.com/docs/en/setup) · [2.1.353 Linux x64](https://registry.npmjs.org/@anthropic-ai/claude-code-linux-x64/2.1.353) | Expect `2.1.353 (Claude Code)`. Cosmikase pins the glibc native binary without running npm hooks. |
| `agy` | [Google CLI](https://antigravity.google/docs/getting-started/) · [Linux amd64 manifest](https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/linux_amd64.json) | Expect `1.6.1`. Cosmikase installs the official archive member directly without running the shell bootstrap or editing startup files. |

The reviewed [archive definitions](../src/cosmikase/tools.py) control the
initial download and extracted checksums. The moving Google manifest was
checked on 20 December 2026. Its SHA-512 matched the 1.6.1 archive before
the archive and executable SHA-256 pins were recorded. Recheck both layers
before refreshing pins. Only a reviewed recipe update changes managed pins.

Normal use can trigger vendor updates, including [agy's background updater](https://antigravity.google/docs/cli/troubleshooting/#resolve-self-updater-locks-and-failures).
Cosmikase never silently adopts or downgrades a changed binary. If keeping
vendor-managed updates, review the new version and its source and renew the
private approval. Keep the prior files available until the new login checks
pass. To roll back, move aside only the changed files you reviewed and restore
your saved version and launcher together. Preserve existing private wrappers
and the older versioned Codex directory until recovery is proven.

## Optional graphical applications

Use the official channel in a disposable guest first. The installer never
adds these channels or changes desktop files. A successful static check covers
the installed entry and target. Separately launch the selected app from the
desktop menu, confirm a visible window and version in About, then close it.
Record only the app, version and launch outcome. A pending launch or sign-in
is separate from the static result.

### ChatGPT desktop with Codex

OpenAI's [Linux preview](https://learn.chatgpt.com/docs/linux/linux-app) lists
Ubuntu 26.04, but does not formally list Pop!_OS. If you choose to test it,
download the official Ubuntu/Debian x64 `.deb`, review it and follow the
vendor installation steps. This package is named `chatgpt`. Its signed APT
repository owns updates. The agent check inspects package version, desktop
entry, executable, update source and pinned key. A missing source, changed
key, duplicate channel or launcher override requires manual review. Check
the vendor's published configuration before accepting any key rotation.
The reviewed amd64 package was 26.1215.41732. Its desktop entry runs
`chatgpt %U`. The checker requires the package launcher on PATH and
checks the native target, without starting the application.

### Antigravity App

Use Google's [Antigravity App Linux x64 download](https://antigravity.google/download/).
The IDE and `agy` are separate products. The reviewed
[2.42.0 x64 archive](https://storage.googleapis.com/antigravity-public/antigravity-hub/2.42.0-6194469217894400/linux-x64/Antigravity.tar.gz)
has SHA-256 `3d676365baf5620584ddd81e14f25b62d6886f8dd75305ec06d2827cbf8987b2`.
Verify the archive before extracting into a fresh `~/.local/opt` staging
area. Its directory is `Antigravity-x64`. Keep the full directory intact.

For this manual layout, create a launcher only if one does not already exist.
Use `~/.local/share/applications/antigravity-app.desktop` (or the equivalent
under XDG_DATA_HOME). Replace the placeholder with the absolute home path.
Desktop launchers do not expand shell variables.

```ini
[Desktop Entry]
Type=Application
Name=Antigravity
Exec="<absolute-home>/.local/opt/Antigravity-x64/antigravity-app"
```

The checker matches the reviewed Linux executable and app.asar digests.
The top-level version file identifies Electron. A changed app payload
needs a separate review and updated pins. Updates remain with the user and
Google. Restore the prior archive and launcher together if an update fails.

For either desktop app, keep the old installation and package inventory
private. Review package removal with the distribution's simulation tools
before undoing an installation. Never remove a shared repository, key or
application data merely because a profile was deselected.

## Verification evidence

On 20 December 2026, a disposable Linux x86-64 test home received the
checksum-verified packages with network and desktop access disabled. A fresh
Bash login found each command as a file. Version probes reported Codex 0.179.0,
Claude Code 2.1.353 and agy 1.6.1. The same binaries and Codex wrapper passed
with explicit external approvals. This exercise covered CLI startup only.
Static launcher checks used extracted vendor files in a temporary tree with
synthetic package registration and a manual Antigravity entry.

Separate Linux x86-64 launch checks used the extracted official packages in
a disposable Bubblewrap namespace with no network, a synthetic home, a private
session bus and an Xvfb display. Both desktop files launched via `gio launch`.
`xwininfo` reported a viewable main window twice, three seconds apart, for
ChatGPT 26.1215.41732 and Antigravity 2.42.0. Neither app needed a sandbox
override. This covers startup only. COSMIC session integration, interactive
behavior, account sign-in and update transactions remain unverified.

Use `make check` for synthetic tests covering changed versions, missing
channels, duplicates, wrapper rejection and account-free output.
`COSMIKASE_TOOL_TEST=1 make check` also downloads the reviewed user tools
and runs the three version checks in a temporary home. Use a disposable
development guest for the live exercise.
