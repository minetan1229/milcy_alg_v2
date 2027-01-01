"""tools/knowledge.py の単体・CLI・境界値・異常系テスト。
初期化・追記・検索・後方互換・衛生検証・原子的保存を検証する。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from tools import knowledge


def test_init_creates_template_and_refuses_overwrite_without_force(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "KNOWLEDGE.md"

    rc_first = knowledge.main(["init", "--file", str(target)])
    out_first = capsys.readouterr().out
    raw = target.read_bytes()

    assert rc_first == 0
    assert "INITIALIZED" in out_first
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw
    assert knowledge.ENTRIES_HEADING in raw.decode("utf-8")

    rc_second = knowledge.main(["init", "--file", str(target)])
    err_second = capsys.readouterr().err
    assert rc_second == 1
    assert "already exists" in err_second

    rc_force = knowledge.main(["init", "--file", str(target), "--force"])
    assert rc_force == 0


def test_add_assigns_sequential_ids_and_normalizes_tags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "KNOWLEDGE.md"
    assert knowledge.main(["init", "--file", str(target)]) == 0
    capsys.readouterr()

    rc1 = knowledge.main(
        [
            "add",
            "--file",
            str(target),
            "--date",
            "2026-12-31",
            "--tags",
            "Git,tools,git",
            "--incident",
            "CRLF 改行が混入した",
            "--cause",
            "autocrlf が有効だった",
            "--prevention",
            "core.autocrlf false を設定する",
        ]
    )
    out1 = capsys.readouterr().out.strip()

    rc2 = knowledge.main(
        [
            "add",
            "--file",
            str(target),
            "--incident",
            "依存漏れでテスト失敗",
            "--cause",
            "ローカル仮想環境が古かった",
            "--prevention",
            "verify.py を事前実行する",
        ]
    )
    out2 = capsys.readouterr().out.strip()

    assert rc1 == 0
    assert out1.startswith("- K-001 | 2026-12-31 | git,tools | ")
    assert rc2 == 0
    assert out2.startswith("- K-002 | ")
    assert "| general |" in out2
    assert b"\r" not in target.read_bytes()


def test_add_inserts_before_following_section(tmp_path: Path) -> None:
    target = tmp_path / "KNOWLEDGE.md"
    content = knowledge.KNOWLEDGE_TEMPLATE + "\n## 補足\n\n末尾セクション\n"
    target.write_text(content, encoding="utf-8", newline="\n")

    entry = knowledge.add_knowledge_entry(
        target,
        incident="テスト事象",
        cause="テスト原因",
        prevention="テスト対策",
        tags="ci",
        recorded_date="2026-12-31",
    )
    updated = target.read_text(encoding="utf-8")

    assert entry.entry_id == "K-001"
    assert updated.index(entry.to_markdown_line()) < updated.index("## 補足")
    entries, errors = knowledge.validate_knowledge_file(target)
    assert errors == []
    assert len(entries) == 1


@pytest.mark.parametrize(
    ("bad_value", "expected_fragment"),
    [
        ("   ", "must not be empty"),
        ("foo | bar", "must not contain '|'"),
        ("line1\nline2", "single-line"),
        ("line1\rline2", "single-line"),
        ("github_" + "pat_" + "A" * 24, "secret:github_pat"),
        ("https://hooks." + "slack.com/services/T000/B000/XXXX", "secret:webhook_url"),
        ("/" + "Users/alice/project", "abs_path:unix_home_or_sandbox"),
        ("/" + "working_dir/tmp/out.txt", "abs_path:unix_home_or_sandbox"),
        ("C:\\" + "Users\\alice\\repo", "abs_path:windows_users"),
        ("file" + ":///tmp/sample.txt", "abs_path:file_uri"),
    ],
)
def test_add_rejects_invalid_and_unhygienic_inputs(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    bad_value: str,
    expected_fragment: str,
) -> None:
    target = tmp_path / "KNOWLEDGE.md"
    knowledge.init_knowledge(target)
    before = target.read_text(encoding="utf-8")

    rc = knowledge.main(
        [
            "add",
            "--file",
            str(target),
            "--incident",
            bad_value,
            "--cause",
            "原因",
            "--prevention",
            "対策",
        ]
    )
    err = capsys.readouterr().err

    assert rc == 1
    assert expected_fragment in err
    assert target.read_text(encoding="utf-8") == before


def test_add_rejects_bad_date_bad_tag_and_duplicate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "KNOWLEDGE.md"
    knowledge.init_knowledge(target)

    rc_bad_date = knowledge.main(
        [
            "add",
            "--file",
            str(target),
            "--date",
            "2026-02-30",
            "--incident",
            "事象",
            "--cause",
            "原因",
            "--prevention",
            "対策",
        ]
    )
    assert rc_bad_date == 1
    assert "Non-existent calendar date" in capsys.readouterr().err

    rc_bad_tag = knowledge.main(
        [
            "add",
            "--file",
            str(target),
            "--tags",
            "bad tag!",
            "--incident",
            "事象",
            "--cause",
            "原因",
            "--prevention",
            "対策",
        ]
    )
    assert rc_bad_tag == 1
    assert "Invalid tag" in capsys.readouterr().err

    args = [
        "add",
        "--file",
        str(target),
        "--incident",
        "同じ事象",
        "--cause",
        "同じ原因",
        "--prevention",
        "対策1",
    ]
    assert knowledge.main(args) == 0
    capsys.readouterr()

    rc_dup = knowledge.main(args)
    assert rc_dup == 1
    assert "Duplicate entry" in capsys.readouterr().err


def test_load_filtering_formats_and_zero_entries(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "KNOWLEDGE.md"
    knowledge.init_knowledge(target)

    assert knowledge.main(["load", "--file", str(target)]) == 0
    assert "No knowledge entries found." in capsys.readouterr().out

    assert knowledge.main(["load", "--file", str(target), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out) == []

    knowledge.add_knowledge_entry(
        target,
        incident="CI タイムアウト",
        cause="キャッシュ未設定",
        prevention="uv キャッシュを調整",
        tags="ci,tools",
        recorded_date="2026-12-29",
    )
    knowledge.add_knowledge_entry(
        target,
        incident="Windows パス衝突",
        cause="大文字小文字重複",
        prevention="NFC と小文字一意を確認",
        tags="windows",
        recorded_date="2026-12-30",
    )
    knowledge.add_knowledge_entry(
        target,
        incident="PR 作成失敗",
        cause="保護ブランチ直接 push",
        prevention="作業ブランチで pr_ops.py を使う",
        tags="git,tools",
        recorded_date="2026-12-31",
    )

    rc_json = knowledge.main(
        [
            "load",
            "--file",
            str(target),
            "--tag",
            "tools",
            "--limit",
            "1",
            "--format",
            "json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert rc_json == 0
    assert isinstance(payload, list)
    assert len(payload) == 1
    assert payload[0]["entry_id"] == "K-003"
    assert payload[0]["tags"] == ["git", "tools"]

    rc_query = knowledge.main(
        ["load", "--file", str(target), "--query", "windows", "--format", "text"]
    )
    out_query = capsys.readouterr().out
    assert rc_query == 0
    assert "[K-002]" in out_query
    assert "[K-001]" not in out_query

    rc_bad_limit = knowledge.main(["load", "--file", str(target), "--limit", "0"])
    assert rc_bad_limit == 1
    assert "--limit" in capsys.readouterr().err


def test_legacy_four_column_format_compatibility(tmp_path: Path) -> None:
    target = tmp_path / "KNOWLEDGE.md"
    legacy_line = "- 2026-11-01 | 旧形式事象 | 旧形式原因 | 旧形式対策\n"
    target.write_text(
        knowledge.KNOWLEDGE_TEMPLATE + "\n" + legacy_line,
        encoding="utf-8",
        newline="\n",
    )

    entries_before, errors = knowledge.validate_knowledge_file(target)
    assert errors == []
    assert len(entries_before) == 1
    assert entries_before[0].entry_id == "LEGACY-001"
    assert entries_before[0].tags == ("general",)

    added = knowledge.add_knowledge_entry(
        target,
        incident="新形式事象",
        cause="新形式原因",
        prevention="新形式対策",
        tags="docs",
        recorded_date="2026-12-31",
    )
    assert added.entry_id == "K-001"


def test_validate_detects_bom_crlf_duplicate_id_and_missing_section(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bom_file = tmp_path / "bom.md"
    bom_file.write_bytes(b"\xef\xbb\xbf" + knowledge.KNOWLEDGE_TEMPLATE.encode("utf-8"))
    assert knowledge.main(["validate", "--file", str(bom_file)]) == 1
    assert "UTF-8 BOM" in capsys.readouterr().err

    crlf_file = tmp_path / "crlf.md"
    crlf_file.write_bytes(
        knowledge.KNOWLEDGE_TEMPLATE.replace("\n", "\r\n").encode("utf-8")
    )
    assert knowledge.main(["validate", "--file", str(crlf_file)]) == 1
    assert "Non-LF" in capsys.readouterr().err

    dup_file = tmp_path / "dup.md"
    dup_file.write_text(
        knowledge.KNOWLEDGE_TEMPLATE
        + "\n- K-001 | 2026-12-31 | tools | 事象1 | 原因1 | 対策1\n"
        + "- K-001 | 2026-12-31 | tools | 事象2 | 原因2 | 対策2\n",
        encoding="utf-8",
        newline="\n",
    )
    assert knowledge.main(["validate", "--file", str(dup_file)]) == 1
    assert "duplicate entry ID K-001" in capsys.readouterr().err

    no_section = tmp_path / "no_section.md"
    no_section.write_text("# KNOWLEDGE.md\n", encoding="utf-8", newline="\n")
    assert knowledge.main(["validate", "--file", str(no_section)]) == 1
    assert "Missing required section heading" in capsys.readouterr().err


def test_atomic_write_cleans_up_temp_file_on_replace_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "KNOWLEDGE.md"

    def _fail_replace(src: os.PathLike[str] | str, dst: os.PathLike[str] | str) -> None:
        raise OSError("simulated replace failure")

    monkeypatch.setattr(os, "replace", _fail_replace)

    with pytest.raises(OSError, match="simulated replace failure"):
        knowledge.atomic_write_utf8_lf(target, knowledge.KNOWLEDGE_TEMPLATE)

    assert not target.exists()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("bad_sep", ["\u2028", "\u2029", "\x85", "\x0b", "\x0c"])
def test_add_rejects_unicode_line_separators(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bad_sep: str
) -> None:
    target = tmp_path / "KNOWLEDGE.md"
    assert knowledge.main(["init", "--file", str(target)]) == 0
    capsys.readouterr()

    rc = knowledge.main(
        [
            "add",
            "--file",
            str(target),
            "--incident",
            f"line1{bad_sep}line2",
            "--cause",
            "unicode sep",
            "--prevention",
            "reject sep",
        ]
    )
    assert rc == 1
    assert "single-line" in capsys.readouterr().err


def test_atomic_write_cleans_up_temp_file_on_write_error(tmp_path: Path) -> None:
    target = tmp_path / "KNOWLEDGE.md"
    with pytest.raises(UnicodeEncodeError):
        knowledge.atomic_write_utf8_lf(target, "bad surrogate \ud800\n")
    assert not target.exists()
    assert list(tmp_path.iterdir()) == []


def test_init_refuses_broken_symlink_without_force(tmp_path: Path) -> None:
    link = tmp_path / "KNOWLEDGE.md"
    link.symlink_to(tmp_path / "nonexistent_target.md")
    with pytest.raises(ValueError, match="already exists"):
        knowledge.init_knowledge(link, force=False)


def test_load_tag_empty_rejected_and_multi_tag_or(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "KNOWLEDGE.md"
    assert knowledge.main(["init", "--file", str(target)]) == 0
    assert (
        knowledge.main(
            [
                "add",
                "--file",
                str(target),
                "--tags",
                "alpha",
                "--incident",
                "inc alpha",
                "--cause",
                "cause a",
                "--prevention",
                "prev a",
            ]
        )
        == 0
    )
    assert (
        knowledge.main(
            [
                "add",
                "--file",
                str(target),
                "--tags",
                "beta",
                "--incident",
                "inc beta",
                "--cause",
                "cause b",
                "--prevention",
                "prev b",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert knowledge.main(["load", "--file", str(target), "--tag", ""]) == 1
    assert "valid tag" in capsys.readouterr().err

    assert (
        knowledge.main(
            ["load", "--file", str(target), "--tag", "alpha,beta", "--format", "json"]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "inc alpha" in out and "inc beta" in out
