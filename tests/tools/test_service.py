"""tools.github_pr.service の PR 操作ユースケース関数向け単体・境界値テスト。
PR 一覧・作成・ラベル付与・コメント・レビュー・クローズ・マージの契約を検証する。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from tools.github_pr.service import (
    add_labels,
    close_pr,
    comment_pr,
    create_pr,
    list_open_prs,
    merge_pr,
    normalize_labels,
    post_review,
)


class FakeApiClient:
    def __init__(self, responses: dict[tuple[str, str], Any]) -> None:
        self._responses = responses
        self.calls: list[tuple[str, str, Any]] = []

    def request_json(
        self,
        method: str,
        path_or_url: str,
        *,
        payload: Mapping[str, Any] | None = None,
        params: Mapping[str, str | int] | None = None,
    ) -> Any:
        self.calls.append((method, path_or_url, payload))
        return self._responses[(method, path_or_url)]

    def get_paginated(
        self,
        path: str,
        *,
        params: Mapping[str, str | int] | None = None,
        max_pages: int | None = None,
        max_items: int | None = None,
    ) -> list[dict[str, Any]]:
        self.calls.append(
            ("GET_PAGINATED", path, {"params": params, "max_items": max_items})
        )
        result: list[dict[str, Any]] = self._responses[("GET_PAGINATED", path)]
        return result[:max_items] if max_items is not None else result


def test_list_open_prs_projects_whitelist_and_excludes_patch() -> None:
    raw_pr = {
        "number": 7,
        "title": "Test PR",
        "state": "open",
        "draft": False,
        "html_url": "https://github.com/o/r/pull/7",
        "created_at": "2026-12-30T00:00:00Z",
        "updated_at": "2026-12-30T01:00:00Z",
        "user": {"login": "minetan1229"},
        "labels": [{"name": "enhancement"}],
        "head": {"ref": "feat/x", "sha": "a" * 40},
        "base": {"ref": "master"},
        "body": "long body text",
        "unused_url": "https://api.github.com/noise",
    }
    client = FakeApiClient(
        {
            ("GET_PAGINATED", "/repos/o/r/pulls"): [raw_pr],
            ("GET_PAGINATED", "/repos/o/r/pulls/7/files"): [
                {
                    "filename": "tools/pr_ops.py",
                    "status": "added",
                    "additions": 10,
                    "deletions": 0,
                    "patch": "@@ huge diff @@",
                }
            ],
            ("GET_PAGINATED", "/repos/o/r/issues/7/comments"): [
                {
                    "id": 101,
                    "user": {"login": "bot"},
                    "created_at": "2026-12-30T02:00:00Z",
                    "body": "hello world",
                }
            ],
        }
    )
    items = list_open_prs(
        client,
        "o/r",
        include_files=True,
        include_comments=True,
        max_body_chars=5,
    )
    assert len(items) == 1
    pr = items[0]
    assert "unused_url" not in pr
    assert pr["body"] == "long "
    assert pr["changed_files"] == [
        {
            "filename": "tools/pr_ops.py",
            "status": "added",
            "additions": 10,
            "deletions": 0,
        }
    ]
    assert pr["issue_comments"][0]["body"] == "hello"


def test_merge_pr_validates_sha_and_method() -> None:
    client = FakeApiClient(
        {
            ("GET", "/repos/o/r/pulls/3"): {
                "head": {"sha": "a" * 40},
                "changed_files": 1,
            },
            ("GET_PAGINATED", "/repos/o/r/pulls/3/files"): [
                {"filename": "README.md", "status": "modified"}
            ],
            ("PUT", "/repos/o/r/pulls/3/merge"): {
                "merged": True,
                "sha": "b" * 40,
                "message": "Merged",
            },
        }
    )
    res = merge_pr(client, "o/r", 3, "a" * 40, method="squash")
    assert res["merged"] is True

    with pytest.raises(ValueError, match="40-character"):
        merge_pr(client, "o/r", 3, "shortsha")
    with pytest.raises(ValueError, match="Unsupported merge method"):
        merge_pr(client, "o/r", 3, "a" * 40, method="fast-forward")


def test_merge_pr_blocks_protected_path_without_calling_put() -> None:
    client = FakeApiClient(
        {
            ("GET", "/repos/o/r/pulls/4"): {
                "head": {"sha": "a" * 40},
                "changed_files": 1,
            },
            ("GET_PAGINATED", "/repos/o/r/pulls/4/files"): [
                {"filename": "tools/pr_ops.py", "status": "modified"}
            ],
        }
    )
    with pytest.raises(ValueError, match="Refused automated merge"):
        merge_pr(client, "o/r", 4, "a" * 40)
    assert all(method != "PUT" for method, _, _ in client.calls)


def test_review_comment_close_create_and_labels() -> None:
    client = FakeApiClient(
        {
            ("POST", "/repos/o/r/issues/2/comments"): {
                "id": 5,
                "html_url": "https://github.com/o/r/pull/2#issuecomment-5",
                "created_at": "2026-12-30T00:00:00Z",
            },
            ("PATCH", "/repos/o/r/pulls/2"): {
                "number": 2,
                "state": "closed",
                "html_url": "https://github.com/o/r/pull/2",
            },
            ("POST", "/repos/o/r/pulls"): {
                "number": 9,
                "html_url": "https://github.com/o/r/pull/9",
                "state": "open",
                "draft": False,
                "head": {"sha": "c" * 40},
            },
            ("POST", "/repos/o/r/issues/9/labels"): [
                {"name": "enhancement"},
                {"name": "chore"},
            ],
            ("POST", "/repos/o/r/pulls/9/reviews"): {
                "id": 88,
                "state": "COMMENTED",
                "html_url": "https://github.com/o/r/pull/9#pullrequestreview-88",
                "submitted_at": "2026-12-30T00:00:00Z",
            },
        }
    )
    assert comment_pr(client, "o/r", 2, "closing rationale")["id"] == 5
    assert close_pr(client, "o/r", 2)["state"] == "closed"
    assert create_pr(client, "o/r", title="Add tool", head="feat/x")["number"] == 9
    assert add_labels(
        client, "o/r", 9, [" enhancement ", "", "chore", "enhancement"]
    ) == [
        "enhancement",
        "chore",
    ]
    assert normalize_labels([" a ", "", "a", "b"]) == ["a", "b"]
    assert post_review(client, "o/r", 9, event="COMMENT", body="LGTM")["id"] == 88

    with pytest.raises(ValueError, match="required"):
        post_review(client, "o/r", 9, event="COMMENT", body="   ")


def test_service_edge_cases_negative_bounds_and_none_responses() -> None:
    client = FakeApiClient(
        {
            ("POST", "/repos/o/r/issues/1/comments"): None,
            ("PATCH", "/repos/o/r/pulls/1"): None,
            ("GET", "/repos/o/r/pulls/1"): {
                "head": {"sha": "a" * 40},
                "changed_files": 1,
            },
            ("GET_PAGINATED", "/repos/o/r/pulls/1/files"): [
                {"filename": "README.md", "status": "modified"}
            ],
            ("PUT", "/repos/o/r/pulls/1/merge"): None,
            ("POST", "/repos/o/r/pulls"): None,
            ("POST", "/repos/o/r/pulls/1/reviews"): {
                "id": 9,
                "state": "APPROVED",
                "html_url": "https://github.com/o/r/pull/1",
                "submitted_at": "2026-12-30T00:00:00Z",
            },
        }
    )
    with pytest.raises(ValueError, match="limit"):
        list_open_prs(client, "o/r", limit=0)
    with pytest.raises(ValueError, match="max_body_chars"):
        list_open_prs(client, "o/r", max_body_chars=-1)
    with pytest.raises(ValueError, match="empty"):
        comment_pr(client, "o/r", 1, "   ")
    with pytest.raises(ValueError, match="Unexpected empty"):
        comment_pr(client, "o/r", 1, "ok")
    with pytest.raises(ValueError, match="Unexpected empty"):
        close_pr(client, "o/r", 1)
    with pytest.raises(ValueError, match="Unexpected empty"):
        merge_pr(client, "o/r", 1, "a" * 40)
    with pytest.raises(ValueError, match="Unexpected empty"):
        create_pr(client, "o/r", title="t", head="h")
    with pytest.raises(ValueError, match="required"):
        post_review(client, "o/r", 1, event="REQUEST_CHANGES", body="")
    assert (
        post_review(client, "o/r", 1, event="APPROVE", body="")["state"] == "APPROVED"
    )
