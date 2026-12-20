# Cosmikase commands

Run the launcher from the extracted release or current Pop 26 checkout as
an ordinary user. `./cosmikase --version` prints the recipe release.

## Guided installation

```bash
./cosmikase setup
```

1. Start with Minimal or Developer. On later runs you can reuse your previous
   choices. Toggle any number of individual options by number or name.
2. Press Enter with a blank line to inspect the planned system packages,
   user tools, optional files, app sources, current installations and conflicts.
   Press **e** to edit, **r** to recheck a blocker or **q** to cancel.
3. Approve with **i**. New persistent vendor repositories require a second
   decision. Enter your sudo password when requested. Review any extra
   dependencies, upgrades and disk requirements when APT asks to continue.
   Wait for the verification report before closing the terminal.
4. Start a new login and run `./cosmikase verify --health` in this directory.
   Keep service enrollment and account sign-in separate.

| Command | Behavior |
| --- | --- |
| `./cosmikase profiles` | List individual options. Minimal is implicit. |
| `./cosmikase setup -p development -p codex` | Start at review with these choices. You can still edit. |
| `./cosmikase setup --dry-run -p base` | Show the read-only selection and local preflight. No network check, changes or saved state. |
| `./cosmikase setup --resume` | Read the last selection, inspect the current machine and review the remaining work. |
| `./cosmikase setup --resume --dry-run` | Inspect the last selection without changes. |
| `./cosmikase setup --yes -p development` | Accept this explicit selection without Cosmikase prompts. System packages may still prompt. |
| `./cosmikase verify` | Check the saved selection. On first use without a selection it checks only base. |
| `./cosmikase verify -p base` | Check only the seven base packages, regardless of the saved selection. |

The preflight checks the target, normal user, writable destinations, starting
disk space and package manager health when packages are missing. After approval,
it checks network reachability for the selected downloads. The space values are
minimums to start. Package dependencies, shared runtimes and updates may need
more. A connection check cannot guarantee a download will finish.

`--yes` requires `-p NAME` or `--resume`. New vendor APT packages still require
`--allow-vendor-repos`. Vendor permission is never carried over from a past run.
A changed release requires another review before unattended resume.

## Saved selection

Setup and `install` with explicit profiles write a private mode-0600 record at
`~/.local/state/cosmikase/selection.json`. It contains the recipe version, selected
profiles, names of externally approved tools, planned additions and current step.
The last step helps diagnose a failure. Every run inspects the selected resources
again. The record is neither a full inventory nor proof that an item is safe to
remove. A fresh selection replaces the previous one after approval.

Supply `--external-tools FILE` for [reviewed external tools](compatible-tools.md).
The approval file, its path, and its contents are never copied into the record.
Pass the file again for resume and verification. A missing approval for an
externally managed tool blocks its reuse. Select a fresh configuration explicitly
to change providers after reviewing your existing installation.

## Scripts and diagnostics

- `./cosmikase plan [-p NAME ...] [--json]` compares the selected resources with
  local state. It uses base when no profile is specified. It works on other
  systems for inspection and reports the supported flag separately.
- `./cosmikase install [-p NAME ...] [--allow-vendor-repos]` applies missing
  entries and verifies the result. Review a plan with identical flags before
  using this lower-level command. A bare install targets base and does not
  change the saved selection. `install --dry-run` is equivalent to plan.
  The checkout-only `install.sh` wrapper forwards to install.
- `./cosmikase verify [-p NAME ...] [--health] [--json]` observes selected resource
  state. Explicit profiles override the saved choices for this check only.
  `--health` adds trusted version checks in the current login. A different
  shell alias or function may still take precedence in an interactive session.
  Check with `type -a NAME`. Graphical launches and running services are manual.
- `./cosmikase agent-check [--desktop chatgpt] [--desktop antigravity] [--json]`
  checks all three agent CLIs plus optional desktop entries. For one agent use
  `verify --health -p codex` or another individual name. See [agent checks](agents.md).
- `./cosmikase inventory` prints private JSON with the platform, package versions,
  Flatpak IDs and Snap names. Store it outside Git in private storage.

Plan, install, verify and agent-check also accept `--external-tools FILE`.
Plan and verify JSON include `supported`, `profiles` and `resources`. Health checks
add a `health` object. The resource states `managed` and `external` count as ready.
Only `missing` resources can be installed. A `conflict` needs a decision.

## Exit status

| Code | Meaning |
| --- | --- |
| 0 | Successful operation or a conflict-free plan. A plan can still list missing resources. |
| 1 | Plan conflict, blocked setup preview, incomplete verification, unsupported verification target or failed health check. |
| 2 | Usage error, unsupported install, unapproved provider, installation blocker or provider failure. |
| 130 | Cancellation, end of interactive input or keyboard interrupt. |

Return to the [quick start](../README.md#first-use) or [troubleshooting](troubleshooting.md).
