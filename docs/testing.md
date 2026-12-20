# Rehearsal

Run make check on a clean checkout. The offline tests stub mutable providers. Set COSMIKASE_RENDER_TEST=1 and COSMIKASE_TOOL_TEST=1 to also fetch verified artifacts, render actual dotfiles and exercise Node and npm in temporary homes. Rust checks use make plugins-test.

## Live guest

Obtain [System76's generic build 9](https://iso.pop-os.org/26.04/amd64/generic/9/pop-os_26.04_amd64_generic_9.iso) from the [build API](https://api.pop-os.org/builds/26.04/generic?arch=amd64). Compare the published SHA-256 to tests/vm.sh. Use Linux with KVM access, qemu-system-x86_64, xorriso and 8 GiB guest memory. The harness boots the verified live ISO, attaches only a Git archive of the current commit via firmware configuration, reads serial output and checks the success marker. Uncommitted changes are excluded.

```bash
make vm-test ISO=/absolute/path/to/pop.iso
ONLINE=1 make vm-test ISO=/absolute/path/to/pop.iso
```

Default mode is offline and checks platform, inventory, every profile plan and dry-run. Online mode adds user-mode networking, installs the base inside the guest, verifies, repeats and tests refusal to overwrite an edited file. The guest has no persistent drive. Poweroff discards the changes. Do not run tests/smoke.sh directly with ONLINE enabled.

A successful boot cannot certify a physical laptop, desktop responsiveness, personal logins or restored app data. Test each selected optional profile and the graphical session separately before relying on them. Use the [migration checklist](migration.md).
