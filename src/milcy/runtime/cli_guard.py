"""Fail-closed CLI guard, dangerous action 6-type gate, and redacted audit log.

Implements REQ-OPS-001/002 & REQ-SEC-001 (T-08 section 5.1 & 5.3):
- Rejects write operations on ``replica_readonly`` nodes.
- Blocks all 6 dangerous operations unless engine state is ``IDLE`` or ``STOPPED``
  (with GPU flock released and checkpoint flushed when STOPPED), explicit strict-bool
  confirmation is set, and a non-empty reason string is supplied.
- Appends redacted JSONL audit entries with O_NOFOLLOW + fstat regular/st_nlink==1 +
  fchmod(0o600) + full-write loop + fsync and all 6 mandatory fields:
  ``timestamp_utc``, ``actor``, ``action_type``, ``target_id``, ``reason_or_diff``,
  ``result``.
"""

from __future__ import annotations

import json
import os
import re
import stat
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

NodeRole = Literal["primary", "replica_readonly"]
EngineState = Literal["IDLE", "STOPPED", "RUNNING", "THERMAL_PAUSED", "ERROR_PAUSED"]

DANGEROUS_ACTIONS = frozenset(
    {
        "force_discard",
        "unfreeze",
        "delete_branch",
        "promote_branch",
        "switch_role",
        "open_held_out",
    }
)

_REDACT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?"
            r"-----END [A-Z0-9 ]*PRIVATE KEY-----"
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        re.compile(
            r"https://(?:discord\.com/api/webhooks|hooks\.slack\.com/services)/\S+"
        ),
        "[REDACTED_WEBHOOK_URL]",
    ),
    (
        re.compile(r"(https?://)[^/\s:@]+:[^/\s@]+@"),
        r"\1[REDACTED_USERINFO]@",
    ),
    (
        re.compile(r"(https?://[^\s?]+)\?[^\s\"']+"),
        r"\1?[REDACTED_QUERY]",
    ),
    (
        re.compile(r"\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}\b", re.IGNORECASE),
        "[REDACTED_AUTH_HEADER]",
    ),
    (
        re.compile(r"\b(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,})\b"),
        "[REDACTED_TOKEN]",
    ),
    (
        re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
        "[REDACTED_AWS_KEY]",
    ),
    (
        re.compile(
            r"\b(PASSWORD|PASSWD|SECRET|TOKEN|API_KEY|ACCESS_KEY)"
            r"(\s*[:=]\s*)[^\s\"']+",
            re.IGNORECASE,
        ),
        r"\1\2[REDACTED_SECRET]",
    ),
    (
        re.compile(
            r"(?:/(?:home|Users)/[A-Za-z0-9._-]+|C:\\Users\\[A-Za-z0-9._-]+)"
        ),
        "[REDACTED_HOME]",
    ),
    (
        re.compile(
            r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|"
            r"172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"
        ),
        "[REDACTED_PRIVATE_IP]",
    ),
]


class CliGuardError(ValueError):
    """Fail-closed CLI guard error carrying a machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")


def redact_secrets(text: str) -> str:
    """Apply the unified secret redaction filter to logs, errors, and audit trails."""
    out = text
    for pattern, replacement in _REDACT_PATTERNS:
        out = pattern.sub(replacement, out)
    return out


def guard_write_access(node_role: NodeRole) -> None:
    """Fail-closed if a write operation is attempted on a replica_readonly node."""
    if node_role != "primary":
        raise CliGuardError(
            "READONLY_NODE_WRITE_BLOCKED",
            f"write operation is forbidden on node_role={node_role!r}",
        )


def _write_all(fd: int, data: bytes) -> None:
    """Write all bytes to ``fd`` handling POSIX partial writes."""
    view = memoryview(data)
    written = 0
    while written < len(view):
        n = os.write(fd, view[written:])
        if n <= 0:
            raise OSError("short write to audit log")
        written += n


def authorize_dangerous_action(
    *,
    node_role: NodeRole,
    engine_state: EngineState,
    checkpoint_flushed: bool,
    gpu_lock_held: bool,
    actor: str,
    action_type: str,
    target_id: str,
    reason_or_diff: str,
    confirmed: bool,
    audit_log_path: Path | None = None,
) -> dict[str, str]:
    """Gate all 6 dangerous CLI actions and append a redacted 6-field audit entry."""
    if action_type not in DANGEROUS_ACTIONS:
        raise CliGuardError(
            "UNKNOWN_DANGEROUS_ACTION", f"unsupported action_type: {action_type!r}"
        )
    if action_type != "switch_role":
        guard_write_access(node_role)

    if engine_state not in {"IDLE", "STOPPED"}:
        raise CliGuardError(
            "ENGINE_NOT_STOPPED",
            f"action {action_type!r} blocked while engine_state={engine_state!r}",
        )
    if gpu_lock_held is not False or (
        engine_state == "STOPPED" and checkpoint_flushed is not True
    ):
        raise CliGuardError(
            "UNSAFE_STOPPED_STATE",
            "IDLE/STOPPED requires gpu_lock_held=False (and checkpoint_flushed=True "
            "when STOPPED)",
        )
    if confirmed is not True:
        raise CliGuardError(
            "CONFIRMATION_REQUIRED",
            f"action {action_type!r} requires explicit boolean confirmed=True",
        )
    if not isinstance(reason_or_diff, str) or not reason_or_diff.strip():
        raise CliGuardError(
            "REASON_REQUIRED",
            f"action {action_type!r} requires a non-empty reason_or_diff",
        )
    if not isinstance(actor, str) or not actor.strip():
        raise CliGuardError("ACTOR_REQUIRED", "actor must be a non-empty string")
    if not isinstance(target_id, str) or not target_id.strip():
        raise CliGuardError("TARGET_REQUIRED", "target_id must be a non-empty string")

    entry = {
        "timestamp_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "actor": redact_secrets(actor.strip()),
        "action_type": action_type,
        "target_id": redact_secrets(target_id.strip()),
        "reason_or_diff": redact_secrets(reason_or_diff.strip()),
        "result": "AUTHORIZED",
    }

    if audit_log_path is not None:
        o_nofollow = getattr(os, "O_NOFOLLOW", None)
        if o_nofollow is None:
            raise CliGuardError(
                "AUDIT_LOG_UNSAFE_OS", "O_NOFOLLOW is required for audit log append"
            )
        if audit_log_path.is_symlink():
            raise CliGuardError(
                "AUDIT_LOG_SYMLINK", "refusing to append to symlink audit log"
            )
        audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        line = (json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n").encode(
            "utf-8"
        )
        flags = (
            os.O_WRONLY
            | os.O_CREAT
            | os.O_APPEND
            | o_nofollow
            | getattr(os, "O_CLOEXEC", 0)
        )
        fd = os.open(os.fspath(audit_log_path), flags, 0o600)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise CliGuardError(
                    "AUDIT_LOG_UNSAFE_FILE",
                    "audit log must be a single-link regular file",
                )
            os.fchmod(fd, 0o600)
            _write_all(fd, line)
            os.fsync(fd)
        finally:
            os.close(fd)

    return entry
