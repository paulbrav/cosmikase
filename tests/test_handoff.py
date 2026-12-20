"""Two disposable Git checkouts for #13. No real repositories or agent state."""

import json
import subprocess
import sys
from base64 import b64decode, b64encode
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

GIT_ENV = {
    "PATH": "/usr/bin:/bin",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_AUTHOR_DATE": "2026-12-20T00:00:00Z",
    "GIT_COMMITTER_DATE": "2026-12-20T00:00:00Z",
    "GIT_ALLOW_PROTOCOL": "file",
}
CANARY = b"synthetic-source-only"
# Fixed author and timestamps give this fixture a known identity across both hosts.
FIXTURE_HEAD = "3b3ced79cb0572368ef7b4e6469eedb62259c0e3"


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
        cwd=repo,
        env=GIT_ENV,
        capture_output=True,
        timeout=10,
        check=True,
    ).stdout


def init(repo: Path):
    repo.mkdir()
    git(repo, "init", "--template=", "--object-format=sha1", "-b", "main")


def fixture(repo: Path):
    init(repo)
    (repo / ".gitignore").write_text("*.ignored\n")
    (repo / "code.txt").write_text("base\n")
    git(repo, "add", ".gitignore", "code.txt")
    git(repo, "commit", "-m", "Base")
    git(repo, "tag", "baseline")
    (repo / "code.txt").write_text("local commit\n")
    git(repo, "commit", "-am", "Unpushed")
    (repo / "code.txt").write_text("staged\n")
    git(repo, "add", "code.txt")
    (repo / "code.txt").write_text("unstaged\n")
    (repo / "next.txt").write_text("selected\n")
    (repo / "source.ignored").write_bytes(CANARY)
    assert git(repo, "check-ignore", "source.ignored")
    assert git(repo, "rev-list", "--count", "baseline..HEAD") == b"1\n"
    assert not git(repo, "remote")
    assert git(repo, "rev-parse", "HEAD").decode().strip() == FIXTURE_HEAD


def contents(repo: Path) -> dict[str, bytes]:
    return {
        "index": git(repo, "show", ":code.txt"),
        "worktree": (repo / "code.txt").read_bytes(),
        "selected": (repo / "next.txt").read_bytes(),
    }


def evidence(repo: Path) -> dict[str, str]:
    assert git(repo, "status", "--porcelain=v1") == b"MM code.txt\n?? next.txt\n"
    return {
        "head": git(repo, "rev-parse", "HEAD").decode().strip(),
        **{name: sha256(data).hexdigest() for name, data in contents(repo).items()},
    }


def checkpoint(repo: Path) -> bytes:
    # Only this two-commit synthetic fixture. A bundle contains reachable history.
    packet = {"history": git(repo, "bundle", "create", "-", "main"), **contents(repo)}
    assert all(CANARY not in data for data in packet.values())
    return json.dumps({key: b64encode(data).decode() for key, data in packet.items()}).encode()


def restore(root: Path, data: bytes, expected: str):
    if len(data) > 4096 or sha256(data).hexdigest() != expected:
        raise ValueError("incomplete or unexpected checkpoint")
    packet = {key: b64decode(value, validate=True) for key, value in json.loads(data).items()}
    if set(packet) != {"history", "worktree", "index", "selected"}:
        raise ValueError("unexpected checkpoint fields")
    bundle = root / "fixture.bundle"
    bundle.write_bytes(packet["history"])
    repo = root / "destination"
    init(repo)
    git(repo, "bundle", "verify", str(bundle))
    git(repo, "fetch", str(bundle), "refs/heads/main")
    if git(repo, "rev-parse", "FETCH_HEAD").decode().strip() != FIXTURE_HEAD:
        raise ValueError("unexpected fixture revision")
    git(repo, "switch", "--detach", "FETCH_HEAD")
    (repo / "code.txt").write_bytes(packet["index"])
    git(repo, "add", "code.txt")
    (repo / "code.txt").write_bytes(packet["worktree"])
    (repo / "next.txt").write_bytes(packet["selected"])
    assert not (repo / "source.ignored").exists()
    assert {p.name for p in repo.iterdir()} == {".git", ".gitignore", "code.txt", "next.txt"}
    git(repo, "fsck", "--strict")
    return evidence(repo)


def test_interrupted_checkpoint(tmp_path: Path):
    source = tmp_path / "source"
    fixture(source)
    before = evidence(source)
    packet = checkpoint(source)
    digest = sha256(packet).hexdigest()
    extra = json.dumps({**json.loads(packet), "extra": "b2s="}).encode()
    for bad, expected in (
        (packet[: len(packet) // 2], digest),
        (packet + b"x", digest),
        (extra, sha256(extra).hexdigest()),
    ):
        try:
            restore(tmp_path, bad, expected)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid packet accepted")
        assert set(tmp_path.iterdir()) == {source}
    assert restore(tmp_path, packet, digest) == before
    assert evidence(source) == before
    assert (source / "source.ignored").read_bytes() == CANARY


def send(root: Path):
    repo = root / "source"
    fixture(repo)
    before = evidence(repo)
    packet = checkpoint(repo)
    print(sha256(packet).hexdigest())
    print(packet.decode())
    # Give the test controller time to detach. No second launch after reconnect.
    with subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-c",
            "import time,os; time.sleep(2); os.execlp('git','git','fsck','--strict')",
        ],
        cwd=repo,
        env=GIT_ENV,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as job:
        assert job.poll() is None
        while True:
            print("PENDING", flush=True)
            if input() != "status":
                raise ValueError("expected status")
            if job.poll() is not None:
                break
        assert job.returncode == 0
    assert evidence(repo) == before
    assert (repo / "source.ignored").read_bytes() == CANARY
    print(json.dumps(before), flush=True)


def receive(root: Path):
    expected = input()
    try:
        restore(root, input().encode(), expected)
    except ValueError:
        assert not list(root.iterdir())
        print("REFUSED", flush=True)
    else:
        raise AssertionError("first transfer should be interrupted")
    print(json.dumps(restore(root, input().encode(), expected)), flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("run with assertions enabled")
    with TemporaryDirectory() as scratch:
        {"send": send, "receive": receive}[sys.argv[1]](Path(scratch))
