# Profiles

Every choice includes [base](../profiles/base.toml). Run `./cosmikase profiles`
for the terminal list. In scripted commands, repeat `-p NAME` for each choice.

| Name | What it adds |
| --- | --- |
| `base` | Certificates, curl, git, jq, rsync, unzip and SSH client |
| `development` | Native builds, Git LFS, GitHub CLI, search and debugging utilities, tmux, clipboard tools, Rust, uv and Node.js with npm |
| `desktop` | COSMIC Terminal and JetBrains Mono |
| `shell` | Starship, zoxide, fzf and the optional Bash aliases file |
| `cosmic` | COSMIC window tiling and active hint files |
| `code` | VS Code from Microsoft APT |
| `brave` | Brave browser from Brave APT |
| `network` | Tailscale from its vendor APT source. Enrollment is manual. |
| `codex`, `claude`, `agy` | Individual agent CLIs. `agents` selects all three. |
| `containers` | Docker, Compose and Buildx. Package installation may start a daemon. |
| `podman` | Podman and uidmap, independent of Docker |
| `research` | SQLite, hyperfine, gdb, strace, valgrind and ffmpeg |
| `signal`, `obsidian`, `onlyoffice` | Individual Flathub applications. `apps` selects all three. |

Selecting a group and one of its members includes that member only once.
Choosing a smaller set later leaves every other resource in place.

## Maintainers

Each file in [profiles](../profiles) contains nonempty TOML lists. Names start
with a lowercase letter and contain only lowercase letters, digits or hyphens.
Duplicate declarations and unknown keys are errors. The `agents` and `apps`
aliases expand before loading the individual files.

```toml
apt = ["tealdeer", "7zip"]
flatpak = ["org.gimp.GIMP"]
```

| Field | Valid values |
| --- | --- |
| apt | Native package names excluding vendor names and APT operation syntax |
| vendor | brave-browser, code, tailscale |
| flatpak | Application IDs without flags or branch selectors |
| tools | uv, node, rust, codex, claude, agy |
| files | shell, tiling, hint |

Flatpak IDs add flatpak automatically. Rust requires rustup. The three file
choices use literal assets with exclusive publication. Arbitrary commands,
URLs, environment interpolation and local overrides are excluded. When adding
a profile, update the menu, archive allowlist and guest smoke test together.
