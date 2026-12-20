"""Exercise a fresh disposable guest using only an ephemeral synthetic repository."""

import hashlib
import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def verify(channel: Path, repo: Path) -> None:
    def git(*args: str) -> None:
        subprocess.run(
            [
                "/usr/bin/git",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=test@example.invalid",
                *args,
            ],
            cwd=repo,
            env={"HOME": str(repo), "GIT_CONFIG_NOSYSTEM": "1"},
            check=True,
            capture_output=True,
        )

    def dispatch(*args: str, expected: int = 0) -> dict:
        # Every call creates and exits a separate client process.
        request = [
            sys.executable,
            "-I",
            "-S",
            str(HERE / "main.py"),
            *args,
            "--channel",
            str(channel),
        ]
        response = subprocess.run(request, timeout=15, capture_output=True)
        if (
            response.returncode != expected
            or b"SYNTHETIC-PRIVATE" in response.stdout + response.stderr
        ):
            raise RuntimeError("unexpected response during " + args[0])
        if args[0] == "status" and expected == 2:
            assert b"unknown job, transfer may be incomplete" in response.stderr
        record = json.loads(response.stdout) if response.stdout else {}
        if record.get("state") in ("passed", "failed", "cancelled", "lost"):
            fields = {k: v for k, v in record.items() if k != "result_sha256"}
            canonical = json.dumps(fields, sort_keys=True, separators=(",", ":")).encode("ascii")
            assert record["result_sha256"] == hashlib.sha256(canonical).hexdigest()
        return record

    def wait_for(job: str, code: int) -> dict:
        until = time.monotonic() + 65
        while time.monotonic() < until:
            if dispatch("status", job)["state"] != "running":
                return dispatch("result", job, expected=code)
            time.sleep(0.25)
        raise RuntimeError("guest test timeout")

    def fingerprint() -> dict:
        return {
            p.relative_to(repo): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in repo.rglob("*")
            if p.is_file()
        }

    git("init", "-b", "main", "--object-format=sha1")
    selected = repo / "input.txt"
    selected.write_bytes(b"42\n")
    git("add", "input.txt")
    git("commit", "-m", "Synthetic fixture")
    (repo / ".git/info/exclude").write_text("sentinel\n")
    (repo / "sentinel").write_bytes(b"SYNTHETIC-PRIVATE")
    base = ["--repo", str(repo), "--workload", "sum-v1"]
    edited = [*base, "--edit", "input.txt"]

    # A failed local edit must remain frozen even if reverted before guest launch.
    for data, args, expected in [(b"41\n", edited, 1), (b"42\n", base, 0)]:
        selected.write_bytes(data)
        before = fingerprint()
        local = subprocess.run(
            [sys.executable, "-I", "-S", str(HERE / "check.py")],
            cwd=repo,
            capture_output=True,
            timeout=60,
        )
        assert local.returncode == expected
        plan = dispatch("plan", *args)
        job = plan["job"]
        if expected:
            dispatch("submit", job, *base, expected=2)
            # An interrupted packet missing only the final delimiter must never launch.
            with socket.socket(socket.AF_UNIX) as sock:
                sock.connect(str(channel))
                packet = f"0000000000000001 submit {job} {plan['source']['revision']} 41"
                sock.sendall(packet.encode())
            dispatch("status", job, expected=2)
            assert dispatch("stage", job, *args)["launches"] == 0
            assert before == fingerprint()
            selected.write_bytes(b"42\n")
            before = fingerprint()
            dispatch("submit", job, *base, expected=2)
            running = dispatch("run", job)
        else:
            running = dispatch("submit", job, *args)
        assert running["state"] == "running"
        # Leave the guest alone without any client or channel connection.
        time.sleep(1)
        result = wait_for(job, expected)
        assert result["log"].encode() == local.stdout.strip()
        assert result["output_sha256"] == hashlib.sha256(local.stdout).hexdigest()
        assert result["launches"] == 1 and result["exit_code"] == expected
        assert result == dispatch("run", job)
        assert result["source"] == plan["source"]
        assert fingerprint() == before
        print(f"local and guest {result['state']}, one launch, unchanged source")

    git("commit", "--allow-empty", "-m", "Cancellation fixture")
    before = fingerprint()
    job = dispatch("plan", *base)["job"]
    assert dispatch("submit", job, *base)["state"] == "running"
    assert dispatch("submit", job, *base)["launches"] == 1
    cancelled = dispatch("cancel", job)
    assert cancelled["state"] == "cancelled" and cancelled["exit_code"] == -9
    assert dispatch("result", job, expected=3) == cancelled
    assert dispatch("run", job) == cancelled
    assert fingerprint() == before
    print("cancelled, no duplicate, original checkout unchanged")


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        sys.exit("Use python3 -I -S rehearse.py CHANNEL with assertions enabled")
    with tempfile.TemporaryDirectory() as scratch:
        verify(Path(sys.argv[1]), Path(scratch))
