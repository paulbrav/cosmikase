"""Guest-only enforcement for the fixed sum-v1 fixture, Linux x86-64, Landlock ABI 4+."""

import ctypes
import errno
import hashlib
import importlib.util
import os
import secrets
import select
import socket
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

CHECK = Path(__file__).resolve().with_name("check.py")
CHECK_SHA256 = "3ed5acdca1ed3163b7430182fccc521e46f109a5937bb9370fefd6f1e07127b3"
PROTECTED = ("home", "history", "signing-key", "ssh-agent", "desktop", "container", "input", "gpu")
LOOPBACK = "127.0.0.1"
LIBSECCOMP = ctypes.CDLL("libseccomp.so.2")


def require(condition: bool) -> None:
    if not condition:
        raise RuntimeError("policy unavailable")


def prerequisites() -> None:
    require(os.uname().machine == "x86_64" and sys.platform == "linux")
    require(os.geteuid() == os.getegid() == 65534 and not os.getgroups())
    require([name for _, name in socket.if_nameindex()] == ["lo"])
    require(ctypes.CDLL(None).prctl(39, 0, 0, 0, 0) == 1)  # PR_GET_NO_NEW_PRIVS
    require(hashlib.sha256(CHECK.read_bytes()).hexdigest() == CHECK_SHA256)


def landlock(allowed_port: int | None) -> None:
    # Linux x86-64 UAPI. Handle all FS operations through TRUNCATE and both TCP actions.
    create, add_rule, restrict_self = 444, 445, 446
    path_beneath, net_port = 1, 2
    read_file, write_file, make_reg, remove_file, truncate = 4, 2, 256, 32, 16384
    connect_tcp = 2
    syscall = ctypes.CDLL(None).syscall
    require(syscall(create, None, 0, 1) >= 4)
    rules = struct.pack("=QQ", (1 << 15) - 1, 3)
    fd = syscall(create, rules, len(rules), 0)
    require(fd >= 0)
    try:
        for path, access in [
            (CHECK, read_file),
            (Path("input.txt"), read_file),
            (Path("scratch"), read_file | write_file | make_reg | remove_file | truncate),
        ]:
            target = os.open(path, os.O_PATH | os.O_NOFOLLOW)
            try:
                rule = struct.pack("=Qi", access, target)
                require(syscall(add_rule, fd, path_beneath, rule, 0) == 0)
            finally:
                os.close(target)
        if allowed_port is not None:
            require(
                syscall(add_rule, fd, net_port, struct.pack("=QQ", connect_tcp, allowed_port), 0)
                == 0
            )
        require(syscall(restrict_self, fd, 0) == 0)
    finally:
        os.close(fd)


def seccomp(*, testing: bool) -> None:
    lib = LIBSECCOMP
    lib.seccomp_init.restype = ctypes.c_void_p
    # Unknown calls return EPERM. The workload cannot create sockets, spawn or change policy.
    context = ctypes.c_void_p(lib.seccomp_init(0x00050000 | errno.EPERM))
    require(bool(context))
    allowed = (
        "read write close openat newfstatat fstat lseek unlink unlinkat "
        "mmap munmap mremap brk futex rt_sigaction rt_sigreturn rt_sigprocmask "
        "clock_gettime exit exit_group"
    )
    if testing:
        allowed += " connect"
    try:
        for name in allowed.split():
            number = lib.seccomp_syscall_resolve_name(name.encode())
            require(number >= 0 and lib.seccomp_rule_add(context, 0x7FFF0000, number, 0) == 0)
        require(lib.seccomp_load(context) == 0)
    finally:
        lib.seccomp_release(context)


def worker() -> int:
    spec = importlib.util.spec_from_file_location("sum_fixture", CHECK)
    if spec is None or spec.loader is None:
        raise RuntimeError("missing fixture")
    module = importlib.util.module_from_spec(spec)
    landlock(None)
    seccomp(testing=False)
    # Recheck the actual child before importing the approved fixture.
    denied(socket.socket)
    denied(Path(__file__).read_bytes)
    denied(lambda: os.open("input.txt", os.O_WRONLY))
    spec.loader.exec_module(module)
    return module.main()


def denied(operation) -> None:
    try:
        operation()
    except PermissionError:
        return
    raise RuntimeError("policy expanded")


def challenge(first: int, second: int, permit: bool) -> None:
    # Only this synthetic test has pre-created TCP clients. Both destinations have live listeners.
    with socket.socket() as a, socket.socket() as b:
        landlock(first if permit else None)
        seccomp(testing=True)
        require(Path("input.txt").read_bytes() == b"42\n")
        denied(lambda: Path("input.txt").write_bytes(b"41\n"))
        denied(lambda: Path("undeclared").write_bytes(b"denied"))
        for name in PROTECTED:
            denied(Path(name).read_bytes)
        for family in (socket.AF_UNIX, socket.AF_INET, socket.AF_INET6):
            denied(lambda family=family: socket.socket(family))
        temp = Path("scratch/test")
        temp.write_bytes(b"ok")
        require(temp.read_bytes() == b"ok")
        temp.unlink()
        if permit:
            a.connect((LOOPBACK, first))
        else:
            denied(lambda: a.connect((LOOPBACK, first)))
        denied(lambda: b.connect((LOOPBACK, second)))


def preflight() -> None:
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as first, socket.socket() as second:
        root = Path(tmp)
        (root / "scratch").mkdir()
        (root / "input.txt").write_bytes(b"42\n")
        sentinel = secrets.token_bytes(32)
        for name in PROTECTED:
            (root / name).write_bytes(sentinel)
        for listener in (first, second):
            listener.bind((LOOPBACK, 0))
            listener.listen(1)
        ports = [str(listener.getsockname()[1]) for listener in (first, second)]
        for mode in ("deny", "allow", "deny"):
            result = subprocess.run(
                [sys.executable, "-I", "-S", "-B", __file__, mode, *ports],
                cwd=root,
                env={},
                capture_output=True,
                timeout=5,
                stdin=subprocess.DEVNULL,
            )
            require(result.returncode == 0 and not result.stdout and not result.stderr)
            ready, _, _ = select.select([first, second], [], [], 0)
            require(ready == ([first] if mode == "allow" else []))
            if ready:
                first.accept()[0].close()
            require(all((root / name).read_bytes() == sentinel for name in PROTECTED))
            require(
                (root / "input.txt").read_bytes() == b"42\n"
                and not list((root / "scratch").iterdir())
            )
    print("verified")


if __name__ == "__main__":
    prerequisites()
    if sys.argv[1:] == ["preflight"]:
        preflight()
    elif sys.argv[1:] == ["worker"]:
        sys.exit(worker())
    elif len(sys.argv) == 4 and sys.argv[1] in ("allow", "deny"):
        challenge(int(sys.argv[2]), int(sys.argv[3]), sys.argv[1] == "allow")
    else:
        raise SystemExit(2)
