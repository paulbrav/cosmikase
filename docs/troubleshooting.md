# Troubleshooting

- **Conflict**. Preserve the named file, directory or symlink and inspect it privately. A different executable or alias can be intentional. Do not run forced chezmoi apply. Follow [recovery](design.md).
- **Missing package**. Check target release, enabled sources, networking and apt-cache policy. Re-run after correcting the declaration or source. Check third-party signing keys independently.
- **Missing command**. Start a fresh interactive Bash shell and use command -v. Check that the stock Bash configuration sources .bash_aliases. Verify that local wrappers or project environment managers are not taking precedence.
- **Guest failure**. Check for a matching ISO checksum and access to /dev/kvm. Review serial output. A guest plan is not a physical device test. Keep the original disk independent until the acceptance checklist passes.
