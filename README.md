# Cosmikase

Rebuild the public part of a Pop!_OS 26.04 x86_64 workstation, then prove what is present. A normal account runs the program. Only APT and signed repository setup request sudo.

## First use

Use the [reviewed Pop 26 revision](docs/release.md) on a clean account.
Install Git from the OS if needed. The default branch still contains the
Pop 24 installer. Choose an unused directory and leave previous checkouts
and their symlinks in place.

```bash
revision=e64d91f123471a2f7c41a753f119d15357f721b7
git clone --no-checkout --branch codex/cosmikase-pop26 https://github.com/paulbrav/cosmikase.git cosmikase-pop26 &&
cd cosmikase-pop26 &&
git checkout --detach "$revision" &&
git rev-parse HEAD &&
./cosmikase plan
```

Stop if any command failed, the commit differs, or the read-only plan shows
a conflict. Review the plan and the [rollback steps](docs/release.md#rollback)
on this page's revision before installing. From the pinned checkout, as the
same ordinary user, run

```bash
./cosmikase install && ./cosmikase verify
```

Start a new interactive Bash shell after installation. The stock shell loads
the managed `~/.bash_aliases`. Keep personal additions in `~/.bash_aliases.local`.

## Choose the workstation

Every selection includes base. Repeat the same flags for plan, install and verify. No selection is remembered between runs. The base leaves browsers, developer runtimes and third-party repositories alone.

| Profile | Scope |
|---|---|
| base | Git, gh, SSH client, rsync, shell tools, tmux, Starship, pinned chezmoi and Bash aliases |
| development | Native build tools, just, sccache, rustup, Rust stable on first setup, uv, nvm and Node |
| desktop | cosmic-term, JetBrains Mono, Brave and VS Code from vendor channels, COSMIC autotiling and active hint |
| agents | Reviewed pin includes Codex and Claude Code. The candidate adds agy. See [agent checks](docs/agents.md) for login verification and optional desktop apps. |
| network | Tailscale vendor package. Enrollment is private |
| containers | Docker engine, Compose v2 and Buildx. Review daemon startup before opting in |
| podman | Podman and uidmap, independent from Docker |
| research | SQLite, benchmarking, debugging, media tools |
| apps | Flatpak and selected Flathub applications |

```bash
./cosmikase plan -p development -p desktop -p agents
```

After reviewing the additional packages and persistent vendor sources, run

```bash
./cosmikase install -p development -p desktop -p agents --allow-vendor-repos
./cosmikase verify -p development -p desktop -p agents
```

Vendor opt-in adds persistent APT sources. Read [ownership and recovery](docs/design.md) first. Review any conflicts manually. There is no force option or automatic uninstall. Use [the migration checklist](docs/migration.md) for data and device testing.

## Candidate checks

Newer branches add [external provider checks](docs/compatible-tools.md),
[independent preferences and skills](docs/preferences.md) and a
[disconnect rehearsal](docs/reconnect.md). The [manual job proof](proof/dispatch/README.md)
uses disposable synthetic work only. These tools are separate from the
pinned installation procedure above.

## Development

System Python 3.12+ runs the source directly. The Pop 26 image ships 3.14. Use uv, ShellCheck and optionally Cargo for development.

```bash
make check
COSMIKASE_RENDER_TEST=1 COSMIKASE_TOOL_TEST=1 make check
make plugins-test
make vm-test ISO=/absolute/path/to/pop.iso
```

See [CLI](docs/cli-reference.md), [profiles](docs/configuration-reference.md), [integration testing](docs/testing.md), [keybindings](docs/keybindings.md), [troubleshooting](docs/troubleshooting.md) and the [implementation plan](docs/plan.md). The Rust launcher workspace is independent. The old theme collection and global menu remain available in Git history at `77c1cba`. Do not run those installers on a migrated home.
