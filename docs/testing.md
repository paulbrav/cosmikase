# Test a Pop 26 release

Use a clean checkout at the revision you want to ship. Run all privileged
work in a disposable guest. Do not test by installing on your workstation.

## Source and archive

```bash
make check
COSMIKASE_TOOL_TEST=1 make check
make plugins-test
make bundle
```

Run the Python checks on 3.12 and 3.14. The default suite simulates mutable
providers. The opt-in suite downloads reviewed inputs into temporary homes and
checks real Node, npm, uv, uvx and agent commands. The optional Rust plugins
have a separate test suite. The release builder reads committed files at HEAD.
Use a new `OUT` directory after changing the payload without changing its name.

The archive test unpacks the exact tarball in a path with spaces, checks its
checksum, contents, executable modes, local guide links and version, then
exercises the launcher in an empty home. A second fixture checks byte stability,
rejection of unexpected symlinks and exclusion of uncommitted files.

## Live image

Use [System76 generic build 9](https://iso.pop-os.org/26.04/amd64/generic/9/pop-os_26.04_amd64_generic_9.iso).
The [boot harness](../tests/vm.sh) verifies the pinned SHA-256 before boot.
It requires Linux, KVM, qemu-system-x86_64 and xorriso. Ordinary checks need
8 GiB of guest memory. Extended and app checks use 24 GiB for the temporary
overlay. The guest has no writable disk or host shares.

```bash
make vm-test ISO=/absolute/path/to/pop.iso
ONLINE=1 make vm-test ISO=/absolute/path/to/pop.iso
ONLINE=1 EXTENDED=1 APPS=1 make vm-test ISO=/absolute/path/to/pop.iso
```

To test a prebuilt download, set `BUNDLE=/absolute/path/to/cosmikase-pop26-v1.0.0.tar.gz`
and put its one-entry SHA256SUMS beside it. The default builds a temporary
bundle from HEAD. Run the harness from an unchanged checkout throughout each test.

- Offline checks include platform, inventory, individual choices and the base
  setup preview. The virtual NIC is disconnected.
- Online adds user-mode networking. The ordinary guest account verifies the
  checksum, unpacks the release, tests a previous alias symlink, approves the
  selection and repeats it with `setup --resume`. A plain verify must match
  the exact reviewed profiles and resources.
- EXTENDED exercises developer tools, the desktop, preferences, all three
  vendor sources, both container options, research tools and all three agents.
  APPS includes the per-user Flathub applications. The full run builds an
  offline Cargo project and checks its output from Node. It also verifies a
  reviewed external agent, preserves custom edits, restores the original
  symlink and retests the developer tools in a fresh login.

Both the exit code and the final `COSMIKASE_GUEST_PASSED` marker must indicate
success. A live guest cannot prove that changes survive a reboot.

## Persistent release rehearsal

Use a fresh Pop 26 installation on a new virtual disk without host drives
attached. Shut down, remove the installer media and preserve a clean VM
snapshot. Use an ordinary synthetic account for every trial.

1. Follow the [download instructions](../README.md#first-use), including the
   checksum. Place a harmless custom alias in `~/.bash_aliases`. Capture its
   digest and file identity. No credentials or personal data are needed.
2. Choose Developer plus Codex. Cancel at review and check that no selection
   was written. If Pop is updating packages, wait and use the recheck option.
3. Approve setup. Interrupt the user-level Node download after APT finishes.
   Check that the recorded step is `tools/node` and bare verify reports the
   remaining resources. Resume. Confirm that completed steps were reused.
4. Reboot the installed guest with no network or installation media. Log in
   again normally. Run `./cosmikase verify --health`. Exercise a small offline
   Cargo project, a Node script and a Python command. Confirm the custom alias.
5. Run `./cosmikase setup --resume --yes` again offline. Compare the complete
   verification JSON, selected files, links, timestamps and package database.
   Expect zero additions.
6. In another snapshot, test refusing a conflicting shell choice, detecting a
   truncated tool and restoring an absent launcher from an intact managed
   payload. Check Minimal with an existing alias file.

Keep raw guest logs private. Record the release digest, platform, selected
resources, observed outcomes and remaining limitations. Desktop sign-ins,
physical devices and private recovery have a separate [checklist](migration.md).

## Independent experiments

[Reconnect](reconnect.md), [disconnect](disconnect.md),
[manual dispatch](../proof/dispatch/README.md) and
[isolation](../proof/isolation/README.md) stay outside installer acceptance.
