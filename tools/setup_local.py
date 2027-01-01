# ローカル開発環境の初期設定（Git改行/パス規約・可搬データ4領域）と診断を行うCLI。
# REQ-DAT-001/OPS-008に従いリポジトリ外・クラウド同期外の配置を検証する。

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

DATA_ZONES: tuple[str, ...] = (
    "provisional",
    "smoke_only",
    "calibrated_fit",
    "holdout_final",
)
MAX_ROOT_UTF16_UNITS = 80
GIT_TIMEOUT_SECONDS = 15
CLOUD_SYNC_EXACT: frozenset[str] = frozenset(
    {
        "onedrive",
        "dropbox",
        "google drive",
        "googledrive",
        "googledrivefs",
        "icloud",
        "icloud drive",
        "mobile documents",
        "box sync",
        "box drive",
        "nextcloud",
        "owncloud",
        "pcloud",
        "syncthing",
        "mega",
        "my drive",
        "マイ ドライブ",
    }
)
CLOUD_SYNC_PREFIXES: tuple[str, ...] = (
    "onedrive",
    "dropbox",
    "google drive",
    "icloud drive",
    "box sync",
    "box drive",
)
CLOUD_SYNC_ENV_VARS: tuple[str, ...] = (
    "OneDrive",
    "OneDriveConsumer",
    "OneDriveCommercial",
)
REQUIRED_GIT_CONFIG: tuple[tuple[str, str], ...] = (
    ("core.autocrlf", "false"),
    ("core.quotepath", "false"),
)
WINDOWS_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:[\\/]")
UNC_PREFIX_RE = re.compile(r"^[\\/]{2}")
FORBIDDEN_WIN_CHARS_RE = re.compile(r'[<>"|?*]')

StatusKind = Literal["ok", "warn", "fail"]


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: StatusKind
    detail: str


def _is_junction(path: Path) -> bool:
    fn = getattr(os.path, "isjunction", None)
    if fn is None:
        return False
    try:
        return bool(fn(path))
    except OSError:
        return False


def _utf16_code_units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _has_forbidden_control_or_bidi(text: str) -> bool:
    for ch in text:
        code = ord(ch)
        if code < 0x20 or 0x7F <= code <= 0x9F:
            return True
        if unicodedata.category(ch) == "Cf":
            return True
    return False


def _check_raw_path_syntax(raw_path: str) -> str | None:
    if not raw_path or not raw_path.strip():
        return "data_root is empty"
    if raw_path != raw_path.strip():
        return "data_root must not have leading or trailing whitespace"
    if _has_forbidden_control_or_bidi(raw_path):
        return "data_root contains control or invisible format characters"
    if UNC_PREFIX_RE.match(raw_path):
        return "UNC or device paths are forbidden by REQ-DAT-001"
    if FORBIDDEN_WIN_CHARS_RE.search(raw_path):
        return "data_root contains OS-forbidden path characters"
    return _check_segments_and_colons(raw_path)


def _check_segments_and_colons(raw_path: str) -> str | None:
    has_drive = bool(WINDOWS_DRIVE_PREFIX_RE.match(raw_path))
    rest = raw_path[2:] if has_drive else raw_path
    if ":" in rest:
        return "alternate data stream or non-drive colon is forbidden"
    segments = [seg for seg in re.split(r"[\\/]+", rest) if seg]
    if ".." in segments:
        return "parent traversal ('..') is forbidden by REQ-DAT-001"
    return None


def _check_no_links_before_resolve(abs_path: Path) -> str | None:
    chain = [*reversed(abs_path.parents), abs_path]
    for node in chain:
        try:
            is_link = node.is_symlink() or _is_junction(node)
        except OSError as exc:
            return f"failed to inspect path component {node}: {exc}"
        if is_link:
            return f"symlink or junction detected before resolve: {node}"
    return None


def _check_cloud_sync_path(resolved_path: Path) -> str | None:
    for part in resolved_path.parts:
        low = part.lower().strip().rstrip(" .")
        if low in CLOUD_SYNC_EXACT or any(
            low.startswith(prefix) for prefix in CLOUD_SYNC_PREFIXES
        ):
            return f"cloud-sync directory {part!r} is forbidden by REQ-DAT-001"
    for env_key in CLOUD_SYNC_ENV_VARS:
        env_val = os.environ.get(env_key)
        if not env_val:
            continue
        try:
            env_root = Path(env_val).resolve(strict=False)
        except OSError:
            continue
        if resolved_path.is_relative_to(env_root):
            return f"path is inside {env_key} cloud-sync root ({env_root})"
    return None


def _check_repo_containment(resolved_data: Path, resolved_repo: Path) -> str | None:
    if resolved_data.is_relative_to(resolved_repo):
        return "data_root must be outside the repository directory"
    if resolved_repo.is_relative_to(resolved_data):
        return "data_root must not be an ancestor of the repository directory"
    return None


def validate_data_root(
    raw_path: str,
    repo_root: Path,
) -> tuple[Path | None, list[str], list[str]]:
    warnings: list[str] = []
    syntax_err = _check_raw_path_syntax(raw_path)
    if syntax_err is not None:
        return None, [syntax_err], warnings

    expanded_str = os.path.expanduser(raw_path)
    expanded_err = _check_raw_path_syntax(expanded_str)
    if expanded_err is not None:
        return None, [f"expanded path invalid: {expanded_err}"], warnings

    candidate = Path(expanded_str)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate

    link_err = _check_no_links_before_resolve(candidate)
    if link_err is not None:
        return None, [link_err], warnings

    return _validate_resolved_data_root(candidate, repo_root, warnings)


def _validate_resolved_data_root(
    candidate: Path,
    repo_root: Path,
    warnings: list[str],
) -> tuple[Path | None, list[str], list[str]]:
    errors: list[str] = []
    try:
        resolved_data = candidate.resolve(strict=False)
        resolved_repo = repo_root.resolve(strict=True)
    except OSError as exc:
        return None, [f"failed to resolve path: {exc}"], warnings

    repo_err = _check_repo_containment(resolved_data, resolved_repo)
    if repo_err is not None:
        errors.append(repo_err)

    cloud_err = _check_cloud_sync_path(resolved_data)
    if cloud_err is not None:
        errors.append(cloud_err)

    if resolved_data.exists() and not resolved_data.is_dir():
        errors.append("data_root exists and is not a directory")

    units = _utf16_code_units(str(resolved_data))
    if units > MAX_ROOT_UTF16_UNITS:
        warnings.append(
            f"data_root length is {units} UTF-16 code units "
            f"(recommended <= {MAX_ROOT_UTF16_UNITS} per REQ-DAT-001)"
        )

    if errors:
        return None, errors, warnings
    return resolved_data, errors, warnings


def _prevalidate_zones(resolved: Path) -> list[CheckResult]:
    failures: list[CheckResult] = []
    for zone in DATA_ZONES:
        zone_path = resolved / zone
        if zone_path.is_symlink() or _is_junction(zone_path):
            failures.append(
                CheckResult(f"zone:{zone}", "fail", f"symlink/junction: {zone_path}")
            )
        elif zone_path.exists() and not zone_path.is_dir():
            failures.append(
                CheckResult(f"zone:{zone}", "fail", f"not a directory: {zone_path}")
            )
    return failures


def init_data_root(raw_path: str, repo_root: Path) -> tuple[list[CheckResult], int]:
    resolved, errors, warnings = validate_data_root(raw_path, repo_root)
    results: list[CheckResult] = []
    if errors or resolved is None:
        return [CheckResult("data_root", "fail", err) for err in errors], 1

    for warn in warnings:
        results.append(CheckResult("data_root_length", "warn", warn))

    zone_failures = _prevalidate_zones(resolved)
    if zone_failures:
        results.extend(zone_failures)
        return results, 1

    try:
        resolved.mkdir(parents=True, exist_ok=True)
        for zone in DATA_ZONES:
            zone_path = resolved / zone
            zone_path.mkdir(exist_ok=True)
            results.append(CheckResult(f"zone:{zone}", "ok", str(zone_path)))
    except OSError as exc:
        results.append(CheckResult("data_root", "fail", f"mkdir failed: {exc}"))
        return results, 1

    return results, 0


def _run_git(repo_root: Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    cmd = ["git", *args]
    try:
        return subprocess.run(
            cmd,
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            cmd, 127, stdout="", stderr="git executable not found"
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            cmd,
            124,
            stdout="",
            stderr=f"git command timed out after {GIT_TIMEOUT_SECONDS}s",
        )
    except OSError as exc:
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr=str(exc))


def apply_git_config(repo_root: Path) -> tuple[list[CheckResult], int]:
    results: list[CheckResult] = []
    for key, value in REQUIRED_GIT_CONFIG:
        proc = _run_git(repo_root, ["config", "--local", key, value])
        if proc.returncode != 0:
            detail = proc.stderr.strip() or f"git config failed (rc={proc.returncode})"
            results.append(CheckResult(f"git:{key}", "fail", detail))
            return results, 1
        results.append(CheckResult(f"git:{key}", "ok", f"set to {value}"))
    return results, 0


def _python_version_tuple() -> tuple[int, int, int]:
    ver = sys.version_info
    return (ver.major, ver.minor, ver.micro)


def _check_python_version() -> CheckResult:
    major, minor, micro = _python_version_tuple()
    ver_str = f"{major}.{minor}.{micro}"
    if (major, minor) == (3, 12):
        return CheckResult("python", "ok", ver_str)
    return CheckResult("python", "fail", f"{ver_str} (requires >=3.12,<3.13)")


def _check_git_settings(repo_root: Path) -> list[CheckResult]:
    if shutil.which("git") is None:
        return [CheckResult("git", "fail", "git executable not found")]

    inside = _run_git(repo_root, ["rev-parse", "--is-inside-work-tree"])
    if inside.returncode != 0 or inside.stdout.strip().lower() != "true":
        detail = inside.stderr.strip() or f"not a git repository: {repo_root}"
        return [CheckResult("git", "fail", detail)]

    results: list[CheckResult] = []
    for key, expected in REQUIRED_GIT_CONFIG:
        proc = _run_git(repo_root, ["config", "--local", "--get", key])
        actual = proc.stdout.strip().lower()
        if proc.returncode == 0 and actual == expected:
            results.append(CheckResult(f"git:{key}", "ok", actual))
        else:
            found = actual if actual else "<unset>"
            results.append(
                CheckResult(
                    f"git:{key}",
                    "fail",
                    f"expected {expected!r}, found {found} (run --apply-git-config)",
                )
            )

    wt_proc = _run_git(repo_root, ["worktree", "list", "--porcelain"])
    if wt_proc.returncode == 0:
        results.append(CheckResult("git:worktree", "ok", "available"))
    else:
        results.append(CheckResult("git:worktree", "fail", wt_proc.stderr.strip()))
    return results


def _check_optional_tools() -> list[CheckResult]:
    results: list[CheckResult] = []
    for tool in ("uv", "ruff", "mypy", "pytest"):
        found = shutil.which(tool)
        if found:
            results.append(CheckResult(f"tool:{tool}", "ok", found))
        else:
            hint = (
                "install uv (https://docs.astral.sh/uv/)"
                if tool == "uv"
                else "not on PATH (install or invoke verify.py via uv run)"
            )
            results.append(CheckResult(f"tool:{tool}", "warn", hint))
    return results


def _check_data_root_doctor(
    raw_path: str | None,
    repo_root: Path,
    require_data_root: bool,
) -> list[CheckResult]:
    if raw_path is None:
        status: StatusKind = "fail" if require_data_root else "warn"
        return [
            CheckResult(
                "data_root",
                status,
                "MILCY_DATA_ROOT is unset (pass --data-root or set MILCY_DATA_ROOT)",
            )
        ]

    resolved, errors, warnings = validate_data_root(raw_path, repo_root)
    if errors or resolved is None:
        return [CheckResult("data_root", "fail", "; ".join(errors))]

    results: list[CheckResult] = [
        CheckResult("data_root_length", "warn", warn) for warn in warnings
    ]
    results.extend(_inspect_existing_zones(resolved))
    return results


def _inspect_existing_zones(resolved: Path) -> list[CheckResult]:
    results: list[CheckResult] = []
    missing: list[str] = []
    for zone in DATA_ZONES:
        zone_path = resolved / zone
        if zone_path.is_symlink() or _is_junction(zone_path):
            results.append(
                CheckResult(f"zone:{zone}", "fail", f"symlink/junction: {zone_path}")
            )
        elif zone_path.exists() and not zone_path.is_dir():
            results.append(
                CheckResult(f"zone:{zone}", "fail", f"not a directory: {zone_path}")
            )
        elif not zone_path.exists():
            missing.append(zone)

    if missing:
        results.append(
            CheckResult(
                "data_root",
                "fail",
                f"missing zones under {resolved}: {', '.join(missing)} "
                "(run --init-data-root)",
            )
        )
    elif not results:
        results.append(CheckResult("data_root", "ok", f"{resolved} (4 zones verified)"))
    return results


def run_doctor(
    repo_root: Path,
    data_root: str | None,
    require_data_root: bool,
) -> tuple[list[CheckResult], int]:
    results: list[CheckResult] = [_check_python_version()]
    results.extend(_check_git_settings(repo_root))
    results.extend(_check_optional_tools())
    results.extend(_check_data_root_doctor(data_root, repo_root, require_data_root))
    has_fail = any(item.status == "fail" for item in results)
    return results, (1 if has_fail else 0)


def _find_repo_root(start: Path | None = None) -> Path:
    base = (start or Path(__file__).resolve().parent.parent).resolve()
    proc = _run_git(base, ["rev-parse", "--show-toplevel"])
    if proc.returncode == 0 and proc.stdout.strip():
        return Path(proc.stdout.strip()).resolve()
    return base


def _resolve_repo_root_arg(raw_repo_root: str | None) -> tuple[Path | None, str | None]:
    if raw_repo_root is None:
        return _find_repo_root(), None
    candidate = Path(os.path.expanduser(raw_repo_root))
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    link_err = _check_no_links_before_resolve(candidate)
    if link_err is not None:
        return None, link_err
    if not candidate.exists():
        return None, f"repo_root does not exist: {candidate}"
    if not candidate.is_dir():
        return None, f"repo_root is not a directory: {candidate}"
    return candidate.resolve(strict=True), None


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Local setup and environment diagnostics for milcy_alg_v2."
    )
    parser.add_argument(
        "--apply-git-config",
        action="store_true",
        help="Set repo-local core.autocrlf=false and core.quotepath=false.",
    )
    parser.add_argument(
        "--init-data-root",
        action="store_true",
        help="Create the 4 REQ-DAT-001 data zones under --data-root / MILCY_DATA_ROOT.",
    )
    parser.add_argument(
        "--data-root",
        default=None,
        help="Portable data root path (overrides MILCY_DATA_ROOT).",
    )
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Run read-only environment diagnostics (default when no action given).",
    )
    parser.add_argument(
        "--require-data-root",
        action="store_true",
        help="Fail --doctor if MILCY_DATA_ROOT / --data-root is unset.",
    )
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Override repository root path (primarily for testing).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit results as JSON.",
    )
    return parser


def _emit_results(results: Sequence[CheckResult], as_json: bool) -> None:
    if as_json:
        payload = [asdict(item) for item in results]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    for item in results:
        print(f"[{item.status.upper():4s}] {item.name}: {item.detail}")


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    repo_root, repo_err = _resolve_repo_root_arg(args.repo_root)
    if repo_err is not None or repo_root is None:
        _emit_results(
            [CheckResult("repo_root", "fail", repo_err or "invalid repo_root")],
            args.as_json,
        )
        return 1

    effective_data_root = (
        args.data_root
        if args.data_root is not None
        else os.environ.get("MILCY_DATA_ROOT")
    )
    do_doctor = args.doctor or (not args.apply_git_config and not args.init_data_root)

    results: list[CheckResult] = []
    rc = 0

    if args.apply_git_config:
        git_res, git_rc = apply_git_config(repo_root)
        results.extend(git_res)
        rc = max(rc, git_rc)

    if args.init_data_root:
        if effective_data_root is None:
            results.append(
                CheckResult(
                    "data_root",
                    "fail",
                    "--init-data-root requires --data-root or MILCY_DATA_ROOT",
                )
            )
            rc = 1
        else:
            init_res, init_rc = init_data_root(effective_data_root, repo_root)
            results.extend(init_res)
            rc = max(rc, init_rc)

    if do_doctor:
        doc_res, doc_rc = run_doctor(
            repo_root,
            effective_data_root,
            args.require_data_root,
        )
        results.extend(doc_res)
        rc = max(rc, doc_rc)

    _emit_results(results, args.as_json)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
