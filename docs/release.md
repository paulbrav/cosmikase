# Pop!_OS 26.04 installation decision

The supported path for a clean amd64 account is the Python redesign at
[`e64d91f123471a2f7c41a753f119d15357f721b7`](https://github.com/paulbrav/cosmikase/tree/e64d91f123471a2f7c41a753f119d15357f721b7).
Use the [pinned checkout commands](../README.md#first-use). Select
`./cosmikase plan`, review its output, then run `./cosmikase install` and
`./cosmikase verify` with the same profiles. The pin covers the recipe.
Distribution package versions can advance.

| Revision | Entry point and ownership | Decision |
| --- | --- | --- |
| `master` at [`785d006`](https://github.com/paulbrav/cosmikase/tree/785d006112c04eb16908772ff8448578f1323580) | Pop 24, Make, Ansible and global chezmoi operations | Keep the old checkout intact for existing users. Exclude from the Pop 26 procedure. |
| `remake/first-principles` at [`77c1cba`](https://github.com/paulbrav/cosmikase/tree/77c1cbae55d62044fa30e69b990aeb7128ffc069) | Pop 24, chezmoi hooks for packages and preferences | Historical reference. Preserve linked files. |
| `codex/cosmikase-pop26` at `e64d91f` | Pop 26, system Python, strict TOML and named file targets | Reviewed baseline. The old `install.sh` name forwards to the same CLI for compatibility. |

The [baseline CI run](https://github.com/paulbrav/cosmikase/actions/runs/50569758759)
passed. A diskless Pop 26.04 generic build 9 rehearsal verified 54 selected
resources, repeated installation and preserved an edited shell file after
refusing an overwrite. Hardware, personal recovery and graphical workflows
require separate [migration checks](migration.md).

New commits remain candidates until reviewed. Run [the rehearsal](testing.md)
from a fresh checkout of the exact candidate, record the SHA, selected profiles,
results and rollback check, then review a pin update separately. Changing the
default branch or replacing a previous installation requires a release decision.

## Rollback

1. Before applying, keep the previous checkout, worktrees and symlink targets
   at their original locations. Record the old revision and package inventory
   privately. Preserve local edits and an independent backup. Stop on a link
   or file conflict and inspect it privately.
2. After a preview only, return to the previous checkout. No rollback command
   is necessary. For a diskless rehearsal, shut down the guest.
3. After an installation, preserve new edits first. Restore any deliberately
   moved files or links from the backup after checking their destinations.
   Review the APT history and follow [provider recovery](design.md) for
   newly added packages, user tools and vendor sources. Switching branches
   does not undo system changes. Never run a legacy installer over the new home.
4. Start a fresh shell and verify the original symlink targets, local edits and
   tool versions. If the previous state cannot be established, stop and recover
   from the verified fallback.
