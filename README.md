# Cosmikase

Set up a **Pop!_OS 26.04 x86_64** workstation after your first login. Choose the
tools you want, review the changes and pick up where you left off if a download
stops. Cosmikase runs as your normal user with the Python shipped by Pop.

## First use

Download **cosmikase-pop26-v1.0.0.tar.gz** and **SHA256SUMS** from the
[Pop 26 release](https://github.com/paulbrav/cosmikase/releases/tag/pop26-v1.0.0)
into an empty directory. Open a terminal there and run

```bash
sha256sum -c SHA256SUMS &&
tar -xzf cosmikase-pop26-v1.0.0.tar.gz &&
cd cosmikase-pop26-v1.0.0 &&
./cosmikase setup
```

If you already have a fresh Pop 26 checkout, run **`./cosmikase setup`** in it.
Keep previous checkouts and their symlinks in place. Read the
[recovery guide](packaging/RECOVERY.md) before installing on a machine you use.

| Starting point | Included |
| --- | --- |
| **1 · Minimal** | Git, SSH client, curl, certificates, jq, rsync and unzip |
| **2 · Developer** | Minimal plus Rust, uv for Python, Node.js, npm, native build tools and command-line utilities |

Toggle options by name or number. For example, enter `code codex` to add
VS Code and Codex. Press Enter on an empty line to review, then **i** to install,
**e** to edit or **q** to cancel. If Pop is updating packages, wait and press **r**
to recheck. You can select browsers, editors, agents, container engines, apps,
shell changes and COSMIC preferences independently.

Review runs offline. After you approve, Cosmikase checks connectivity and asks for
sudo only for system package changes. New third-party APT sources need separate
approval. It leaves existing personal files alone and stops on selected conflicts.

## After setup

Sign out and back in, return to this folder and run **`./cosmikase verify --health`**.
It checks the selection and tests trusted commands in the new login. Open the
desktop apps you chose and sign in separately. A reboot is needed if Pop requests it.

| Task | Command |
| --- | --- |
| Review unfinished work or repeat a setup | `./cosmikase setup --resume` |
| See all choices | `./cosmikase profiles` |
| Preview Developer with only Codex | `./cosmikase setup --dry-run -p development -p codex` |
| Recheck saved resources without launching tools | `./cosmikase verify` |

Setup saves your choices privately. It checks the actual installation on every
run. Deselecting an option leaves its software and settings untouched.
[See troubleshooting](docs/troubleshooting.md) for interrupted installs and
[existing tools](docs/compatible-tools.md) for reviewed external providers.

## Reference

[Commands](docs/cli-reference.md) · [Profiles](docs/configuration-reference.md) ·
[Ownership](docs/design.md) · [Release and rollback](docs/release.md) ·
[Testing](docs/testing.md) · [Physical migration](docs/migration.md)

Cosmikase configures an installed OS. You remain in control of disks, backups,
account enrollment and private data. The [Pop 24 installer](https://github.com/paulbrav/cosmikase/tree/785d006112c04eb16908772ff8448578f1323580)
is archived for existing checkouts. Keep it separate from Pop 26.
