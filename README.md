# Cosmikase

Rebuild the public part of a Pop!_OS 26.04 x86_64 workstation, then prove what is present. A normal account runs the program. Only APT and signed repository setup request sudo.

## First use

On a clean account, install Git from the OS if needed. Check out the redesign explicitly while the default branch is still on the old installer.

```bash
git clone --branch codex/cosmikase-pop26 https://github.com/paulbrav/cosmikase.git
cd cosmikase
git rev-parse HEAD
./cosmikase plan
./cosmikase install
./cosmikase verify
```

Review the commit and plan before installing. For a repeatable rehearsal, record the commit and check it out detached on the next machine. Start a new interactive Bash shell after installation. The stock shell loads the managed `~/.bash_aliases`. Keep personal additions in `~/.bash_aliases.local`.

## Choose the workstation

Every selection includes base. Repeat the same flags for plan, install and verify. No selection is remembered between runs. The base leaves browsers, developer runtimes and third-party repositories alone.

| Profile | Scope |
|---|---|
| base | Git, gh, SSH client, rsync, shell tools, tmux, Starship, pinned chezmoi and Bash aliases |
| development | Native build tools, just, sccache, rustup, Rust stable on first setup, uv, nvm and Node |
| desktop | cosmic-term, JetBrains Mono, Brave and VS Code from vendor channels, COSMIC autotiling and active hint |
| agents | Pinned Codex and Claude Code CLI packages plus Node. No sign-in or account import |
| network | Tailscale vendor package. Enrollment is private |
| containers | Docker engine, Compose v2 and Buildx. Review daemon startup before opting in |
| podman | Podman and uidmap, independent from Docker |
| research | SQLite, benchmarking, debugging, media tools |
| apps | Flatpak and selected Flathub applications |

```bash
./cosmikase plan -p development -p desktop -p agents
./cosmikase install -p development -p desktop -p agents --allow-vendor-repos
./cosmikase verify -p development -p desktop -p agents
```

Vendor opt-in adds persistent APT sources. Read [ownership and recovery](docs/design.md) first. Review any conflicts manually. There is no force option or automatic uninstall. Use [the migration checklist](docs/migration.md) for data and device testing.

## Development

System Python 3.12+ runs the source directly. The Pop 26 image ships 3.14. Use uv, ShellCheck and optionally Cargo for development.

```bash
make check
COSMIKASE_RENDER_TEST=1 COSMIKASE_TOOL_TEST=1 make check
make plugins-test
make vm-test ISO=/absolute/path/to/pop.iso
```

See [CLI](docs/cli-reference.md), [profiles](docs/configuration-reference.md), [integration testing](docs/testing.md), [keybindings](docs/keybindings.md), [troubleshooting](docs/troubleshooting.md) and the [implementation plan](docs/plan.md). The Rust launcher workspace is independent. The old theme collection and global menu remain available in Git history at `77c1cba`. Do not run those installers on a migrated home.
