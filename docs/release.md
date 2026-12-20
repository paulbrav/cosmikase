# Pop 26 releases

The [first-use guide](../README.md#first-use) and
[standalone bundle](https://github.com/paulbrav/cosmikase/releases/tag/pop26-v1.0.0)
use the same system Python CLI. Start with `./cosmikase setup`.
The tag pins the installer, manifests and reviewed user archives. APT packages,
Flatpaks and Rust stable can advance independently.

| Revision | Purpose |
| --- | --- |
| `main` | Pop 26 development and the default checkout |
| `pop26-v1.0.0` | Guided release for ordinary accounts on Pop!_OS 26.04 x86_64 |
| [Preview 1](https://github.com/paulbrav/cosmikase/releases/tag/pop26-preview.1) | Earlier bundle with implicit shell defaults and grouped application choices |
| [Pop 24 at 785d006](https://github.com/paulbrav/cosmikase/tree/785d006112c04eb16908772ff8448578f1323580) | Frozen legacy checkout for existing installations |

## Moving from the preview

Keep the previous directory and any symlink targets intact. Extract the new
release separately. Choose what you want to manage going forward. Desktop now
includes the terminal and font. Select `code`, `brave` and `cosmic` separately to
include those choices. Select `shell` only if you want the bundled shell defaults.
The old `agents` and `apps` groups still work. Existing chezmoi installations
are left alone. Managed Node can add in-home command links for a stock login.

## Build a release

Use a clean reviewed commit. Set `RELEASE` in `src/cosmikase/__init__.py` and
keep the project version, first-use links and archive name in sync. `make bundle` reads a fixed
list of Git blobs at HEAD. It writes the archive and SHA256SUMS under
`target/<release>`. Use `OUT=/new/path` for a separate build. It refuses to
replace a different archive. Do not publish inventories, local configuration,
machine logs, developer tests or unrelated historical guides.

Run [the checks](testing.md) against the archive. Rebuild from the final
commit and compare bytes before publishing. After upload, download both assets
from the tag and run the checksum and plan again.

## Rollback

Before installation, keep an independent backup and a private inventory.
Cancel before approval to leave the workstation unchanged. After applying,
check the [recovery guide](../packaging/RECOVERY.md) and
[provider ownership](design.md) before undoing changes. Switching versions
does not remove packages or undo APT transactions. Restore older links or
files only after checking their targets and preserving any newer work.
Do not run legacy installers over a Pop 26 home.
