"""Relative path contract, Windows reserved stem guard, and TOCTOU-safe open.

Implements REQ-DAT-001 (T-09/T-11):
- Allowed characters: lowercase ASCII ``[a-z0-9._/-]`` only (no trailing newline).
- Rejects empty path, leading/trailing ``/``, ``//``, ``.``, ``..``,
  trailing dot on any component, and Windows reserved stems
  (``CON``, ``PRN``, ``AUX``, ``NUL``, ``COM1..9``, ``LPT1..9``) before first dot
  on every path component.
- Maximum relative path length: ``<= 120`` characters (reserving Phase 1B ``.zst``).
- Exact first-component smoke isolation check (``^smoke/`` or exact ``smoke``).
- Symlink, FIFO, non-regular file, and hardlink rejection via
  ``openat(..., O_DIRECTORY | O_NOFOLLOW)``, ``O_NONBLOCK``, and
  ``fstat(fd).st_nlink == 1``. Raises ``ValueError`` for contract/hardlink/non-reg
  violations and ``OSError`` for symlink/OS-level open failures.
"""

from __future__ import annotations

import os
import re
import stat
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

MAX_REL_PATH_LEN = 120

_ALLOWED_PATH_RE = re.compile(r"^[a-z0-9._/-]+\Z")

WINDOWS_RESERVED_STEMS = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)


def validate_rel_path(rel_path: object, *, max_len: int = MAX_REL_PATH_LEN) -> str:
    """Validate a DATA_ROOT-relative POSIX path fail-closed."""
    if not isinstance(rel_path, str):
        raise ValueError("relative path must be a string")
    if not rel_path:
        raise ValueError("relative path must not be empty")
    if len(rel_path) > max_len:
        raise ValueError(
            f"relative path exceeds {max_len} chars ({len(rel_path)}): {rel_path!r}"
        )
    if rel_path.startswith("/") or rel_path.endswith("/"):
        raise ValueError(f"leading or trailing '/' is forbidden: {rel_path!r}")
    if "//" in rel_path:
        raise ValueError(f"consecutive '//' is forbidden: {rel_path!r}")
    if not _ALLOWED_PATH_RE.fullmatch(rel_path):
        raise ValueError(
            f"relative path contains forbidden characters (must match [a-z0-9._/-]): "
            f"{rel_path!r}"
        )

    for comp in rel_path.split("/"):
        if comp in {"", ".", ".."}:
            raise ValueError(f"forbidden path component {comp!r} in {rel_path!r}")
        if comp.endswith("."):
            raise ValueError(
                f"trailing dot in path component {comp!r} is forbidden: {rel_path!r}"
            )
        stem = comp.split(".", 1)[0]
        if stem in WINDOWS_RESERVED_STEMS:
            raise ValueError(
                f"Windows reserved stem {stem!r} in component {comp!r} is forbidden: "
                f"{rel_path!r}"
            )
    return rel_path


def is_smoke_rel_path(rel_path: str) -> bool:
    """Return True iff validated rel_path is inside the top-level ``smoke/`` tree."""
    validated = validate_rel_path(rel_path)
    return validated == "smoke" or validated.startswith("smoke/")


def check_case_collisions(rel_paths: Iterable[str]) -> list[tuple[str, str]]:
    """Detect case-insensitive path collisions across a set of relative paths."""
    seen: dict[str, str] = {}
    collisions: list[tuple[str, str]] = []
    for path in rel_paths:
        folded = path.casefold()
        existing = seen.get(folded)
        if existing is not None and existing != path:
            collisions.append((existing, path))
        else:
            seen[folded] = path
    return collisions


@contextmanager
def safe_open_readonly(root: Path, rel_path: str) -> Iterator[BinaryIO]:
    """Open a regular file under trusted ``root`` rejecting symlinks/FIFOs/hardlinks.

    Raises ``ValueError`` for invalid relative paths, non-regular files (directories,
    FIFOs, sockets, devices), or hardlinks (``st_nlink != 1``). Raises ``OSError``
    if symlinks are encountered under ``root`` or if the platform lacks
    ``O_NOFOLLOW`` / ``O_DIRECTORY`` support (fail-closed).
    """
    validated = validate_rel_path(rel_path)
    o_nofollow = getattr(os, "O_NOFOLLOW", None)
    o_directory = getattr(os, "O_DIRECTORY", None)
    if o_nofollow is None or o_directory is None:
        raise OSError("O_NOFOLLOW and O_DIRECTORY are required for TOCTOU-safe open")

    o_cloexec = getattr(os, "O_CLOEXEC", 0)
    o_nonblock = getattr(os, "O_NONBLOCK", 0)
    root_flags = os.O_RDONLY | o_directory | o_cloexec
    dir_flags = os.O_RDONLY | o_directory | o_nofollow | o_cloexec
    file_flags = os.O_RDONLY | o_nofollow | o_nonblock | o_cloexec

    parts = validated.split("/")
    current_fd = os.open(os.fspath(root), root_flags)
    file_fd: int | None = None
    try:
        for directory in parts[:-1]:
            next_fd = os.open(directory, dir_flags, dir_fd=current_fd)
            os.close(current_fd)
            current_fd = next_fd
        file_fd = os.open(parts[-1], file_flags, dir_fd=current_fd)
        os.close(current_fd)
        current_fd = -1

        st = os.fstat(file_fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"target is not a regular file: {validated!r}")
        if st.st_nlink != 1:
            raise ValueError(
                f"hardlinked file (st_nlink={st.st_nlink}) is forbidden: {validated!r}"
            )

        with os.fdopen(file_fd, "rb") as handle:
            file_fd = None
            yield handle
    finally:
        if current_fd >= 0:
            os.close(current_fd)
        if file_fd is not None:
            os.close(file_fd)
