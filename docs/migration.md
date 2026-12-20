# SSD cutover checklist

Use a separate, encrypted private runbook for identifiers and recovery keys. This installer never selects disks, restores secrets, starts a trading workload or enrolls accounts.

## Rehearse before shutdown

- [ ] Verify recovery factors, unlock credentials, device compatibility, independent encrypted backup and an actual restore from it. Verify the official ISO checksum and test an independent USB boot.
- [ ] Record the current user, numeric IDs, home path, boot mode, firmware settings, kernel parameters and hardware exceptions privately. Run inventory with output directed to private storage. Record system and user services, enabled timers, local wrappers and symlink targets separately. Decide what should come back.
- [ ] Preserve Git common directories, all linked worktrees, absolute paths, dirty files, stashes, submodules, ignored valuable files, local branches and untracked data. Record status, branch tips and worktree listings independently. Include earlier Cosmikase checkouts. Never rely on a fresh clone for this.
- [ ] Back up browser profiles and keyrings together, editor state, SSH and GPG material, agent settings, sessions, private tools, skills, cloud profiles, Snap and Flatpak data and irreplaceable research recordings. Record recovery steps in case keyrings or host-bound credentials do not transfer.
- [ ] Inventory Docker including Snap storage outside home, rootless Podman, volumes, bind mounts and Compose projects. Export consistent application-level backups and prove a restore. Record original database major versions. Avoid untested raw engine copies. Stop writers for a final backup. Verify checksums and omissions.
- [ ] Rehearse this checkout on a disposable guest. In a live desktop test suspend, external display and dock, actual webcam capture, audio, Wi-Fi, input and power. Exercise normal and narrow browser and editor tiles, maximize, restore, drag, stack and workspace switching.

## Install and verify the public baseline

- [ ] Shut down. Physically disconnect the old disk. Fit the new internal disk and identify it by model, serial and size. Stop on ambiguity. Use the verified USB installer, encryption and an independently stored unlock secret. Match the original user path and IDs. Confirm independent boot and password login before configuring biometrics.
- [ ] Verify the release checksum. Run `./cosmikase setup`, review your choices and install. After login run `./cosmikase verify --health`, then `./cosmikase setup --resume` to confirm a repeat needs no changes. Confirm new terminals find the intended tools and projects honor their runtime pins. Build a representative public project before importing private overlays. Keep older distribution compatibility builds in their own container or CI environment.
- [ ] Record the original disk identity before attaching the enclosure. Use read-only block and LUKS access. Check LVM identifiers and restrict activation to the intended old volume. For clean ext4 use a read-only mount without journal replay. If dirty, ambiguous or colliding, work on an independent clone. Never repair or rename the fallback disk.

## Restore privately

- [ ] Stage data and verify bytes, symlinks, hard links, owners, permissions, ACLs and extended attributes. Restore selectively. Keep OS files, desktop state, private settings and generated build outputs separate. Preserve all old work until comparison passes.
- [ ] Compare Git status, branches and worktrees before pruning anything. Test agent resumption in the original directories, selected profiles, authorized SSH, Git, cloud access and keyring unlock. Re-enroll networking deliberately. Avoid simultaneous duplicate identities.
- [ ] Restore container data into isolated projects. Verify actual content, connectivity, Compose and Buildx. Test Rust, Python and web builds. Re-enable reviewed jobs individually after dependencies and accounts are available.
- [ ] Keep the old drive unchanged for at least a month and through a verified independent backup. If rolling back, preserve post-cutover work first, power off, disconnect the new drive and refit the original internally. External USB boot is not assumed.
