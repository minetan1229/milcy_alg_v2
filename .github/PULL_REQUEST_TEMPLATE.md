## 概要

- 対象 ToDo / 要件 ID:（例: `T-13a` / `REQ-OPS-006`）
- 変更内容:

## 検証チェックリスト

- [ ] `python3 scripts/check_traceability_dag.py` が通過した
- [ ] `python3 scripts/check_gate_a.py` が通過した（LF・大文字小文字衝突・AST禁止シリアライズ・4層依存・秘密スキャン・SPDX台帳）
- [ ] `ruff check src tests scripts` が 0 errors である
- [ ] `pytest -v` が全件通過した
- [ ] `AGENTS.md` を変更していない
- [ ] (`native/` 変更時のみ) Compute PC pinned OCI で Gate B を通過した
