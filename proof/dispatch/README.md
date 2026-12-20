# Manual test dispatch

[Cosmikase #14](https://github.com/paulbrav/cosmikase/issues/14) exercises one CPU
test, `sum-v1`, in a disposable guest. It is independent of the installer.
The receiver can run only the reviewed `check.py` shipped in that guest. It
accepts no executable, shell command, runtime options, archive or file path
from the caller. Automatic delegation remains disabled.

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

A timeout or missing reply leaves the outcome unknown. Reconnect to the same
guest and check the original ID. Repeating a submission with that identity
returns its existing record. Do not retry elsewhere automatically. The guest
keeps at most eight records and one active process, with a 60-second execution
limit. Scratch is removed at completion. Records survive client disconnect
until the disposable guest is destroyed. Stop the VM and remove its private
channel after collecting the results. Guest loss requires manual reconciliation.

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

This verifies separate host and guest kernels and real client disconnect.
Physical laptop suspension, a second physical machine, recovery after losing
the guest and the complete private transport and teardown checks in #20 remain
unverified. Keep the proof restricted to synthetic data.
