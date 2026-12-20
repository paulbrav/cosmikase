# Manual test dispatch

[Cosmikase #14](https://github.com/paulbrav/cosmikase/issues/14) exercises one CPU
test, `sum-v1`, in a disposable guest. It is independent of the installer.
The receiver can run only the reviewed `check.py` shipped in that guest. It
accepts no executable, shell command, runtime options, archive or file path
from the caller. The [shared placement instructions](clients.md) cover the
disabled-by-default, operator-approved rehearsal for three client labels.

## Boundary

Use only a synthetic, locally created Git repository. The entire tracked tree
must be one ordinary `input.txt` containing `42` and a newline. Its index must
equal HEAD. The one permitted unstaged edit is `41` and a newline, selected by
`--edit input.txt`. This makes the test fail. Links, additional tracked files,
ambiguous staging and other input are refused. Untracked and ignored files stay
local.

After the policy and implementation check, a submission sends only the action,
job ID, full synthetic Git revision and value `41` or `42`. The receiver recreates
the input in fresh guest scratch. The ID binds the revision, edit, input digest,
workload, code digest, policy, OS, architecture, Python version and guest session.
Each completed test records its exit code, PASS or FAIL and output digest.
Neither a changed snapshot nor another guest can resume that ID.
The receiver remembers the latest record digest for each ID and rejects
replaced, replayed and deleted records. A terminal `result_sha256` covers
the whole response except the digest itself. Recompute SHA-256 over the
sorted ASCII JSON object with no spaces between tokens. The client verifies
the identity, allowed fields, launch count and expected outcome independently.
These checks bind the result to the plan. Trust in the guest and private
transport still requires independent verification.

## Worker isolation

[Issue #19](https://github.com/paulbrav/cosmikase/issues/19) uses the disposable
KVM boundary retained after #18. An operator must review and provision the
guest image separately. The client cannot select a different policy or allow
new destinations. Keep the review, image and channel outside the workload.
The receiver pins the guard digest. The guard pins the fixture digest.
Re-review both before changing a pin.

The guest runs a mandatory preflight before accepting requests. It uses a
temporary input, eight mock protected files and two live loopback listeners.
Both connections must be refused by default. One separate test process gets
permission to connect to the first listener only. A third process must be
denied both again. The check verifies actual listener queues and unchanged
sentinels, then removes the files and closes the listeners.

A fresh worker applies [Landlock](https://docs.kernel.org/6.8/userspace-api/landlock.html)
and a [seccomp allowlist](https://man7.org/linux/man-pages/man3/seccomp_rule_add.3.html)
before importing the fixture. It has read access to the fixture and input,
a per-job scratch directory and an output pipe. No socket creation or connect
call is allowed in the worker. It inherits no credentials or controller channel.
The receiver accepts only the expected test output. Unexpected output is
discarded and the job marked lost.

## Rehearse

Use a disposable x86-64 Linux guest with a private serial channel, Landlock
ABI 4 or later, `libseccomp.so.2` and Python 3.12+ with its standard library.
Expose only an active loopback interface to the receiver. Exclude persistent
disks, host homes, agent histories, signing keys, forwarded sockets, input
devices and GPUs. Install `main.py`, `check.py` and `policy.py` from the same
reviewed revision in a root-owned directory. The files and directory must be
read-only to the receiver. Run the following as UID and GID 65534 with
supplementary groups cleared and `no_new_privs` set.
Provide a fresh writable guest `/tmp`, raw serial stdin and stdout with echo
disabled and no other console output on that channel.

```sh
python3 -I -S -u main.py serve
```

Set `CHANNEL` privately to the serial endpoint on the laptop, a Unix socket
owned by the current user within a private directory (mode 0700). The operator
must verify the VM and channel before use. The hello check detects incompatible
versions. It cannot establish the isolation of an unknown guest. Keep endpoint
details and raw job records private.

Run these checks from the project root. Use a fresh guest for the rehearsal.

```sh
make check
python3 -I -S proof/dispatch/rehearse.py "$CHANNEL"
```

The rehearsal creates a throwaway Git repository and ignored sentinel, runs
both variants locally, interrupts a transfer, stages the failing edit and
reverts the client file before guest launch. It exits each client process
between requests. It checks the recovered output and exit code, duplicate
launch count, cancellation and byte-for-byte preservation of the checkout.

## Manual controls

For a synthetic repo matching the boundary above with the failing edit,
inspect the plan and save its `job` as `JOB` before submitting. Omit the edit
option on both commands for the passing HEAD.

```sh
client=proof/dispatch/main.py
python3 -I -S "$client" plan --channel "$CHANNEL" --repo "$FIXTURE" --workload sum-v1 --edit input.txt
python3 -I -S "$client" submit "$JOB" --channel "$CHANNEL" --repo "$FIXTURE" --workload sum-v1 --edit input.txt
python3 -I -S "$client" status "$JOB" --channel "$CHANNEL"
python3 -I -S "$client" result "$JOB" --channel "$CHANNEL"
```

Use `stage` in place of `submit` to freeze a snapshot before launching.
Then use `run "$JOB" --channel "$CHANNEL"`. Use `cancel` with the same ID
to cancel a staged or running test. `status` reports JSON, including the
worker exit code. `result` exits 0 for a verified pass, 1 for a verified
failure, 2 for refusal or unavailable evidence, and 3 for pending, cancelled
or lost work.

## Reconnect and manual recovery

Keep the planned job ID privately before transferring any data. Reconnect to
the same guest with `status` or `result` and that ID. A retry can return
an existing record without starting another process.

| Observation | Manual action |
| --- | --- |
| Transfer interrupted, unknown job | Confirm the same live guest and check the original ID. If still absent, explicitly repeat the same submission using the original plan. |
| Staged | Use `run` or `cancel` with the original ID. |
| Running or lost reply | Recover status or request cancellation. Wait for a terminal record. |
| Passed or failed | Verify the output and result digests. Preserve a failed outcome. |
| Cancelled or worker lost | Inspect the terminal record and confirm teardown. Repeating `run` cannot restart this ID. |
| Failed policy, identity mismatch, guest loss or unknown cancellation | Stop dispatch. Reconcile prior activity independently and confirm guest teardown before choosing any new local or remote run. |

There is no automatic fallback. After confirming that no prior work can
continue, a manual local run of `check.py` in the disposable fixture is
available. Record its outcome separately.

One guest holds at most eight records and one active worker. Its non-renewable
120-second lifetime starts after preflight. Each worker has at most 60 seconds,
bounded by the remaining session lifetime. Scratch is removed before each
terminal result. At expiry or receiver channel closure, the receiver stops
any remaining worker, removes the private job directory and exits. Client
disconnect alone leaves the guest channel open. Use an independent outer VM
timeout and destroy the guest and its transport after the exercise, including
on receiver failure. Keep only sanitized verification outcomes.

## Evidence and limits

On 20 December 2026, QEMU 8.2.2 with KVM, Linux 6.8 x86-64 and Python 3.12.3
passed the rehearsal above. Passing and failing output matched local execution
with one launch each. Active cancellation returned signal 9. The interrupted
packet created no job. The source remained unchanged. The guest was shut down
and the channel removed.

The rehearsal also passed with Landlock ABI 4 and libseccomp 2.5.5 enabled.
The preflight confirmed the deny, allow and revoke sequence, denied reads
of all eight protected files, preserved the original input, denied undeclared
writes and allowed scratch writes. In a separate guest missing libseccomp,
startup exited 2 before creating any job directory. No credential was required.

### Private transport and teardown

For [#20](https://github.com/paulbrav/cosmikase/issues/20), two disposable
KVM guests carried the same manual protocol over a private test transport.
The receiver, guard and workload matched revision `a05eb56`. A guest observer
counted four distinct seccomp-filtered children. The original synthetic Git
checkout retained its revision and file hashes.

| Case | Child launches | Recovered state | Exit | Log |
| --- | ---: | --- | ---: | --- |
| Frozen failing edit | 1 | failed | 1 | FAIL |
| Original input | 1 | passed | 0 | PASS |
| Client cancellation | 1 | cancelled | -9 | empty |
| Forced loss of the isolated child | 1 | lost | -9 | empty |

An interrupted transfer created no job. A lost reply after acceptance was
reconciled by querying the original ID. Retries preserved the terminal records.
The client independently matched all four result hashes at 22.87 and 105.46
seconds. The observer found identical records through 119.58 seconds with
no scratch or child remaining. By 120.35 seconds the receiver had exited
and removed the records, with 250 ms between observations. The test channel
no longer accepted requests while the private transport was still running.
Both temporary registrations were revoked, the coordination table was empty
and both guests powered off.

The local rehearsal exercises the dispatcher. Independent private transport,
worker-loss observation and access revocation require a separate disposable
test environment. Physical laptop suspension, two physical machines, recovery
after loss of the whole guest and production workloads remain unverified.
Keep the proof restricted to synthetic data.
