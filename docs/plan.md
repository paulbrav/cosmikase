# Pop!_OS 26 workstation rebuild plan

## Goal

Rebuild the shareable part of a development workstation from a clean Pop!_OS 26.04 amd64 account. Prove a useful desktop and development toolchain before restoring private state. Keep Pop in charge of drivers, updates, power policy, authentication and recovery.

## Delivery sequence

1. Start from the committed first-principles rewrite in an isolated worktree. Preserve the existing checkout, including private local edits. Retire the second installation path and the global forced theme apply.
2. Replace the YAML and hook protocol with one standard-library Python CLI, strict TOML and explicit package ownership. Use system Python with a Bash bootstrap. Use uv only for locked development checks. Keep the runtime directly executable from source.
3. Ship a small default with selectable development, desktop, container, research and other profiles. Expose plan, install, verify and inventory. Read actual state on every run. Stop on missing required work. Never remove undeclared software.
4. Isolate privileged APT operations. Use trusted archives or reviewed pinned artifacts. Use per-user Flatpaks. Keep chezmoi limited to small owned dotfiles. Refuse existing conflicting files. Never manage personal credentials or session state.
5. Preserve the Rust plugins as a separate opt-in workspace. Retain the historical guides as references. Replace stale CI, smoke tests and documentation. Include a disposable QEMU/KVM rehearsal and a private migration checklist with undo and recovery steps.
6. Prove parser rejection, plan purity, conflict refusal, repeated runs, retry, drift, provider failures and an isolated dotfile render. Check the 26.04 package set. Record what still requires a real Pop session.
7. Commit the candidate. Have independent agents review the same revision for safety, correctness and usability. Resolve findings, repeat verification and push the reviewed result to a new branch. Leave the default branch and installed machine alone.

## Acceptance

A plan needs no sudo, downloads or writes. A successful install must pass a fresh check of every selected item. Failed steps are visible and retryable. Changing a user preference cannot trigger a system installation. Unrelated files and private state survive. No SSD operations, service activation policy, account migration or host provisioning are part of this development run.
