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
import tempfile
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from dataclasses import dataclass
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

_FALLBACK_SKIP_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "node_modules",
    }
)

_CRLF_ALLOWED_EXTS = frozenset({".bat", ".cmd"})

_WIN_RESERVED_NAMES = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)

_UTF16_OR_32_BOMS: tuple[bytes, ...] = (
    b"\xff\xfe\x00\x00",
    b"\x00\x00\xfe\xff",
    b"\xff\xfe",
    b"\xfe\xff",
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

_FENCE_OPEN_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_BULLET_RE = re.compile(r"^([ \t]*)(?:[-*+]|\d+\.)\s+")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)(?:\s+#+\s*)?$")
_ANCHOR_STRIP_RE = re.compile(r"[^\w\s-]", re.UNICODE)
_HTML_ID_RE = re.compile(r"""\b(?:id|name)\s*=\s*["']([^"']+)["']""")
_INLINE_CODE_RE = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_HANDOFF_ALLOW_RE = re.compile(r"^docs/要件定義/handoff_[^/]+\.md$")
_REQ_DIR_PREFIX = "docs/要件定義/"
_REQ_INDEX_REL = "docs/要件定義/main.md"
_CAL_HEADING_RE = re.compile(r"^###\s+CAL-\d+\b")
_CAL_WHAT_TBD_RE = re.compile(r"^\s*-\s+\*\*what_tbd\*\*:")
_DESELECTED_RE = re.compile(r"\b(\d+)\s+deselected\b")


@dataclass(frozen=True)
class LoadedFile:
    """Single-pass loaded repository file snapshot."""

    rel: str
    path: Path
    raw: bytes
    is_binary: bool
    utf8_text: str | None
    utf8_error: str | None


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
        if any(part in _FALLBACK_SKIP_DIRS for part in path.parts):
            continue
        if path.is_file() or path.is_symlink():
            items.append(path.relative_to(repo_root).as_posix())
    return sorted(items)


def _has_utf16_or_32_bom(raw: bytes) -> bool:
    return any(raw.startswith(bom) for bom in _UTF16_OR_32_BOMS)


def _load_files(repo_root: Path, rel_paths: Sequence[str]) -> list[LoadedFile]:
    loaded: list[LoadedFile] = []
    for rel in rel_paths:
        full = repo_root / rel
        if full.is_symlink() or not full.is_file():
            continue
        raw = full.read_bytes()
        is_bin = full.suffix.lower() in _BINARY_EXTS or (
            b"\x00" in raw and not _has_utf16_or_32_bom(raw)
        )
        utf8_text: str | None = None
        utf8_error: str | None = None
        if not is_bin:
            try:
                utf8_text = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                utf8_error = exc.reason
        loaded.append(
            LoadedFile(
                rel=rel,
                path=full,
                raw=raw,
                is_binary=is_bin,
                utf8_text=utf8_text,
                utf8_error=utf8_error,
            )
        )
    return loaded


def _check_path_portability(rel: str) -> list[str]:
    errors: list[str] = []
    if unicodedata.normalize("NFC", rel) != rel:
        errors.append(f"path not NFC normalized: {rel}")
    for part in rel.split("/"):
        if part.endswith((" ", ".")):
            errors.append(f"trailing space or dot in path segment: {rel}")
            break
        stem = part.split(".", 1)[0].lower()
        if stem in _WIN_RESERVED_NAMES:
            errors.append(f"Windows reserved path segment ({part}): {rel}")
            break
    return errors


def check_text_and_paths(
    repo_root: Path,
    rel_paths: Sequence[str],
    loaded: Sequence[LoadedFile] | None = None,
) -> list[str]:
    """Check symlinks, UTF-8 (no BOM), LF line endings, NFC, and case collisions."""
    errors: list[str] = []
    seen_lower: dict[str, str] = {}
    for rel in rel_paths:
        errors.extend(_check_path_portability(rel))
        key = rel.lower()
        if key in seen_lower and seen_lower[key] != rel:
            errors.append(f"case collision: {seen_lower[key]} vs {rel}")
        seen_lower[key] = rel
        if (repo_root / rel).is_symlink():
            errors.append(f"symlink is not allowed: {rel}")

    items = _load_files(repo_root, rel_paths) if loaded is None else loaded
    for item in items:
        if item.is_binary:
            continue
        if item.raw.startswith(b"\xef\xbb\xbf"):
            errors.append(f"UTF-8 BOM found: {item.rel}")
        allow_crlf = item.path.suffix.lower() in _CRLF_ALLOWED_EXTS
        raw_no_crlf = item.raw.replace(b"\r\n", b"") if allow_crlf else item.raw
        if b"\r\n" in raw_no_crlf or b"\r" in raw_no_crlf:
            errors.append(f"non-LF line ending found: {item.rel}")
        if item.utf8_error is not None:
            errors.append(f"invalid UTF-8 in {item.rel}: {item.utf8_error}")
    return errors


def check_secrets_and_hygiene(
    repo_root: Path,
    rel_paths: Sequence[str],
    loaded: Sequence[LoadedFile] | None = None,
) -> list[str]:
    """Scan tracked non-binary-extension files for leaked secrets or absolute paths."""
    errors: list[str] = []
    items = _load_files(repo_root, rel_paths) if loaded is None else loaded
    for item in items:
        if item.path.suffix.lower() in _BINARY_EXTS:
            continue
        text = (
            item.utf8_text
            if item.utf8_text is not None and "\x00" not in item.utf8_text
            else item.raw.replace(b"\x00", b"").decode("utf-8", errors="replace")
        )
        for name, pattern in _SECRET_PATTERNS:
            if pattern.search(text):
                errors.append(f"secret pattern ({name}) matched in {item.rel}")
        for name, pattern in _ABS_PATH_PATTERNS:
            if pattern.search(text):
                errors.append(f"absolute path ({name}) matched in {item.rel}")
    return errors


def _strip_fenced_and_inline_code(lines: Sequence[str]) -> list[tuple[int, str]]:
    cleaned: list[tuple[int, str]] = []
    fence_char = ""
    fence_len = 0
    for idx, line in enumerate(lines, start=1):
        if fence_char:
            stripped = line.lstrip()
            if (
                stripped.startswith(fence_char * fence_len)
                and not stripped.lstrip(fence_char).strip()
            ):
                fence_char = ""
                fence_len = 0
            continue
        match = _FENCE_OPEN_RE.match(line)
        if match:
            token = match.group(1)
            rest = line[match.end() :]
            if token[0] != "`" or "`" not in rest:
                fence_char = token[0]
                fence_len = len(token)
                continue
        cleaned.append((idx, _INLINE_CODE_RE.sub("", line)))
    return cleaned


def _is_escaped(line: str, pos: int) -> bool:
    backslashes = 0
    idx = pos - 1
    while idx >= 0 and line[idx] == "\\":
        backslashes += 1
        idx -= 1
    return backslashes % 2 == 1


def _is_image_link(line: str, close_bracket: int) -> bool:
    depth = 0
    pos = close_bracket - 1
    while pos >= 0:
        if not _is_escaped(line, pos):
            ch = line[pos]
            if ch == "]":
                depth += 1
            elif ch == "[":
                if depth == 0:
                    return (
                        pos > 0
                        and line[pos - 1] == "!"
                        and not _is_escaped(line, pos - 1)
                    )
                depth -= 1
        pos -= 1
    return False


def _extract_markdown_targets(line: str, *, include_images: bool = True) -> list[str]:
    targets: list[str] = []
    idx = 0
    n = len(line)
    while idx < n:
        bracket = line.find("](", idx)
        if bracket == -1:
            break
        is_image = not include_images and _is_image_link(line, bracket)
        start = bracket + 2
        if start < n and line[start] == "<":
            close = line.find(">", start + 1)
            if close != -1:
                paren_close = line.find(")", close + 1)
                if paren_close != -1:
                    if not is_image:
                        targets.append(line[start + 1 : close])
                    idx = paren_close + 1
                    continue
        depth = 1
        pos = start
        while pos < n and depth > 0:
            ch = line[pos]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            pos += 1
        if depth == 0:
            raw_target = line[start : pos - 1].strip()
            if raw_target and not is_image:
                targets.append(raw_target.split(None, 1)[0])
        idx = pos
    return targets


def _extract_heading_anchors(stripped_lines: Sequence[tuple[int, str]]) -> set[str]:
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    for _, line in stripped_lines:
        for html_id in _HTML_ID_RE.findall(line):
            anchors.add(unicodedata.normalize("NFC", html_id.strip().lower()))
        match = _HEADING_RE.match(line)
        if not match:
            continue
        raw = unicodedata.normalize("NFC", match.group(1).strip().lower())
        slug = re.sub(r"\s+", "-", _ANCHOR_STRIP_RE.sub("", raw))
        if not slug:
            continue
        seen = counts.get(slug, 0)
        counts[slug] = seen + 1
        anchors.add(slug if seen == 0 else f"{slug}-{seen}")
    return anchors


def _check_bullet_depth(
    rel: str, stripped_lines: Sequence[tuple[int, str]]
) -> list[str]:
    errors: list[str] = []
    for line_no, stripped in stripped_lines:
        match = _BULLET_RE.match(stripped)
        if match and len(match.group(1).expandtabs(4)) >= 4:
            errors.append(f"markdown bullet exceeds max 2 levels in {rel}:{line_no}")
    return errors


def _validate_single_link(
    repo_root: Path,
    repo_root_resolved: Path,
    rel: str,
    line_no: int,
    target: str,
    tracked_files: set[str],
    tracked_dirs: set[str],
    anchor_index: dict[str, set[str]],
) -> str | None:
    if not target or target.startswith(
        ("http://", "https://", "mailto:", "tel:", "data:")
    ):
        return None
    base_part, _, raw_frag = target.partition("#")
    path_part = urllib.parse.unquote(base_part.split("?", 1)[0])
    fragment = unicodedata.normalize("NFC", urllib.parse.unquote(raw_frag)).lower()
    if not path_part:
        return (
            f"broken anchor link in {rel}:{line_no} -> {target}"
            if fragment and fragment not in anchor_index.get(rel, set())
            else None
        )
    if path_part.startswith("/"):
        return f"absolute markdown link in {rel}:{line_no} -> {target}"
    parent_posix = posixpath.dirname(rel)
    joined = posixpath.join(parent_posix, path_part) if parent_posix else path_part
    norm_rel = posixpath.normpath(joined)
    resolved = ((repo_root / rel).parent / path_part).resolve()
    err: str | None = None
    if (
        norm_rel == ".."
        or norm_rel.startswith("../")
        or not resolved.is_relative_to(repo_root_resolved)
    ):
        err = f"markdown link escapes repo root in {rel}:{line_no} -> {target}"
    elif not resolved.exists():
        err = f"broken relative link in {rel}:{line_no} -> {target}"
    elif norm_rel not in tracked_files and norm_rel not in tracked_dirs:
        err = f"relative link case/NFC/tracked mismatch in {rel}:{line_no} -> {target}"
    elif (
        fragment and norm_rel in anchor_index and fragment not in anchor_index[norm_rel]
    ):
        err = f"broken anchor link in {rel}:{line_no} -> {target}"
    return err


def _check_markdown_links(
    repo_root: Path,
    rel: str,
    stripped_lines: Sequence[tuple[int, str]],
    tracked_files: set[str],
    tracked_dirs: set[str],
    anchor_index: dict[str, set[str]],
) -> list[str]:
    errors: list[str] = []
    repo_root_resolved = repo_root.resolve()
    for line_no, stripped in stripped_lines:
        for target in _extract_markdown_targets(stripped):
            err = _validate_single_link(
                repo_root,
                repo_root_resolved,
                rel,
                line_no,
                target,
                tracked_files,
                tracked_dirs,
                anchor_index,
            )
            if err is not None:
                errors.append(err)
    return errors


def _check_placeholders_in_doc(
    rel: str, stripped_lines: Sequence[tuple[int, str]]
) -> list[str]:
    norm = unicodedata.normalize("NFC", rel)
    if _HANDOFF_ALLOW_RE.match(norm):
        return []
    is_cal_doc = norm == "docs/要件定義/calibration_parameters.md"
    in_cal_section = False
    errors: list[str] = []
    for line_no, stripped in stripped_lines:
        if is_cal_doc:
            if _CAL_HEADING_RE.match(stripped):
                in_cal_section = True
            elif stripped.startswith("#"):
                in_cal_section = False
        allow_tbd_only = (
            is_cal_doc and in_cal_section and bool(_CAL_WHAT_TBD_RE.match(stripped))
        )
        for token in _FORBIDDEN_PLACEHOLDERS:
            if allow_tbd_only and token == "[TBD]":
                continue
            if token in stripped:
                errors.append(f"forbidden placeholder {token!r} in {rel}:{line_no}")
    return errors


def _resolve_repo_relative_posix(doc_rel: str, path_part: str) -> str | None:
    if path_part.startswith("/") or "\\" in path_part:
        return None
    base_dir = posixpath.dirname(doc_rel)
    joined = posixpath.normpath(posixpath.join(base_dir, path_part))
    if joined in ("", ".") or joined == ".." or joined.startswith("../"):
        return None
    return joined


def _extract_linked_rel_paths(
    doc_rel: str, stripped_lines: Sequence[tuple[int, str]]
) -> set[str]:
    linked: set[str] = set()
    for _, stripped in stripped_lines:
        for target in _extract_markdown_targets(stripped, include_images=False):
            if not target or target.startswith(
                ("http://", "https://", "mailto:", "tel:", "data:", "#")
            ):
                continue
            base_part = target.partition("#")[0]
            path_part = urllib.parse.unquote(base_part.split("?", 1)[0])
            if not path_part:
                continue
            rel_target = _resolve_repo_relative_posix(doc_rel, path_part)
            if rel_target is not None:
                linked.add(unicodedata.normalize("NFC", rel_target))
    return linked


def _check_requirements_toc(
    repo_root: Path,
    rel_paths: Sequence[str],
    parsed_index: dict[str, list[tuple[int, str]]],
) -> list[str]:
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

    stripped_index = parsed_index.get(_REQ_INDEX_REL)
    if stripped_index is None:
        return [f"failed to parse required TOC index: {_REQ_INDEX_REL}"]

    linked_targets = _extract_linked_rel_paths(_REQ_INDEX_REL, stripped_index)
    return [
        f"missing TOC entry in {_REQ_INDEX_REL} for: {rel}"
        for rel in sorted(req_md_files)
        if rel != _REQ_INDEX_REL and rel not in linked_targets
    ]


def check_docs_gate(
    repo_root: Path,
    rel_paths: Sequence[str],
    loaded: Sequence[LoadedFile] | None = None,
) -> list[str]:
    """Validate Markdown links, anchors, bullet depth, placeholders, and req TOC."""
    errors: list[str] = []
    items = _load_files(repo_root, rel_paths) if loaded is None else loaded
    tracked_files = set(rel_paths)
    tracked_dirs: set[str] = {"."}
    for rel in rel_paths:
        cur = posixpath.dirname(rel)
        while cur and cur not in tracked_dirs:
            tracked_dirs.add(cur)
            cur = posixpath.dirname(cur)

    parsed_docs: list[tuple[str, list[tuple[int, str]]]] = []
    anchor_index: dict[str, set[str]] = {}
    for item in items:
        if not item.rel.lower().endswith(".md") or item.is_binary:
            continue
        if item.utf8_text is None:
            errors.append(f"cannot parse non-UTF-8 markdown: {item.rel}")
            continue
        stripped_lines = _strip_fenced_and_inline_code(item.utf8_text.splitlines())
        parsed_docs.append((item.rel, stripped_lines))
        anchor_index[item.rel] = _extract_heading_anchors(stripped_lines)

    for rel, stripped_lines in parsed_docs:
        errors.extend(
            _check_markdown_links(
                repo_root,
                rel,
                stripped_lines,
                tracked_files,
                tracked_dirs,
                anchor_index,
            )
        )
        errors.extend(_check_bullet_depth(rel, stripped_lines))
        errors.extend(_check_placeholders_in_doc(rel, stripped_lines))
    parsed_index = {
        unicodedata.normalize("NFC", rel): lines for rel, lines in parsed_docs
    }
    errors.extend(_check_requirements_toc(repo_root, rel_paths, parsed_index))
    return errors


def _is_unlocked_doc_path(rel_posix: str) -> bool:
    norm = unicodedata.normalize("NFC", rel_posix).replace("\\", "/")
    lowered = norm.lower()
    parts = lowered.split("/")
    if not lowered.startswith("docs/") or not lowered.endswith(".md"):
        return False
    if "holdout_final" in parts:
        return False
    if parts[-1] in ("physics_invariants.json", "gate_tuning_provisional.json"):
        return False
    if lowered.startswith("docs/要件定義/"):
        return bool(
            _HANDOFF_ALLOW_RE.match(lowered) or lowered == "docs/要件定義/todo.md"
        )
    return True


def _parse_nul_name_status(stdout_bytes: bytes) -> list[str] | None:
    try:
        tokens = stdout_bytes.decode("utf-8", errors="strict").split("\x00")
    except UnicodeDecodeError:
        return None
    if tokens and tokens[-1] == "":
        tokens.pop()
    changed: list[str] = []
    idx = 0
    while idx < len(tokens):
        status = tokens[idx]
        idx += 1
        if not status:
            return None
        is_pair = status[0] in ("R", "C")
        needed = 2 if is_pair else 1
        if idx + needed > len(tokens):
            return None
        changed.extend(tokens[idx : idx + needed])
        idx += needed
    return changed


def is_docs_fast_only(repo_root: Path, base_ref: str | None) -> bool:
    """Return True only when working tree is clean and diff is unlocked docs/ only."""
    if not base_ref or base_ref.startswith("-"):
        return False
    status_proc = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if status_proc.returncode != 0 or status_proc.stdout.strip():
        return False

    proc = subprocess.run(
        [
            "git",
            "-c",
            "core.quotepath=false",
            "diff",
            "-z",
            "--name-status",
            "--find-renames",
            "--find-copies",
            f"{base_ref}...HEAD",
            "--",
        ],
        cwd=repo_root,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return False
    changed = _parse_nul_name_status(proc.stdout)
    if not changed:
        return False
    return all(_is_unlocked_doc_path(path) for path in changed)


def _resolve_tool(name: str) -> str | None:
    exe_dir = Path(sys.executable).resolve().parent
    for suffix in ("", ".exe"):
        candidate = exe_dir / f"{name}{suffix}"
        if candidate.is_file():
            return str(candidate)
    return shutil.which(name)


def _run_tool(cmd: Sequence[str], repo_root: Path) -> tuple[int, str]:
    proc = subprocess.run(
        list(cmd),
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    output = (proc.stdout + proc.stderr).strip()
    return proc.returncode, output


def _inspect_junit_xml(xml_path: Path) -> list[str]:
    if not xml_path.is_file():
        return ["pytest did not produce junitxml report"]
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
        suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
        total_tests = sum(int(s.attrib.get("tests", "0")) for s in suites)
        total_skipped = sum(int(s.attrib.get("skipped", "0")) for s in suites)
        total_failures = sum(int(s.attrib.get("failures", "0")) for s in suites)
        total_errors = sum(int(s.attrib.get("errors", "0")) for s in suites)
    except (ET.ParseError, ValueError) as exc:
        return [f"invalid pytest JUnit XML: {exc}"]
    if total_tests < 1:
        return ["pytest collected 0 tests"]
    if total_skipped > 0:
        return [
            f"unapproved skipped/xfail detected in pytest ({total_skipped} skipped)"
        ]
    if total_failures > 0 or total_errors > 0:
        return [f"pytest reported failures={total_failures}, errors={total_errors}"]
    return []


def _run_pytest_with_junit(repo_root: Path) -> list[str]:
    """Run pytest with xfail_strict and JUnit XML skip/count verification."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        junit_path = Path(tmp_dir) / "junit.xml"
        rc, out = _run_tool(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-o",
                "xfail_strict=true",
                f"--junitxml={junit_path}",
            ],
            repo_root,
        )
        if rc != 0:
            return [f"pytest failed:\n{out}"]
        junit_errors = _inspect_junit_xml(junit_path)
        if junit_errors:
            return junit_errors
        last_line = next(
            (line for line in reversed(out.splitlines()) if line.strip()), ""
        )
        if _DESELECTED_RE.search(last_line):
            return [f"unapproved deselected tests detected: {last_line}"]
    return []


def check_python_quality(repo_root: Path) -> list[str]:
    """Run ruff lint/format, mypy --strict, and pytest with structured JUnit guard."""
    targets = [d for d in ("src", "tools", "tests") if (repo_root / d).exists()]
    if not targets:
        return []
    ruff_bin = _resolve_tool("ruff")
    mypy_bin = _resolve_tool("mypy")
    if ruff_bin is None or mypy_bin is None:
        return ["missing required tool(s): ruff and mypy must be installed"]

    for label, cmd in (
        ("ruff check", [ruff_bin, "check", *targets]),
        ("ruff format", [ruff_bin, "format", "--check", *targets]),
        ("mypy --strict", [mypy_bin, "--strict", *targets]),
    ):
        rc, out = _run_tool(cmd, repo_root)
        if rc != 0:
            return [f"{label} failed:\n{out}"]

    return _run_pytest_with_junit(repo_root)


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
    loaded = _load_files(repo_root, rel_paths)
    docs_fast = is_docs_fast_only(repo_root, base_ref)
    mode = "docs_fast" if docs_fast else "full"
    print(f"[verify] mode={mode} files={len(rel_paths)}")

    all_errors: list[str] = []
    checks: list[tuple[str, Callable[[], list[str]]]] = [
        ("text_and_paths", lambda: check_text_and_paths(repo_root, rel_paths, loaded)),
        (
            "secrets_hygiene",
            lambda: check_secrets_and_hygiene(repo_root, rel_paths, loaded),
        ),
        ("docs_gate", lambda: check_docs_gate(repo_root, rel_paths, loaded)),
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
