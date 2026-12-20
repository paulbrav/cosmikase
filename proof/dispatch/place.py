"""Manual placement of the sum-v1 rehearsal. No service or installed configuration."""

import argparse
import os
import re
import select
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from . import main as dispatch
else:
    # With -I the script directory is deliberately absent.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import main as dispatch

ROOT = Path("/run/cosmikase-proof")
PRIVATE = ROOT / "private"
CHANNEL = PRIVATE / "guest"
IMPLEMENTATION = "7a12211f67b9bb72cbf6dd9b3cd3d809427980f7abc29d887b93d910a109f9cb"
WORKLOAD = "sum-v1"
POLICY = "landlock-4-seccomp-v1"
MEMORY_MIB = 128
FRESH_SECONDS = 15
CLIENTS = ("codex", "claude", "agy")


def approval() -> dict:
    """The operator supplies a read-only, short-lived grant in the disposable client."""
    grant = ROOT / "approval.toml"
    for path, kind in ((ROOT, stat.S_ISDIR), (grant, stat.S_ISREG)):
        meta = path.lstat()
        dispatch.require(
            kind(meta.st_mode)
            and meta.st_uid == 0
            and not meta.st_mode & 0o022
            and not os.access(path, os.W_OK),
            "operator approval required",
        )
    dispatch.require(grant.stat().st_size <= 4096, "invalid approval")
    private = PRIVATE.lstat()
    dispatch.require(
        stat.S_ISDIR(private.st_mode)
        and private.st_uid == os.getuid()
        and private.st_mode & 0o077 == 0,
        "private session required",
    )
    return tomllib.loads(grant.read_text(encoding="utf-8"))


def validate(grant: dict, options: argparse.Namespace, snapshot: str) -> None:
    required = {
        "workload": WORKLOAD,
        "host": "disposable-kvm",
        "policy": POLICY,
        "job": options.job,
        "snapshot": snapshot,
    }
    flags = {"guest_approved", "local_approved"}
    numbers = {"sampled_at", "available_mib", "cpus"}
    dispatch.require(
        set(grant) == set(required) | flags | numbers
        and required.items() <= grant.items()
        and all(type(grant[k]) is bool for k in flags)
        and all(type(grant[k]) is int and grant[k] >= 0 for k in numbers),
        "unapproved workload, host, policy or snapshot",
    )
    dispatch.require(
        0 <= time.monotonic() - grant["sampled_at"] < FRESH_SECONDS,
        "capacity or approval expired",
    )


def permitted(snapshot: str, *, consume: bool) -> bool:
    """Only the lab supervisor can prime this read-only FIFO, once per snapshot."""
    path = ROOT / snapshot
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        meta = os.fstat(fd)
        dispatch.require(
            stat.S_ISFIFO(meta.st_mode)
            and meta.st_uid == 0
            and not meta.st_mode & 0o222
            and not os.access(path, os.W_OK),
            "operator gate required",
        )
        return available(fd, consume=consume)
    finally:
        os.close(fd)


def available(fd: int, *, consume: bool) -> bool:
    poller = select.poll()
    poller.register(fd, select.POLLIN)
    if poller.poll(0) != [(fd, select.POLLIN)]:
        return False
    try:
        return not consume or os.read(fd, 2) == b"1"
    except BlockingIOError:
        # Another client claimed the operation between poll and read.
        return False


def decide(options: argparse.Namespace, grant: dict) -> tuple[str, str]:
    """Only a hello and a local plan may precede a fallback. No job has been submitted."""
    if options.mode == "local" or not grant["guest_approved"]:
        reason = "local only"
    elif grant["cpus"] < 1 or grant["available_mib"] < MEMORY_MIB:
        reason = "insufficient guest capacity"
    else:
        try:
            plan = dispatch.dispatch(
                argparse.Namespace(
                    action="plan", channel=CHANNEL, repo=options.repo, edit=options.edit
                )
            )
        except (FileNotFoundError, ConnectionRefusedError, TimeoutError):
            reason = "guest offline before submission"
        else:
            env = plan["environment"]
            dispatch.require(
                plan["job"] == options.job
                and env["policy"] == POLICY
                and env["implementation"] == IMPLEMENTATION
                and env["arch"] == "x86_64",
                "guest identity or policy mismatch",
            )
            return "guest", "approved guest ready"
    dispatch.require(options.mode != "guest", reason)
    dispatch.require(grant["local_approved"], "local execution not approved")
    return "local", reason


def local(answer: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "input.txt").write_bytes((answer + "\n").encode())
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(dispatch.CHECK.resolve())],
            cwd=tmp,
            env={},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=dispatch.TIME_LIMIT,
        )
    failed = answer == "41"
    dispatch.require(
        result.returncode == int(failed)
        and result.stdout == (b"FAIL\n" if failed else b"PASS\n")
        and not result.stderr,
        "unexpected local result",
    )
    return {"state": "failed" if failed else "passed", "exit_code": result.returncode}


def place(options: argparse.Namespace) -> dict:
    dispatch.require(options.mode != "off", "delegation disabled")
    dispatch.require(
        options.mode in ("local", "guest", "auto")
        and options.action in ("plan", "run")
        and options.client in CLIENTS
        and options.workload == WORKLOAD
        and re.fullmatch("[0-9a-f]{64}", options.job) is not None
        and dispatch.implementation() == IMPLEMENTATION,
        "unreviewed request or implementation",
    )
    grant = approval()
    source, answer = dispatch.capture(options.repo, options.edit)
    snapshot = dispatch.digest(dispatch.encode(source))
    validate(grant, options, snapshot)
    result = {"client": options.client, "job": options.job}
    blocked = {
        **result,
        "destination": "none",
        "state": "blocked",
        "reason": "approval unavailable or already claimed",
        "recovery": "inspect the original attempt by its job ID",
    }
    if not permitted(snapshot, consume=False):
        return blocked
    destination, reason = decide(options, grant)
    result.update(destination=destination, reason=reason, state="planned")
    # Recheck operator evidence after I/O, then claim before either kind of launch.
    dispatch.require(approval() == grant, "operator approval changed")
    validate(grant, options, snapshot)
    if options.action == "plan":
        return result
    if not permitted(snapshot, consume=True):
        return blocked
    try:
        if destination == "local":
            return {**result, **local(answer)}
        reply = dispatch.dispatch(
            argparse.Namespace(
                action="submit",
                channel=CHANNEL,
                job=options.job,
                repo=options.repo,
                edit=options.edit,
            )
        )
        return {**result, "state": reply["state"], "launches": reply["launches"]}
    except (dispatch.Refused, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return {
            **result,
            "state": "unknown",
            "reason": "no verified acknowledgement",
            "recovery": "check status with this job ID"
            if destination == "guest"
            else "inspect local attempt",
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("plan", "run"))
    parser.add_argument("--client", choices=CLIENTS, required=True)
    parser.add_argument("--mode", choices=("off", "local", "guest", "auto"), default="off")
    parser.add_argument("--workload", choices=[WORKLOAD], required=True)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--edit", choices=["input.txt"])
    parser.add_argument("--job", required=True)
    args = parser.parse_args()
    try:
        result = place(args)
    except dispatch.Refused as error:
        parser.exit(2, f"blocked: {error}\n")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        parser.exit(2, "blocked: operator evidence, fixture or guest unavailable\n")
    print(dispatch.encode(result).decode())
    if result["state"] in ("blocked", "unknown"):
        parser.exit(2, "Inspect the original attempt. Never rerun locally on uncertainty.\n")
    if result["state"] == "failed":
        parser.exit(1)
    if result["state"] in ("lost", "cancelled", "staged"):
        parser.exit(3)


if __name__ == "__main__":
    main()
