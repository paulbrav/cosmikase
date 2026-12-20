#!/usr/bin/env bash
# This harness runs in the diskless live guest only.
set -Eeuo pipefail
trap 'echo "Guest smoke check failed on line $LINENO (status $?)" >&2' ERR
[[ "$EUID" != 0 && -e /sys/firmware/qemu_fw_cfg/by_name/opt/input/raw ]] || {
    echo 'Run this script only inside the disposable live guest' >&2
    exit 2
}
sha256sum -c SHA256SUMS
read -r _ archive < SHA256SUMS
work="$(mktemp -d)"
tar -xzf "$archive" -C "$work"
cd "$work/${archive%.tar.gz}"
[[ -x ./cosmikase && -s README.md ]]
python3 -V
profiles=(-p base -p shell -p development -p desktop -p cosmic -p code -p brave
          -p containers -p network -p agents -p research -p podman)
./cosmikase inventory | jq -e '.os=="pop" and .release=="26.04" and .architecture=="x86_64"' >/dev/null
./cosmikase plan --json "${profiles[@]}" -p apps | jq -e '
    .supported and (.resources | has("tools/codex") and has("tools/agy") and
    has("apt/docker.io") and has("files/tiling") and has("tools/rust") and
    has("vendor/code") and has("vendor/brave-browser") and has("flatpak/org.signal.Signal") and
    has("files/shell") and (has("tools/chezmoi") | not))' >/dev/null
./cosmikase plan --json -p code -p codex -p obsidian | jq -e '
    .resources | has("vendor/code") and has("tools/codex") and has("flatpak/md.obsidian.Obsidian")
    and (has("vendor/brave-browser") or has("tools/claude") or has("tools/agy") or
         has("flatpak/org.signal.Signal") or has("files/shell") or has("files/tiling") | not)' >/dev/null
./cosmikase setup --dry-run -p base
echo 'Independent application choices and minimal preview passed'
if [[ "${ONLINE:-0}" != 1 ]]; then exit 0; fi
grep -qw 'cosmikase.online=1' /proc/cmdline
selected=(-p base -p shell)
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
./cosmikase plan --json | jq -e '.resources | has("apt/git") and (has("files/shell") | not)' >/dev/null
./cosmikase plan -p containers --json | jq -e '.resources | has("apt/docker.io")' >/dev/null
expect_shell_refusal
echo 'Custom shell link blocks only the selected shell profile'
[[ "$(readlink "$HOME/.bash_aliases")" == "$prior/aliases" ]]
mv "$HOME/.bash_aliases" "$prior/saved-link"

./cosmikase plan --json "${selected[@]}" > "$prior/selection.json"
./cosmikase setup --yes "${selected[@]}" --allow-vendor-repos
./cosmikase verify
identity="$(stat -c '%d:%i:%y' "$HOME/.bash_aliases")"
./cosmikase setup --resume --yes --allow-vendor-repos
[[ "$(stat -c '%d:%i:%y' "$HOME/.bash_aliases")" == "$identity" ]]
./cosmikase verify --json | jq -er --slurpfile plan "$prior/selection.json" '
    select(.supported and (.profiles | sort) == ($plan[0].profiles | sort) and
           (.resources | keys) == ($plan[0].resources | keys) and
           (.resources | all(. == "managed" or . == "external"))) |
    "Resume verified all \(.resources | length) selected resources and preserved shell identity"'
bash -lic 'set -e; command -v starship; command -v j; ./cosmikase verify --health'
if [[ "${EXTENDED:-0}" == 1 ]]; then
    bash -lic 'set -e; rustc --version; cargo --version; node -v; npm -v; uv --version;
        codex --version; claude --version; docker compose version; docker buildx version;
        podman --version; tailscale version; brave-browser --version; code --version;
        ./cosmikase agent-check'

    # Build a local crate without registry access, then exercise the result from Node.
    project="$prior/fixture"
    bash -lic 'cargo new --offline --quiet --vcs none "$1"' bash "$project"
    printf '%s\n' 'fn main() { println!("{}", 6 * 7); }' > "$project/src/main.rs"
    cat > "$project/check.js" <<'JS'
const { execFileSync } = require("node:child_process");
const result = execFileSync("./target/debug/fixture", { encoding: "utf8" });
require("node:assert/strict").equal(result.trim(), "42");
JS
    bash -lic 'set -e; cd "$1"; cargo build --quiet --offline; node check.js' bash "$project"
    echo 'Fresh login built the Rust project and Node validated its output'

    # Rehearse a separately maintained installation in this disposable account.
    owned="$HOME/.local/bin/agy"
    external="$prior/agy"
    mv "$owned" "$external"
    ln -s "$external" "$owned"
    pins="$prior/approved.toml"
    cat > "$pins" <<EOF
[agy]
version = "1.6.1"
binary = "$external"
sha256 = "93a2c733b736b700109b4efe9455e553fd97727d69f3dd3974cda0229b899a57"
EOF
    before="$(stat -Lc '%d:%i:%y' "$external")"
    ./cosmikase plan -p agents --external-tools "$pins" --json |
        jq -e '.resources["tools/agy"] == "external"' >/dev/null
    ./cosmikase install -p agents --external-tools "$pins"
    bash -lic './cosmikase agent-check --external-tools "$1"' bash "$pins"
    [[ "$(readlink "$owned")" == "$external" ]]
    [[ "$(stat -Lc '%d:%i:%y' "$external")" == "$before" ]]
    mv "$owned" "$prior/approved-link"
    mv "$external" "$owned"
    echo 'Approved external agent verified and preserved'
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
if [[ "${EXTENDED:-0}" == 1 ]]; then
    bash -lic './cosmikase verify -p development --health'
    echo 'Developer tools passed in a fresh login with the original shell link'
fi
