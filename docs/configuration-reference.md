# Profile contract

Each profiles/NAME.toml file contains one or more nonempty lists of strings. Names begin with a lowercase letter and contain only lowercase letters, digits or hyphens. Base is implicit. Duplicate declarations and unknown keys are errors. Selecting the same profile twice is harmless.

```toml
apt = ["tealdeer", "7zip"]
flatpak = ["org.gimp.GIMP"]
```

| Field | Values |
|---|---|
| apt | Native package names, excluding reserved vendor packages and APT option or operation syntax |
| vendor | brave-browser, code, tailscale |
| flatpak | Application IDs, no command-line flags or branch selectors |
| tools | chezmoi, uv, node, rust, codex, claude |
| files | shell, tiling, hint |

Dependencies are automatic. Files need chezmoi. Flatpak IDs require flatpak. Agents require Node. Rust needs rustup. No arbitrary shell commands, URLs, environment interpolation or local override files are accepted. Add a small profile for a real workflow and include it in the full guest plan. Use selections that name all desired profiles. Review source changes like code.
