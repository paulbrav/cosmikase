# Recover work across a disconnect

[Cosmikase #13](https://github.com/paulbrav/cosmikase/issues/13) · 20 December 2026

**Keep the job where it started.** Reconnect to the original process to check
its result. If the destination needs a fresh copy of the code, start from a
verified checkpoint. Only use a client’s conversation handoff after the turn
has finished and the destination has access to the same project.

## Client evidence

I checked Linux x86-64 CLI versions and help in disposable offline guests with
empty homes. The last two columns describe the linked official guides. No
client was signed in, paired or given a real conversation. Desktop builds,
live turns and each client's handling of an interrupted move remain unverified.

| Client and observed version | Observed CLI surface | Reconnect to work on its host | Transfer a conversation and Git state |
| --- | --- | --- | --- |
| Codex CLI 0.179.0 | `resume`, `--remote` | The desktop app can [open a project on an SSH host](https://learn.chatgpt.com/docs/remote-connections#connect-to-an-ssh-host). The host must remain available. | [Desktop Handoff](https://learn.chatgpt.com/docs/remote-connections#hand-off-a-task-between-hosts) moves chat and Git state to a matching saved project. It interrupts a running response. Check index and working tree separately after moving. |
| Claude Code 2.1.353 | `--resume`, `--remote-control`, `--cloud` | [Remote Control](https://code.claude.com/docs/en/remote-control) depends on the original process. An SSH disconnect can terminate that process unless its terminal persists. | [Cloud and teleport](https://code.claude.com/docs/en/claude-code-on-the-web) use a cloud session. Bringing its branch back requires a matching checkout and a pushed branch. A cloud bundle may include repository history. Direct transfer of an active turn and a dirty index between two private hosts is unverified. |
| Antigravity CLI 1.6.0 | `--resume`, `--remote-control`, `--remote-agent` | [Interactive Remote Control](https://antigravity.google/docs/remote-control/?tab=cli) ends when that CLI exits. A headless daemon is a separate installation choice. | Local [conversation resume](https://antigravity.google/docs/cli/using/) reopens saved context. Moving a live process or an edited checkout to another host is unverified. |
| T3 Code CLI 0.1.6 | `environment link` in help | [Remote access](https://t3.codes/docs/remote-access) can reconnect to a host. Replacing the running server can interrupt its work. | The [linked-machine move](https://t3.codes/docs/remote-access#continue-a-thread-on-another-machine) requires an idle thread. It can carry unpushed commits, edits and new files. Ignored files stay behind, long histories may be shortened and the old thread becomes read-only. Check staging separately. |

A CLI flag proves only that the command is present. Codex warned about creating
helper aliases inside a temporary home. T3 required its packaged dependencies
alongside the executable. No service installation was needed for these checks.

## Tested fallback

Two independent, diskless KVM guests ran Linux 6.8, Python 3.12.3 and Git
2.43.0 without NICs or host shares. Each ran the test as an unprivileged user.
A private controller relayed the synthetic packet between separate serial
consoles. The checks passed twice.

| Check | Observed result |
| --- | --- |
| Source disconnection | The console detached while one delayed `git fsck --strict` job was pending. Reattachment recovered exit 0 from that child without restarting it. |
| Partial transfer | The destination console disconnected halfway through the packet. After reconnect the truncated line failed validation before any file was written. |
| Retry and access | The full packet restored a detached checkout. The destination could read the local commit, stage changes, write independent worktree content and run `git fsck --strict`. |
| Source recovery | The original checkout retained its revision, edit hashes and ignored synthetic sentinel. The sentinel was absent from the destination. |

These are the synthetic values on **both** hosts.

| Item | Value |
| --- | --- |
| HEAD, one commit beyond the baseline | `3b3ced79cb0572368ef7b4e6469eedb62259c0e3` |
| Index, SHA-256 | `9ac007af3de930baf647288da0c843b26a5f046a3fe1351f1bb039b242d22cdf` |
| Working copy of the same file, SHA-256 | `09bf907bc70edbe94c4a9187d585423efd8a831614145ee1b620ab173a96af75` |
| Selected untracked file, SHA-256 | `8575b2c9683596d519df1c89545df6f65d4ddd2fe3387b9a6b3cadd0b4ba2c36` |

## Reproduce

Run `uv run --locked pytest -q tests/test_handoff.py` for local coverage,
including altered data and an unexpected extra field. This test only
creates temporary repositories.

To exercise a disconnect, put the same [test file](../tests/test_handoff.py)
on two disposable Linux hosts with system Git and Python 3.12 or newer.
Use private consoles whose guest processes persist on detach. Leave terminal
echo off. The packet contains a bundle of this fixed synthetic history. Its
checksum detects truncation, so only accept the packet from the trusted test
source. Never send other repositories, configuration, logs or session files.

1. On A, run `python3 -I -u test_handoff.py send`. Capture the digest and
   packet as two separate lines. Detach as soon as `PENDING` appears.
2. On B, run `python3 -I -u test_handoff.py receive`. Send the digest line,
   then half the packet without a newline. Detach, reconnect and send only a
   newline, omitting the missing bytes. Require `REFUSED`.
3. Send the complete original packet on one line to B. Keep the resulting
   JSON summary. B checks the exact commit and both Git status columns.
4. Reconnect to A after at least two seconds. Send `status`. If still pending,
   repeat the status check. Require exit 0 on both hosts and identical JSON.
   Discard both guests and the temporary packet.

## Decision

Keep the existing clients. The gap is proving that a particular destination
has the expected project revision, staged and unstaged files **and** a known
job status. A Git checkpoint cannot resume an agent turn. A serial reconnect
does not exercise SSH loss, host suspension or a provider outage.

For each future authorized native trial, repeat the same fixture, select the
matching test project and record the desktop build, turn state and access
result. Interrupt a move and compare both copies before retrying. Treat
partial or divergent state as unresolved. Keep the source and avoid starting
a second job until the first outcome is known. If the client cannot move the
thread, resume on the source or start a fresh conversation with a reviewed
summary and a verified checkout. Keep automatic delegation disabled pending
the separate [isolation and recovery proof](https://github.com/paulbrav/cosmikase/issues/20).

For each pending task, use the [disconnect checklist](disconnect.md).
