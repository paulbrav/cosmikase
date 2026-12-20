# Cosmikase for Pop!_OS 26.04

Use an ordinary account on a fresh 64-bit Intel or AMD installation. The included
launcher uses the system Python. Before running it, verify the download with
`sha256sum -c SHA256SUMS` in the directory containing both release assets.
Stop if the archive fails verification.

## Set up your workstation

1. Keep a backup of any work you want to preserve. Read [Recovery](RECOVERY.md)
   before approving changes.
2. In this directory, run `./cosmikase setup` without sudo.
3. Choose **Minimal** or **Developer**, pick individual apps and preferences,
   then review the changes. Cancel if a path or package looks unfamiliar.
4. Confirm the installation. Downloads require Internet access. Only system
   package changes need sudo. Third-party repositories stay enabled for updates.
5. Sign out and back in. Return to this directory and run
   `./cosmikase verify --health` to check the selection and launch trusted
   version checks. Sign in to your chosen services separately.

You can preview the development tools offline with
`./cosmikase setup --dry-run -p development`. The preview does not change your
selection. To continue an interrupted setup, run `./cosmikase setup --resume`
and review the remaining work.

## Explicit profiles

For a scripted workflow, use the same profiles at each step. For example, start
with `./cosmikase plan -p development -p codex`. Review the plan before running
`./cosmikase install -p development -p codex`. Then run
`./cosmikase verify -p development -p codex`. You can read each profile in the
included `profiles` directory.
