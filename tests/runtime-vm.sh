#!/usr/bin/env bash
# Opt-in #18 comparison. Only the disposable provisioning guest has a NIC.
set -euo pipefail
[[ ${ONLINE:-0} == 1 && $# == 2 && "$EUID" != 0 ]] || {
    echo "As a regular user, run ONLINE=1 tests/runtime-vm.sh IMAGE DEB" >&2
    exit 2
}
[[ -r /dev/kvm && -w /dev/kvm ]] || { echo 'KVM unavailable' >&2; exit 1; }
root=$(cd "$(dirname "$0")"/.. && pwd)
tmp=$(mktemp -d --tmpdir="$(realpath "${TMPDIR:-/tmp}")")
trap 'rm -r -- "$tmp"' EXIT
# Pin each transferred input. There is no checkout, home or socket share.
copy_checked() {
    [[ -f "$1" ]] || { echo "Missing $2" >&2; exit 1; }
    cp --reflink=auto -- "$1" "$tmp/$2"
    [[ $(sha256sum < "$tmp/$2" | cut -d' ' -f1) == "$3" ]] || {
        echo "Unexpected digest for $2" >&2
        exit 1
    }
}
copy_checked "$1" base.img 3deac6366b7ab3a2f0c60e96292362ec707ea245c8a5d3cbdff02f5afaa6f1c0
copy_checked "$2" openshell.deb 569556584c17f2a4e79a99ccf2ab0699a513819f640913b204715966ff1d7384
copy_checked "$root/proof/dispatch/check.py" check.py 3ed5acdca1ed3163b7430182fccc521e46f109a5937bb9370fefd6f1e07127b3
cp "$root/proof/isolation/probe.py" "$tmp/"
cd "$tmp"
chmod 644 check.py probe.py openshell.deb
qemu-img create -q -f qcow2 -F qcow2 -b base.img guest.qcow2 15G
boot() {
    local phase=$1 net=$2
    shift 2
    printf 'instance-id: rehearsal-%s\nlocal-hostname: rehearsal\n' "$phase" > meta-data
    cp "$root/proof/isolation/guest.sh" user-data
    genisoimage -quiet -o seed.iso -V cidata -J -R user-data meta-data "$@"
    echo "Starting $phase"
    : > summary
    timeout 1200 qemu-system-x86_64 -enable-kvm -cpu host -m 6144 -smp 4 -display none \
        -serial null -serial file:summary -monitor none -nic "$net" -no-reboot \
        -drive file=guest.qcow2,if=virtio,format=qcow2 \
        -drive file=seed.iso,media=cdrom,readonly=on
    tr -d '\r' < summary > report
    grep '^REHEARSAL ' report || true
    grep -qx 'COSMIKASE_STAGE=0' report || { echo "Failed during $phase" >&2; exit 1; }
}
boot provision user,model=virtio-net-pci openshell.deb
boot measure none probe.py check.py
grep -qx "REHEARSAL teardown=stopped" report
