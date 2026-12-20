# Keep an existing installation

A resource is **managed** when it matches the normal recipe, **external** when
a compatible installation has a different owner, **missing** when the recipe
can provide it, or **conflict** when proceeding could interfere with existing
state. The first two count as ready. The label describes the current match.
It does not prove which program originally installed a file.

External resources stay with their existing provider for updates and removal.
A plan checks the selected resources again every time. No approval is saved in
the checkout or inferred from a command name. Back up existing files before
changing anything. Never remove a wrapper, key or source to silence a conflict.

## Agent tools, uv and nvm

Use a private TOML file outside Git when a trusted provider already supplies a
tool. Review the provider, architecture, version, release digests and any
wrapper's behavior before approving its contents. A digest of an unknown file
alone cannot establish trust. Keep the file under your control, without
credentials. Supply it explicitly on each invocation.

```bash
pins="$HOME/.config/cosmikase/reviewed-tools.toml"
./cosmikase plan -p agents -p development --external-tools "$pins" --json
./cosmikase verify -p agents -p development --external-tools "$pins"
```

After reviewing the plan, use the same options with `./cosmikase install` for
any missing items. Leave out unneeded profiles. Approval never selects an
additional profile. A changed or missing approved target is a conflict even
when there is a managed alternative.

Use one table per approved tool. The following example is a template. Replace
each placeholder with an independently checked path or 64 lowercase hex
digits. Use absolute canonical paths without environment variables.

```toml
[claude]
version = "2.1.400"
binary = "/opt/example/bin/claude"
sha256 = "<native executable digest>"

[codex]
version = "0.180.0"
binary = "/opt/example/bin/codex"
sha256 = "<native executable digest>"
wrapper = "/opt/example/bin/reviewed-launcher"
wrapper_sha256 = "<launcher digest>"

[uv]
version = "0.11.15"
binary = "/opt/example/bin/uv"
sha256 = "<uv executable digest>"
uvx_binary = "/opt/example/bin/uvx"
uvx_sha256 = "<uvx executable digest>"

[node]
version = "24.25.0"
sha256 = "<node executable digest>"
nvm_sha256 = "<nvm.sh digest>"
npm_sha256 = "<npm-cli.js digest>"
```

The numeric version is your review attestation. The plan never executes a
wrapper, sources nvm, or runs a binary to ask for its version. The supported
range starts at the following reviewed versions and ends before the next
major version.

| Section | Minimum |
| --- | --- |
| `codex` | 0.179.0 |
| `claude` | 2.1.353 |
| `agy` | 1.6.1 |
| `node` | 24.24.0 |
| `uv` and `uvx` | 0.11.15 |

- For a native CLI, all matching entries on PATH and in `~/.local/bin` must
  resolve to the reviewed x86-64 ELF executable. For a wrapper, add both
  wrapper fields. All visible entries must then resolve to that launcher.
  The reviewer must verify that it uses the declared binary directly.
  Dynamic dispatch, shell aliases and private wrapper configuration cannot be
  verified by these checks. Review them separately after login.
- For uv, review both the native uv and uvx binaries. All visible command
  entries must resolve to the declared pair. Unreviewed PATH entries block
  installation to avoid replacing a working tool with a higher-priority one.
- For nvm, use `~/.nvm`, a literal default alias such as `v24.25.0` followed
  by a newline, and the exact `versions/node/v24.25.0` directory. Check
  `bin/node` and `lib/node_modules/npm/bin/npm-cli.js` under that directory.
  The `bin/npm` symlink must still point to the npm script. Any active node
  and npm commands must agree with the reviewed selection. Your shell
  continues to own activation. A Git checkout of nvm requires explicit review
  even if the versions match. No nvm hook is installed for an external tool.

When the provider updates, review the new release and adjust the private
approval. To undo an approval, omit that table and re-run the plan. Restore
any previous release through its original provider before reusing old pins.

## Existing package channels

A vendor package can qualify without a private file. The package must be
installed, and the exact version must be offered by the single expected
amd64 origin in the local APT indexes. The channel must use the expected
HTTPS URI, suite and main component, with the pinned key digest checked
against a regular file under `/etc/apt/keyrings` or `/usr/share/keyrings`.
See [the vendor pins](../src/cosmikase/apt.py). Only a narrow subset of
[APT source formats](https://manpages.debian.org/trixie/apt/sources.list.5.en.html)
is recognized, including [Brave's source](https://brave-browser-apt-release.s3.brave.com/brave-browser.sources)
and an explicit signed Tailscale list entry.

A duplicate source, unknown option, missing package on an external channel,
different key, or unavailable version leaves a conflict. Review local
`apt-cache madison PACKAGE` output and the provider's channel instructions.
Planning uses local metadata with [disk cache generation disabled](https://manpages.debian.org/trixie/apt/apt.conf.5.en.html).
It cannot reconstruct the historical origin of installed bytes. Review
updates independently. The installer never takes over an external channel
or turns off signature verification.

A single supported system-wide Flatpak also counts as external. Keep its
scope and remote unchanged. See [ownership and recovery](design.md).
