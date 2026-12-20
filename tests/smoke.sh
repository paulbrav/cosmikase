#!/usr/bin/env bash
# This harness runs in the diskless live guest only.
set -euo pipefail
python3 -V
profiles=(-p development -p desktop -p containers -p network -p agents -p research -p podman)
./cosmikase inventory | jq -e '.os=="pop" and .release=="26.04" and .architecture=="x86_64"' >/dev/null
./cosmikase plan --json "${profiles[@]}" -p apps | jq -e '
    .supported and (.resources | has("tools/codex") and has("apt/docker.io") and
    has("files/tiling") and has("tools/rust") and has("vendor/code") and
    has("flatpak/org.signal.Signal") and has("tools/chezmoi"))' >/dev/null
./install.sh --dry-run >/dev/null
if [[ "${ONLINE:-0}" != 1 ]]; then exit 0; fi
grep -qw 'cosmikase.online=1' /proc/cmdline
[[ -e /sys/firmware/qemu_fw_cfg/by_name/opt/repo/raw ]]
selected=()
if [[ "${EXTENDED:-0}" == 1 ]]; then
    selected=("${profiles[@]}")
fi
if [[ "${APPS:-0}" == 1 ]]; then
    selected+=(-p apps)
fi
./install.sh "${selected[@]}" --allow-vendor-repos
./cosmikase verify "${selected[@]}"
./install.sh "${selected[@]}" --allow-vendor-repos
bash -ic 'command -v chezmoi && command -v starship && command -v j'
if [[ "${EXTENDED:-0}" == 1 ]]; then
    bash -ic 'set -e; rustc --version; cargo --version; node -v; npm -v; uv --version; codex --version; claude --version; docker compose version; docker buildx version; podman --version; tailscale version; brave-browser --version; code --version'
fi
printf '# test marker\n' >> "$HOME/.bash_aliases"
before="$(sha256sum "$HOME/.bash_aliases")"
rc=0
./install.sh > "$HOME/refusal.log" 2>&1 || rc=$?
[[ "$rc" == 2 ]]
grep -q '^conflict .*files/shell ' "$HOME/refusal.log"
[[ "$before" == "$(sha256sum "$HOME/.bash_aliases")" ]]
echo 'Edited shell file preserved'
