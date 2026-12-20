"""Build the public Pop 26 recipe from a fixed list of committed Git blobs."""

import argparse
import gzip
import hashlib
import io
import re
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = """
__init__ agent_profile apt cli engine external files flatpak health model preflight
selection setup sources system tools ui
""".split()
PROFILES = """
agy base brave claude code codex containers cosmic desktop development
network obsidian onlyoffice podman research shell signal
""".split()
SOURCES = (
    "LICENSE",
    "cosmikase",
    "packaging/README.md",
    "packaging/RECOVERY.md",
    "assets/dot_bash_aliases",
    "assets/dot_config/cosmic/com.system76.CosmicComp/v1/active_hint",
    "assets/dot_config/cosmic/com.system76.CosmicComp/v1/autotile",
    "src/main.py",
    "src/cosmikase/codex-files.json",
    *(f"src/cosmikase/{name}.py" for name in MODULES),
    *(f"profiles/{name}.toml" for name in PROFILES),
)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def archive(commit: str, prefix: str) -> bytes:
    tree = {}
    for record in git("ls-tree", "-r", commit, "--", *SOURCES).decode().splitlines():
        metadata, name = record.split("\t")
        tree[name] = metadata.split()

    result = io.BytesIO()
    # Omit the output path, wall clock, local ownership and umask from both layers.
    with (
        gzip.GzipFile(fileobj=result, mode="wb", mtime=0, compresslevel=9) as stream,
        tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as bundle,
    ):
        for source in sorted(SOURCES):
            if source not in tree:
                raise SystemExit(f"Missing committed input: {source}")
            mode, kind, oid = tree[source]
            expected = "100755" if source == "cosmikase" else "100644"
            if kind != "blob" or mode != expected:
                raise SystemExit(f"Expected regular file mode {expected}: {source}")
            data = git("cat-file", "blob", oid)
            info = tarfile.TarInfo(f"{prefix}/{source.removeprefix('packaging/')}")
            info.mode = int(mode, 8) & 0o777
            info.size = len(data)
            bundle.addfile(info, io.BytesIO(data))
    return result.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", help="require this exact release tag")
    parser.add_argument("--out", help="new or empty output directory")
    args = parser.parse_args()
    commit = git("rev-parse", "HEAD").decode().strip()
    # Read the committed version without importing a potentially edited package.
    init = git("show", f"{commit}:src/cosmikase/__init__.py").decode()
    matches = re.findall(
        r'^RELEASE = "(pop26-v[0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9.]+)?)"$', init, re.M
    )
    if len(matches) != 1:
        parser.error("set one valid RELEASE in the committed src/cosmikase/__init__.py")
    version = matches[0]
    if args.version and args.version != version:
        parser.error(f"HEAD declares {version}, requested {args.version}")
    prefix = f"cosmikase-{version}"
    name = f"{prefix}.tar.gz"
    data = archive(commit, prefix)
    checksum = f"{hashlib.sha256(data).hexdigest()}  {name}\n"
    outputs = {name: data, "SHA256SUMS": checksum.encode()}

    out = Path(args.out or f"target/{version}")
    out.mkdir(parents=True, exist_ok=True)
    if out.is_symlink() or any(
        p.is_symlink()
        or not p.is_file()
        or p.name not in outputs
        or p.read_bytes() != outputs[p.name]
        for p in out.iterdir()
    ):
        raise SystemExit("Choose a new output directory to preserve the existing files.")
    for filename, contents in outputs.items():
        path = out / filename
        if not path.exists():
            with path.open("xb") as target:
                target.write(contents)
    print(f"Built {out / name} from {commit}")
    print(checksum, end="")


if __name__ == "__main__":
    main()
