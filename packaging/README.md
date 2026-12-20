# Cosmikase for Pop!_OS 26.04

Set up an existing 64-bit Intel or AMD installation from an ordinary account.
Cosmikase uses the system Python. Keep your backups and existing checkouts intact.

## First use

1. Check the download with `sha256sum -c SHA256SUMS` in the folder containing
   the two release files. Stop if the check fails.
2. Extract the archive into a new folder. Open a terminal inside the extracted
   directory containing this README, the [recovery guide](RECOVERY.md) and `cosmikase`.
3. Run **`./cosmikase setup`** without sudo. Pick **1** for Minimal or **2** for
   Developer. Type numbers or names such as `code codex` to toggle options.
   Press Enter on a blank line to review your choices.
4. Read the changes. Press **e** to edit, **q** to cancel or **i** to install.
   If Pop is updating packages, wait and press **r** to recheck. Installation
   requires Internet access for downloads. Only system package operations ask
   for sudo. Check any additional dependencies, upgrades and disk usage when
   APT asks to continue. Third-party repositories need separate approval and
   remain enabled.
5. Sign out and back in. Return to this folder and run **`./cosmikase verify --health`**.
   This checks the selected resources and starts trusted command-line tools for
   version checks. Open desktop apps and check services and sign-ins yourself.

## Resume or customize

Use `./cosmikase setup --resume` to review unfinished work. A retry checks the
machine again and leaves completed items in place. Changing your selection never
removes software. If you used a reviewed external tools file, supply it again
with `--external-tools FILE`.

Use `./cosmikase profiles` to see individual choices. To preview a selection
offline without saving anything, run `./cosmikase setup --dry-run -p development -p codex`.
The desktop and shell options are independent. Leave them off to keep your settings.
