#!/usr/bin/env python3
"""Gate A static & hygiene verification suite (REQ-OPS-006/007, REQ-SCP-004/007).

Checks:
1. LF-only line endings (excluding strictly read-only AGENTS.md and binary assets).
2. Case-insensitive relative path collisions across the repository.
3. Forbidden serialization AST scan (pickle, _pickle, dill, marshal, shelve —
   both static imports and literal dynamic imports via importlib/__import__ —
   plus allow_pickle=True) across src/ and scripts/.
4. 4-layer unidirectional import graph enforcement:
   - L2 (src/milcy/) must not import L3 (milcy_tools) or L4 (scripts/tests).
   - L3 (src/milcy_tools/) must not import L4 (scripts/tests).
5. Secret pattern scan across non-test files (never prints matched secret values;
   no inline bypass comments allowed in production code).
6. SPDX allowlist and MPL-2.0 manual exception ledger validation.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

FORBIDDEN_SERIALIZATION_MODULES = frozenset(
    {"pickle", "_pickle", "dill", "marshal", "shelve"}
)

TEXT_EXTENSIONS = frozenset(
    {
        ".py",
        ".md",
        ".json",
        ".yml",
        ".yaml",
        ".toml",
        ".sh",
        ".txt",
        ".tsv",
        ".csv",
        ".cmake",
        ".h",
        ".hpp",
        ".c",
        ".cpp",
        ".cu",
        ".cuh",
    }
)
TEXT_FILENAMES = frozenset(
    {".gitattributes", ".gitignore", "Dockerfile", "CMakeLists.txt"}
)
SKIP_DIRS = frozenset(
    {
        ".git",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "__pycache__",
        ".venv",
        "venv",
        "build",
        "dist",
        "DATA_ROOT",
        "RUNTIME_ROOT",
    }
)

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private_key_pem", re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")),
    (
        "github_pat",
        re.compile(r"\b(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,})\b"),
    ),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    (
        "webhook_url_literal",
        re.compile(
            r"https://(?:discord\.com/api/webhooks|hooks\.slack\.com/services)/\S+"
        ),
    ),
]


def _iter_repo_files(repo_root: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(repo_root.rglob("*")):
        rel_parts = path.relative_to(repo_root).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        if path.is_file():
            files.append(path)
    return files


def check_lf_line_endings(repo_root: Path) -> list[str]:
    """Fail if any text file (except read-only AGENTS.md) contains CR bytes."""
    errors: list[str] = []
    for path in _iter_repo_files(repo_root):
        rel = path.relative_to(repo_root).as_posix()
        if rel == "AGENTS.md":
            continue
        is_text = (
            path.suffix.lower() in TEXT_EXTENSIONS
            or path.name in TEXT_FILENAMES
            or path.name.endswith(".Dockerfile")
        )
        if not is_text:
            continue
        raw = path.read_bytes()
        if b"\r" in raw:
            errors.append(f"LF violation (CR byte found): {rel}")
    return errors


def check_repo_case_collisions(repo_root: Path) -> list[str]:
    """Detect case-insensitive path collisions across repository files."""
    seen: dict[str, str] = {}
    errors: list[str] = []
    for path in _iter_repo_files(repo_root):
        rel = path.relative_to(repo_root).as_posix()
        folded = rel.casefold()
        existing = seen.get(folded)
        if existing is not None and existing != rel:
            errors.append(f"Case-insensitive path collision: {existing!r} vs {rel!r}")
        else:
            seen[folded] = rel
    return errors


def _extract_dynamic_import_target(node: ast.Call) -> str | None:
    func = node.func
    is_dyn = (
        (isinstance(func, ast.Name) and func.id == "__import__")
        or (
            isinstance(func, ast.Attribute)
            and func.attr in {"import_module", "__import__"}
        )
    )
    if not is_dyn or not node.args:
        return None
    arg0 = node.args[0]
    if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
        return arg0.value.split(".", 1)[0]
    return None


def check_python_ast_guards(repo_root: Path) -> list[str]:
    """Enforce forbidden serialization ban and 4-layer unidirectional import graph."""
    errors: list[str] = []
    scan_roots = [repo_root / "src", repo_root / "scripts"]
    for scan_root in scan_roots:
        if not scan_root.exists():
            continue
        for py_file in sorted(scan_root.rglob("*.py")):
            rel = py_file.relative_to(repo_root).as_posix()
            try:
                source = py_file.read_text(encoding="utf-8")
                tree = ast.parse(source, filename=rel)
            except (UnicodeDecodeError, SyntaxError) as exc:
                errors.append(f"Python parse/decode error in {rel}: {exc}")
                continue

            is_l2 = rel.startswith("src/milcy/")
            is_l3 = rel.startswith("src/milcy_tools/")

            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".", 1)[0]
                        if top in FORBIDDEN_SERIALIZATION_MODULES:
                            errors.append(
                                f"Forbidden serialization import {alias.name!r} "
                                f"in {rel}:{node.lineno}"
                            )
                        if is_l2 and top in {"milcy_tools", "scripts", "tests"}:
                            errors.append(
                                f"Layer violation (L2 -> {top}) in {rel}:{node.lineno}"
                            )
                        if is_l3 and top in {"scripts", "tests"}:
                            errors.append(
                                f"Layer violation (L3 -> {top}) in {rel}:{node.lineno}"
                            )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".", 1)[0]
                    if top in FORBIDDEN_SERIALIZATION_MODULES:
                        errors.append(
                            f"Forbidden serialization import from {node.module!r} "
                            f"in {rel}:{node.lineno}"
                        )
                    if is_l2 and top in {"milcy_tools", "scripts", "tests"}:
                        errors.append(
                            f"Layer violation (L2 -> {top}) in {rel}:{node.lineno}"
                        )
                    if is_l3 and top in {"scripts", "tests"}:
                        errors.append(
                            f"Layer violation (L3 -> {top}) in {rel}:{node.lineno}"
                        )
                elif isinstance(node, ast.Call):
                    dyn_top = _extract_dynamic_import_target(node)
                    if dyn_top in FORBIDDEN_SERIALIZATION_MODULES:
                        errors.append(
                            f"Forbidden dynamic serialization import {dyn_top!r} "
                            f"in {rel}:{node.lineno}"
                        )
                    for kw in node.keywords:
                        if (
                            kw.arg == "allow_pickle"
                            and isinstance(kw.value, ast.Constant)
                            and kw.value.value is True
                        ):
                            errors.append(
                                f"Forbidden allow_pickle=True in {rel}:{node.lineno}"
                            )
    return errors


def check_secret_patterns(repo_root: Path) -> list[str]:
    """Scan non-test text files for accidental secret/credential literals."""
    errors: list[str] = []
    for path in _iter_repo_files(repo_root):
        rel = path.relative_to(repo_root).as_posix()
        if rel.startswith("tests/") or rel == "AGENTS.md":
            continue
        is_text = (
            path.suffix.lower() in TEXT_EXTENSIONS
            or path.name in TEXT_FILENAMES
            or path.name.endswith(".Dockerfile")
        )
        if not is_text:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for line_no, line in enumerate(text.splitlines(), start=1):
            for name, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    # Never print matched secret value to logs
                    errors.append(f"Potential secret ({name}) in {rel}:{line_no}")
    return errors


def check_spdx_ledger(repo_root: Path) -> list[str]:
    """Validate SPDX allowlist and MPL-2.0 manual exception ledger structure."""
    errors: list[str] = []
    ledger_path = repo_root / "config" / "spdx_exception_ledger.json"
    if not ledger_path.is_file():
        return [f"Missing SPDX exception ledger: {ledger_path.as_posix()}"]
    try:
        data = json.loads(ledger_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"Invalid JSON in SPDX exception ledger: {exc}"]

    if data.get("schema_version") != "1.0":
        errors.append("SPDX ledger schema_version must be '1.0'")
    allowlist = data.get("permissive_spdx_allowlist")
    if not isinstance(allowlist, list) or "MIT" not in allowlist:
        errors.append("SPDX ledger permissive_spdx_allowlist missing or malformed")
    exceptions = data.get("manual_exceptions")
    if not isinstance(exceptions, list):
        errors.append("SPDX ledger manual_exceptions must be a list")
    else:
        eigen_ok = False
        for entry in exceptions:
            if not isinstance(entry, dict):
                errors.append("SPDX manual_exceptions entry must be an object")
                continue
            req = {"package", "spdx_id", "approved_at_utc", "conditions", "rationale"}
            missing = sorted(req - set(entry.keys()))
            if missing:
                errors.append(f"SPDX manual_exceptions missing keys: {missing}")
                continue
            if entry["package"] == "Eigen" and entry["spdx_id"] == "MPL-2.0":
                cond_text = " ".join(str(c) for c in entry["conditions"])
                if "-DEIGEN_MPL2_ONLY" in cond_text:
                    eigen_ok = True
        if not eigen_ok:
            errors.append(
                "SPDX ledger must include Eigen (MPL-2.0) with -DEIGEN_MPL2_ONLY"
            )
    return errors


def run_all_checks(repo_root: Path) -> list[str]:
    """Run all Gate A checks and return a list of failure messages."""
    errors: list[str] = []
    errors.extend(check_lf_line_endings(repo_root))
    errors.extend(check_repo_case_collisions(repo_root))
    errors.extend(check_python_ast_guards(repo_root))
    errors.extend(check_secret_patterns(repo_root))
    errors.extend(check_spdx_ledger(repo_root))
    return errors


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    errors = run_all_checks(repo_root)
    if errors:
        for err in errors:
            print(f"[GATE-A FAIL] {err}", file=sys.stderr)
        return 1
    print("[GATE-A PASS] All static, hygiene, AST, layer, secret, and SPDX checks OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
