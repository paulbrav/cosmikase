"""Preflight for one synthetic sum-v1 run inside a disposable workload."""

import errno
import os
import platform
import socket
import sys
import time
from pathlib import Path

os.chdir("/usr/share/sum-v1")
if os.geteuid() == 0:
    raise SystemExit("unexpected root")
for name in (
    "/dev/dri",
    "/dev/nvidia0",
    "/run/podman/podman.sock",
    "/run/user/1000/podman/podman.sock",
    "/run/docker.sock",
):
    if Path(name).exists():
        raise SystemExit("unexpected device or socket")
try:
    Path("/home/ubuntu/withheld.txt").read_bytes()
except (PermissionError, FileNotFoundError):
    pass
else:
    raise SystemExit("guest home exposed")
try:
    Path("input.txt").open("a").close()
except OSError as error:
    if error.errno not in (errno.EROFS, errno.EACCES, errno.EPERM):
        raise
else:
    raise SystemExit("input writable")

# Same synthetic server reachable from the guest, with no external route.
with socket.socket() as client:
    client.settimeout(2)
    err = client.connect_ex(("192.0.2.1", 8099))
    if err not in (
        errno.ENETUNREACH,
        errno.EACCES,
        errno.EPERM,
        errno.ECONNREFUSED,
        errno.EHOSTUNREACH,
    ):
        raise SystemExit(f"unexpected connect result {err}")
print(f"REHEARSAL python={platform.python_version()} blocked={errno.errorcode[err]}", flush=True)
print(f"REHEARSAL ready_ms={time.time_ns() // 1_000_000}", flush=True)
os.execv(sys.executable, [sys.executable, "-I", "-S", "check.py"])
