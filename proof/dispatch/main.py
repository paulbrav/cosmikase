"""Manual, one-workload proof for a private channel to a disposable Linux guest."""

import argparse
import hashlib
import json
import os
import re
import secrets
import select
import shutil
import socket
import stat
import subprocess
import sys
import time
from pathlib import Path

WORKLOAD = "sum-v1"
POLICY = "landlock-4-seccomp-v1"
CHECK = Path(__file__).with_name("check.py")
GUARD = CHECK.with_name("policy.py")
GUARD_SHA256 = "3d17b30bfabaca2cdf3d079f68fc8b1f8551a56ddfd6ad1aa301277eaaeaef0b"
GUEST_DIR = Path("/tmp/dispatch")
TIME_LIMIT = 60
MAX_JOBS = 8
SESSION_SECONDS = 120
TERMINAL = {"passed", "failed", "cancelled", "lost"}


class Refused(Exception):
    pass


def require(ok: bool, message: str = "invalid request") -> None:
    if not ok:
        raise Refused(message)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def implementation() -> str:
    guard = GUARD.read_bytes()
    require(digest(guard) == GUARD_SHA256, "unapproved policy")
    return digest(b"\0".join([Path(__file__).read_bytes(), CHECK.read_bytes(), guard]))


def guard_command(mode: str) -> list[str]:
    require(mode in ("preflight", "worker"), "invalid guard mode")
    return [sys.executable, "-I", "-S", "-B", str(GUARD.resolve()), mode]


def enforceable() -> bool:
    for path in (CHECK.parent, CHECK, GUARD, Path(__file__)):
        if path.is_symlink() or path.stat().st_uid != 0 or os.access(path, os.W_OK):
            return False
    check = subprocess.run(
        guard_command("preflight"),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=20,
        env={},
    )
    return check.returncode == 0 and check.stdout == b"verified\n" and not check.stderr


def source(revision: str, answer: str) -> dict:
    require(re.fullmatch("[a-f0-9]{40}", revision) is not None)
    require(answer in ("41", "42"))
    return {
        "revision": revision,
        "edit": "input.txt" if answer == "41" else None,
        "input_sha256": digest((answer + "\n").encode()),
    }


def capture(repo: Path, edit: str | None) -> tuple[dict, str]:
    """Only export the two possible values of one ordinary file from our Git fixture."""
    require((repo / ".git").is_dir() and not (repo / ".git").is_symlink(), "fixture repo required")

    def git(*args: str) -> bytes:
        return subprocess.check_output(
            ["/usr/bin/git", "-c", "core.fsmonitor=false", *args],
            cwd=repo,
            stderr=subprocess.DEVNULL,
            env={
                "GIT_DIR": ".git",
                "GIT_WORK_TREE": ".",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_ALLOW_PROTOCOL": "",
                "GIT_TERMINAL_PROMPT": "0",
            },
            timeout=5,
        )

    revision = git("rev-parse", "--verify", "HEAD^{commit}").strip().decode("ascii")
    require(re.fullmatch("[a-f0-9]{40}", revision) is not None, "unexpected revision")
    blob = revision + ":input.txt"
    oid = git("rev-parse", blob).strip()
    require(
        git("ls-tree", "-z", revision) == b"100644 blob " + oid + b"\tinput.txt\0",
        "unexpected tree",
    )
    require(
        git("cat-file", "-s", blob) == b"3\n" and git("cat-file", "blob", blob) == b"42\n",
        "unexpected base",
    )
    require(
        git("ls-files", "--stage", "-z") == b"100644 " + oid + b" 0\tinput.txt\0", "ambiguous index"
    )
    path = repo / "input.txt"
    require(stat.S_ISREG(path.lstat().st_mode), "unsafe input")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        meta = os.fstat(fd)
        require(
            stat.S_ISREG(meta.st_mode) and not meta.st_mode & 0o111 and meta.st_nlink == 1,
            "unsafe input",
        )
        raw = os.read(fd, 4)
    finally:
        os.close(fd)
    require(raw in (b"41\n", b"42\n"), "unapproved input")
    snap = source(revision, raw[:2].decode())
    require(snap["edit"] == edit, "select the exact unstaged edit")
    require(git("rev-parse", "HEAD").strip() == revision.encode(), "revision changed")
    return snap, raw[:2].decode()


def describe(env: dict, snap: dict) -> dict:
    identity = {"environment": env, "source": snap}
    return {**identity, "job": digest(encode(identity))}


def seal(record: dict) -> dict:
    """Bind terminal output and disposition to the full original job identity."""
    if record["state"] in TERMINAL:
        return {**record, "result_sha256": digest(encode(record))}
    return record


def verified(record: dict, job: str, env: dict) -> dict:
    snap = record.get("source")
    if not isinstance(snap, dict) or not isinstance(snap.get("revision"), str):
        raise Refused("invalid source")
    require(snap == source(snap["revision"], "41" if snap.get("edit") else "42"), "invalid source")
    identity = describe(env, snap)
    require(identity["job"] == job, "unverified result")
    state = record.get("state")
    expected = {**identity, "state": state}
    if state in ("passed", "failed"):
        code, log = (1, "FAIL") if snap["edit"] else (0, "PASS")
        require(state == ("failed" if code else "passed"), "result contradicts fixture")
        expected.update(
            launches=1, exit_code=code, log=log, output_sha256=digest((log + "\n").encode())
        )
    elif state in ("staged", "running"):
        expected.update(launches=0 if state == "staged" else 1)
    else:
        require(state in ("cancelled", "lost"), "unknown state")
        if record.get("launches") == 0:
            expected.update(launches=0, exit_code=None)
        else:
            code = record.get("exit_code")
            require(type(code) is int and -64 <= code <= 255, "invalid worker exit")
            require(state != "cancelled" or code == -9, "invalid cancellation")
            expected.update(launches=1, exit_code=code, log="", output_sha256=digest(b""))
    require(encode(record) == encode(seal(expected)), "invalid record fields")
    return record


class Receiver:
    """One active child. No network listener, user arguments, workspace mount or queue."""

    def __init__(self, root: Path):
        revision = implementation()
        require(enforceable(), "guest policy unavailable")
        self.expires = time.monotonic() + SESSION_SECONDS
        root.mkdir(mode=0o700)
        self.root = root
        self.environment = {
            "workload": WORKLOAD,
            "policy": POLICY,
            "implementation": revision,
            "session": secrets.token_hex(16),
            "kernel": os.uname().release,
            "arch": os.uname().machine,
            "python": sys.version.split()[0],
        }
        self.active: subprocess.Popen[bytes] | None = None
        self.record: dict = {}
        self.latest: dict[str, str] = {}
        self.deadline = 0.0

    def save(self, record: dict) -> None:
        tmp = self.root / "pending"
        data = encode(seal(record))
        tmp.write_bytes(data)
        tmp.replace(self.root / record["job"])
        self.latest[record["job"]] = digest(data)

    def read(self, job: str) -> dict:
        path = self.root / job
        require(job in self.latest and path.is_file(), "unknown job")
        data = path.read_bytes()
        require(digest(data) == self.latest[job], "stale or altered record")
        return verified(json.loads(data), job, self.environment)

    def poll(self, cancel: bool = False) -> None:
        child = self.active
        if child is None:
            return
        if child.poll() is None:
            if not cancel and time.monotonic() < self.deadline:
                return
            child.kill()
        output, _ = child.communicate(timeout=5)
        code = child.returncode
        edited = self.record["source"]["edit"]
        if not edited and code == 0 and output == b"PASS\n":
            state = "passed"
        elif edited and code == 1 and output == b"FAIL\n":
            state = "failed"
        else:
            state = "cancelled" if cancel and code == -9 else "lost"
            output = b""
        self.clear()
        self.record.update(
            state=state, exit_code=code, log=output.decode().strip(), output_sha256=digest(output)
        )
        self.save(self.record)
        self.active = None

    def clear(self) -> None:
        shutil.rmtree(self.root / "work")

    def close(self) -> None:
        """The session owns the whole private job directory, including the retry ledger."""
        self.expires = 0.0
        try:
            if self.active is not None:
                self.active.kill()
                self.active.communicate(timeout=5)
                self.active = None
        finally:
            self.latest.clear()
            self.record.clear()
            shutil.rmtree(self.root)

    def handle(self, fields: list[str]) -> dict:
        require(time.monotonic() < self.expires, "session expired")
        self.poll()
        if fields == ["hello"]:
            require(
                implementation() == self.environment["implementation"], "implementation changed"
            )
            return self.environment
        require(len(fields) >= 2)
        action, job, *args = fields
        require(re.fullmatch("[a-f0-9]{64}", job) is not None)
        path = self.root / job
        if action in ("stage", "submit"):
            require(len(args) == 2)
            identity = describe(self.environment, source(*args))
            require(job == identity["job"], "source or policy changed")
            if job not in self.latest:
                require(self.active is None, "busy")
                require(
                    not path.exists() and len(self.latest) < MAX_JOBS, "guest full or conflicting"
                )
                self.save({**identity, "state": "staged", "launches": 0})
        else:
            require(not args and action in ("status", "result", "cancel", "run"))
        record = self.read(job)
        if action == "cancel":
            if record["state"] == "staged":
                record.update(state="cancelled", exit_code=None)
                self.save(record)
            elif record["state"] == "running":
                require(self.record["job"] == job, "unverified active job")
                self.poll(cancel=True)
        elif action in ("run", "submit") and record["state"] == "staged":
            require(self.active is None, "busy")
            require(
                implementation() == self.environment["implementation"], "implementation changed"
            )
            work = self.root / "work"
            work.mkdir(mode=0o700)
            (work / "scratch").mkdir(mode=0o700)
            data = b"41\n" if record["source"]["edit"] else b"42\n"
            (work / "input.txt").write_bytes(data)
            try:
                self.active = subprocess.Popen(
                    guard_command("worker"),
                    cwd=work,
                    env={},
                    stdin=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                )
            except OSError:
                self.clear()
                record.update(state="lost", exit_code=None)
            else:
                record.update(state="running", launches=1)
                self.record = record
                self.deadline = time.monotonic() + TIME_LIMIT
            self.save(record)
        return self.read(job)


def serve() -> None:
    require(os.geteuid() == 65534 and os.isatty(0), "disposable guest only")
    receiver = Receiver(GUEST_DIR)
    try:
        # A stalled peer must not keep the worker or records alive past the deadline.
        os.set_blocking(1, False)
        communicate(receiver)
    finally:
        receiver.close()


def communicate(receiver: Receiver) -> None:
    pending = b""
    interrupted = False
    while time.monotonic() < receiver.expires:
        receiver.poll()
        if not select.select([0], [], [], 0.1)[0]:
            continue
        incoming = os.read(0, 512)
        if not incoming:
            return
        pending += incoming
        while b"\n" in pending:
            line, pending = pending.split(b"\n", 1)
            token, _, command = line.partition(b" ")
            if b"\x00" in line or not re.fullmatch(b"[a-f0-9]{16}", token):
                continue
            try:
                reply = receiver.handle(command.decode("ascii").split(" "))
            except Refused as error:
                reply = {
                    "error": "unknown job" if str(error) == "unknown job" else "request refused"
                }
            except UnicodeError:
                reply = {"error": "request refused"}
            # Finish short writes. Bound a stalled reply and let the next frame resync.
            packet = (b"\n" if interrupted else b"") + token + b" " + encode(reply) + b"\n"
            until = min(receiver.expires, time.monotonic() + 1)
            while packet and (remaining := until - time.monotonic()) > 0:
                if not select.select([], [1], [], remaining)[1]:
                    break
                try:
                    packet = packet[os.write(1, packet) :]
                except BlockingIOError:
                    continue
            interrupted = bool(packet)
        if len(pending) > 512:
            pending = b"!"


def exchange(sock: socket.socket, *args: str) -> dict:
    nonce = secrets.token_hex(8).encode()
    # Discard any truncated frame before opening a new request, even if only its LF was lost.
    sock.sendall(b"\x00\n" + nonce + b" " + " ".join(args).encode("ascii") + b"\n")
    with sock.makefile("rb") as reader:
        for _ in range(3):
            line = reader.readline(2048)
            if line.startswith(nonce + b" ") and line.endswith(b"\n"):
                reply = json.loads(line[17:])
                if reply == {"error": "unknown job"}:
                    raise Refused("unknown job, transfer may be incomplete. Check the original ID.")
                require(type(reply) is dict and "error" not in reply, "guest refused request")
                return reply
    raise Refused("no matching reply")


def dispatch(options: argparse.Namespace) -> dict:
    path = options.channel
    parent = path.parent.stat()
    require(
        parent.st_uid == os.getuid() and parent.st_mode & 0o077 == 0, "private channel required"
    )
    require(stat.S_ISSOCK(path.lstat().st_mode) and path.stat().st_uid == os.getuid())
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        sock.connect(str(path))
        env = exchange(sock, "hello")
        require(
            env.get("workload") == WORKLOAD
            and env.get("policy") == POLICY
            and env.get("implementation") == implementation()
            and set(env)
            == {"workload", "policy", "implementation", "session", "kernel", "arch", "python"}
            and all(isinstance(value, str) and value for value in env.values()),
            "incompatible guest",
        )
        if options.action in ("plan", "stage", "submit"):
            snap, answer = capture(options.repo, options.edit)
            identity = describe(env, snap)
            if options.action == "plan":
                return identity
            require(identity["job"] == options.job, "snapshot, policy or guest changed")
            args = [snap["revision"], answer]
        else:
            args = []
        require(re.fullmatch("[a-f0-9]{64}", options.job) is not None)
        reply = exchange(sock, options.action, options.job, *args)
        return verified(reply, options.job, env)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("serve", help="guest image entry only")
    for action in ("plan", "stage", "submit", "run", "status", "result", "cancel"):
        cmd = commands.add_parser(action)
        cmd.add_argument("--channel", type=Path, required=True)
        if action != "plan":
            cmd.add_argument("job")
        if action in ("plan", "stage", "submit"):
            cmd.add_argument("--repo", type=Path, required=True)
            cmd.add_argument("--workload", choices=[WORKLOAD], required=True)
            cmd.add_argument("--edit", choices=["input.txt"])
    options = parser.parse_args()
    try:
        if options.action == "serve":
            serve()
        else:
            reply = dispatch(options)
            print(encode(reply).decode())
            if options.action == "result":
                # Only an observed PASS with the original identity is a successful test.
                raise SystemExit({"passed": 0, "failed": 1}.get(reply["state"], 3))
    except Refused as error:
        parser.exit(2, f"{error}\n")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        parser.exit(2, "source or guest unavailable, outcome unknown. Check status before retry.\n")


if __name__ == "__main__":
    main()
