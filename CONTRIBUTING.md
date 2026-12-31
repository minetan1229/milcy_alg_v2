# 開発ルール

## 目次

- [前提](#premise)
- [コーディングルール](#coding_rules)
- [テスト配置・棚卸し運用](#test_governance)

<h2 id="premise">前提</h2>

- 2W1H を明確にして設計・報告する
- 不要なエンベロープは使用しない
- ネスト構造を減らし、単一責任を守る
- プロパティおよびデータキーの命名規則は `snake_case` とする
- 日時は ISO8601（UTC）形式を使用する
- 関数名はひと目で役割がわかるようにし、責務外の副作用を持たせない
- 並行 PR は他との衝突を過度に意識せず独立して開発してよい（ただし依存関係がある場合は PR 本文に明記し、ADR 連番衝突の調整は `AGENTS.md` に従う）。マージ時の衝突解消・統合はメンテナー（リポジトリオーナー）が判断して行う

<h2 id="coding_rules">コーディングルール</h2>

- 改行コードは LF（ただし `.gitattributes` 定義の `*.bat`・`*.cmd` は CRLF 例外）・文字コードは UTF-8（BOM なし）で統一する
- Python 3.12 のフォーマット・lint は `pyproject.toml`（`ruff`）に従う
- 公開 API や物理定数・単位（SI）・座標系（FRD/NED）は明示的な型・契約で表現する

<h2 id="test_governance">テスト配置・棚卸し運用</h2>

- 新規テストは `tests/` 直下へ置かず、責務・保護 Tier に応じた許可サブディレクトリへ配置する（ルート直下許可は共通 `tests/conftest.py` および必要時の `tests/__init__.py` のみ；規範正本は `docs/要件定義/06_data_operations_security.md` の `REQ-OPS-007`/`008`）
  - Tier 1（強ロック）: `tests/harness/`（Phase 0 故障注入等）、`tests/physics/`（Gate A/A+/B・物理不変条件・モック禁止）
  - Tier 2（通常保護）: `tests/tools/`（`tools/` 開発補助ツール）、`tests/core/`（Python 制御コア）、`tests/peripheral/`（CLI・印刷・`mivio` 取込）
  - Tier 3（時限・原則空）: `tests/ephemeral/`（移行確認・一時再現限定。廃止条件・確認期限・承認者を冒頭記載し、恒久回帰テストは配置禁止）
- CI の決定論的ハードゲート対象（LF／UTF-8 BOM なし、`ruff`、新規ファイルおよび既存削除禁止の冒頭役割記述、構造化必須日時キーの ISO8601 UTC、許可外テストパス拒否）と、PR／独立レビュー対象（What コメント禁止、全体 `snake_case`、設計原則、責務変更時の冒頭記述更新）を分離運用する
- 経過期間や各境界出口ゲートは自動削除ではなく棚卸しトリガとする。不要テストの削除・退役および Tier 降格は、対象廃止・置換・統合または時限満了の実証と人間専用承認を伴う独立 PR で実施し、機能変更 PR へ抱き合わせない
