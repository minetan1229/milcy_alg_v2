"""Safe Git operations with environment-injected HTTPS authentication."""

from __future__ import annotations

import math
import os
import re
import subprocess
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from .auth import build_basic_auth_value, mask_secrets

DEFAULT_GIT_TIMEOUT_SECONDS = 120.0
MAX_OUTPUT_CHARS = 16_384
GITHUB_EXTRAHEADER_KEY = "http.https://github.com/.extraheader"
PROTECTED_BRANCHES = frozenset({"master", "main", "develop"})
_SCP_GITHUB_RE = re.compile(r"^(?:[^@\s]+@)?github\.com:([^/\s]+)/([^/\s]+)$")
_REPO_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_FORBIDDEN_BRANCH_SUBSTRINGS = ("..", "@{", "//")
_FORBIDDEN_BRANCH_CHARS = frozenset("^~*?[]\\:")


class GitOpsError(RuntimeError):
    """Raised when a Git command or validation fails."""


@dataclass(frozen=True)
class GitCommandResult:
    """Captured output of a Git subprocess invocation."""

    returncode: int
    stdout: str
    stderr: str


class GitRunner(Protocol):
    """Injectable subprocess runner for Git commands."""

    def __call__(
        self, args: list[str], *, env: dict[str, str], timeout: float
    ) -> GitCommandResult: ...


def _default_runner(
    args: list[str], *, env: dict[str, str], timeout: float
) -> GitCommandResult:
    try:
        completed = subprocess.run(
            ["git", *args],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise GitOpsError(f"Git command timed out after {timeout}s.") from exc
    except OSError as exc:
        raise GitOpsError(f"Failed to execute git: {exc}") from exc
    return GitCommandResult(
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def _validate_timeout(timeout: float) -> float:
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a finite number > 0.")
    return timeout


def _truncate_and_mask(text: str, token: str = "") -> str:
    masked = mask_secrets(text, token) if token else text
    return masked[:MAX_OUTPUT_CHARS]


def _validate_remote_name(remote: str) -> str:
    if not remote or remote.startswith("-") or any(ch.isspace() for ch in remote):
        raise GitOpsError(f"Invalid git remote name: {remote!r}")
    return remote


def _validate_push_branch(branch: str) -> str:
    if not branch or any(
        ch.isspace() or ord(ch) < 0x20 or ch == "\x7f" for ch in branch
    ):
        raise GitOpsError(
            "Branch name must not be empty or contain whitespace or control characters."
        )
    if branch.startswith(("-", "+")) or ":" in branch:
        raise GitOpsError(
            "Unsafe refspec or option-like branch name is forbidden for push."
        )
    if branch.startswith("refs/") and not branch.startswith("refs/heads/"):
        raise GitOpsError(
            "Only local branch names or refs/heads/<name> are allowed for push."
        )
    normalized = branch.removeprefix("refs/heads/")
    if not normalized or normalized.startswith("/") or normalized.endswith("/"):
        raise GitOpsError(f"Invalid branch name for push: '{branch}'.")
    if any(sub in normalized for sub in _FORBIDDEN_BRANCH_SUBSTRINGS) or any(
        ch in _FORBIDDEN_BRANCH_CHARS for ch in normalized
    ):
        raise GitOpsError(f"Forbidden Git ref characters in branch name: '{branch}'.")
    for segment in normalized.split("/"):
        if (
            not segment
            or segment.startswith(".")
            or segment.endswith(".")
            or segment.endswith(".lock")
        ):
            raise GitOpsError(f"Invalid branch path segment in '{branch}'.")
    lowered = normalized.lower()
    if lowered in PROTECTED_BRANCHES:
        raise GitOpsError(f"Direct push to protected branch '{branch}' is forbidden.")
    if (
        lowered == "head"
        or lowered.startswith("head/")
        or normalized == "@"
        or normalized.startswith("@/")
    ):
        raise GitOpsError(f"Symbolic ref '{branch}' is forbidden for push.")
    return normalized


def _verify_local_branch_ref(
    normalized: str,
    *,
    runner: GitRunner,
    timeout: float,
    token: str = "",
) -> str:
    expected_ref = f"refs/heads/{normalized}"
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    result = runner(
        [
            "rev-parse",
            "--verify",
            "--symbolic-full-name",
            "--end-of-options",
            expected_ref,
        ],
        env=env,
        timeout=timeout,
    )
    if result.returncode != 0:
        masked = _truncate_and_mask(result.stderr, token)
        raise GitOpsError(
            f"Local branch '{normalized}' could not be resolved: {masked}"
        )
    resolved = result.stdout.strip()
    if resolved != expected_ref:
        raise GitOpsError(
            f"Branch '{normalized}' resolved to unexpected ref '{resolved}'."
        )
    if resolved.removeprefix("refs/heads/").lower() in PROTECTED_BRANCHES:
        raise GitOpsError(f"Direct push to protected branch '{resolved}' is forbidden.")
    return expected_ref


def _validate_refspec(refspec: str) -> str:
    if not refspec or refspec.startswith("-") or any(ch.isspace() for ch in refspec):
        raise GitOpsError("Invalid refspec for fetch.")
    return refspec


def parse_github_repo_url(remote_url: str) -> str:
    """Parse a GitHub HTTPS or SSH remote URL into 'owner/repo'."""
    cleaned = remote_url.strip()
    scp_match = _SCP_GITHUB_RE.match(cleaned)
    if scp_match:
        owner = scp_match.group(1)
        repo = scp_match.group(2).rstrip("/").removesuffix(".git")
        if _REPO_SEGMENT_RE.match(owner) and _REPO_SEGMENT_RE.match(repo):
            return f"{owner}/{repo}"
        raise GitOpsError("Unable to parse GitHub owner/repo from SSH remote.")

    parsed = urllib.parse.urlsplit(cleaned)
    host = (parsed.hostname or "").lower()
    if host != "github.com":
        raise GitOpsError(
            "Remote host is not github.com; specify --repo owner/name explicitly."
        )
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) != 2:
        raise GitOpsError(
            "Remote URL path does not match owner/repo; specify --repo explicitly."
        )
    owner = parts[0]
    repo = parts[1].removesuffix(".git")
    if not (_REPO_SEGMENT_RE.match(owner) and _REPO_SEGMENT_RE.match(repo)):
        raise GitOpsError("Invalid GitHub owner/repo characters in remote URL.")
    return f"{owner}/{repo}"


def build_authenticated_git_env(
    token: str, base_env: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Build a sanitized env injecting GitHub HTTPS extraheader via GIT_CONFIG_*."""
    source = os.environ if base_env is None else base_env
    env = {
        key: value
        for key, value in source.items()
        if not key.startswith("GIT_TRACE") and key != "GIT_CURL_VERBOSE"
    }
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_CONFIG_NOSYSTEM"] = "1"

    raw_count = env.get("GIT_CONFIG_COUNT", "0").strip()
    try:
        count = int(raw_count) if raw_count else 0
    except ValueError as exc:
        raise GitOpsError("Existing GIT_CONFIG_COUNT is not an integer.") from exc
    if count < 0:
        raise GitOpsError("Existing GIT_CONFIG_COUNT must be non-negative.")

    # Disable cached credential helpers (e.g., Windows GCM) and reset extraheader.
    env[f"GIT_CONFIG_KEY_{count}"] = "credential.helper"
    env[f"GIT_CONFIG_VALUE_{count}"] = ""
    env[f"GIT_CONFIG_KEY_{count + 1}"] = GITHUB_EXTRAHEADER_KEY
    env[f"GIT_CONFIG_VALUE_{count + 1}"] = ""
    env[f"GIT_CONFIG_KEY_{count + 2}"] = GITHUB_EXTRAHEADER_KEY
    env[f"GIT_CONFIG_VALUE_{count + 2}"] = (
        f"AUTHORIZATION: basic {build_basic_auth_value(token)}"
    )
    env["GIT_CONFIG_COUNT"] = str(count + 3)
    return env


def _get_remote_url(
    remote: str,
    *,
    runner: GitRunner,
    timeout: float = DEFAULT_GIT_TIMEOUT_SECONDS,
    token: str = "",
) -> str:
    _validate_remote_name(remote)
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    result = runner(["remote", "get-url", "--", remote], env=env, timeout=timeout)
    if result.returncode != 0:
        masked = _truncate_and_mask(result.stderr, token)
        raise GitOpsError(f"Failed to read remote '{remote}' URL: {masked}")
    return result.stdout.strip()


def _require_https_github_remote(
    remote: str,
    *,
    runner: GitRunner,
    timeout: float = DEFAULT_GIT_TIMEOUT_SECONDS,
    token: str = "",
) -> None:
    remote_url = _get_remote_url(remote, runner=runner, timeout=timeout, token=token)
    if (
        not remote_url
        or any(ch.isspace() or ord(ch) < 0x20 or ch == "\x7f" for ch in remote_url)
        or "?" in remote_url
        or "#" in remote_url
    ):
        raise GitOpsError(
            f"Remote '{remote}' must use a clean https://github.com/ URL "
            "without query, fragment, or control characters."
        )
    parsed = urllib.parse.urlsplit(remote_url)
    try:
        port = parsed.port
    except ValueError as exc:
        raise GitOpsError(f"Remote '{remote}' URL has an invalid port.") from exc
    if (
        parsed.scheme.lower() != "https"
        or (parsed.hostname or "").lower() != "github.com"
        or port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
        or "@" in parsed.netloc
    ):
        raise GitOpsError(
            f"Remote '{remote}' must use https://github.com/ for token authentication."
        )


def detect_origin_repo(
    remote: str = "origin", *, runner: GitRunner | None = None
) -> str:
    """Infer 'owner/repo' from the configured git remote URL."""
    active_runner = _default_runner if runner is None else runner
    return parse_github_repo_url(_get_remote_url(remote, runner=active_runner))


def get_current_branch(
    *, runner: GitRunner | None = None, timeout: float = DEFAULT_GIT_TIMEOUT_SECONDS
) -> str:
    """Return the active local Git branch name."""
    _validate_timeout(timeout)
    active_runner = _default_runner if runner is None else runner
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    result = active_runner(
        ["rev-parse", "--abbrev-ref", "HEAD"],
        env=env,
        timeout=timeout,
    )
    branch = result.stdout.strip()
    if result.returncode != 0 or not branch or branch == "HEAD":
        raise GitOpsError("Unable to determine current branch (detached HEAD?).")
    return branch


def push_branch(
    token: str,
    *,
    remote: str = "origin",
    branch: str | None = None,
    set_upstream: bool = True,
    runner: GitRunner | None = None,
    timeout: float = DEFAULT_GIT_TIMEOUT_SECONDS,
) -> dict[str, str]:
    """Push a non-protected branch to GitHub HTTPS remote without force options."""
    _validate_timeout(timeout)
    active_runner = _default_runner if runner is None else runner
    _validate_remote_name(remote)
    _require_https_github_remote(
        remote, runner=active_runner, timeout=timeout, token=token
    )
    target = (
        get_current_branch(runner=active_runner, timeout=timeout)
        if branch is None
        else branch
    )
    normalized = _validate_push_branch(target)
    local_ref = _verify_local_branch_ref(
        normalized, runner=active_runner, timeout=timeout, token=token
    )
    refspec = f"{local_ref}:{local_ref}"

    args = ["push"]
    if set_upstream:
        args.append("-u")
    args.extend(["--", remote, refspec])

    env = build_authenticated_git_env(token)
    result = active_runner(args, env=env, timeout=timeout)
    combined = _truncate_and_mask(f"{result.stdout}\n{result.stderr}".strip(), token)
    if result.returncode != 0:
        raise GitOpsError(f"git push failed (exit {result.returncode}): {combined}")
    return {"remote": remote, "branch": target, "output": combined}


def fetch_remote(
    token: str,
    *,
    remote: str = "origin",
    refspec: str | None = None,
    runner: GitRunner | None = None,
    timeout: float = DEFAULT_GIT_TIMEOUT_SECONDS,
) -> dict[str, str]:
    """Fetch from a GitHub HTTPS remote using env-injected token auth."""
    _validate_timeout(timeout)
    active_runner = _default_runner if runner is None else runner
    _validate_remote_name(remote)
    _require_https_github_remote(
        remote, runner=active_runner, timeout=timeout, token=token
    )

    args = ["fetch", "--", remote]
    if refspec is not None:
        args.append(_validate_refspec(refspec))

    env = build_authenticated_git_env(token)
    result = active_runner(args, env=env, timeout=timeout)
    combined = _truncate_and_mask(f"{result.stdout}\n{result.stderr}".strip(), token)
    if result.returncode != 0:
        raise GitOpsError(f"git fetch failed (exit {result.returncode}): {combined}")
    return {"remote": remote, "refspec": refspec or "", "output": combined}
