"""Token loading and secret redaction for GitHub PR operations."""

from __future__ import annotations

import base64
import os
import urllib.parse
from collections.abc import Mapping

DEFAULT_TOKEN_ENV = "GITHUB_TOKEN"
FALLBACK_TOKEN_ENV = "GH_TOKEN"
REDACTED = "***"
_FORBIDDEN_CHARS = ("\r", "\n", "\x00")


def _validate_token(token: str, env_name: str) -> str:
    if not token or not token.strip():
        raise ValueError(f"Environment variable {env_name} is empty.")
    if any(ch in token for ch in _FORBIDDEN_CHARS):
        raise ValueError(
            f"Environment variable {env_name} contains forbidden control characters."
        )
    return token


def load_github_token(
    token_env: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> str:
    """Load and validate a GitHub token strictly from environment variables."""
    env = os.environ if environ is None else environ
    if token_env is not None:
        raw = env.get(token_env, "")
        return _validate_token(raw, token_env)

    primary = env.get(DEFAULT_TOKEN_ENV, "")
    if primary:
        return _validate_token(primary, DEFAULT_TOKEN_ENV)

    fallback = env.get(FALLBACK_TOKEN_ENV, "")
    if fallback:
        return _validate_token(fallback, FALLBACK_TOKEN_ENV)

    raise ValueError(
        f"GitHub token not found in {DEFAULT_TOKEN_ENV} or {FALLBACK_TOKEN_ENV}."
    )


def build_basic_auth_value(token: str) -> str:
    """Return Base64-encoded x-access-token credential for Git HTTPS auth."""
    raw = f"x-access-token:{token}".encode()
    return base64.b64encode(raw).decode("ascii")


def _redaction_variants(token: str) -> list[str]:
    if not token:
        return []
    raw_bytes = token.encode("utf-8")
    basic_bytes = f"x-access-token:{token}".encode()
    candidates = {
        token,
        urllib.parse.quote(token, safe=""),
        base64.b64encode(raw_bytes).decode("ascii"),
        base64.urlsafe_b64encode(raw_bytes).decode("ascii"),
        base64.b64encode(basic_bytes).decode("ascii"),
        base64.urlsafe_b64encode(basic_bytes).decode("ascii"),
    }
    expanded: set[str] = set()
    for item in candidates:
        if item:
            expanded.add(item)
            stripped = item.rstrip("=")
            if stripped:
                expanded.add(stripped)
    return sorted(expanded, key=len, reverse=True)


def mask_secrets(text: str, token: str) -> str:
    """Mask raw, URL-encoded, and Base64 variants of token in text."""
    if not text or not token:
        return text
    masked = text
    for variant in _redaction_variants(token):
        masked = masked.replace(variant, REDACTED)
    return masked
