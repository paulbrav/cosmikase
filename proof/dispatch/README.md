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

## Rehearse

Use a disposable Linux VM with a private serial channel and no host directories,
persistent disks, network, credentials or accelerators. Supply only `main.py`
and `check.py` from the same revision as the client alongside Python 3.12+
and its standard library. Configure the guest to run the following from the
read-only code directory as UID 65534 with cleared groups and no new privileges.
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

This verifies separate host and guest kernels and real client disconnect.
Physical laptop suspension, a second physical machine, recovery after losing
the guest and the full policy and teardown checks in #19 and #20 remain
unverified. Keep the proof restricted to synthetic data.
