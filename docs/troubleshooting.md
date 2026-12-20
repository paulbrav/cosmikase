# Troubleshooting

- **Conflict**. Preserve the named file, directory or symlink and inspect it privately. A different executable or alias can be intentional. Do not run forced chezmoi apply. Follow [recovery](design.md).
- **Missing package**. Check target release, enabled sources, networking and apt-cache policy. Re-run after correcting the declaration or source. Check third-party signing keys independently.
- **Interrupted Rust setup**. A pre-existing ~/.rustup without a default is a conflict. Check for symlinks and back up existing settings and toolchains before doing anything. For a trusted, ordinary installation, inspect `/usr/bin/rustup show` outside a project. If you want stable and the connection is restored, run `/usr/bin/rustup default stable` as your user. Check `rustc --version` and rerun `./cosmikase verify -p development`. Restore your saved default if needed. Do not follow or replace an unfamiliar link.
- **Missing command**. Start a fresh interactive Bash shell and use command -v. Check that the stock Bash configuration sources .bash_aliases. Verify that local wrappers or project environment managers are not taking precedence.
- **Guest failure**. Check for a matching ISO checksum and access to /dev/kvm. Review serial output. A guest plan is not a physical device test. Keep the original disk independent until the acceptance checklist passes.
