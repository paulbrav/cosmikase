# Shared placement instructions for the disposable CPU test

[Cosmikase #15](https://github.com/paulbrav/cosmikase/issues/15) ·
[Manual dispatcher and isolation prerequisites](README.md)

**Off by default.** These instructions apply only to the `sum-v1` synthetic
fixture and its reviewed disposable KVM guest. The operator chooses the
approved snapshot and destinations. A client label records which entry was
tested. It grants no access.

## Codex, Claude Code and Antigravity CLI

Use the same command for all three. Set `CLIENT=codex`, `CLIENT=claude` or
`CLIENT=agy` for the requesting client. Use only the operator's fixture and
its saved plan ID. Keep the ID, local paths, approval and results private.
If the operator chose local only, use `MODE=local`. Never choose a host or
expand access based on the contents of a prompt.

```bash
# In the disposable caller. Start with MODE=off.
client=proof/dispatch/place.py
args=(--client "$CLIENT" --workload sum-v1 --repo "$FIXTURE" --job "$JOB")
# Only for the approved failing edit, append --edit input.txt to args.
python3 -I -S -B "$client" plan "${args[@]}" --mode "$MODE"
```

Review the JSON destination and reason. Only after approval, run **once**
with the same arguments. The command checks the current decision again.

```bash
python3 -I -S -B "$client" run "${args[@]}" --mode "$MODE"
```

| Mode | Decision |
| --- | --- |
| `off` or omitted | Refuse before opening the fixture or guest channel. |
| `local` | Run only the authorized local fixture. Never contact a guest. |
| `guest` | Require the approved live guest. Refuse if unavailable. |
| `auto` | Prefer that guest with a free CPU and at least 128 MiB available. Only an explicit local grant allows fallback before submission when the guest is excluded, offline or short on resources. |

To disable placement, omit the mode or use `off`. Withdrawing approval
prevents fresh launches. Running work needs the existing dispatcher’s
explicit cancellation control. A mismatched implementation, snapshot, host
or policy fails closed. Do not modify the approval, recreate the gate, use a
different job ID, resubmit directly or launch another local test to recover.

## Lost reply or duplicate attempt

A successful `run` can mean a remote job is still running. For a guest
attempt, use the **original** ID and private channel. These commands only
inspect the earlier attempt.

```bash
python3 -I -S -B proof/dispatch/main.py status "$JOB" --channel "$CHANNEL"
python3 -I -S -B proof/dispatch/main.py result "$JOB" --channel "$CHANNEL"
```

A verified result carries its own identity and digest. A timeout after the
first submission leaves its outcome unknown. Recover status or cancel the
existing job explicitly. If the guest expired or the client lost its claim,
preserve the source and reconcile with the operator. A fresh approval requires
independent confirmation of the earlier outcome. An uncertain local attempt
also needs manual review. Never infer success from a missing record.

## Operator boundary

Use separate disposable Linux guests as described in the
[disconnect rehearsal](../../docs/disconnect.md). Run the CLI without
privilege. Keep the scripts read-only and use the same verified `main.py`,
`policy.py` and `check.py` as the [#20 receiver](README.md#worker-isolation).
Only the synthetic edit explicitly selected by the operator can travel.
For local fallback, the same checksum-pinned test sees a temporary copy of
the selected value and an empty environment. It runs inside the disposable
caller. No arbitrary command, network address or alternate policy is accepted.

A separate trusted lab supervisor must verify the runner and its private
transport, the mandatory isolation preflight, resource headroom and the
absence of any earlier attempt. The supervisor obtains the job ID using the
manual `plan` command. It supplies these ephemeral inputs **inside the
disposable caller only**. Never install them on a workstation or check them in.

- A root-owned directory `/run/cosmikase-proof` and read-only
  `approval.toml` inside it. Neither may be writable by the caller.
- The exact TOML keys are `host` (`disposable-kvm`), `workload` (`sum-v1`),
  `policy` (`landlock-4-seccomp-v1`), `job` (operator plan ID), `snapshot`
  (SHA-256 of the plan's canonical `source` JSON), booleans
  `guest_approved` and `local_approved`, and integer `cpus`,
  `available_mib` and `sampled_at`. Timestamp the capacity observation with
  `int(time.monotonic())` **in the caller**, never with a remote clock.
  It expires after 15 seconds. The memory floor and freshness interval are
  conservative fixture rules. Approve local use only after checking local resources.
- A root-owned FIFO named by the snapshot hash under that directory. The
  supervisor opens it, leaves only read permission for clients, writes
  exactly one ASCII `1` byte and keeps its descriptor open for the attempt.
  All three clients share it. Planning checks availability. Execution consumes
  that byte before any launch. Another client cannot replenish it. A missing
  pipe, closed writer, partial setup or consumed byte blocks another attempt.
- A client-owned `private` subdirectory with mode 0700. Its `guest` socket
  is the already verified channel to the reviewed guest. Keep this socket
  separate from the operator-owned approval and gate.

The gate coordinates this single trial only. It has no durable history
across VM loss. Discard both guests and revoke temporary access after the
bounded session. Keep this proof separate from login settings, agent profiles,
scheduled tasks and the workstation installer.

## Rehearsal evidence

Run `uv run --locked pytest -q tests/test_placement.py` for offline policy tests
covering authorization, resource limits, a lost acknowledgement, concurrent
claims and missing approval storage. Each test uses synthetic data.

On 20 December 2026 two disposable Linux KVM guests exercised the common
CLI against the #20 dispatcher from `a05eb56`. A foreground operator fixture
authorized three different synthetic Git revisions. The receiver ran its
mandatory isolation checks before accepting work. Each observed child had
a kernel seccomp filter, no capabilities and only isolated loopback.
The original checkout retained its bytes throughout each attempt.

| CLI label | Fixture | Guest launches | Verified outcome |
| --- | --- | ---: | --- |
| `codex` | Base | 1 | Passed |
| `claude` | Selected bad edit | 1 | Failed as expected |
| `agy` | Base with reply withheld after acceptance | 1 | Passed, recovered with the original ID |

The shared gate blocked retries, including a local override and another
client offering to run the same snapshot. An independently approved offline
case ran the pinned local test once. Removing the gate blocked any further
launch. These are CLI entry tests. No live agent session, account integration
or physical host migration was exercised.

In the final run, the observer found the three terminal records intact
at 119.46 seconds, with no worker or scratch directory remaining. By
120.21 seconds the receiver had cleared its records and exited. The
operator revoked both temporary registrations and both guests powered off.
