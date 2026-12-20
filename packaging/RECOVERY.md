# Recovery

Keep your original backup and prior checkouts intact. A failed install can leave
some changes in place. Changing directories or unpacking another release does
not undo them. Setup keeps your selection and last step in
`~/.local/state/cosmikase/selection.json`. Keep this record private.

## Continue safely

- **File conflict** — Preserve the file or symlink and its target. Deselect the
  optional setting in `./cosmikase setup` to keep your version. Back up edits
  before deliberately moving any file.
- **Download or package failure** — Check the connection, free space and any
  running package updates. Wait for the package manager to finish. If a checksum
  or signature fails, stop and verify the source. Never bypass verification.
- **Interrupted setup** — Return to this extracted directory as the same user.
  Run `./cosmikase setup --resume` and review the fresh plan. If no selection
  was saved, restart [setup](README.md) and choose your options again.
- **Missing command** — Sign out and back in, then run `./cosmikase verify --health`.
  Check which executable your shell finds with `command -v NAME` and review any
  previous installation before changing it. A missing Node or Codex launcher
  can be restored offline if its underlying files still match.
- **Saved choices** — If setup cannot read its record, check file ownership and
  permissions. Only the owner should have read or write access. Keep a private
  backup before moving a damaged record. Use a fresh selection to start again.

## Undo selected changes

Keep new work and application data backed up. Restore only confirmed changes.

- For shell or desktop preferences, compare the target with the corresponding
  file under `assets`. Keep any edits. Restore the prior version from backup or
  remove only an unchanged file created by this installation.
- For APT, review `/var/log/apt/history.log`. Simulate any removal first with
  `apt-get --simulate remove PACKAGE`. Check dependencies and avoid removing
  shared keys or sources. System packages can start services or upgrade existing
  software. Use a tested system backup for a full rollback.
- For Flatpak, check the application ID and user scope with `flatpak list --user`.
  Remove only newly added apps. Preserve their data and shared remotes.
- For developer tools, keep unrelated toolchains, global packages, wrappers and
  project settings. Follow the tool provider's removal instructions and restore
  any previous copies from backup. Verify your projects in a fresh login.
