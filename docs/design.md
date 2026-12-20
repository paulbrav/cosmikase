# Ownership and recovery

The distribution owns the desktop, login, drivers, firmware, power policy, upgrades and recovery. System Python loads TOML once and builds an ordered set of named resources. The same observations drive plan, install and verify. There is no success cache. A failed transaction can leave completed items behind. Rerunning observes the machine again. A resource removed from a profile is left alone.

## System scope

APT owns archive packages. Only missing packages are requested. Refresh errors stop the run. Both simulation and installation use --no-remove. APT can still install dependencies, upgrade packages, start services and run package maintainer scripts. Normal APT logs record the transaction. No distribution upgrade, automatic cleanup, PAM editing, group enrollment or global timer setup is requested by the driver.

At the end of the APT phase the installer runs sudo -k to expire cached authorization before user tools run. This may also end a previous sudo session in the same terminal.

The desktop and network profiles require explicit vendor opt-in to provision missing resources. Review src/cosmikase/apt.py for the exact key URLs and SHA-256 pins. Keys are scoped to individual deb822 sources via Signed-By. An existing installation can satisfy the selection through [a verified external channel](compatible-tools.md). Unverified or overlapping sources are conflicts. Check for preexisting vendor channels on non-fresh systems. Third-party packages have system privileges. Review the repository and trust its signing authority before selecting it. Signatures authenticate packages, but channels still advance. When keys rotate, independently check the published fingerprint and review the changed checksum. Do not work around a mismatch by disabling authentication.

Undo by comparing /var/log/apt/history.log with the prior inventory, simulating removal of only newly added packages and reviewing reverse dependencies. Preserve databases and application data first. Remove only the matching cosmikase-<package>.sources in /etc/apt/sources.list.d and corresponding cosmikase-<package> key in /etc/apt/keyrings after the package no longer needs updates. Refresh indexes and check apt-cache policy. Never delete a shared signing key. Restore an independent image to reverse a system upgrade reliably.

## User scope

Flatpaks use a per-user Flathub remote for new installs. A single existing user or system copy from a Flathub remote with the expected URL and signature checks enabled satisfies the profile. A different origin, disabled remote or ambiguous duplicate is a conflict. Verify with flatpak list --app. Uninstall only newly installed IDs in the corresponding scope and retain data. Keep an existing remote if other applications rely on it.

Only three checked-in files are eligible for publication. A pinned chezmoi renders selected source files in a temporary home. Scripts, external user config and persistent state are outside the operation. The driver compares bytes before using exclusive hard links to publish fresh files. A different existing destination or symlink is a conflict. No automatic replacement, global apply, cleanup or reset. A conflict may be legitimate. Review the diff locally, make a private backup, and move the old path aside only if you choose the new version. To undo, restore the old file or remove only the unchanged generated copy. Restart the shell or sign back in, then verify the behavior. Change themes through COSMIC itself.

User archives are HTTPS downloads with pinned SHA-256 checks. chezmoi, uv and uvx live under ~/.local/bin. nvm.sh, a pinned Node tree and a default alias live under ~/.nvm. Codex and Claude use checksum-pinned native Linux archives directly, avoiding npm lifecycle scripts and global writes. Codex helpers are checked against codex-files.json under a dedicated versioned tree in ~/.local/share/cosmikase. The node.bash hook in that directory is present only with managed Node. Rustup is an archive package, with a per-user default toolchain. Individual projects still own their compiler and package locks.

Use [explicit external approvals](compatible-tools.md) to keep a compatible CLI or nvm installation under its provider. For an intentional managed version change, back up and move aside only conflicting files after checking other users of that runtime. Keep unrelated nvm versions, Rust toolchains and global packages. Prefer the appropriate native uninstall command, then restore saved files and verify from a fresh login. A new profile version must never remove an existing tool silently.

## Boundaries

No private overlay belongs in this repository. Public configuration knows nothing about account tokens, SSH destinations, browser profiles, proxy endpoints, local MCP state or login secrets. Keep that material and any migration inventory encrypted outside the checkout. Use a disposable guest for the public build. A green resource check is only one part of migration acceptance.

## Independently versioned preferences

Run the [optional dotfiles and skills command](preferences.md) separately.
Workstation profiles never invoke it. Personal settings, private shell includes
and reusable skills can change without a package transaction.
