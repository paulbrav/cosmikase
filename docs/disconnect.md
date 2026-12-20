# Before closing the lid

[Cosmikase #16](https://github.com/paulbrav/cosmikase/issues/16) · 20 December 2026

**Check each task separately.** A remote conversation, a copy of your files
and a running job can be on different machines. Pause local edits while you
compare them. Keep the laptop available if any work still depends on it or
its location is uncertain. A VM on the laptop suspends with it. The lab
rehearsal below demonstrates link loss only. For real continuity the worker
must run on an independently powered host.

| State | Evidence right now | Can I disconnect? |
| --- | --- | --- |
| Local only | The process runs here, a remote controller points here, or an edit exists only here. | No. Finish or checkpoint it first. |
| Remotely running | A fresh reply identifies the expected independent worker, original job, source, policy and running process. The job needs no local files, tunnel, approvals or services. | That job can continue while this client is away. Check other work separately. |
| Transferred and verified | The destination opens the matching project and has the expected revision, index, working files and selected new files. Its copy excludes the sentinel. Any required conversation is available there. | That copy is ready to resume. Check outstanding turns and jobs separately. |
| Blocked | A move was refused, a check failed, or the only record is staged with zero launches. | No. Preserve the source and resolve the failure. |
| Unknown | The link dropped, a reply is missing, evidence is stale or the identity changed. | No assurance. Reconnect and check the original job before any retry. |

A completed job has an outcome. A verified failure stays failed. A cancelled
or lost job needs a separate recovery decision. A pending transfer, a running
spinner or a peer listed as online is insufficient. Recheck after every
source edit, reconnect or change of worker. Never start a second copy to
resolve an uncertain outcome.

## Use the existing controls

1. Check the [client matrix](reconnect.md). Reconnect to an existing process
   on its original host. For a move, wait for an idle conversation and verify
   destination access. If the client cannot move a session, save a reviewed
   summary and checkpoint locally. **The active turn will not move with Git.**
2. Compare `git rev-parse HEAD`, `git status --porcelain=v1` and the hashes of
   both staged and working bytes at each end. For the synthetic fixture use Bash with
   `set -o pipefail` before running
   `git show :code.txt | sha256sum` and `sha256sum code.txt next.txt`. Require
   successful reads, matching hashes and the ignored file only on the source.
   Keep private filenames and output local.
3. For the [manual proof](../proof/dispatch/README.md), retain the original
   job ID and plan privately. Use only the verified channel for that guest.
   Inspect `state` and `launches` even if the status command exits successfully.
   The synthetic receiver has a 120-second lifetime from startup. Retrieve
   the result within that window. A lost receipt means the outcome is unknown.

   ```sh
   python3 -I -S proof/dispatch/main.py status "$JOB" --channel "$CHANNEL"
   python3 -I -S proof/dispatch/main.py result "$JOB" --channel "$CHANNEL"
   ```

   Compare identity and source to the saved plan. The result exit code is 0
   for pass, 1 for failure, 2 for refusal or unavailable evidence, and 3 for
   pending, cancelled or lost work. A timeout after submission can mean the
   acknowledgement was lost. Reconnect to the original worker and reconcile
   its records. If the worker disappeared, keep the source and investigate.

Use native controls and the manual status commands. A picker
would have no reliable way to establish the missing cross-client evidence.
Leave suspension, session termination and project transfer under user control.
Automatic delegation remains disabled.

## Disposable Tailscale rehearsal

Two independent diskless Linux 6.8 x86-64 KVM guests ran Python 3.12.3 and
Git 2.43.0. Tailscale 1.106.6 used a [custom coordination server](https://tailscale.com/docs/how-to/set-up-custom-coordination-server?tab=linux)
with Headscale 0.29.8 inside the lab. [Tagged single-use registrations](https://headscale.net/stable/ref/registration/),
[in-memory client state](https://tailscale.com/docs/features/ephemeral-nodes)
and [guest-only relay configuration](https://headscale.net/stable/ref/derp/)
kept accounts, public services and persistent grants out of the rehearsal.

This is a lab procedure for an isolated operator. The repository provides
the fixtures and commands. It does not provision a network or a public
listener. Keep the lab setup, identities and raw logs private.

1. Provide a disposable link between the guests with no host networking,
   default route, host shares or external control plane. Require a single
   expected peer in each direction and verify both ends of the test stream
   use the overlay. Confirm the stream cannot connect while the guest link
   is down.
2. Run the [two-host Git fixture](reconnect.md#reproduce). Disable the source
   guest link midway through the packet. Reject the partial line before any
   write. Restore the link and retry with the original complete packet.
3. Transport the original manual channel over the guest-only stream. Keep
   the receiver and its sole approved workload in a separate unprivileged
   network namespace with only loopback. Use the same dispatcher at both
   ends. Expose no shell or general command interface.
4. Interrupt the selected edit submission before its final delimiter.
   Check the original ID after reconnect and inspect receiver evidence
   before staging again. Require zero records from the partial submission.
5. Run the failing edit and passing base separately. Verify the running job
   before interrupting the client link. Check that status is unavailable
   while disconnected. Reconnect, compare the original identity, exit code
   and output digest, and confirm that retrying the original ID preserves
   the record and launch count. Destroy both guests after verification.

| Observed on 20 December 2026 | Result |
| --- | --- |
| Git recovery | Partial packet refused before writes. Retry matched all [four synthetic values](reconnect.md#tested-fallback), with the sentinel only at source. |
| Interrupted submission | The incomplete command reached the receiver and produced zero job records. The verified retry staged exactly the selected edit without launching. |
| Link loss during execution | Both fresh running states matched their plans. Status failed while disconnected. After reconnect the edited input failed with exit 1 and the base passed with exit 0. |
| Recovery and cleanup | One observed worker process per job. Original IDs, environment, source bytes and output hashes matched. Repeated requests returned the existing terminal records. No work directory remained. |

The Git fixture came from `44a0de4`. Both `bc49ab8` and the stricter
`42a7282` dispatcher passed the transport rehearsal. The final run added
the explicit fresh status read before each link loss.

This evidence covers the synthetic workloads and guest link loss only.
Physical suspend, an authenticated client move, public relay traversal,
hosted coordination and worker reboot remain unverified. Require the
[separate isolation and teardown checks](https://github.com/paulbrav/cosmikase/issues/20)
before considering automatic dispatch.
