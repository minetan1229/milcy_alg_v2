# milcy_alg_v2 プロジェクト運用コンテキスト

- **デフォルトブランチ**: `master`（`master` への direct/force push 禁止、短命ブランチから PR 経由でマージ）
- **単一検証コマンド**: `python tools/verify.py`（Phase 0 で導入予定。CI 実行時は `--no-cache`）
- **GitHub 運用方針**: 個人開発・1 アカウント運用（GitHub Pro Rulesets で `master` 直 push 禁止＋必須ステータスチェック `verify-ci` を有効化。自己承認不可制約のため `Required approvals = 0`・`Code Owners = OFF`。ローカル AI プロファイルでは `GH_TOKEN` / `GIT_CONFIG_GLOBAL` を分離）
- **Windows ローカル環境注意**:
  - `git config core.autocrlf false` を設定し、改行コードは LF に統一する
  - 可搬データルートは OneDrive 同期対象外（例: `C:\milcy_data`）に配置する
- **worktree 運用**: タスク／PR 単位で `../worktrees/<branch>` へ分離し、マージ後に `git worktree remove` で削除する
- **`KNOWLEDGE.md` の位置づけ**: 非規範の「一度犯したミス一覧（再発防止メモ）」。仕様や検証基準の正本は `docs/要件定義/` と契約ファイルに置く
