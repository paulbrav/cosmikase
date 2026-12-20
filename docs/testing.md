# Rehearsal

Run make check on a clean checkout. The offline tests stub mutable providers. Set COSMIKASE_RENDER_TEST=1 and COSMIKASE_TOOL_TEST=1 to also fetch verified artifacts, render actual dotfiles and exercise Node and npm and validate native Codex and Claude bundles in temporary homes. Rust checks use make plugins-test.

## Live guest

Obtain [System76's generic build 9](https://iso.pop-os.org/26.04/amd64/generic/9/pop-os_26.04_amd64_generic_9.iso) from the [build API](https://api.pop-os.org/builds/26.04/generic?arch=amd64). Compare the published SHA-256 to tests/vm.sh. Use Linux with KVM access, qemu-system-x86_64, xorriso and 8 GiB guest memory. The harness boots the verified live ISO, attaches only a Git archive of the current commit via firmware configuration, reads serial output and checks the success marker. Uncommitted changes are excluded.

```bash
make vm-test ISO=/absolute/path/to/pop.iso
ONLINE=1 make vm-test ISO=/absolute/path/to/pop.iso
ONLINE=1 EXTENDED=1 make vm-test ISO=/absolute/path/to/pop.iso
ONLINE=1 APPS=1 make vm-test ISO=/absolute/path/to/pop.iso
ONLINE=1 EXTENDED=1 APPS=1 make vm-test ISO=/absolute/path/to/pop.iso
```

Default mode is offline and checks platform, inventory, the base plan and the
full set of profiles. Online mode adds user-mode networking. The guest checks
that a previous shell symlink blocks installation, moves the fixture aside,
runs the selected plan, installs and verifies twice, and checks that the
second install preserved the shell file. It tests refusal on an edited file
and restores the original link, retaining the edits separately. This rehearses
file rollback only.

EXTENDED selects every profile except apps, including opt-in third-party APT
repositories, and exercises the actual runtime commands. APPS adds the
Flathub profile. Either flag uses 24 GiB guest memory to accommodate the
temporary overlay. The guest has no persistent drive. Poweroff discards the
changes. Do not run tests/smoke.sh directly with ONLINE enabled.

A successful boot cannot certify a physical laptop, desktop responsiveness, personal logins or restored app data. Test each selected optional profile and the graphical session separately before relying on them. Use the [migration checklist](migration.md).

## Reconnect and checkpoint recovery

The [two-host rehearsal](reconnect.md) separates the offline Git fixture from client-specific conversation handoff and recovery of an existing job.
