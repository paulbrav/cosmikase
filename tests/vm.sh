#!/usr/bin/env bash
# Boot System76 generic build 9 in RAM. Attach no writable drives or host shares.
set -euo pipefail
iso="$(realpath "${1:?provide the Pop 26.04 generic build 9 ISO}")"
sha=6be1bc1aec9a623d3c2ef766ef6a985eca24915b2f62f3cf4aff5c1032450e11
[[ -f "$iso" && "$(sha256sum < "$iso" | cut -d' ' -f1)" == "$sha" ]] || { echo 'Wrong image checksum' >&2; exit 1; }
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
casper=casper_pop-os_26.04_amd64_generic_debug_236
xorriso -osirrox on -indev "$iso" -extract "/$casper/vmlinuz.efi" "$tmp/linux" -extract "/$casper/initrd.gz" "$tmp/initrd" 2>/dev/null
git archive HEAD -- cosmikase install.sh profiles src chezmoi tests/smoke.sh > "$tmp/repo.tar"
net=none
memory=8192
if [[ "${EXTENDED:-0}" == 1 || "${APPS:-0}" == 1 ]]; then
    [[ "${ONLINE:-0}" == 1 ]] || { echo 'Select ONLINE=1' >&2; exit 2; }
    memory=24576
fi
if [[ "${ONLINE:-0}" == 1 ]]; then net=user,model=virtio-net-pci; fi
cat > "$tmp/guest" <<'GUEST'
#!/bin/bash
set -eu
mkdir /tmp/review
tar -xf /sys/firmware/qemu_fw_cfg/by_name/opt/repo/raw -C /tmp/review
cd /tmp/review
id pop-os
if grep -q cosmikase.online=1 /proc/cmdline; then
    systemctl start systemd-resolved NetworkManager
    mount -o remount,size=16G /run
    for i in {1..30}; do
        if getent hosts apt.pop-os.org >/dev/null; then break; fi
        sleep 1
    done
    extended=0
    apps=0
    if grep -qw 'cosmikase.extended=1' /proc/cmdline; then extended=1; fi
    if grep -qw 'cosmikase.apps=1' /proc/cmdline; then apps=1; fi
    runuser -u pop-os -- env ONLINE=1 EXTENDED="$extended" APPS="$apps" bash tests/smoke.sh
else
    runuser -u pop-os -- bash tests/smoke.sh
fi
echo COSMIKASE_GUEST_PASSED
GUEST
cmd="systemd.run=\"/bin/sh -c 'modprobe qemu_fw_cfg && /bin/bash /sys/firmware/qemu_fw_cfg/by_name/opt/script/raw > /dev/ttyS0 2>&1'\""
line="root=live:CDLABEL=Pop_OS_26.04_amd64 rd.live.image rd.live.dir=/$casper rd.live.squashimg=filesystem.squashfs rd.live.overlay hostname=pop-os username=pop-os noprompt"
timeout 1200 qemu-system-x86_64 -enable-kvm -cpu host -m "$memory" -smp 4 -display none -serial stdio -monitor none -nic "$net" -no-reboot \
    -cdrom "$iso" -kernel "$tmp/linux" -initrd "$tmp/initrd" \
    -fw_cfg "name=opt/script,file=$tmp/guest" -fw_cfg "name=opt/repo,file=$tmp/repo.tar" \
    -append "$line console=ttyS0 systemd.show_status=no $cmd cosmikase.online=${ONLINE:-0} cosmikase.extended=${EXTENDED:-0} cosmikase.apps=${APPS:-0} systemd.run_success_action=poweroff systemd.run_failure_action=poweroff" | tee "$tmp/log"
grep -q '^COSMIKASE_GUEST_PASSED' "$tmp/log"
