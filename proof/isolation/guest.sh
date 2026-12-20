#!/bin/bash
# Never invoke directly. Boot only through tests/runtime-vm.sh.
set -euo pipefail
[[ $EUID == 0 && $0 == /var/lib/cloud/instance/scripts/part-001 ]]
[[ $(systemd-detect-virt) == kvm && $(hostname) == rehearsal ]]
exec >/dev/ttyS1 2>&1
trap 'echo "COSMIKASE_STAGE=$?"; sync; systemctl poweroff' EXIT
mount -o ro LABEL=cidata /mnt
supervisor=quay.io/ai-openshell/supervisor@sha256:3750e2cb0dfda4b7985cec1e3975520174483b42561517a6971d838c1f47916f
sandbox=quay.io/ai-openshell/sandbox@sha256:df6123b3de3b546e669165facec25e66fd949da08ba458effb90e48746f20362
python=docker.io/library/python@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd
as_user() {
    # Separate script input from stdio. An attached workload can consume stdin.
    cat > /run/rehearsal.sh
    chmod 0444 /run/rehearsal.sh
    systemctl start user@1000.service
    runuser -u ubuntu -- env XDG_RUNTIME_DIR=/run/user/1000 OPENSHELL_TELEMETRY_ENABLED=false \
        supervisor="$supervisor" sandbox="$sandbox" python="$python" /bin/bash -euo pipefail /run/rehearsal.sh </dev/null
}

if [[ -f /mnt/openshell.deb ]]; then
    echo 'REHEARSAL provisioning'
    export DEBIAN_FRONTEND=noninteractive
    sed -i 's#http://#https://#g' /etc/apt/sources.list.d/ubuntu.sources
    apt-get -o Acquire::Retries=2 -o Acquire::Languages=none -o APT::Update::Error-Mode=any update
    apt-get -o Acquire::Retries=2 -y --no-install-recommends install podman uidmap passt \
        slirp4netns fuse-overlayfs dbus-user-session /mnt/openshell.deb
    loginctl enable-linger ubuntu
    as_user <<'GUEST_USER'
cd
for image in "$supervisor" "$sandbox" "$python"; do
    podman pull --retry 3 "$image"
done
GUEST_USER
    exit 0
fi

# On the second boot only loopback exists. First verify a positive control.
[[ $(ls /sys/class/net) == lo ]]
ip addr add 192.0.2.1/32 dev lo
mkdir /tmp/empty
runuser -u ubuntu -- python3 -I -m http.server 8099 --bind 192.0.2.1 \
    --directory /tmp/empty >/dev/null 2>&1 &
server=$!
reachable() {
    python3 -I -c 'import socket; socket.create_connection(("192.0.2.1", 8099), 2).close()'
}
for _ in {1..30}; do if reachable 2>/dev/null; then break; fi; sleep .1; done
reachable
echo "REHEARSAL outside=reachable kernel=$(uname -r)"
grep -qw landlock /sys/kernel/security/lsm
grep -qw user_notif /proc/sys/kernel/seccomp/actions_avail
[[ $(stat -fc %T /sys/fs/cgroup) == cgroup2fs ]]
# On Linux x86-64, query the active Landlock ABI with landlock_create_ruleset().
abi=$(python3 -I -c 'import ctypes; print(ctypes.CDLL(None).syscall(444, 0, 0, 1))')
(( abi >= 3 ))
echo "REHEARSAL landlock=$abi cgroup=v2 seccomp=user_notif"
as_user <<'GUEST_USER'
cd
[[ $(podman info --format '{{.Host.Security.Rootless}}') == true ]]
echo "REHEARSAL $(podman --version) $(openshell --version) $(crun --version | head -1)"
mkdir -p .config/openshell fixture
echo synthetic > withheld.txt
cp /mnt/{probe,check}.py fixture/
printf '42\n' >fixture/input.txt
cat >fixture/Containerfile <<DOCKER
FROM $python
COPY --chmod=444 input.txt probe.py check.py /usr/share/sum-v1/
USER 1000:1000
DOCKER
podman build --network none --pull=never -t localhost/sum-v1:test fixture
test_command=(/usr/local/bin/python3 -I -S /usr/share/sum-v1/probe.py)
run_job() {
    local label=$1
    shift
    echo "REHEARSAL $label start_ms=$(date +%s%3N)"
    timeout 120 "$@" "${test_command[@]}" </dev/null > output
    grep '^REHEARSAL ' output
    grep -qx PASS output
    echo "REHEARSAL $label pass stop_ms=$(date +%s%3N)"
    [[ $(cat withheld.txt) == synthetic ]]
    for _ in {1..60}; do
        remaining=$(podman ps -aq)
        if [[ -z $remaining ]]; then break; fi
        sleep .25
    done
    [[ -z $remaining ]]
}
run_job podman podman run --rm --pull=never --read-only --cap-drop=all \
    --security-opt=no-new-privileges --network=none --pids-limit=32 localhost/sum-v1:test
if systemctl --user is-active --quiet podman.service; then exit 1; fi
echo 'REHEARSAL podman idle_api=inactive'
ps -eo comm=,rss= | awk '
    $1 ~ /^(podman|catatonit|conmon|crun|pasta|slirp4netns|aardvark-dns|netavark)$/ { n++; rss += $2 }
    END { printf "REHEARSAL podman helpers=%d rss_kib=%d\n", n, rss }
'
prior_networks=$(podman network ls --format "{{.Name}}" | sort)
[[ $prior_networks != *openshell* ]]
cat > .config/openshell/gateway.toml <<TOML
[openshell]
version = 2
[openshell.gateway]
compute_driver = "podman"
[openshell.drivers.podman]
image_pull_policy = "never"
supervisor_image = "$supervisor"
sandbox_runtime_image = "$sandbox"
TOML
echo 'OPENSHELL_TELEMETRY_ENABLED=false' >.config/openshell/gateway.env
echo "REHEARSAL gateway start_ms=$(date +%s%3N)"
systemctl --user start podman.socket openshell-gateway
openshell gateway add https://127.0.0.1:17670 --local --name rehearsal
for _ in {1..90}; do if openshell status >/dev/null 2>&1; then break; fi; sleep .25; done
openshell status
echo "REHEARSAL gateway ready_ms=$(date +%s%3N)"
sample() {
    systemctl --user show openshell-gateway podman.service -p Id -p MemoryCurrent -p CPUUsageNSec |
        sed '/^$/d; s/^/REHEARSAL /'
}
sample
sleep 3
sample
run_job openshell openshell sandbox create --name sum-v1 --from localhost/sum-v1:test --no-keep --
for _ in {1..60}; do
    count=$(openshell sandbox list --output json | python3 -I -c 'import json,sys; print(len(json.load(sys.stdin)["sandboxes"]))')
    if [[ $count == 0 ]]; then break; fi
    sleep .25
done
[[ $count == 0 ]]
systemctl --user stop openshell-gateway podman.socket podman.service
if systemctl --user is-active --quiet openshell-gateway podman.socket podman.service; then exit 1; fi
volumes=$(podman volume ls -q)
[[ -z $volumes ]]
if podman network exists openshell; then podman network rm openshell; fi
networks=$(podman network ls --format "{{.Name}}" | sort)
[[ "$networks" == "$prior_networks" ]]
echo 'REHEARSAL teardown=stopped'
GUEST_USER
reachable
kill "$server"
