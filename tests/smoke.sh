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
./cosmikase plan >/dev/null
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
expect_shell_refusal() {
    local rc=0
    ./cosmikase install "${selected[@]}" --allow-vendor-repos > "$HOME/refusal.log" 2>&1 || rc=$?
    [[ "$rc" == 2 ]]
    grep -q '^conflict .*files/shell ' "$HOME/refusal.log"
}

# A previous checkout can still be the target of a user's live shell symlink.
prior="$(mktemp -d "$HOME/previous checkout.XXXXXX")"
printf '# previous settings\n' > "$prior/aliases"
ln -s "$prior/aliases" "$HOME/.bash_aliases"
expect_shell_refusal
[[ "$(readlink "$HOME/.bash_aliases")" == "$prior/aliases" ]]
mv "$HOME/.bash_aliases" "$prior/saved-link"

./cosmikase plan "${selected[@]}"
./cosmikase install "${selected[@]}" --allow-vendor-repos
./cosmikase verify "${selected[@]}"
identity="$(stat -c '%d:%i:%y' "$HOME/.bash_aliases")"
./cosmikase install "${selected[@]}" --allow-vendor-repos
[[ "$(stat -c '%d:%i:%y' "$HOME/.bash_aliases")" == "$identity" ]]
./cosmikase verify "${selected[@]}"
bash -ic 'command -v chezmoi && command -v starship && command -v j'
if [[ "${EXTENDED:-0}" == 1 ]]; then
    bash -ic 'set -e; rustc --version; cargo --version; node -v; npm -v; uv --version; codex --version; claude --version; docker compose version; docker buildx version; podman --version; tailscale version; brave-browser --version; code --version'
    bash -lic './cosmikase agent-check'
fi
printf '# test marker\n' >> "$HOME/.bash_aliases"
before="$(sha256sum "$HOME/.bash_aliases")"
expect_shell_refusal
[[ "$before" == "$(sha256sum "$HOME/.bash_aliases")" ]]
echo 'Edited shell file preserved'

# Rehearse restoring just the original link while preserving the new edits.
mv "$HOME/.bash_aliases" "$prior/edited"
mv "$prior/saved-link" "$HOME/.bash_aliases"
[[ "$(readlink "$HOME/.bash_aliases")" == "$prior/aliases" ]]
printf '# previous settings\n' | cmp - "$HOME/.bash_aliases"
grep -qx '# test marker' "$prior/edited"
echo 'Previous shell link restored and target unchanged'
