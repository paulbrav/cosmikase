# Compare isolated execution for one test

[Cosmikase #18](https://github.com/paulbrav/cosmikase/issues/18) uses the
[manual dispatch fixture](../dispatch/README.md). Both runtimes get the same
image with a pinned copy of `check.py`, the three bytes `42\n` and a synthetic
preflight. The guest accepts no caller-supplied command, policy or project.

## Result and decision · 20 December 2026

**Keep the disposable KVM boundary for the manual proof.** When the job needs
an OCI environment, choose the direct rootless [Podman run](https://docs.podman.io/en/v5.7.0/markdown/podman-run.1.html)
inside that guest. Defer OpenShell. The additional gateway, API socket and
supervisor gave us policy decisions and sandbox status, but the offline test
already runs without their continuing cost. Keep the test local if the
approved guest or its controls are unavailable. If a submission may have
started, reconcile the original job ID before rerunning anything.

QEMU 8.2.2 with KVM booted Ubuntu 26.04.1 amd64, kernel 7.0.0-48-generic,
Landlock ABI 8, cgroups v2 and seccomp user notifications. Both paths used
rootless Podman 5.7.0, crun 1.21 and Python 3.12.16. The synthetic TCP listener
was reachable in the guest before and after the tests. A connection refusal alone cannot prove isolation. Neither workload
could read the withheld guest home file or open its input for writing.

| Observation | Direct rootless Podman | OpenShell 0.1.12 over rootless Podman |
| --- | --- | --- |
| `sum-v1` | PASS, exit 0 | PASS, exit 0 |
| Filesystem | Read-only root, no shared paths | [Default policy](https://github.com/ai-openshell/openshell/blob/v0.1.12/docs/how-it-works/policies/default-policy.mdx), writable sandbox workspace and temporary directory, no shared paths |
| TCP attempt | Network namespace without routes, `ENETUNREACH` | No provider or egress rules, `EACCES` |
| Gateway start to healthy | No gateway | 2.022 s |
| Launch to preflight complete | 1.387 s | 5.993 s after gateway readiness |
| Launch to observed PASS | 7.050 s | 33.813 s after gateway readiness |
| Idle after setup | No container left, API inactive, two helpers at 7.3 MiB summed RSS | 158.0 MiB at second sample, 40.05 ms CPU over about 3 s |
| Observability | Exit code, stdout and local Podman events | Plus gateway journal, sandbox status and deletion acknowledgement |
| Telemetry | Local logging, no exporter configured | [Usage counts enabled by default](https://github.com/ai-openshell/openshell/blob/v0.1.12/README.md#telemetry). Disabled with `OPENSHELL_TELEMETRY_ENABLED=false` in the gateway environment |

These figures come from one clean rehearsal on a busy host. Cold launch starts
at the first runtime command with images provisioned. It excludes VM boot,
image preparation and the separate gateway startup. OpenShell idle figures use
`MemoryCurrent` and `CPUUsageNSec` for the gateway and Podman API cgroups
before the job. They include charged cache and exclude the guest itself.
The direct CLI helper census uses named process RSS after completion. It can
double-count shared pages and cannot be compared directly with cgroup memory.
Both paths need a running guest. An inactive API does not establish
zero system resource use.

The rehearsal checks for zero remaining containers, sandboxes and volumes,
stops the gateway and API units and verifies the guest network list is
restored. Destroying the overlay removes synthetic state, local gateway TLS
material and logs. This exercise does not qualify the physical destination,
a scoped egress allowance, cancellation, interrupted transfer or automatic
delegation. Require [#19](https://github.com/paulbrav/cosmikase/issues/19)
and [#20](https://github.com/paulbrav/cosmikase/issues/20) before relying on
those controls.

## Reproduce privately

Run as a regular user with KVM access on Linux amd64. Reserve four vCPUs,
6 GiB RAM and temporary disk space for a 15 GiB sparse overlay. Use QEMU,
qemu-img, genisoimage, GNU coreutils and Bash. From the repository root,
obtain the [Ubuntu cloud image](https://cloud-images.ubuntu.com/releases/26.04/release-20261212/)
and [OpenShell package](https://github.com/ai-openshell/openshell/releases/tag/v0.1.12).
Validate the cloud image against Canonical's signed checksums. The harness
also checks both downloads and the workload by SHA-256 before launching.

```bash
image=ubuntu-26.04-server-cloudimg-amd64.img
deb=openshell_0.1.12-1_amd64.deb
base=https://cloud-images.ubuntu.com/releases/26.04/release-20261212
inputs=$(mktemp -d)
for file in SHA256SUMS SHA256SUMS.gpg "$image"; do
    curl -fLSs "$base/$file" -o "$inputs/$file" || exit 1
done
(
    cd "$inputs" &&
    gpgv --keyring /usr/share/keyrings/ubuntu-cloudimage-keyring.gpg SHA256SUMS.gpg SHA256SUMS &&
    grep -F " *$image" SHA256SUMS | sha256sum -c -
) || exit 1
curl -fLSs "https://github.com/ai-openshell/openshell/releases/download/v0.1.12/$deb" -o "$inputs/$deb"
ONLINE=1 tests/runtime-vm.sh "$inputs/$image" "$inputs/$deb"
```

The first boot uses QEMU user-mode networking to provision distribution
packages and digest-pinned OCI images inside a fresh guest. No host port is
forwarded. The second boot has no NIC and runs both tests from the same image.
The listener on the documentation address belongs to loopback in that guest.
The comparison checks it from outside the workload before and after both tests.
No home, hardware accelerator, host service or API socket is forwarded. Each
guest powers off. The harness removes temporary disks and serial logs on exit.
Discard the downloaded public artifacts in `$inputs` when finished.
Never execute `guest.sh` directly.

## Eligibility

The [OpenShell 0.1.13 matrix](https://github.com/ai-openshell/openshell/blob/v0.1.13/docs/about/support-matrix.mdx)
requires more than a recent kernel. For the rootless Podman driver check the
5.x engine, cgroups v2, subordinate IDs and UID/GID mapping helpers, networking
helper and user socket. Check the active Landlock ABI (at least 3) and seccomp
user notifications. The runtime itself must admit the workload under the
current profile, including its nested notification and descriptor delivery,
parent-child memory and loopback binding checks. Refuse to run if qualification
fails. Keep restrictions enabled.

The development host had working KVM, Landlock ABI 8, seccomp user notification
support, cgroups v2, 65,536 subordinate IDs of each kind and the helper tools,
but Podman 4.9.3 falls below the OpenShell floor. No host gateway was started.
The [0.1.13 release](https://github.com/ai-openshell/openshell/releases/tag/v0.1.13)
moved Linux packaging and local compute drivers out of the core release.
The separate [package channel](https://github.com/ai-openshell/packages/releases)
offered only a prerelease when checked. This experiment uses the complete
[0.1.12 bundle and its matrix](https://github.com/ai-openshell/openshell/blob/v0.1.12/docs/about/support-matrix.mdx)
to measure feasibility. Requalify a supported package on the intended
compute host before adoption.

## Deployment scope

[NemoClaw Agent Configs](https://github.com/NVIDIA/NemoClaw/tree/352ef3847ae6b58b055234c5ff1f6dbdc52be1d8)
has a useful review pattern. Describe a desired state, preview the changes,
then explicitly apply them. Defer its agent and inference deployment stack.
A single offline test requires neither managed inference nor provider access.
