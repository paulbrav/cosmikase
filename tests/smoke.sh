#!/usr/bin/env bash
# The online installer path is only for the disposable Pop guest.
set -euo pipefail
python3 -V
./cosmikase inventory >/dev/null
./cosmikase plan -p development -p desktop -p apps -p containers -p network -p agents -p research -p podman
./install.sh --dry-run >/dev/null
if [[ "${ONLINE:-0}" == 1 ]]; then
    [[ -r /sys/firmware/qemu_fw_cfg/by_name/opt/repo/raw ]] || [[ -e /sys/firmware/qemu_fw_cfg/by_name/opt/repo/raw ]]
    ./install.sh
    ./cosmikase verify
    ./install.sh
    bash -ic 'command -v chezmoi && command -v starship && command -v j'
    printf '# test marker\n' >> "$HOME/.bash_aliases"
    if ./install.sh; then echo "Conflict ignored" >&2; exit 1; fi
    grep -q 'test marker' "$HOME/.bash_aliases"
fi
