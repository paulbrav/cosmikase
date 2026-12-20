# Troubleshooting

| Symptom | Next step |
| --- | --- |
| Pop is updating packages | Let the other operation finish. Press **r** to recheck setup. Leave the lock files in place. |
| Unfinished package work | Review `dpkg --audit` and complete any OS repairs before retrying. |
| Existing aliases, links or tiling settings | Press **e** and deselect `shell` or `cosmic` to keep your settings. Preserve existing symlink targets and edits. |
| Unexpected command provider | Check `type -a NAME` in a fresh login. Review the installation before choosing [external approvals](compatible-tools.md) or editing the selection. |
| Download interruption | Restore connectivity, then run `./cosmikase setup --resume`. Re-enter any external approvals. The new plan shows which items remain. |
| Checksum or signature failure | Stop and check the provider and source revision. Never bypass a failed integrity check. |
| Missing package | Check the release, enabled sources and `apt-cache policy PACKAGE`. Review the vendor key and APT definitions independently. |
| Missing command after setup | Sign out and back in. Confirm your login adds `~/.local/bin` to PATH. A custom shell can set this itself. Run `./cosmikase verify --health` again. |
| Unexpected Rust toolchain | Inspect the selected default and any project override. A pre-existing Rust toolchain needs a manual launch check after review. Do not delete an unrelated `~/.rustup`. |
| Missing or unreadable saved state | The record is `~/.local/state/cosmikase/selection.json`. Check ownership, mode 0600 and parent directories. Preserve a private backup of a damaged record. A fresh setup can recreate a selection after review. |
| Need to undo an installation | Follow [recovery](../packaging/RECOVERY.md) and check [provider ownership](design.md). Switching Git branches does not uninstall packages. |

An uncatchable shutdown can leave temporary directories under `~/.nvm/versions`
or `~/.cosmikase-rust-*`. Cosmikase leaves abandoned directories alone. Confirm
their contents and ownership before deciding what to keep. Never remove a runtime
or personal file just to clear a conflict.
