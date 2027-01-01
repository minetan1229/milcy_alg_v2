#!/usr/bin/env python3
"""KNOWLEDGE.md の構造化管理（初期化・追記・読み込み・検証）を行う CLI ツール。
非規範の再発防止メモを安全かつ機械可読な 1 行形式で扱う。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Final

ENTRIES_HEADING: Final[str] = "## 記録一覧"
DEFAULT_TAG: Final[str] = "general"

_ENTRY_ID_RE: Final[re.Pattern[str]] = re.compile(r"^K-(\d{3,})$")
_ISO_DATE_RE: Final[re.Pattern[str]] = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TAG_RE: Final[re.Pattern[str]] = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

# tools/verify.py の secrets_hygiene 誤検知を避けるためパターンを連結構築する
_SECRET_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    ("github_pat", re.compile("github_" + "pat_[A-Za-z0-9_]{20,}")),
    ("github_token", re.compile(r"\bgh" + r"[pousr]_[A-Za-z0-9]{20,}")),
    ("aws_access_key", re.compile(r"\bAK" + r"IA[0-9A-Z]{16}\b")),
    (
        "private_key_header",
        re.compile("-----BEGIN " + "(?:RSA |EC |OPENSSH |DSA )?" + "PRIVATE KEY-----"),
    ),
    (
        "webhook_url",
        re.compile(
            "https://(?:"
            + "hooks\\.slack\\.com/services/"
            + "|discord(?:app)?\\.com/api/webhooks/"
            + "|outlook\\.office\\.com/webhook/"
            + ")\\S+"
        ),
    ),
)

_ABS_PATH_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    (
        "unix_home_or_sandbox",
        re.compile("(?:/" + "Users/|/" + "home/|/" + "working_dir/)"),
    ),
    ("windows_users", re.compile(r"[A-Za-z]:\\" + r"Users\\")),
    ("file_uri", re.compile("file" + "://")),
)

KNOWLEDGE_TEMPLATE: Final[str] = (
    "\n".join(
        (
            "# KNOWLEDGE.md",
            "",
            "一度犯したミスや環境固有の罠を記録する非規範の再発防止メモ。"
            "仕様や検証基準の正本は `docs/要件定義/` および契約ファイルに置く。",
            "",
            "Public リポジトリ衛生: 秘密情報（PAT・Webhook URL・資格情報）"
            "やローカル絶対パスを記載しない。",
            "",
            "## 記録フォーマット",
            "",
            "- `K-001 | YYYY-MM-DD | tag1,tag2 | 事象 | 原因 | 再発防止策`",
            "- 旧 4 列形式（`YYYY-MM-DD | 事象 | 原因 | 再発防止策`）も "
            "`tools/knowledge.py` で後方互換読み取り可能。",
            "",
            "## 使い方（tools/knowledge.py）",
            "",
            "```bash",
            "python3 tools/knowledge.py add --tags tools,git \\",
            '  --incident "事象" --cause "原因" --prevention "再発防止策"',
            "python3 tools/knowledge.py load --tag tools --limit 10",
            "python3 tools/knowledge.py validate",
            "```",
            "",
            ENTRIES_HEADING,
        )
    )
    + "\n"
)


@dataclass(frozen=True)
class KnowledgeEntry:
    """1 件の再発防止メモを表す不変データモデル。"""

    entry_id: str
    recorded_date: str
    tags: tuple[str, ...]
    incident: str
    cause: str
    prevention: str

    def to_markdown_line(self) -> str:
        """6 列 1 行 Markdown 箇条書きへ変換する。"""
        tags_str = ",".join(self.tags)
        return (
            f"- {self.entry_id} | {self.recorded_date} | {tags_str} "
            f"| {self.incident} | {self.cause} | {self.prevention}"
        )

    def to_text_line(self) -> str:
        """人間・AI エージェント向けの簡潔な 1 行表示へ変換する。"""
        tags_str = ",".join(self.tags)
        return (
            f"[{self.entry_id}] ({self.recorded_date}) [{tags_str}] "
            f"{self.incident} | {self.cause} -> {self.prevention}"
        )

    def to_dict(self) -> dict[str, object]:
        """フラット JSON 出力用の snake_case 辞書へ変換する。"""
        return {
            "entry_id": self.entry_id,
            "recorded_date": self.recorded_date,
            "tags": list(self.tags),
            "incident": self.incident,
            "cause": self.cause,
            "prevention": self.prevention,
        }


def default_knowledge_path() -> Path:
    """リポジトリルート直下の KNOWLEDGE.md パスを相対基準で解決する。"""
    return Path(__file__).resolve().parent.parent / "KNOWLEDGE.md"


def check_hygiene(text: str) -> list[str]:
    """秘密情報またはローカル絶対パスが含まれる場合、違反ルール名一覧を返す。"""
    violations: list[str] = []
    for name, pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            violations.append(f"secret:{name}")
    for name, pattern in _ABS_PATH_PATTERNS:
        if pattern.search(text):
            violations.append(f"abs_path:{name}")
    return violations


def validate_iso_date(raw_date: str) -> str:
    """YYYY-MM-DD 形式の実在日付であることを検証して返す。"""
    cleaned = raw_date.strip()
    if not _ISO_DATE_RE.match(cleaned):
        raise ValueError(f"Invalid date format (expected YYYY-MM-DD): {raw_date!r}")
    try:
        date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"Non-existent calendar date: {raw_date!r}") from exc
    return cleaned


def normalize_tags(raw_tags: str | Sequence[str] | None) -> tuple[str, ...]:
    """タグ文字列またはリストを検証し、重複除去・昇順ソート済みタプルへ正規化する。"""
    if raw_tags is None:
        return (DEFAULT_TAG,)
    items = raw_tags.split(",") if isinstance(raw_tags, str) else list(raw_tags)
    normalized: set[str] = set()
    for item in items:
        for piece in item.split(","):
            tag = piece.strip().lower()
            if not tag:
                continue
            if not _TAG_RE.match(tag):
                raise ValueError(f"Invalid tag {tag!r}: use [a-z0-9][a-z0-9_-]*")
            normalized.add(tag)
    return tuple(sorted(normalized)) if normalized else (DEFAULT_TAG,)


def validate_field(field_name: str, value: str) -> str:
    """1 行テキスト項目を検証し、前後空白を除いた文字列を返す。"""
    if any(
        ch in value
        for ch in (
            "\n",
            "\r",
            "\x0b",
            "\x0c",
            "\x1c",
            "\x1d",
            "\x1e",
            "\x85",
            "\u2028",
            "\u2029",
        )
    ):
        raise ValueError(f"Field '{field_name}' must be single-line (no newlines).")
    if "|" in value:
        raise ValueError(f"Field '{field_name}' must not contain '|'.")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"Field '{field_name}' must not be empty.")
    violations = check_hygiene(cleaned)
    if violations:
        raise ValueError(
            f"Field '{field_name}' failed hygiene check: {', '.join(violations)}"
        )
    return cleaned


def parse_entry_line(line: str, *, legacy_index: int) -> KnowledgeEntry:
    """箇条書き 1 行（新 6 列または旧 4 列）を KnowledgeEntry へパースする。"""
    stripped = line.strip()
    if not stripped.startswith("- "):
        raise ValueError("Entry line must start with '- '.")
    parts = [part.strip() for part in stripped[2:].split("|")]
    if len(parts) == 6:
        entry_id, raw_date, raw_tags, incident, cause, prevention = parts
        if not _ENTRY_ID_RE.match(entry_id):
            raise ValueError(f"Invalid entry ID: {entry_id!r}")
        tags = normalize_tags(raw_tags)
    elif len(parts) == 4:
        raw_date, incident, cause, prevention = parts
        entry_id = f"LEGACY-{legacy_index:03d}"
        tags = (DEFAULT_TAG,)
    else:
        raise ValueError(f"Expected 6 or 4 pipe-separated fields, got {len(parts)}.")
    return KnowledgeEntry(
        entry_id=entry_id,
        recorded_date=validate_iso_date(raw_date),
        tags=tags,
        incident=validate_field("incident", incident),
        cause=validate_field("cause", cause),
        prevention=validate_field("prevention", prevention),
    )


def parse_knowledge_text(text: str) -> tuple[list[KnowledgeEntry], list[str]]:
    """KNOWLEDGE.md 全文から記録一覧セクションをパースし、(entries, errors) を返す。"""
    lines = text.splitlines()
    start_idx = next(
        (i for i, line in enumerate(lines) if line.strip() == ENTRIES_HEADING),
        None,
    )
    if start_idx is None:
        return [], [f"Missing required section heading: {ENTRIES_HEADING}"]

    entries: list[KnowledgeEntry] = []
    errors: list[str] = []
    seen_ids: set[str] = set()
    legacy_count = 0
    for line_no, line in enumerate(lines[start_idx + 1 :], start=start_idx + 2):
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        if not stripped or stripped.startswith("<!--"):
            continue
        try:
            entry = parse_entry_line(line, legacy_index=legacy_count + 1)
        except ValueError as exc:
            errors.append(f"line {line_no}: {exc}")
            continue
        if entry.entry_id.startswith("LEGACY-"):
            legacy_count += 1
        elif entry.entry_id in seen_ids:
            errors.append(f"line {line_no}: duplicate entry ID {entry.entry_id}")
            continue
        seen_ids.add(entry.entry_id)
        entries.append(entry)
    return entries, errors


def validate_knowledge_file(path: Path) -> tuple[list[KnowledgeEntry], list[str]]:
    """ファイルをバイト検査（BOM/CRLF/UTF-8）・衛生検査・構文検査して結果を返す。"""
    if not path.is_file():
        return [], [f"Knowledge file not found: {path.name}"]
    raw = path.read_bytes()
    errors: list[str] = []
    if raw.startswith(b"\xef\xbb\xbf"):
        errors.append("UTF-8 BOM is not allowed.")
    if b"\r" in raw:
        errors.append("Non-LF line ending is not allowed.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [], [*errors, f"Invalid UTF-8: {exc.reason}"]

    hygiene_errors = check_hygiene(text)
    if hygiene_errors:
        errors.append(f"Hygiene violation: {', '.join(hygiene_errors)}")
    entries, parse_errors = parse_knowledge_text(text)
    errors.extend(parse_errors)
    return entries, errors


def filter_entries(
    entries: Sequence[KnowledgeEntry],
    *,
    tags: Sequence[str] | None = None,
    query: str | None = None,
    limit: int | None = None,
) -> list[KnowledgeEntry]:
    """タグ（OR 一致）・キーワード（部分一致）・末尾件数でエントリを絞り込む。"""
    if limit is not None and limit <= 0:
        raise ValueError("--limit must be a positive integer.")
    tag_set: set[str] | None = None
    if tags:
        parsed_tags: set[str] = set()
        for item in tags:
            for piece in item.split(","):
                tag = piece.strip().lower()
                if not tag:
                    continue
                if not _TAG_RE.match(tag):
                    raise ValueError(f"Invalid tag {tag!r}: use [a-z0-9][a-z0-9_-]*")
                parsed_tags.add(tag)
        if not parsed_tags:
            raise ValueError("--tag must specify at least one valid tag.")
        tag_set = parsed_tags
    needle = query.strip().casefold() if query else ""

    matched: list[KnowledgeEntry] = []
    for entry in entries:
        if tag_set is not None and not (tag_set & set(entry.tags)):
            continue
        if needle:
            haystack = " ".join(
                (
                    entry.entry_id,
                    entry.recorded_date,
                    ",".join(entry.tags),
                    entry.incident,
                    entry.cause,
                    entry.prevention,
                )
            ).casefold()
            if needle not in haystack:
                continue
        matched.append(entry)
    return matched[-limit:] if limit is not None else matched


def next_entry_id(entries: Sequence[KnowledgeEntry]) -> str:
    """既存 K-NNN の最大番号 + 1 を採番する（旧 4 列行は採番に干渉しない）。"""
    max_num = 0
    for entry in entries:
        match = _ENTRY_ID_RE.match(entry.entry_id)
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f"K-{max_num + 1:03d}"


def is_duplicate_entry(
    entries: Sequence[KnowledgeEntry], incident: str, cause: str
) -> bool:
    """正規化済み incident + cause の重複有無を判定する。"""
    key = (incident.strip().casefold(), cause.strip().casefold())
    return any(
        (e.incident.strip().casefold(), e.cause.strip().casefold()) == key
        for e in entries
    )


def append_entry_to_text(text: str, entry: KnowledgeEntry) -> str:
    """記録一覧セクションの末尾へ 1 行追記した Markdown テキストを返す。"""
    lines = text.splitlines()
    start_idx = next(
        (i for i, line in enumerate(lines) if line.strip() == ENTRIES_HEADING),
        None,
    )
    if start_idx is None:
        raise ValueError(f"Missing required section heading: {ENTRIES_HEADING}")
    end_idx = len(lines)
    for i in range(start_idx + 1, len(lines)):
        if lines[i].strip().startswith("## "):
            end_idx = i
            break
    insert_at = end_idx
    while insert_at > start_idx + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    if insert_at == start_idx + 1:
        lines.insert(insert_at, "")
        insert_at += 1
    lines.insert(insert_at, entry.to_markdown_line())
    return "\n".join(lines) + "\n"


def atomic_write_utf8_lf(path: Path, content: str) -> None:
    """対象ファイルと同一ディレクトリの一時ファイル経由で UTF-8/LF 原子的保存を行う。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise


def init_knowledge(path: Path, *, force: bool = False) -> Path:
    """標準テンプレートで KNOWLEDGE.md を初期化する（既存時は --force 必須）。"""
    if (path.exists() or path.is_symlink()) and not force:
        raise ValueError(
            f"Knowledge file already exists: {path.name} (pass --force to overwrite)."
        )
    atomic_write_utf8_lf(path, KNOWLEDGE_TEMPLATE)
    return path


def add_knowledge_entry(
    path: Path,
    *,
    incident: str,
    cause: str,
    prevention: str,
    tags: str | Sequence[str] | None = None,
    recorded_date: str | None = None,
) -> KnowledgeEntry:
    """既存 KNOWLEDGE.md を検証し、新規エントリを自動採番して原子的追記する。"""
    entries, errors = validate_knowledge_file(path)
    if errors:
        raise ValueError(
            "Cannot add entry because existing file is invalid: " + "; ".join(errors)
        )
    clean_incident = validate_field("incident", incident)
    clean_cause = validate_field("cause", cause)
    clean_prevention = validate_field("prevention", prevention)
    if is_duplicate_entry(entries, clean_incident, clean_cause):
        raise ValueError("Duplicate entry detected (same incident and cause).")

    date_str = (
        validate_iso_date(recorded_date)
        if recorded_date is not None
        else datetime.now(UTC).date().isoformat()
    )
    entry = KnowledgeEntry(
        entry_id=next_entry_id(entries),
        recorded_date=date_str,
        tags=normalize_tags(tags),
        incident=clean_incident,
        cause=clean_cause,
        prevention=clean_prevention,
    )
    updated = append_entry_to_text(path.read_text(encoding="utf-8"), entry)
    atomic_write_utf8_lf(path, updated)
    return entry


def build_parser() -> argparse.ArgumentParser:
    """tools/knowledge.py の CLI パーサーを構築する。"""
    parser = argparse.ArgumentParser(
        prog="knowledge.py",
        description="Manage KNOWLEDGE.md entries (init, add, load, validate).",
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--file",
        default=None,
        help="Path to KNOWLEDGE.md (defaults to repository root KNOWLEDGE.md).",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser(
        "init", parents=[common], help="Create KNOWLEDGE.md from template."
    )
    p_init.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing file.",
    )

    p_add = sub.add_parser(
        "add", parents=[common], help="Append a validated entry to KNOWLEDGE.md."
    )
    p_add.add_argument("--incident", required=True, help="What went wrong.")
    p_add.add_argument("--cause", required=True, help="Root cause.")
    p_add.add_argument("--prevention", required=True, help="Prevention action.")
    p_add.add_argument(
        "--tags",
        default=None,
        help="Comma-separated tags (default: general).",
    )
    p_add.add_argument(
        "--date",
        default=None,
        help="UTC date as YYYY-MM-DD (defaults to today in UTC).",
    )

    p_load = sub.add_parser(
        "load", parents=[common], help="Filter and display entries."
    )
    p_load.add_argument(
        "--tag",
        action="append",
        default=None,
        help="Filter by tag (repeatable or comma-separated, OR match).",
    )
    p_load.add_argument(
        "--query",
        default=None,
        help="Case-insensitive substring search.",
    )
    p_load.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Return at most the latest N matching entries.",
    )
    p_load.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )

    sub.add_parser(
        "validate",
        parents=[common],
        help="Validate KNOWLEDGE.md structure and hygiene.",
    )
    return parser


def _resolve_target(raw_file: str | None) -> Path:
    return Path(raw_file) if raw_file else default_knowledge_path()


def _cmd_init(args: argparse.Namespace) -> int:
    target = init_knowledge(_resolve_target(args.file), force=bool(args.force))
    print(f"[knowledge] INITIALIZED {target.name}")
    return 0


def _cmd_add(args: argparse.Namespace) -> int:
    entry = add_knowledge_entry(
        _resolve_target(args.file),
        incident=args.incident,
        cause=args.cause,
        prevention=args.prevention,
        tags=args.tags,
        recorded_date=args.date,
    )
    print(entry.to_markdown_line())
    return 0


def _cmd_load(args: argparse.Namespace) -> int:
    entries, errors = validate_knowledge_file(_resolve_target(args.file))
    if errors:
        for err in errors:
            print(f"[knowledge] FAIL {err}", file=sys.stderr)
        return 1
    matched = filter_entries(entries, tags=args.tag, query=args.query, limit=args.limit)
    if args.format == "json":
        payload = [entry.to_dict() for entry in matched]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    if not matched:
        print("No knowledge entries found.")
        return 0
    for entry in matched:
        print(entry.to_text_line())
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    entries, errors = validate_knowledge_file(_resolve_target(args.file))
    if errors:
        for err in errors:
            print(f"[knowledge] FAIL {err}", file=sys.stderr)
        return 1
    print(f"[knowledge] PASS entries={len(entries)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI エントリポイント（0: 正常、1: 検証/業務制約/I/O エラー、2: 引数エラー）。"""
    args = build_parser().parse_args(argv)
    handlers = {
        "init": _cmd_init,
        "add": _cmd_add,
        "load": _cmd_load,
        "validate": _cmd_validate,
    }
    try:
        return handlers[args.command](args)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
