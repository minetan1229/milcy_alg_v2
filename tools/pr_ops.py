#!/usr/bin/env python3
"""CLI entrypoint for GitHub PR and safe Git operations."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    _REPO_ROOT = str(Path(__file__).resolve().parent.parent)
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)

from tools.github_pr.api import (  # noqa: E402
    DEFAULT_TIMEOUT_SECONDS,
    GitHubApiError,
    GitHubClient,
)
from tools.github_pr.auth import load_github_token, mask_secrets  # noqa: E402
from tools.github_pr.git_ops import (  # noqa: E402
    DEFAULT_GIT_TIMEOUT_SECONDS,
    GitOpsError,
    detect_origin_repo,
    fetch_remote,
    push_branch,
)
from tools.github_pr.service import (  # noqa: E402
    add_labels,
    close_pr,
    comment_pr,
    create_pr,
    list_open_prs,
    merge_pr,
    normalize_labels,
    post_review,
)

CODERABBIT_REVIEW_COMMENT = "@coderabbitai review"


def _add_body_args(parser: argparse.ArgumentParser, *, required: bool) -> None:
    group = parser.add_mutually_exclusive_group(required=required)
    group.add_argument("--body", help="Markdown body text.")
    group.add_argument(
        "--body-file",
        help="Path to UTF-8 text file, or '-' to read from stdin.",
    )


def _read_body(args: argparse.Namespace) -> str | None:
    body_text: str | None = getattr(args, "body", None)
    if body_text is not None:
        return body_text
    body_file: str | None = getattr(args, "body_file", None)
    if body_file is None:
        return None
    if body_file == "-":
        return sys.stdin.read()
    return Path(body_file).read_text(encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="pr_ops.py",
        description="Safe GitHub PR and Git operations using Python stdlib only.",
    )
    parser.add_argument(
        "--repo",
        help="Target repository as owner/name (inferred from origin if omitted).",
    )
    parser.add_argument(
        "--token-env",
        default=None,
        help="Env var holding GitHub token (default: GITHUB_TOKEN or GH_TOKEN).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Timeout in seconds (default: 30s API, 120s Git).",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Emit compact single-line JSON output.",
    )

    sub_common = argparse.ArgumentParser(add_help=False)
    sub_common.add_argument("--repo", default=argparse.SUPPRESS)
    sub_common.add_argument("--token-env", default=argparse.SUPPRESS)
    sub_common.add_argument("--timeout", type=float, default=argparse.SUPPRESS)
    sub_common.add_argument("--compact", action="store_true", default=argparse.SUPPRESS)

    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser(
        "list-prs", parents=[sub_common], help="List open PRs (or inspect one PR)."
    )
    p_list.add_argument("--pr", type=int, default=None, help="Specific PR number.")
    p_list.add_argument("--limit", type=int, default=None, help="Max PRs to return.")
    p_list.add_argument("--include-files", action="store_true")
    p_list.add_argument("--include-comments", action="store_true")
    p_list.add_argument("--include-review-comments", action="store_true")
    p_list.add_argument("--max-body-chars", type=int, default=None)

    p_push = sub.add_parser(
        "push", parents=[sub_common], help="Safely push current or named branch."
    )
    p_push.add_argument("--remote", default="origin")
    p_push.add_argument("--branch", default=None)
    p_push.add_argument("--no-upstream", action="store_true")

    p_fetch = sub.add_parser(
        "fetch", parents=[sub_common], help="Fetch from remote with env auth."
    )
    p_fetch.add_argument("--remote", default="origin")
    p_fetch.add_argument("--refspec", default=None)

    p_comment = sub.add_parser(
        "comment", parents=[sub_common], help="Post an issue comment on a PR."
    )
    p_comment.add_argument("--pr", type=int, required=True)
    _add_body_args(p_comment, required=True)

    p_close = sub.add_parser(
        "close", parents=[sub_common], help="Close a PR without deleting its branch."
    )
    p_close.add_argument("--pr", type=int, required=True)
    _add_body_args(p_close, required=False)

    p_merge = sub.add_parser(
        "merge", parents=[sub_common], help="Merge a PR with strict HEAD SHA match."
    )
    p_merge.add_argument("--pr", type=int, required=True)
    p_merge.add_argument("--sha", required=True)
    p_merge.add_argument(
        "--method", default="merge", choices=("merge", "squash", "rebase")
    )
    p_merge.add_argument("--commit-title", default=None)
    p_merge.add_argument("--commit-message", default=None)

    p_create = sub.add_parser(
        "create", parents=[sub_common], help="Create a pull request."
    )
    p_create.add_argument("--title", required=True)
    p_create.add_argument("--head", required=True)
    p_create.add_argument("--base", default="master")
    p_create.add_argument("--draft", action="store_true")
    p_create.add_argument(
        "--labels",
        default="",
        help="Comma-separated label names to apply after creation.",
    )
    p_create.add_argument(
        "--no-coderabbit-review",
        action="store_true",
        help="Skip posting automatic @coderabbitai review comment after PR creation.",
    )
    _add_body_args(p_create, required=False)

    p_review = sub.add_parser(
        "review",
        parents=[sub_common],
        help="Submit a PR review (use COMMENT for self-authored PRs).",
    )
    p_review.add_argument("--pr", type=int, required=True)
    p_review.add_argument(
        "--event", required=True, choices=("COMMENT", "APPROVE", "REQUEST_CHANGES")
    )
    _add_body_args(p_review, required=False)

    return parser


def _resolve_repo(args: argparse.Namespace) -> str:
    repo: str | None = args.repo
    return repo if repo else detect_origin_repo()


def _dispatch(args: argparse.Namespace, token: str) -> Any:
    api_timeout = (
        DEFAULT_TIMEOUT_SECONDS if args.timeout is None else float(args.timeout)
    )
    git_timeout = (
        DEFAULT_GIT_TIMEOUT_SECONDS if args.timeout is None else float(args.timeout)
    )

    if args.command == "push":
        return push_branch(
            token,
            remote=args.remote,
            branch=args.branch,
            set_upstream=not args.no_upstream,
            timeout=git_timeout,
        )
    if args.command == "fetch":
        return fetch_remote(
            token, remote=args.remote, refspec=args.refspec, timeout=git_timeout
        )

    repo = _resolve_repo(args)
    client = GitHubClient(token, timeout=api_timeout)

    if args.command == "list-prs":
        return list_open_prs(
            client,
            repo,
            pr_number=args.pr,
            limit=args.limit,
            include_files=args.include_files,
            include_comments=args.include_comments,
            include_review_comments=args.include_review_comments,
            max_body_chars=args.max_body_chars,
        )
    if args.command == "comment":
        body = _read_body(args) or ""
        return comment_pr(client, repo, args.pr, body)
    if args.command == "close":
        close_body = _read_body(args)
        posted: dict[str, Any] | None = None
        if close_body is not None:
            posted = comment_pr(client, repo, args.pr, close_body)
        try:
            closed = close_pr(client, repo, args.pr)
        except (GitHubApiError, ValueError) as exc:
            if posted is not None:
                raise RuntimeError(
                    f"Partial success: posted comment id={posted['id']} "
                    f"({posted['html_url']}), but close failed: {exc}"
                ) from None
            raise
        if posted is not None:
            closed["comment_id"] = posted["id"]
        return closed
    if args.command == "merge":
        return merge_pr(
            client,
            repo,
            args.pr,
            args.sha,
            method=args.method,
            commit_title=args.commit_title,
            commit_message=args.commit_message,
        )
    if args.command == "create":
        body = _read_body(args) or ""
        created = create_pr(
            client,
            repo,
            title=args.title,
            head=args.head,
            base=args.base,
            body=body,
            draft=args.draft,
        )
        labels = normalize_labels(args.labels.split(",")) if args.labels else []
        if labels:
            try:
                created["labels"] = add_labels(client, repo, created["number"], labels)
            except (GitHubApiError, ValueError) as exc:
                raise RuntimeError(
                    f"Partial success: created PR #{created['number']} "
                    f"({created['html_url']}), but adding labels failed: {exc}"
                ) from None
        if not args.draft and not args.no_coderabbit_review:
            try:
                review_trigger = comment_pr(
                    client, repo, created["number"], CODERABBIT_REVIEW_COMMENT
                )
            except (GitHubApiError, ValueError) as exc:
                raise RuntimeError(
                    f"Partial success: created PR #{created['number']} "
                    f"({created['html_url']}), but posting CodeRabbit review "
                    f"trigger failed: {exc}"
                ) from None
            created["coderabbit_review_comment_id"] = review_trigger["id"]
        return created
    if args.command == "review":
        body = _read_body(args) or ""
        return post_review(client, repo, args.pr, event=args.event, body=body)
    raise ValueError(f"Unknown command: {args.command}")


def main(argv: Sequence[str] | None = None) -> int:
    """Run CLI command, printing flat JSON on success or masked error on failure."""
    parser = build_parser()
    args = parser.parse_args(argv)
    token = ""
    try:
        token = load_github_token(args.token_env)
        result = _dispatch(args, token)
    except (ValueError, OSError, GitHubApiError, GitOpsError, RuntimeError) as exc:
        safe_msg = mask_secrets(str(exc), token)
        print(f"error: {safe_msg}", file=sys.stderr)
        return 1

    if args.compact:
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
