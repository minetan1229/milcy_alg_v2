#!/usr/bin/env python3
"""Local 1-command incremental backup & SHA-256 readback verifier (REQ-DAT-005).

Copies regular files from a DATA_ROOT tree to an external/USB backup root using:
- Containment guard rejecting dst_root == src_root or dst_root inside src_root.
- Relative path contract validation and symlink/hardlink rejection
  (via ``milcy.contracts.paths.safe_open_readonly`` and destination symlink checks).
- Incremental skip when destination file already exists and matches source SHA-256.
- Atomic destination write via ``tempfile.mkstemp``:
  ``tmp -> fsync(tmp) -> posix_fadvise(DONTNEED) -> os.replace -> fsync(parent_dir)``.
- Post-copy readback SHA-256 verification and ``backup_manifest.json`` generation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Allow running directly as a script from repo root
_REPO_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_REPO_SRC) not in sys.path:
    sys.path.insert(0, str(_REPO_SRC))

from milcy.contracts.paths import safe_open_readonly, validate_rel_path  # noqa: E402

_CHUNK_BYTES = 1024 * 1024  # 1 MiB


def _sha256_file_safe(root: Path, rel_path: str) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    with safe_open_readonly(root, rel_path) as fh:
        while chunk := fh.read(_CHUNK_BYTES):
            digest.update(chunk)
            total += len(chunk)
    return digest.hexdigest(), total


def _fsync_dir(directory: Path) -> None:
    o_dir = getattr(os, "O_DIRECTORY", 0)
    fd = os.open(os.fspath(directory), os.O_RDONLY | o_dir)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _drop_page_cache_best_effort(fd: int) -> str:
    fadvise = getattr(os, "posix_fadvise", None)
    dontneed = getattr(os, "POSIX_FADV_DONTNEED", None)
    if fadvise is None or dontneed is None:
        return "unsupported"
    try:
        fadvise(fd, 0, 0, dontneed)
        return "posix_fadvise_dontneed"
    except OSError:
        return "failed"


def _assert_no_dst_symlinks(dst_root: Path, rel_path: str) -> None:
    current = dst_root
    for part in rel_path.split("/"):
        current = current / part
        if current.is_symlink():
            raise ValueError(
                f"destination path contains forbidden symlink: {current.as_posix()}"
            )


def _atomic_write_bytes(dest_path: Path, data: bytes) -> None:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=dest_path.parent, prefix=f".{dest_path.name}.tmp."
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, dest_path)
        _fsync_dir(dest_path.parent)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _atomic_copy_file(src_root: Path, rel_path: str, dst_path: Path) -> tuple[str, str]:
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=dst_path.parent, prefix=f".{dst_path.name}.tmp."
    )
    tmp_path = Path(tmp_name)
    digest = hashlib.sha256()
    cache_drop_mode = "unsupported"
    try:
        with safe_open_readonly(src_root, rel_path) as src_fh, os.fdopen(
            fd, "wb"
        ) as dst_fh:
            while chunk := src_fh.read(_CHUNK_BYTES):
                digest.update(chunk)
                dst_fh.write(chunk)
            dst_fh.flush()
            os.fsync(dst_fh.fileno())
            cache_drop_mode = _drop_page_cache_best_effort(dst_fh.fileno())
        os.replace(tmp_path, dst_path)
        _fsync_dir(dst_path.parent)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    return digest.hexdigest(), cache_drop_mode


def run_incremental_backup(
    src_root: Path,
    dst_root: Path,
    *,
    manifest_name: str = "backup_manifest.json",
) -> dict[str, Any]:
    """Incrementally mirror src_root to dst_root and verify every file by SHA-256."""
    validate_rel_path(manifest_name)
    if "/" in manifest_name:
        raise ValueError(f"manifest_name must be a single filename: {manifest_name!r}")

    src_root = src_root.resolve()
    dst_root = dst_root.resolve()
    if not src_root.is_dir():
        raise ValueError(f"source root is not a directory: {src_root}")
    if dst_root == src_root or dst_root.is_relative_to(src_root):
        raise ValueError("dst_root must not equal or be nested inside src_root")
    if src_root.is_relative_to(dst_root):
        raise ValueError("src_root must not be nested inside dst_root")
    dst_root.mkdir(parents=True, exist_ok=True)

    copied = 0
    skipped = 0
    cache_drop_modes: set[str] = set()
    entries: list[dict[str, Any]] = []

    for candidate in sorted(src_root.rglob("*")):
        if candidate.is_dir() and not candidate.is_symlink():
            continue
        rel_path = candidate.relative_to(src_root).as_posix()
        validate_rel_path(rel_path)
        if rel_path == manifest_name:
            raise ValueError(f"source file collides with manifest_name: {rel_path!r}")
        _assert_no_dst_symlinks(dst_root, rel_path)

        src_sha, size_bytes = _sha256_file_safe(src_root, rel_path)
        dst_file = dst_root / rel_path

        if dst_file.exists():
            dst_sha, dst_size = _sha256_file_safe(dst_root, rel_path)
            if dst_sha == src_sha and dst_size == size_bytes:
                skipped += 1
                entries.append(
                    {
                        "rel_path": rel_path,
                        "sha256": src_sha,
                        "size_bytes": size_bytes,
                        "status": "verified_existing",
                    }
                )
                continue

        copied_sha, cache_mode = _atomic_copy_file(src_root, rel_path, dst_file)
        cache_drop_modes.add(cache_mode)
        readback_sha, readback_size = _sha256_file_safe(dst_root, rel_path)
        if (
            readback_sha != src_sha
            or copied_sha != src_sha
            or readback_size != size_bytes
        ):
            raise RuntimeError(
                f"SHA-256 readback mismatch for {rel_path!r}: "
                f"expected={src_sha}, got={readback_sha}"
            )
        copied += 1
        entries.append(
            {
                "rel_path": rel_path,
                "sha256": readback_sha,
                "size_bytes": readback_size,
                "status": "copied_and_verified",
            }
        )

    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "created_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "copied_count": copied,
        "skipped_count": skipped,
        "total_files": len(entries),
        "readback_cache_drop": (
            sorted(cache_drop_modes)[0] if len(cache_drop_modes) == 1 else "none_copied"
        ),
        "files": entries,
    }
    manifest_bytes = (
        json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    _atomic_write_bytes(dst_root / manifest_name, manifest_bytes)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Incremental fail-closed backup with SHA-256 readback verification."
    )
    parser.add_argument("src_root", type=Path, help="Source DATA_ROOT directory")
    parser.add_argument("dst_root", type=Path, help="Destination backup directory")
    args = parser.parse_args(argv)
    manifest = run_incremental_backup(args.src_root, args.dst_root)
    print(
        f"[BACKUP PASS] total={manifest['total_files']} "
        f"copied={manifest['copied_count']} skipped={manifest['skipped_count']} "
        f"cache_drop={manifest['readback_cache_drop']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
