# CLI

- `./cosmikase plan [-p NAME ...] [--json]` compares the selected declarations to local state. It does not fetch candidates. It works before chezmoi is installed.
- `./cosmikase install [-p NAME ...] [--allow-vendor-repos]` installs missing items, stops on failure, and verifies again. Only Pop!_OS 26.04 x86_64 ordinary accounts can install. Run the checked-out program directly. Do not prefix it with sudo.
- `./install.sh` is a compatibility entry point for install. Its `--dry-run` is plan.
- `./cosmikase verify [-p NAME ...] [--json]` requires a supported host and complete selected state. It does not launch applications or log in to services.
- `./cosmikase inventory` emits JSON with platform, native package versions, Flatpak IDs and versions, and Snap names. Save it privately outside Git with a restrictive umask. It does not inspect credentials, project contents or shell history.
- `./cosmikase agent-check [--external-tools FILE] [--desktop chatgpt] [--desktop antigravity] [--json]` verifies the three CLIs from the current login and selected desktop launchers. See [agent checks](agents.md) for manual channels, status and recovery.

Plan returns 0 for a valid conflict-free plan including missing items, and 1 if there are conflicts. Verify returns 1 for incomplete state or unsupported systems. An unsuccessful final observation returns 1. Usage, installation guard and provider errors return 2. Interrupt returns 130. No failure writes a success stamp.
