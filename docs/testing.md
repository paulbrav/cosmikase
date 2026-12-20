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

See the [disconnect checklist](disconnect.md) before switching hosts.
The [manual dispatch proof](../proof/dispatch/README.md) and
[runtime comparison](../proof/isolation/README.md) are separate guest-only
experiments. Neither is invoked by workstation provisioning.

## Candidate evidence

On 20 December 2026 a fresh clone of `afaf7e1` passed both the offline plan
and the online base rehearsal (18/18). Another clean clone at `7d71d2a`
passed the offline check and the full online rehearsal with EXTENDED and
APPS enabled (55/55 ready on both installs and both verifies). Both used
the checksum-pinned generic build 9 above. The extended run started Codex,
Claude and agy from a new login shell, preserved a reviewed external agy
target and link, then refused an edited shell file and restored the previous
symlink without changing its target. Subsequent commits require their own
verification. This evidence covers software inside the guest only.
