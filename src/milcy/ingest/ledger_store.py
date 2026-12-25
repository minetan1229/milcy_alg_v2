"""Phase 1A append-only JSONL ledger and two-tier manifest store (T-09 / T-14).

Implements ``docs/基本設計/02_Phase1Aデータ契約.md``:
- Dual-namespace isolation: ``DATA_ROOT`` (``production``) vs ``DATA_ROOT/smoke/``
  (``smoke``) with completely independent ``commit_seq`` counters and fail-closed
  cross-tier rejection.
- Strict POSIX permissions (``0700`` dirs via ``dir_fd``+``fchmod`` / ``0600``
  regular files via pre-rename ``fchmod``), symlink and hardlink rejection,
  relative paths ``<= 120`` chars.
- Artifact whitelist: ``{.pdf, .json, .svg, .csv, .png}`` and ``<= 10 MB`` each.
- Media whitelist: ``{.mp4, .mov, .mkv, .avi, .webm}`` with streaming SHA-256 copy.
- Strict JSONL envelope (9 keys, ``schema_version="1.0"``, ``<= 4 MB`` per line,
  UTF-8 no BOM, LF, ``allow_nan=False``, contiguous ``commit_seq`` 1..N, automatic
  segment rollover on sealed ``0444`` or 64 MB / 50,000-line limits, short-write
  loop + ``ftruncate`` rollback on error).
- Strict commit order: media verify -> ``manifest_media.json`` atomic replace ->
  ``manifest_core.json`` atomic replace embedding ``media_manifest_sha256``.
- Fail-closed full verification via ``verify_data_root`` (exact file-set check,
  JSONL cross-tier & ``commit_seq`` contiguity check, orphan media rejection).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import stat
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from milcy.contracts.mivio import parse_json_strict
from milcy.contracts.paths import (
    is_smoke_rel_path,
    safe_open_readonly,
    validate_rel_path,
)
from milcy.runtime.checkpoint import (
    atomic_write_bytes,
    atomic_write_json,
    atomic_write_stream,
)

MAX_JSONL_LINE_BYTES = 4 * 1024 * 1024
MAX_ARTIFACT_BYTES = 10 * 1024 * 1024
MAX_SEGMENT_BYTES = 64 * 1024 * 1024
MAX_SEGMENT_LINES = 50_000
STREAM_CHUNK_BYTES = 256 * 1024

ARTIFACT_ALLOWED_EXTENSIONS = frozenset({".pdf", ".json", ".svg", ".csv", ".png"})
MEDIA_ALLOWED_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".avi", ".webm"})
ALLOWED_RECORD_TYPES = frozenset(
    {"design", "print_batch", "specimen", "flight_trial", "eval", "audit"}
)
ALLOWED_DATASET_TIERS = frozenset({"production", "smoke"})
_MAX_SAFE_SEQ = (1 << 53) - 1
_SEG_NAME_RE = re.compile(r"^seg_([0-9]{6})\.jsonl\Z")

DatasetTier = Literal["production", "smoke"]


class LedgerCorruptionError(ValueError):
    """Raised when an existing JSONL ledger violates Phase 1A invariants."""


class ManifestVerificationError(ValueError):
    """Raised when manifest_core.json or manifest_media.json fails verification."""


@dataclass(frozen=True)
class _SegmentInspection:
    sha256: str
    size_bytes: int
    sealed: bool
    record_count: int
    min_commit_seq: int | None
    max_commit_seq: int | None
    commit_seqs: tuple[int, ...]


def utc_now_rfc3339() -> str:
    """Return current UTC timestamp in strict RFC3339 ``Z`` format."""
    return (
        datetime.now(UTC)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def sha256_file_safe(root: Path, rel_path: str) -> tuple[str, int]:
    """Hash a regular file under ``root`` via TOCTOU-safe ``safe_open_readonly``."""
    h = hashlib.sha256()
    total = 0
    with safe_open_readonly(root, rel_path) as fh:
        while True:
            chunk = fh.read(STREAM_CHUNK_BYTES)
            if not chunk:
                break
            h.update(chunk)
            total += len(chunk)
    return h.hexdigest(), total


def _ensure_root_dir_0700(root: Path) -> None:
    """Create ``root`` if needed and enforce ``0700`` without following symlinks."""
    if root.is_symlink():
        raise ValueError(f"root directory must not be a symlink: {root}")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    o_dir = getattr(os, "O_DIRECTORY", 0)
    o_nofollow = getattr(os, "O_NOFOLLOW", 0)
    o_cloexec = getattr(os, "O_CLOEXEC", 0)
    fd = os.open(os.fspath(root), os.O_RDONLY | o_dir | o_nofollow | o_cloexec)
    try:
        os.fchmod(fd, 0o700)
    finally:
        os.close(fd)


def _ensure_dir_0700(root: Path, rel_dir: str) -> Path:
    """Create directories under ``root`` with ``dir_fd`` + ``fchmod(0o700)``."""
    validated = validate_rel_path(rel_dir)
    _ensure_root_dir_0700(root)
    o_dir = getattr(os, "O_DIRECTORY", 0)
    o_nofollow = getattr(os, "O_NOFOLLOW", 0)
    o_cloexec = getattr(os, "O_CLOEXEC", 0)
    dir_flags = os.O_RDONLY | o_dir | o_nofollow | o_cloexec

    current_fd = os.open(os.fspath(root), dir_flags)
    try:
        for part in validated.split("/"):
            with contextlib.suppress(FileExistsError):
                os.mkdir(part, mode=0o700, dir_fd=current_fd)
            next_fd = os.open(part, dir_flags, dir_fd=current_fd)
            os.close(current_fd)
            current_fd = next_fd
            os.fchmod(current_fd, 0o700)
    finally:
        if current_fd >= 0:
            os.close(current_fd)
    return root / validated


def iter_jsonl_records(root: Path, rel_path: str) -> Iterator[dict[str, Any]]:
    """Stream and strictly parse JSONL records from a ledger segment in O(1) RAM."""
    with safe_open_readonly(root, rel_path) as fh:
        for idx, raw_line in enumerate(fh, start=1):
            if len(raw_line) > MAX_JSONL_LINE_BYTES:
                raise LedgerCorruptionError(f"{rel_path}:{idx}: line exceeds 4 MB")
            if not raw_line.endswith(b"\n"):
                raise LedgerCorruptionError(
                    f"{rel_path}:{idx}: ledger line missing trailing LF"
                )
            if b"\r" in raw_line:
                raise LedgerCorruptionError(f"{rel_path}:{idx}: CRLF forbidden")
            try:
                line_text = raw_line[:-1].decode("utf-8")
            except UnicodeDecodeError as exc:
                raise LedgerCorruptionError(
                    f"{rel_path}:{idx}: non-UTF8 ledger line"
                ) from exc
            if idx == 1 and line_text.startswith("\ufeff"):
                raise LedgerCorruptionError(f"BOM forbidden in ledger {rel_path!r}")
            if not line_text:
                raise LedgerCorruptionError(f"{rel_path}:{idx}: blank line forbidden")
            try:
                rec = parse_json_strict(line_text)
            except Exception as exc:
                raise LedgerCorruptionError(
                    f"{rel_path}:{idx}: invalid JSON record: {exc}"
                ) from exc
            yield rec


def _inspect_jsonl_segment(
    root: Path,
    rel_path: str,
    *,
    expected_tier: DatasetTier,
) -> _SegmentInspection:
    """Single-pass streaming hash, fstat sealed check, and JSONL schema inspection."""
    hasher = hashlib.sha256()
    size_bytes = 0
    seqs: list[int] = []

    with safe_open_readonly(root, rel_path) as fh:
        st_mode = os.fstat(fh.fileno()).st_mode
        sealed = (st_mode & 0o222) == 0
        for idx, raw_line in enumerate(fh, start=1):
            hasher.update(raw_line)
            size_bytes += len(raw_line)
            if len(raw_line) > MAX_JSONL_LINE_BYTES:
                raise LedgerCorruptionError(f"{rel_path}:{idx}: line exceeds 4 MB")
            if not raw_line.endswith(b"\n"):
                raise LedgerCorruptionError(
                    f"{rel_path}:{idx}: ledger line missing trailing LF"
                )
            if b"\r" in raw_line:
                raise LedgerCorruptionError(f"{rel_path}:{idx}: CRLF forbidden")
            try:
                line_text = raw_line[:-1].decode("utf-8")
            except UnicodeDecodeError as exc:
                raise LedgerCorruptionError(
                    f"{rel_path}:{idx}: non-UTF8 ledger line"
                ) from exc
            if idx == 1 and line_text.startswith("\ufeff"):
                raise LedgerCorruptionError(f"BOM forbidden in ledger {rel_path!r}")
            if not line_text:
                raise LedgerCorruptionError(f"{rel_path}:{idx}: blank line forbidden")
            try:
                rec = parse_json_strict(line_text)
            except Exception as exc:
                raise LedgerCorruptionError(
                    f"{rel_path}:{idx}: invalid JSON record: {exc}"
                ) from exc
            if rec.get("schema_version") != "1.0":
                raise LedgerCorruptionError(
                    f"{rel_path}:{idx}: unsupported schema_version "
                    f"{rec.get('schema_version')!r}"
                )
            if rec.get("dataset_tier") != expected_tier:
                raise LedgerCorruptionError(
                    f"{rel_path}:{idx}: cross-tier record {rec.get('dataset_tier')!r}"
                )
            seq = rec.get("commit_seq")
            if isinstance(seq, bool) or not isinstance(seq, int) or seq < 1:
                raise LedgerCorruptionError(f"{rel_path}:{idx}: invalid commit_seq")
            seqs.append(seq)

    return _SegmentInspection(
        sha256=hasher.hexdigest(),
        size_bytes=size_bytes,
        sealed=sealed,
        record_count=len(seqs),
        min_commit_seq=min(seqs) if seqs else None,
        max_commit_seq=max(seqs) if seqs else None,
        commit_seqs=tuple(seqs),
    )


def _iter_regular_rel_paths(
    data_root: Path,
    base_rel: str,
    *,
    allowed_suffix: str | None = None,
) -> list[str]:
    """List sorted DATA_ROOT-relative POSIX paths under ``base_rel``."""
    base_dir = data_root / base_rel
    if base_dir.is_symlink():
        raise ManifestVerificationError(f"symlink directory forbidden: {base_rel!r}")
    if not base_dir.exists():
        return []
    rel_paths: list[str] = []
    for dirpath, dirnames, filenames in os.walk(base_dir, followlinks=False):
        dirnames.sort()
        filenames.sort()
        cur_dir = Path(dirpath)
        for dname in dirnames:
            if (cur_dir / dname).is_symlink():
                raise ManifestVerificationError(
                    f"symlink directory forbidden under {base_rel!r}: {dname!r}"
                )
        for fname in filenames:
            if ".tmp." in fname:
                continue
            if allowed_suffix is not None and not fname.endswith(allowed_suffix):
                continue
            full_path = cur_dir / fname
            if full_path.is_symlink():
                raise ManifestVerificationError(
                    f"symlink file forbidden: {full_path.as_posix()}"
                )
            rel = full_path.relative_to(data_root).as_posix()
            validate_rel_path(rel)
            rel_paths.append(rel)
    return sorted(rel_paths)


def _check_contiguous_seqs(seqs: list[int], context: str) -> int:
    """Verify namespace-wide ``commit_seq`` is strictly ``1..N`` (no gaps/dups)."""
    if not seqs:
        return 0
    sorted_seqs = sorted(seqs)
    for expected, actual in enumerate(sorted_seqs, start=1):
        if actual != expected:
            raise LedgerCorruptionError(
                f"{context}: non-contiguous or duplicate commit_seq "
                f"(expected {expected}, got {actual})"
            )
    return sorted_seqs[-1]


class Phase1ALedgerStore:
    """Append-only Phase 1A JSONL + two-tier manifest writer for one tier."""

    def __init__(
        self,
        data_root: Path,
        *,
        dataset_tier: DatasetTier,
        primary_epoch: int = 1,
    ) -> None:
        if dataset_tier not in ALLOWED_DATASET_TIERS:
            raise ValueError(f"invalid dataset_tier: {dataset_tier!r}")
        if (
            isinstance(primary_epoch, bool)
            or not isinstance(primary_epoch, int)
            or primary_epoch < 1
        ):
            raise ValueError(f"primary_epoch must be int >= 1, got {primary_epoch!r}")
        if data_root.is_symlink():
            raise ValueError(f"data_root must not be a symlink: {data_root}")

        self.data_root = data_root
        self.dataset_tier: DatasetTier = dataset_tier
        self.primary_epoch = primary_epoch
        self.prefix = "smoke/" if dataset_tier == "smoke" else ""
        _ensure_root_dir_0700(self.data_root)
        if self.dataset_tier == "smoke":
            _ensure_dir_0700(self.data_root, "smoke")

    def _rel(self, sub_path: str) -> str:
        rel = f"{self.prefix}{sub_path}"
        validate_rel_path(rel)
        if is_smoke_rel_path(rel) != (self.dataset_tier == "smoke"):
            raise ValueError(
                f"tier/path mismatch: {rel!r} vs dataset_tier={self.dataset_tier!r}"
            )
        return rel

    def _scan_namespace_max_seq(self) -> int:
        ledger_base = f"{self.prefix}ledger"
        all_seqs: list[int] = []
        for rel in _iter_regular_rel_paths(
            self.data_root, ledger_base, allowed_suffix=".jsonl"
        ):
            insp = _inspect_jsonl_segment(
                self.data_root, rel, expected_tier=self.dataset_tier
            )
            all_seqs.extend(insp.commit_seqs)
        return _check_contiguous_seqs(all_seqs, f"tier={self.dataset_tier}")

    def iter_ledger_records(self, ledger_name: str) -> Iterator[dict[str, Any]]:
        """Stream all validated JSONL records for a ledger category."""
        rel_dir = self._rel(f"ledger/{ledger_name}")
        for rel in _iter_regular_rel_paths(
            self.data_root, rel_dir, allowed_suffix=".jsonl"
        ):
            for rec in iter_jsonl_records(self.data_root, rel):
                if rec.get("dataset_tier") != self.dataset_tier:
                    raise LedgerCorruptionError(
                        f"cross-tier record in {rel!r}: {rec.get('dataset_tier')!r}"
                    )
                yield rec

    def read_ledger_records(self, ledger_name: str) -> list[dict[str, Any]]:
        """Return all validated JSONL records for a ledger category."""
        return list(self.iter_ledger_records(ledger_name))

    def write_artifact_bytes(self, sub_rel_path: str, data: bytes) -> str:
        """Atomically write a whitelisted lightweight artifact (<= 10 MB)."""
        rel = self._rel(f"artifacts/{sub_rel_path}")
        suffix = Path(rel).suffix
        if suffix not in ARTIFACT_ALLOWED_EXTENSIONS:
            raise ValueError(
                f"artifact extension {suffix!r} not in "
                f"{sorted(ARTIFACT_ALLOWED_EXTENSIONS)}"
            )
        if len(data) > MAX_ARTIFACT_BYTES:
            raise ValueError(
                f"artifact size {len(data)} exceeds 10 MB limit for {rel!r}"
            )
        parent_rel = Path(rel).parent.as_posix()
        _ensure_dir_0700(self.data_root, parent_rel)
        dest = self.data_root / rel
        atomic_write_bytes(dest, data, read_only=False, mode=0o600)
        return rel

    def write_artifact_json(self, sub_rel_path: str, payload: dict[str, Any]) -> str:
        """Atomically write deterministic UTF-8 LF JSON under ``artifacts/``."""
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
        return self.write_artifact_bytes(sub_rel_path, raw)

    def copy_media_stream(
        self,
        src_root: Path,
        src_rel_path: str,
        dst_sub_rel_path: str,
        *,
        expected_sha256: str | None = None,
    ) -> tuple[str, str, int]:
        """Stream-copy a whitelisted video from ``src_root`` into ``media/``.

        Returns ``(dest_rel_path, sha256_hex, size_bytes)``.
        """
        rel = self._rel(f"media/{dst_sub_rel_path}")
        suffix = Path(rel).suffix
        if suffix not in MEDIA_ALLOWED_EXTENSIONS:
            raise ValueError(
                f"media extension {suffix!r} not in "
                f"{sorted(MEDIA_ALLOWED_EXTENSIONS)}"
            )
        parent_rel = Path(rel).parent.as_posix()
        _ensure_dir_0700(self.data_root, parent_rel)
        dest = self.data_root / rel

        with safe_open_readonly(src_root, src_rel_path) as src_fh:
            def _chunks() -> Iterator[bytes]:
                while True:
                    chunk = src_fh.read(STREAM_CHUNK_BYTES)
                    if not chunk:
                        break
                    yield chunk

            digest, size_b = atomic_write_stream(
                dest,
                _chunks(),
                read_only=False,
                mode=0o600,
                expected_sha256=expected_sha256,
            )
        return rel, digest, size_b

    def write_quarantine_diag(
        self, event_id: str, payload: dict[str, Any]
    ) -> str:
        """Atomically write a quarantine diagnostic JSON under ``quarantine/``."""
        rel = self._rel(f"quarantine/{event_id[:2]}/{event_id}/diag.json")
        parent_rel = Path(rel).parent.as_posix()
        _ensure_dir_0700(self.data_root, parent_rel)
        dest = self.data_root / rel
        atomic_write_json(dest, payload, read_only=False, mode=0o600)
        return rel

    def _select_open_segment(
        self, ledger_name: str, incoming_bytes: int
    ) -> tuple[str, bool]:
        """Pick latest open segment or roll over if sealed / over 64 MB / 50k lines."""
        rel_dir = self._rel(f"ledger/{ledger_name}")
        existing = _iter_regular_rel_paths(
            self.data_root, rel_dir, allowed_suffix=".jsonl"
        )
        numbered: list[tuple[int, str]] = []
        for rel in existing:
            m = _SEG_NAME_RE.fullmatch(Path(rel).name)
            if m is None:
                raise LedgerCorruptionError(f"unexpected ledger filename: {rel!r}")
            numbered.append((int(m.group(1)), rel))

        if not numbered:
            return self._rel(f"ledger/{ledger_name}/seg_000001.jsonl"), True

        numbered.sort()
        latest_idx, latest_rel = numbered[-1]
        insp = _inspect_jsonl_segment(
            self.data_root, latest_rel, expected_tier=self.dataset_tier
        )
        if (
            insp.sealed
            or insp.size_bytes + incoming_bytes > MAX_SEGMENT_BYTES
            or insp.record_count >= MAX_SEGMENT_LINES
        ):
            next_idx = latest_idx + 1
            return (
                self._rel(f"ledger/{ledger_name}/seg_{next_idx:06d}.jsonl"),
                True,
            )
        return latest_rel, False

    def append_upsert(
        self,
        *,
        ledger_name: str,
        record_type: str,
        payload: dict[str, Any],
        recorded_at_utc: str | None = None,
    ) -> tuple[int, str]:
        """Append one validated ``upsert`` envelope line with rollover & rollback."""
        if record_type not in ALLOWED_RECORD_TYPES:
            raise ValueError(f"invalid record_type: {record_type!r}")
        if not isinstance(payload, dict):
            raise ValueError("payload must be a dict for op=='upsert'")
        payload_tier = payload.get("dataset_tier")
        if payload_tier is not None and payload_tier != self.dataset_tier:
            raise ValueError(
                f"payload dataset_tier {payload_tier!r} != {self.dataset_tier!r}"
            )

        next_seq = self._scan_namespace_max_seq() + 1
        if next_seq > _MAX_SAFE_SEQ:
            raise LedgerCorruptionError("commit_seq exceeded 2^53 - 1 safety cap")

        ts = recorded_at_utc if recorded_at_utc is not None else utc_now_rfc3339()
        envelope: dict[str, Any] = {
            "schema_version": "1.0",
            "primary_epoch": self.primary_epoch,
            "commit_seq": next_seq,
            "op": "upsert",
            "tombstone": None,
            "recorded_at_utc": ts,
            "dataset_tier": self.dataset_tier,
            "record_type": record_type,
            "payload": payload,
        }
        line_str = json.dumps(
            envelope,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        line_bytes = (line_str + "\n").encode("utf-8")
        if len(line_bytes) > MAX_JSONL_LINE_BYTES:
            raise ValueError(
                f"JSONL line length {len(line_bytes)} exceeds 4 MB limit"
            )

        rel_dir = self._rel(f"ledger/{ledger_name}")
        _ensure_dir_0700(self.data_root, rel_dir)
        seg_rel, is_new_seg = self._select_open_segment(ledger_name, len(line_bytes))

        o_dir = getattr(os, "O_DIRECTORY", 0)
        o_nofollow = getattr(os, "O_NOFOLLOW", 0)
        o_cloexec = getattr(os, "O_CLOEXEC", 0)
        dir_flags = os.O_RDONLY | o_dir | o_nofollow | o_cloexec

        parts = seg_rel.split("/")
        cur_fd = os.open(os.fspath(self.data_root), dir_flags)
        file_fd: int | None = None
        try:
            for dpart in parts[:-1]:
                nxt = os.open(dpart, dir_flags, dir_fd=cur_fd)
                os.close(cur_fd)
                cur_fd = nxt

            open_flags = os.O_WRONLY | os.O_APPEND | o_nofollow | o_cloexec
            if is_new_seg:
                open_flags |= os.O_CREAT | os.O_EXCL
            file_fd = os.open(parts[-1], open_flags, mode=0o600, dir_fd=cur_fd)

            st = os.fstat(file_fd)
            if not stat.S_ISREG(st.st_mode):
                raise ValueError(f"ledger segment is not a regular file: {seg_rel!r}")
            if st.st_nlink != 1:
                raise ValueError(
                    f"hardlinked ledger segment forbidden (nlink={st.st_nlink}): "
                    f"{seg_rel!r}"
                )
            if not is_new_seg and (st.st_mode & 0o222) == 0:
                raise PermissionError(f"refusing write to sealed segment: {seg_rel!r}")

            orig_size = st.st_size
            if is_new_seg:
                os.fchmod(file_fd, 0o600)
            try:
                view = memoryview(line_bytes)
                written = 0
                while written < len(view):
                    n = os.write(file_fd, view[written:])
                    if n <= 0:
                        raise OSError(f"short write to ledger segment: {seg_rel!r}")
                    written += n
                os.fsync(file_fd)
            except BaseException:
                try:
                    os.ftruncate(file_fd, orig_size)
                    os.fsync(file_fd)
                except OSError:
                    pass
                raise
            os.fsync(cur_fd)
        finally:
            if file_fd is not None:
                os.close(file_fd)
            if cur_fd >= 0:
                os.close(cur_fd)
        return next_seq, seg_rel

    def _next_manifest_seq(self, manifest_rel: str) -> int:
        path = self.data_root / manifest_rel
        if path.is_symlink():
            raise ManifestVerificationError(
                f"symlink manifest forbidden: {manifest_rel!r}"
            )
        try:
            with safe_open_readonly(self.data_root, manifest_rel) as fh:
                data = parse_json_strict(fh.read().decode("utf-8"))
        except FileNotFoundError:
            return 1
        prev = data.get("manifest_seq")
        if isinstance(prev, bool) or not isinstance(prev, int) or prev < 1:
            raise ManifestVerificationError(
                f"invalid manifest_seq in {manifest_rel!r}: {prev!r}"
            )
        return prev + 1

    def commit_manifests(
        self,
        *,
        media_trial_map: dict[str, str] | None = None,
        precomputed_media: dict[str, tuple[str, int]] | None = None,
        generated_at_utc: str | None = None,
    ) -> tuple[str, str | None]:
        """Commit ``manifest_media.json`` (if media exists) then ``manifest_core.json``.

        Returns ``(manifest_core_sha256, manifest_media_sha256_or_none)``.
        """
        ts = generated_at_utc if generated_at_utc is not None else utc_now_rfc3339()

        # 1. manifest_media.json (strictly before manifest_core.json)
        media_base = f"{self.prefix}media"
        media_rel_paths = _iter_regular_rel_paths(self.data_root, media_base)
        media_manifest_sha: str | None = None
        media_manifest_rel = self._rel("manifest_media.json")
        media_manifest_path = self.data_root / media_manifest_rel
        if media_manifest_path.is_symlink():
            raise ManifestVerificationError(
                f"symlink manifest forbidden: {media_manifest_rel!r}"
            )

        if media_rel_paths or media_manifest_path.exists():
            existing_entries: dict[str, dict[str, Any]] = {}
            if media_manifest_path.exists():
                with safe_open_readonly(self.data_root, media_manifest_rel) as fh:
                    old_media = parse_json_strict(fh.read().decode("utf-8"))
                for entry in old_media.get("entries", []):
                    if isinstance(entry, dict) and isinstance(
                        entry.get("rel_path"), str
                    ):
                        existing_entries[entry["rel_path"]] = entry

            precomp = precomputed_media or {}
            media_entries: list[dict[str, Any]] = []
            for rel in media_rel_paths:
                if rel in precomp:
                    digest, size_b = precomp[rel]
                elif (
                    rel in existing_entries
                    and existing_entries[rel].get("status") == "present_verified"
                    and os.lstat(self.data_root / rel).st_size
                    == existing_entries[rel].get("uncompressed_size_bytes")
                ):
                    digest = str(existing_entries[rel]["uncompressed_sha256"])
                    size_b = int(existing_entries[rel]["uncompressed_size_bytes"])
                else:
                    digest, size_b = sha256_file_safe(self.data_root, rel)

                parts = rel.split("/")
                if self.dataset_tier == "smoke" and len(parts) >= 5:
                    inferred_tid = parts[3]
                elif self.dataset_tier == "production" and len(parts) >= 4:
                    inferred_tid = parts[2]
                else:
                    inferred_tid = ""
                prev_tid = (
                    str(existing_entries[rel].get("flight_trial_id", ""))
                    if rel in existing_entries
                    else ""
                )
                tid = (
                    (media_trial_map or {}).get(rel)
                    or prev_tid
                    or inferred_tid
                )
                media_entries.append(
                    {
                        "rel_path": rel,
                        "flight_trial_id": tid,
                        "uncompressed_sha256": digest,
                        "uncompressed_size_bytes": size_b,
                        "compression": "none",
                        "status": "present_verified",
                        "external_archive_ref": None,
                    }
                )

            media_manifest: dict[str, Any] = {
                "schema_version": "1.0",
                "primary_epoch": self.primary_epoch,
                "manifest_seq": self._next_manifest_seq(media_manifest_rel),
                "generated_at_utc": ts,
                "entries": media_entries,
            }
            atomic_write_json(
                media_manifest_path, media_manifest, read_only=False, mode=0o600
            )
            media_manifest_sha, _ = sha256_file_safe(self.data_root, media_manifest_rel)

        # 2. manifest_core.json (ledger/**/*.jsonl, calibration/*.json, artifacts/**)
        core_rel_paths: list[str] = []
        core_rel_paths.extend(
            _iter_regular_rel_paths(
                self.data_root, f"{self.prefix}ledger", allowed_suffix=".jsonl"
            )
        )
        core_rel_paths.extend(
            _iter_regular_rel_paths(
                self.data_root, f"{self.prefix}calibration", allowed_suffix=".json"
            )
        )
        core_rel_paths.extend(
            _iter_regular_rel_paths(self.data_root, f"{self.prefix}artifacts")
        )
        core_rel_paths = sorted(set(core_rel_paths))

        core_entries: list[dict[str, Any]] = []
        for rel in core_rel_paths:
            if rel.endswith(".jsonl"):
                insp = _inspect_jsonl_segment(
                    self.data_root, rel, expected_tier=self.dataset_tier
                )
                core_entries.append(
                    {
                        "rel_path": rel,
                        "uncompressed_sha256": insp.sha256,
                        "uncompressed_size_bytes": insp.size_bytes,
                        "compression": "none",
                        "min_commit_seq": insp.min_commit_seq,
                        "max_commit_seq": insp.max_commit_seq,
                        "record_count": insp.record_count,
                        "sealed": insp.sealed,
                    }
                )
            else:
                with safe_open_readonly(self.data_root, rel) as fh:
                    sealed = (os.fstat(fh.fileno()).st_mode & 0o222) == 0
                    h = hashlib.sha256()
                    size_b = 0
                    while True:
                        chunk = fh.read(STREAM_CHUNK_BYTES)
                        if not chunk:
                            break
                        h.update(chunk)
                        size_b += len(chunk)
                    digest = h.hexdigest()
                core_entries.append(
                    {
                        "rel_path": rel,
                        "uncompressed_sha256": digest,
                        "uncompressed_size_bytes": size_b,
                        "compression": "none",
                        "min_commit_seq": None,
                        "max_commit_seq": None,
                        "record_count": None,
                        "sealed": sealed,
                    }
                )

        core_manifest_rel = self._rel("manifest_core.json")
        core_manifest: dict[str, Any] = {
            "schema_version": "1.0",
            "primary_epoch": self.primary_epoch,
            "manifest_seq": self._next_manifest_seq(core_manifest_rel),
            "generated_at_utc": ts,
            "media_manifest_sha256": media_manifest_sha,
            "genesis_ref": None,
            "entries": core_entries,
        }
        core_path = self.data_root / core_manifest_rel
        atomic_write_json(core_path, core_manifest, read_only=False, mode=0o600)
        core_sha, _ = sha256_file_safe(self.data_root, core_manifest_rel)
        return core_sha, media_manifest_sha


def verify_data_root(data_root: Path, *, smoke: bool = False) -> dict[str, Any]:
    """Verify ``manifest_core.json`` and ``manifest_media.json`` fail-closed."""
    if data_root.is_symlink():
        raise ManifestVerificationError(
            f"data_root must not be a symlink: {data_root}"
        )
    expected_tier: DatasetTier = "smoke" if smoke else "production"
    prefix = "smoke/" if smoke else ""
    core_rel = f"{prefix}manifest_core.json"
    validate_rel_path(core_rel)
    if (data_root / core_rel).is_symlink():
        raise ManifestVerificationError(f"symlink manifest forbidden: {core_rel!r}")
    if not (data_root / core_rel).exists():
        raise ManifestVerificationError(f"missing {core_rel!r}")

    with safe_open_readonly(data_root, core_rel) as fh:
        core = parse_json_strict(fh.read().decode("utf-8"))

    if core.get("schema_version") != "1.0":
        raise ManifestVerificationError(
            f"unsupported manifest_core schema_version: {core.get('schema_version')!r}"
        )

    entries = core.get("entries")
    if not isinstance(entries, list):
        raise ManifestVerificationError("manifest_core.entries must be a list")

    manifest_core_rels: set[str] = set()
    all_ledger_seqs: list[int] = []
    verified_core = 0

    for entry in entries:
        if not isinstance(entry, dict):
            raise ManifestVerificationError("manifest_core entry must be an object")
        rel = entry.get("rel_path")
        if not isinstance(rel, str):
            raise ManifestVerificationError("manifest_core entry rel_path must be str")
        validate_rel_path(rel)
        if is_smoke_rel_path(rel) != smoke:
            raise ManifestVerificationError(
                f"cross-tier entry {rel!r} in {core_rel!r}"
            )
        if rel in manifest_core_rels:
            raise ManifestVerificationError(
                f"duplicate rel_path {rel!r} in {core_rel!r}"
            )
        manifest_core_rels.add(rel)

        if rel.endswith(".jsonl"):
            try:
                insp = _inspect_jsonl_segment(
                    data_root, rel, expected_tier=expected_tier
                )
            except LedgerCorruptionError as exc:
                raise ManifestVerificationError(str(exc)) from exc
            digest, size_b = insp.sha256, insp.size_bytes
            if insp.record_count != entry.get("record_count"):
                raise ManifestVerificationError(
                    f"record_count mismatch for {rel!r}: "
                    f"actual={insp.record_count}, "
                    f"expected={entry.get('record_count')!r}"
                )
            if insp.min_commit_seq != entry.get("min_commit_seq"):
                raise ManifestVerificationError(
                    f"min_commit_seq mismatch for {rel!r}"
                )
            if insp.max_commit_seq != entry.get("max_commit_seq"):
                raise ManifestVerificationError(
                    f"max_commit_seq mismatch for {rel!r}"
                )
            all_ledger_seqs.extend(insp.commit_seqs)
        else:
            digest, size_b = sha256_file_safe(data_root, rel)

        if size_b != entry.get("uncompressed_size_bytes"):
            raise ManifestVerificationError(
                f"size mismatch for {rel!r}: actual={size_b}, "
                f"expected={entry.get('uncompressed_size_bytes')!r}"
            )
        if digest != entry.get("uncompressed_sha256"):
            raise ManifestVerificationError(
                f"SHA-256 mismatch for {rel!r}: actual={digest}, "
                f"expected={entry.get('uncompressed_sha256')!r}"
            )
        verified_core += 1

    try:
        _check_contiguous_seqs(all_ledger_seqs, f"verify({expected_tier})")
    except LedgerCorruptionError as exc:
        raise ManifestVerificationError(str(exc)) from exc

    # Verify exact on-disk core file set (no unexpected extra/unmanifested files)
    on_disk_core: set[str] = set()
    on_disk_core.update(
        _iter_regular_rel_paths(
            data_root, f"{prefix}ledger", allowed_suffix=".jsonl"
        )
    )
    on_disk_core.update(
        _iter_regular_rel_paths(
            data_root, f"{prefix}calibration", allowed_suffix=".json"
        )
    )
    on_disk_core.update(_iter_regular_rel_paths(data_root, f"{prefix}artifacts"))
    extra_core = sorted(on_disk_core - manifest_core_rels)
    if extra_core:
        raise ManifestVerificationError(
            f"unmanifested extra core files on disk: {extra_core}"
        )

    # Verify manifest_media.json linkage
    expected_media_sha = core.get("media_manifest_sha256")
    verified_media = 0
    media_rel = f"{prefix}manifest_media.json"
    media_path = data_root / media_rel
    if media_path.is_symlink():
        raise ManifestVerificationError(f"symlink manifest forbidden: {media_rel!r}")
    on_disk_media = set(_iter_regular_rel_paths(data_root, f"{prefix}media"))

    if expected_media_sha is None:
        if media_path.exists():
            raise ManifestVerificationError(
                f"orphan {media_rel!r} exists while media_manifest_sha256 is null"
            )
        if on_disk_media:
            raise ManifestVerificationError(
                f"unmanifested media files exist on disk: {sorted(on_disk_media)}"
            )
    else:
        if not media_path.exists():
            raise ManifestVerificationError(
                f"manifest_core references media_manifest_sha256, "
                f"but {media_rel!r} is missing"
            )
        actual_media_sha, _ = sha256_file_safe(data_root, media_rel)
        if actual_media_sha != expected_media_sha:
            raise ManifestVerificationError(
                f"manifest_media.json hash mismatch (possible mid-commit crash): "
                f"actual={actual_media_sha}, expected={expected_media_sha}"
            )
        with safe_open_readonly(data_root, media_rel) as fh:
            media = parse_json_strict(fh.read().decode("utf-8"))
        if media.get("schema_version") != "1.0":
            raise ManifestVerificationError(
                f"unsupported manifest_media schema_version: "
                f"{media.get('schema_version')!r}"
            )
        media_entries = media.get("entries")
        if not isinstance(media_entries, list):
            raise ManifestVerificationError("manifest_media.entries must be a list")

        present_manifest_media: set[str] = set()
        for entry in media_entries:
            if not isinstance(entry, dict) or not isinstance(
                entry.get("rel_path"), str
            ):
                raise ManifestVerificationError("invalid manifest_media entry")
            rel = entry["rel_path"]
            validate_rel_path(rel)
            if is_smoke_rel_path(rel) != smoke:
                raise ManifestVerificationError(
                    f"cross-tier media entry {rel!r} in {media_rel!r}"
                )
            status = entry.get("status")
            if status == "present_verified":
                present_manifest_media.add(rel)
                digest, size_b = sha256_file_safe(data_root, rel)
                if (
                    size_b != entry.get("uncompressed_size_bytes")
                    or digest != entry.get("uncompressed_sha256")
                ):
                    raise ManifestVerificationError(
                        f"corrupt_hash_mismatch for media {rel!r}"
                    )
            elif status in {"archived_external_verified", "excluded_by_replica_scope"}:
                pass
            else:
                raise ManifestVerificationError(
                    f"unhealthy media status {status!r} for {rel!r}"
                )
            verified_media += 1

        extra_media = sorted(on_disk_media - present_manifest_media)
        if extra_media:
            raise ManifestVerificationError(
                f"unmanifested extra media files on disk: {extra_media}"
            )

    return {
        "verified": True,
        "dataset_tier": expected_tier,
        "verified_core_entries": verified_core,
        "verified_media_entries": verified_media,
        "manifest_seq": core["manifest_seq"],
    }
