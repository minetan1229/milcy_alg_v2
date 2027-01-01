"""Single-responsibility GitHub PR use-case functions."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from .merge_guard import verify_merge_allowed

_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_MERGE_METHODS = frozenset({"merge", "squash", "rebase"})
_REVIEW_EVENTS = frozenset({"COMMENT", "APPROVE", "REQUEST_CHANGES"})


class ApiClient(Protocol):
    """Minimal GitHub client interface required by PR service functions."""

    def request_json(
        self,
        method: str,
        path_or_url: str,
        *,
        payload: Mapping[str, Any] | None = None,
        params: Mapping[str, str | int] | None = None,
    ) -> Any: ...

    def get_paginated(
        self,
        path: str,
        *,
        params: Mapping[str, str | int] | None = None,
        max_pages: int | None = None,
        max_items: int | None = None,
    ) -> list[dict[str, Any]]: ...


def _validate_repo(repo: str) -> str:
    cleaned = repo.strip()
    if not _REPO_RE.match(cleaned):
        raise ValueError(f"Invalid repository format (expected owner/name): {repo!r}")
    return cleaned


def _validate_pr_number(pr_number: int) -> int:
    if isinstance(pr_number, bool) or pr_number < 1:
        raise ValueError(f"PR number must be >= 1, got {pr_number}.")
    return pr_number


def _validate_sha(sha: str) -> str:
    cleaned = sha.strip()
    if not _SHA_RE.match(cleaned):
        raise ValueError("HEAD SHA must be a 40-character hexadecimal string.")
    return cleaned


def normalize_labels(labels: Sequence[str]) -> list[str]:
    """Trim whitespace and remove empty or duplicate label names."""
    seen: set[str] = set()
    result: list[str] = []
    for raw in labels:
        item = raw.strip()
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _clip_text(value: Any, max_chars: int | None) -> str:
    text = str(value) if value is not None else ""
    if max_chars is not None and len(text) > max_chars:
        return text[:max_chars]
    return text


def _as_mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _require_mapping(
    value: Any, context: str, required_keys: Sequence[str] = ()
) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"Unexpected empty or non-object response for {context}.")
    for key in required_keys:
        if key not in value:
            raise ValueError(f"Missing expected key '{key}' in {context} response.")
    return value


def _project_pr(
    raw: Mapping[str, Any], *, max_body_chars: int | None
) -> dict[str, Any]:
    head = _as_mapping(raw.get("head"))
    base = _as_mapping(raw.get("base"))
    user = _as_mapping(raw.get("user"))
    raw_labels_obj = raw.get("labels")
    raw_labels: list[Any] = raw_labels_obj if isinstance(raw_labels_obj, list) else []
    labels = [
        str(lbl["name"])
        for lbl in raw_labels
        if isinstance(lbl, Mapping) and "name" in lbl
    ]
    return {
        "number": int(raw["number"]),
        "title": str(raw.get("title", "")),
        "state": str(raw.get("state", "")),
        "draft": bool(raw.get("draft", False)),
        "html_url": str(raw.get("html_url", "")),
        "created_at": str(raw.get("created_at", "")),
        "updated_at": str(raw.get("updated_at", "")),
        "author": str(user.get("login", "")),
        "labels": labels,
        "head_ref": str(head.get("ref", "")),
        "head_sha": str(head.get("sha", "")),
        "base_ref": str(base.get("ref", "")),
        "body": _clip_text(raw.get("body", ""), max_body_chars),
    }


def list_open_prs(
    client: ApiClient,
    repo: str,
    *,
    pr_number: int | None = None,
    limit: int | None = None,
    include_files: bool = False,
    include_comments: bool = False,
    include_review_comments: bool = False,
    max_body_chars: int | None = None,
) -> list[dict[str, Any]]:
    """Return projected open PR metadata (or a single PR) without envelope."""
    valid_repo = _validate_repo(repo)
    if limit is not None and limit < 1:
        raise ValueError("limit must be >= 1.")
    if max_body_chars is not None and max_body_chars < 0:
        raise ValueError("max_body_chars must be >= 0.")

    raw_prs: Sequence[Mapping[str, Any]]
    if pr_number is not None:
        num = _validate_pr_number(pr_number)
        single = client.request_json("GET", f"/repos/{valid_repo}/pulls/{num}")
        raw_prs = [single] if isinstance(single, Mapping) else []
    else:
        list_params: dict[str, str | int] = {"state": "open"}
        if limit is not None:
            list_params["per_page"] = min(limit, 100)
        raw_prs = client.get_paginated(
            f"/repos/{valid_repo}/pulls",
            params=list_params,
            max_items=limit,
        )

    results: list[dict[str, Any]] = []
    for raw in raw_prs:
        item = _project_pr(raw, max_body_chars=max_body_chars)
        num = item["number"]
        if include_files:
            files = client.get_paginated(f"/repos/{valid_repo}/pulls/{num}/files")
            item["changed_files"] = [
                {
                    "filename": str(f.get("filename", "")),
                    **(
                        {"previous_filename": str(f["previous_filename"])}
                        if f.get("previous_filename")
                        else {}
                    ),
                    "status": str(f.get("status", "")),
                    "additions": int(f.get("additions", 0)),
                    "deletions": int(f.get("deletions", 0)),
                }
                for f in files
            ]
        if include_comments:
            comments = client.get_paginated(
                f"/repos/{valid_repo}/issues/{num}/comments"
            )
            item["issue_comments"] = [
                {
                    "id": int(c["id"]),
                    "author": str((c.get("user") or {}).get("login", "")),
                    "created_at": str(c.get("created_at", "")),
                    "body": _clip_text(c.get("body", ""), max_body_chars),
                }
                for c in comments
            ]
        if include_review_comments:
            rcomments = client.get_paginated(
                f"/repos/{valid_repo}/pulls/{num}/comments"
            )
            item["review_comments"] = [
                {
                    "id": int(c["id"]),
                    "author": str((c.get("user") or {}).get("login", "")),
                    "path": str(c.get("path", "")),
                    "line": c.get("line"),
                    "created_at": str(c.get("created_at", "")),
                    "body": _clip_text(c.get("body", ""), max_body_chars),
                }
                for c in rcomments
            ]
        results.append(item)
    return results


def comment_pr(
    client: ApiClient, repo: str, pr_number: int, body: str
) -> dict[str, Any]:
    """Post an issue comment on a pull request."""
    valid_repo = _validate_repo(repo)
    num = _validate_pr_number(pr_number)
    if not body.strip():
        raise ValueError("Comment body must not be empty.")
    raw = client.request_json(
        "POST",
        f"/repos/{valid_repo}/issues/{num}/comments",
        payload={"body": body},
    )
    resp = _require_mapping(raw, "comment_pr", ("id",))
    return {
        "id": int(resp["id"]),
        "html_url": str(resp.get("html_url", "")),
        "created_at": str(resp.get("created_at", "")),
    }


def close_pr(client: ApiClient, repo: str, pr_number: int) -> dict[str, Any]:
    """Close a pull request without deleting its remote branch."""
    valid_repo = _validate_repo(repo)
    num = _validate_pr_number(pr_number)
    raw = client.request_json(
        "PATCH",
        f"/repos/{valid_repo}/pulls/{num}",
        payload={"state": "closed"},
    )
    resp = _require_mapping(raw, "close_pr", ("number",))
    return {
        "number": int(resp["number"]),
        "state": str(resp.get("state", "")),
        "html_url": str(resp.get("html_url", "")),
    }


def merge_pr(
    client: ApiClient,
    repo: str,
    pr_number: int,
    sha: str,
    *,
    method: str = "merge",
    commit_title: str | None = None,
    commit_message: str | None = None,
) -> dict[str, Any]:
    """Merge a pull request with strict HEAD SHA matching."""
    valid_repo = _validate_repo(repo)
    num = _validate_pr_number(pr_number)
    valid_sha = _validate_sha(sha)
    if method not in _MERGE_METHODS:
        raise ValueError(f"Unsupported merge method: {method!r}")
    verify_merge_allowed(client, valid_repo, num, valid_sha)
    payload: dict[str, Any] = {"sha": valid_sha, "merge_method": method}
    if commit_title is not None:
        payload["commit_title"] = commit_title
    if commit_message is not None:
        payload["commit_message"] = commit_message
    raw = client.request_json(
        "PUT", f"/repos/{valid_repo}/pulls/{num}/merge", payload=payload
    )
    resp = _require_mapping(raw, "merge_pr")
    return {
        "merged": bool(resp.get("merged", False)),
        "sha": str(resp.get("sha", "")),
        "message": str(resp.get("message", "")),
    }


def create_pr(
    client: ApiClient,
    repo: str,
    *,
    title: str,
    head: str,
    base: str = "master",
    body: str = "",
    draft: bool = False,
) -> dict[str, Any]:
    """Create a pull request."""
    valid_repo = _validate_repo(repo)
    if not title.strip():
        raise ValueError("PR title must not be empty.")
    if not head.strip() or not base.strip():
        raise ValueError("PR head and base branches must not be empty.")
    raw = client.request_json(
        "POST",
        f"/repos/{valid_repo}/pulls",
        payload={
            "title": title,
            "head": head,
            "base": base,
            "body": body,
            "draft": draft,
        },
    )
    resp = _require_mapping(raw, "create_pr", ("number",))
    head_obj = _as_mapping(resp.get("head"))
    return {
        "number": int(resp["number"]),
        "html_url": str(resp.get("html_url", "")),
        "state": str(resp.get("state", "")),
        "draft": bool(resp.get("draft", False)),
        "head_sha": str(head_obj.get("sha", "")),
    }


def add_labels(
    client: ApiClient, repo: str, pr_number: int, labels: Sequence[str]
) -> list[str]:
    """Add normalized labels to a pull request."""
    valid_repo = _validate_repo(repo)
    num = _validate_pr_number(pr_number)
    cleaned = normalize_labels(labels)
    if not cleaned:
        return []
    resp = client.request_json(
        "POST",
        f"/repos/{valid_repo}/issues/{num}/labels",
        payload={"labels": cleaned},
    )
    if isinstance(resp, list):
        return [
            str(lbl["name"])
            for lbl in resp
            if isinstance(lbl, Mapping) and "name" in lbl
        ]
    return cleaned


def post_review(
    client: ApiClient,
    repo: str,
    pr_number: int,
    *,
    event: str,
    body: str = "",
) -> dict[str, Any]:
    """Submit a pull request review."""
    valid_repo = _validate_repo(repo)
    num = _validate_pr_number(pr_number)
    if event not in _REVIEW_EVENTS:
        raise ValueError(f"Unsupported review event: {event!r}")
    if event in ("COMMENT", "REQUEST_CHANGES") and not body.strip():
        raise ValueError(f"Review body is required for event {event}.")
    raw = client.request_json(
        "POST",
        f"/repos/{valid_repo}/pulls/{num}/reviews",
        payload={"event": event, "body": body},
    )
    resp = _require_mapping(raw, "post_review", ("id",))
    return {
        "id": int(resp["id"]),
        "state": str(resp.get("state", "")),
        "html_url": str(resp.get("html_url", "")),
        "submitted_at": str(resp.get("submitted_at", "")),
    }
