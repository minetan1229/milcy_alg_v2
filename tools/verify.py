#!/usr/bin/env python3
"""単一検証エントリポイント（Phase 0 / CI-1 最小ハードゲート）。
秘密・改行/文字コード・文書リンク/TBD・ruff/mypy/pytest を fail-fast 検証する。
"""

from __future__ import annotations

import argparse
import os
import posixpath
import re
import shutil
import subprocess
import sys
import unicodedata
from collections.abc import Callable, Sequence
from pathlib import Path

_BINARY_EXTS = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".ico",
        ".pdf",
        ".zip",
        ".gz",
        ".tar",
        ".xz",
        ".7z",
        ".mp4",
        ".mov",
        ".hevc",
        ".wav",
        ".mp3",
        ".parquet",
        ".sqlite",
        ".db",
        ".pyc",
        ".so",
        ".dll",
        ".exe",
    }
)

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("github_pat", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (
        "private_key_header",
        re.compile("-----BEGIN " + "(?:RSA |EC |OPENSSH |DSA )?" + "PRIVATE KEY-----"),
    ),
)

_ABS_PATH_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "unix_home_or_sandbox",
        re.compile("(?:/" + "Users/|/" + "home/|/" + "working_dir/)"),
    ),
    ("windows_users", re.compile(r"[A-Za-z]:\\" + r"Users\\")),
    ("file_uri", re.compile("file" + "://")),
)

_FORBIDDEN_PLACEHOLDERS: tuple[str, ...] = (
    "[TBD]",
    "[TODO]",
    "[FIXME]",
    "[要記入]",
    "[未記入]",
    "TODO:",
    "FIXME:",
    "XXX:",
)

_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
_HANDOFF_ALLOW_RE = re.compile(r"^docs/要件定義/handoff_[^/]+\.md$")
_REQ_DIR_PREFIX = "docs/要件定義/"
_REQ_INDEX_REL = "docs/要件定義/main.md"
_SKIPPED_OR_XFAIL_RE = re.compile(r"\b(\d+)\s+(skipped|xfailed|xpassed)\b")


def list_tracked_files(repo_root: Path) -> list[str]:
    """Return repository-relative POSIX paths of tracked files (or walk fallback)."""
    proc = subprocess.run(
        ["git", "-c", "core.quotepath=false", "ls-files", "-z"],
        cwd=repo_root,
        capture_output=True,
        check=False,
    )
    if proc.returncode == 0:
        raw_items = proc.stdout.decode("utf-8", errors="strict").split("\x00")
        return sorted(item for item in raw_items if item)
    items: list[str] = []
    for path in repo_root.rglob("*"):
        if path.is_file() and ".git" not in path.parts:
            items.append(path.relative_to(repo_root).as_posix())
    return sorted(items)


def _is_binary_file(path: Path, raw: bytes) -> bool:
    return path.suffix.lower() in _BINARY_EXTS or b"\x00" in raw


def check_text_and_paths(repo_root: Path, rel_paths: Sequence[str]) -> list[str]:
    """Check UTF-8 (no BOM), LF line endings, Unicode NFC, and case collisions."""
    errors: list[str] = []
    seen_lower: dict[str, str] = {}
    for rel in rel_paths:
        if unicodedata.normalize("NFC", rel) != rel:
            errors.append(f"path not NFC normalized: {rel}")
        key = rel.lower()
        if key in seen_lower and seen_lower[key] != rel:
            errors.append(f"case collision: {seen_lower[key]} vs {rel}")
        seen_lower[key] = rel

        full = repo_root / rel
        if not full.is_file():
            continue
        raw = full.read_bytes()
        if _is_binary_file(full, raw):
            continue
        if raw.startswith(b"\xef\xbb\xbf"):
            errors.append(f"UTF-8 BOM found: {rel}")
        if b"\r\n" in raw or b"\r" in raw:
            errors.append(f"non-LF line ending found: {rel}")
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"invalid UTF-8 in {rel}: {exc.reason}")
    return errors


def check_secrets_and_hygiene(repo_root: Path, rel_paths: Sequence[str]) -> list[str]:
    """Scan tracked text files for leaked credentials or environment-specific paths."""
    errors: list[str] = []
    for rel in rel_paths:
        full = repo_root / rel
        if not full.is_file():
            continue
        raw = full.read_bytes()
        if _is_binary_file(full, raw):
            continue
        text = raw.decode("utf-8", errors="replace")
        for name, pattern in _SECRET_PATTERNS:
            if pattern.search(text):
                errors.append(f"secret pattern ({name}) matched in {rel}")
        for name, pattern in _ABS_PATH_PATTERNS:
            if pattern.search(text):
                errors.append(f"absolute path ({name}) matched in {rel}")
    return errors


def _strip_fenced_and_inline_code(lines: Sequence[str]) -> list[tuple[int, str]]:
    cleaned: list[tuple[int, str]] = []
    in_fence = False
    for idx, line in enumerate(lines, start=1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            cleaned.append((idx, _INLINE_CODE_RE.sub("", line)))
    return cleaned


def _is_tbd_exempt(rel_posix: str) -> bool:
    norm = unicodedata.normalize("NFC", rel_posix)
    return bool(
        _HANDOFF_ALLOW_RE.match(norm)
        or norm == "docs/要件定義/calibration_parameters.md"
    )


def _parse_relative_link_path(raw_target: str) -> str | None:
    stripped = raw_target.strip()
    if not stripped:
        return None
    if stripped.startswith("<") and ">" in stripped:
        target = stripped[1 : stripped.index(">")].strip()
    else:
        target = stripped.split()[0]
    if not target or target.startswith(("http://", "https://", "mailto:", "#")):
        return None
    return target.split("#", 1)[0].split("?", 1)[0] or None


def _resolve_repo_relative_posix(doc_rel: str, path_part: str) -> str | None:
    if path_part.startswith("/") or "\\" in path_part:
        return None
    base_dir = posixpath.dirname(doc_rel)
    joined = posixpath.normpath(posixpath.join(base_dir, path_part))
    if joined in ("", ".") or joined == ".." or joined.startswith("../"):
        return None
    return joined


def _check_markdown_links(repo_root: Path, rel: str, text: str) -> list[str]:
    errors: list[str] = []
    repo_root_resolved = repo_root.resolve()
    doc_dir = (repo_root / rel).parent
    for line_no, stripped in _strip_fenced_and_inline_code(text.splitlines()):
        for match in _MD_LINK_RE.finditer(stripped):
            path_part = _parse_relative_link_path(match.group(1))
            if path_part is None:
                continue
            resolved = (doc_dir / path_part).resolve()
            if not resolved.is_relative_to(repo_root_resolved) or not resolved.exists():
                raw = match.group(1).strip()
                errors.append(f"broken relative link in {rel}:{line_no} -> {raw}")
    return errors


def _extract_linked_rel_paths(doc_rel: str, text: str) -> set[str]:
    linked: set[str] = set()
    for _, stripped in _strip_fenced_and_inline_code(text.splitlines()):
        for match in _MD_LINK_RE.finditer(stripped):
            if match.group(0).startswith("!"):
                continue
            path_part = _parse_relative_link_path(match.group(1))
            if path_part is None:
                continue
            rel_target = _resolve_repo_relative_posix(doc_rel, path_part)
            if rel_target is not None:
                linked.add(rel_target)
    return linked


def _check_requirements_toc(repo_root: Path, rel_paths: Sequence[str]) -> list[str]:
    """Verify every tracked Markdown file under docs/要件定義/ is linked in main.md."""
    req_md_files = [
        unicodedata.normalize("NFC", orig)
        for orig in rel_paths
        if unicodedata.normalize("NFC", orig).startswith(_REQ_DIR_PREFIX)
        and orig.lower().endswith(".md")
    ]
    if not req_md_files:
        return []
    index_path = repo_root / _REQ_INDEX_REL
    if _REQ_INDEX_REL not in req_md_files or not index_path.is_file():
        return [f"missing required TOC index: {_REQ_INDEX_REL}"]

    try:
        index_text = index_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return []

    linked_targets = _extract_linked_rel_paths(_REQ_INDEX_REL, index_text)
    return [
        f"missing TOC entry in {_REQ_INDEX_REL} for: {rel}"
        for rel in sorted(req_md_files)
        if rel != _REQ_INDEX_REL and rel not in linked_targets
    ]


def check_docs_gate(repo_root: Path, rel_paths: Sequence[str]) -> list[str]:
    """Validate Markdown links, forbidden placeholders, and requirements TOC."""
    errors: list[str] = []
    for rel in rel_paths:
        if not rel.lower().endswith(".md"):
            continue
        full = repo_root / rel
        if not full.is_file():
            continue
        try:
            text = full.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"invalid UTF-8 in {rel}: {exc.reason}")
            continue
        errors.extend(_check_markdown_links(repo_root, rel, text))
        if _is_tbd_exempt(rel):
            continue
        for line_no, stripped in _strip_fenced_and_inline_code(text.splitlines()):
            for token in _FORBIDDEN_PLACEHOLDERS:
                if token in stripped:
                    errors.append(f"forbidden placeholder {token!r} in {rel}:{line_no}")
    errors.extend(_check_requirements_toc(repo_root, rel_paths))
    return errors


def _is_unlocked_doc_path(rel_posix: str) -> bool:
    lowered = unicodedata.normalize("NFC", rel_posix).lower()
    if not lowered.startswith("docs/") or not lowered.endswith(".md"):
        return False
    if lowered.startswith("docs/要件定義/"):
        return bool(
            _HANDOFF_ALLOW_RE.match(lowered) or lowered == "docs/要件定義/todo.md"
        )
    return True


def is_docs_fast_only(repo_root: Path, base_ref: str | None) -> bool:
    """Return True only when all changed/renamed paths are unlocked docs/ files."""
    if not base_ref:
        return False
    proc = subprocess.run(
        [
            "git",
            "-c",
            "core.quotepath=false",
            "diff",
            "--name-status",
            "--find-renames",
            f"{base_ref}...HEAD",
        ],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return False
    changed: list[str] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            return False
        changed.extend(parts[1:])
    if not changed:
        return False
    return all(_is_unlocked_doc_path(path) for path in changed)


def _run_tool(cmd: Sequence[str], repo_root: Path) -> tuple[int, str]:
    proc = subprocess.run(
        list(cmd),
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    output = (proc.stdout + proc.stderr).strip()
    return proc.returncode, output


def check_python_quality(repo_root: Path) -> list[str]:
    """Run ruff lint/format, mypy --strict, and pytest with zero-skip/xfail guard."""
    targets = [d for d in ("src", "tools", "tests") if (repo_root / d).exists()]
    if not targets:
        return []
    errors: list[str] = []
    ruff_bin = shutil.which("ruff")
    mypy_bin = shutil.which("mypy")
    if ruff_bin is None or mypy_bin is None:
        return ["missing required tool(s): ruff and mypy must be installed"]

    for label, cmd in (
        ("ruff check", [ruff_bin, "check", *targets]),
        ("ruff format", [ruff_bin, "format", "--check", *targets]),
        ("mypy --strict", [mypy_bin, "--strict", *targets]),
    ):
        rc, out = _run_tool(cmd, repo_root)
        if rc != 0:
            errors.append(f"{label} failed:\n{out}")
            return errors

    rc, out = _run_tool([sys.executable, "-m", "pytest", "-q"], repo_root)
    if rc != 0:
        errors.append(f"pytest failed:\n{out}")
        return errors
    non_empty = [line.strip() for line in out.splitlines() if line.strip()]
    summary_line = non_empty[-1] if non_empty else ""
    for match in _SKIPPED_OR_XFAIL_RE.finditer(summary_line):
        if int(match.group(1)) > 0:
            errors.append(
                f"unapproved skipped/xfail detected in pytest output: {match.group(0)}"
            )
            break
    return errors


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for tools/verify.py."""
    parser = argparse.ArgumentParser(
        prog="verify.py",
        description="Single verification entrypoint for milcy_alg_v2.",
    )
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Repository root directory (defaults to parent of tools/).",
    )
    parser.add_argument(
        "--base-ref",
        default=os.environ.get("VERIFY_BASE_REF"),
        help="Git base ref for docs_fast diff detection.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run all checks even after earlier failures (disable fail-fast).",
    )
    return parser


def run_verify(
    repo_root: Path, *, base_ref: str | None = None, run_all: bool = False
) -> list[str]:
    """Execute verification checks in cost-ascending order and return error list."""
    rel_paths = list_tracked_files(repo_root)
    docs_fast = is_docs_fast_only(repo_root, base_ref)
    mode = "docs_fast" if docs_fast else "full"
    print(f"[verify] mode={mode} files={len(rel_paths)}")

    all_errors: list[str] = []

    checks: list[tuple[str, Callable[[], list[str]]]] = [
        ("text_and_paths", lambda: check_text_and_paths(repo_root, rel_paths)),
        ("secrets_hygiene", lambda: check_secrets_and_hygiene(repo_root, rel_paths)),
        ("docs_gate", lambda: check_docs_gate(repo_root, rel_paths)),
    ]
    if not docs_fast:
        checks.append(("python_quality", lambda: check_python_quality(repo_root)))

    for name, fn in checks:
        errs = fn()
        if errs:
            all_errors.extend(f"[{name}] {e}" for e in errs)
            if not run_all:
                break
        else:
            print(f"[verify] PASS {name}")
    return all_errors


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning 0 on PASS and 1 on FAIL."""
    args = build_parser().parse_args(argv)
    repo_root = (
        Path(args.repo_root).resolve()
        if args.repo_root
        else Path(__file__).resolve().parent.parent
    )
    errors = run_verify(repo_root, base_ref=args.base_ref, run_all=args.all)
    if errors:
        for err in errors:
            print(f"[verify] FAIL {err}", file=sys.stderr)
        return 1
    print("[verify] ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
