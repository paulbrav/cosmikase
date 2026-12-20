# Independent dotfiles and skills

Use this optional command as the ordinary account after provisioning.
It selects one resource from a reviewed **local Git commit**. It never calls
the workstation installer, fetches a repository, runs selected code, or needs
sudo. Skills and shell code can change agent or shell behavior once loaded.
Review both the source and its origin before use. A commit ID pins bytes and
does not establish trust.

## Ownership

| File or directory | Writer |
| --- | --- |
| `~/.profile`, `~/.bashrc`, personal shell files | User, starting with distribution defaults |
| `~/.bash_aliases` | Base profile via its limited chezmoi render. Existing edits remain a conflict |
| `~/.local/share/cosmikase/node.bash` | Development profile for managed Node |
| `~/.bash_aliases.local` and private includes | User. This is where local overrides take precedence |
| `~/.local/share/cosmikase/preferences/dotfiles/current` | Preferences command, selected dotfiles revision |
| `~/.config/cosmic/com.system76.CosmicComp/v1/{active_hint,autotile}` | Desktop profile seeds missing defaults. After user changes, COSMIC owns preferences and the installer reports drift without overwriting |
| All other COSMIC preferences, themes and shortcuts | COSMIC |
| `~/.agents/skills/NAME` | Preferences command only for a selected, previously unowned name |
| `~/.claude/skills/NAME`, `~/.codex/skills/NAME` | Optional links to the canonical skill. Existing compatible links stay user-owned |
| Other skills and provider directories | Existing provider or user |
| `AGENTS.md`, `CLAUDE.md` | Each project in its own repository |

## Select two independent revisions

Prepare private checkouts outside this repository. The dotfiles checkout
contains `dotfiles/aliases.bash`. A separate skills checkout contains
`skills/sample/SKILL.md` and any resources belonging to that skill. Use
lowercase letters, digits and hyphens in skill names. The whole selected
subtree is copied. Keep credentials, private includes, overrides, histories
and host-specific data elsewhere. Symlinks, submodules, hidden names and
project instruction files are refused. Uncommitted files are ignored.

From this repository, set `DOTS` and `SKILLS` to the local checkout roots.
Set `DOTS_REV` and `SKILL_REV` to reviewed, full lowercase commit IDs.
Record those pins privately before an update. Use system Python 3.12+ and Git.

```bash
python3 -IB src/preferences.py plan dotfiles --source "$DOTS" --revision "$DOTS_REV"
python3 -IB src/preferences.py activate dotfiles --source "$DOTS" --revision "$DOTS_REV"
python3 -IB src/preferences.py verify dotfiles --revision "$DOTS_REV"
```

To enable the shared aliases, review and add this once in your
`~/.bash_aliases.local` before any private overrides. Leave existing lines intact.
Open a new shell to check the result. A custom shell setup can use the same
include in its own user-managed file.

```bash
if [[ -f "$HOME/.local/share/cosmikase/preferences/dotfiles/current/aliases.bash" ]]; then
    source "$HOME/.local/share/cosmikase/preferences/dotfiles/current/aliases.bash"
fi
```

Select a skill separately. Use `--provider claude` or `--provider codex` only
for clients that need a separate link. Omit that option when the client
already reads `~/.agents/skills`. A provider directory linked directly to
the canonical directory stays intact.

```bash
python3 -IB src/preferences.py plan skills/sample --source "$SKILLS" --revision "$SKILL_REV" --provider claude
python3 -IB src/preferences.py activate skills/sample --source "$SKILLS" --revision "$SKILL_REV" --provider claude
python3 -IB src/preferences.py verify skills/sample --revision "$SKILL_REV" --provider claude
```

## Update, verify and recover

Review the skill changes between `SKILL_REV` and `NEXT_REV`. Repeat its
plan, activate and verify with `NEXT_REV`. The canonical link switches
atomically after a local snapshot passes checks. Provider links continue
through that same link. Reload your client and check discovery separately.
To return to a saved revision even when the source is unavailable, run

```bash
python3 -IB src/preferences.py rollback skills/sample --revision "$SKILL_REV" --provider claude
python3 -IB src/preferences.py verify skills/sample --revision "$SKILL_REV" --provider claude
```

Use `rollback dotfiles --revision "$DOTS_REV"` for the shell and open a new
session. Rollback changes the active link only. It cannot undo effects of code
already run. Previous snapshots are retained in
`~/.local/share/cosmikase/preferences`. Checksums detect local drift. They
cannot protect against a writer who can alter both a snapshot and its checksum.

Plans and verification are read-only. Exit 0 means success, 1 indicates a
conflict or failed verification and 2 indicates usage, Git or filesystem
errors. A failed source lookup leaves active files intact. An interruption
after switching can leave requested provider links missing. Verify before
retrying the same activation to complete those links. No unselected link or
old version is pruned. Avoid concurrent edits during a switch.

Before retiring another writer, privately preserve its files and symlink
targets. Test the replacement and its rollback in a disposable account.
Stop if either fails. Resolve conflicting names manually after review.
For first-use removal, undo only the include you added, then unlink only
the new provider aliases and canonical links you verified. Restore the
previous writer from the backup. Leave shared directories and unrelated
skills alone.

Run `uv run --locked pytest -q tests/test_preferences.py` for an offline
rehearsal with synthetic homes, independent Git repositories, edits, linked
skills, a private include, failed switches and unavailable sources.
