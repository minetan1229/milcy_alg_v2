"""Atomic checkpoint writer & immutable O_CLOEXEC GPU flock (REQ-OPS-004).

POSIX-only (Linux/macOS): relies on ``fcntl.flock``, ``os.O_NOFOLLOW``,
``os.O_CLOEXEC``, ``os.fchmod``, and directory ``os.fsync``.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import stat
import tempfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


def fsync_dir(directory: Path) -> None:
    """Fsync a directory descriptor to persist rename/create metadata."""
    o_dir = getattr(os, "O_DIRECTORY", 0)
    o_nofollow = getattr(os, "O_NOFOLLOW", 0)
    o_cloexec = getattr(os, "O_CLOEXEC", 0)
    fd = os.open(os.fspath(directory), os.O_RDONLY | o_dir | o_nofollow | o_cloexec)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write_bytes(
    dest_path: Path,
    data: bytes,
    *,
    read_only: bool = False,
    mode: int = 0o600,
) -> Path:
    """Atomically write bytes: mkstemp -> fchmod -> fsync -> os.replace -> dir fsync.

    Rejects symlink targets fail-closed.
    """
    if dest_path.is_symlink():
        raise ValueError(f"refusing atomic write over symlink: {dest_path.as_posix()}")
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    fd: int | None = None
    tmp_path: Path | None = None
    replaced = False
    target_mode = 0o444 if read_only else mode
    try:
        raw_fd, tmp_name = tempfile.mkstemp(
            dir=dest_path.parent, prefix=f".{dest_path.name}.tmp."
        )
        fd = raw_fd
        tmp_path = Path(tmp_name)
        fh = os.fdopen(fd, "wb")
        fd = None  # ownership transferred to fh
        with fh:
            fh.write(data)
            fh.flush()
            os.fchmod(fh.fileno(), target_mode)
            os.fsync(fh.fileno())
        os.replace(tmp_path, dest_path)
        replaced = True
        fsync_dir(dest_path.parent)
    finally:
        if fd is not None:
            os.close(fd)
        if tmp_path is not None and not replaced:
            tmp_path.unlink(missing_ok=True)
    return dest_path


def atomic_write_stream(
    dest_path: Path,
    chunks: Iterable[bytes],
    *,
    read_only: bool = False,
    mode: int = 0o600,
    expected_sha256: str | None = None,
) -> tuple[str, int]:
    """Stream chunks into a temp file, hash, verify, fchmod, fsync, and replace.

    Returns ``(sha256_hex, size_bytes)``. Rejects symlink targets and unlinks
    the temp file if ``expected_sha256`` mismatches or any error occurs.
    """
    if dest_path.is_symlink():
        raise ValueError(f"refusing atomic write over symlink: {dest_path.as_posix()}")
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    fd: int | None = None
    tmp_path: Path | None = None
    replaced = False
    target_mode = 0o444 if read_only else mode
    hasher = hashlib.sha256()
    total = 0
    try:
        raw_fd, tmp_name = tempfile.mkstemp(
            dir=dest_path.parent, prefix=f".{dest_path.name}.tmp."
        )
        fd = raw_fd
        tmp_path = Path(tmp_name)
        fh = os.fdopen(fd, "wb")
        fd = None
        with fh:
            for chunk in chunks:
                if not chunk:
                    continue
                fh.write(chunk)
                hasher.update(chunk)
                total += len(chunk)
            fh.flush()
            digest = hasher.hexdigest()
            if expected_sha256 is not None and digest != expected_sha256:
                raise ValueError(
                    f"stream SHA-256 mismatch: actual={digest}, "
                    f"expected={expected_sha256}"
                )
            os.fchmod(fh.fileno(), target_mode)
            os.fsync(fh.fileno())
        os.replace(tmp_path, dest_path)
        replaced = True
        fsync_dir(dest_path.parent)
        return digest, total
    finally:
        if fd is not None:
            os.close(fd)
        if tmp_path is not None and not replaced:
            tmp_path.unlink(missing_ok=True)


def atomic_write_json(
    dest_path: Path,
    payload: dict[str, Any],
    *,
    read_only: bool = False,
    mode: int = 0o600,
) -> Path:
    """Atomically write deterministic UTF-8 LF JSON (allow_nan=False)."""
    raw = (
        json.dumps(
            payload,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
    return atomic_write_bytes(dest_path, raw, read_only=read_only, mode=mode)


class GpuLockBusyError(OSError):
    """Raised when the non-blocking GPU flock is already held by another process."""


@contextmanager
def acquire_gpu_flock(lock_path: Path) -> Iterator[int]:
    """Acquire an exclusive non-blocking O_CLOEXEC flock on an immutable lockfile.

    POSIX-only. Never unlinks or renames ``lock_path`` (T-08 section 3.1). Rejects
    symlinks and non-regular files fail-closed.
    """
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    o_nofollow = getattr(os, "O_NOFOLLOW", None)
    if o_nofollow is None:
        raise OSError("O_NOFOLLOW is required for safe GPU flock acquisition")
    o_cloexec = getattr(os, "O_CLOEXEC", 0)
    o_nonblock = getattr(os, "O_NONBLOCK", 0)
    flags = os.O_RDWR | os.O_CREAT | o_nofollow | o_cloexec | o_nonblock

    fd = os.open(os.fspath(lock_path), flags, 0o600)
    locked = False
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"GPU lockfile is not a regular file: {lock_path}")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
        except BlockingIOError as exc:
            raise GpuLockBusyError(f"GPU lock is busy: {lock_path}") from exc
        yield fd
    finally:
        if locked:
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
