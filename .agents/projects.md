# milcy_alg_v2 プロジェクト運用コンテキスト

- **デフォルトブランチ**: `master`（`master` への direct/force push 禁止、短命ブランチから PR 経由でマージ）
- **単一検証コマンド**: `python tools/verify.py`（`CI-1` で導入。CI 契約: `.github/workflows/verify.yml` / workflow `name: verify-ci`、`fetch-depth: 0`、`uv run --no-cache python tools/verify.py`）
- **GitHub 運用方針**: 個人開発・1 アカウント運用（GitHub Pro・Public リポジトリ）
  - **`RS-1`（即時）**: Rulesets で `master` direct/force push 禁止のみ有効化（`Required approvals = 0`・`Code Owners = OFF`）。Secret Scanning / Push Protection を ON にする
  - **`CI-1`（次段階）**: `tools/verify.py` と `.github/workflows/verify.yml`（`verify-ci`）を導入し初回 green を確認する
  - **`RS-2`（`CI-1` の `verify-ci` 初回 green 後）**: 必須ステータスチェック `verify-ci` を Ruleset へ追加する（先行有効化によるデッドロック防止）
  - **ローカル AI プロファイル分離**: AI 用 fine-grained PAT（`GH_TOKEN`）は `contents:write` + `pull_requests:write` のみに限定（`actions:write` / `workflows:write` / `administration:write` なし）し、`GIT_CONFIG_GLOBAL` を分離する。Windows の Git Credential Manager（GCM）キャッシュによるバイパスを防ぐため `GIT_CONFIG_NOSYSTEM=1` と空の `credential.helper=` を明示する
- **Windows ローカル環境注意**:
  - `git config core.autocrlf false` を設定し、改行コードは LF に統一する
  - 可搬データルートは OneDrive 同期対象外（例: `C:\milcy_data`）に配置する
- **worktree 運用**: タスク／PR 単位で `../worktrees/<branch>` へ分離し、マージ後に `git worktree remove` で削除する
- **`KNOWLEDGE.md` の位置づけ**: 非規範の「一度犯したミス一覧（再発防止メモ）」。仕様や検証基準の正本は `docs/要件定義/` と契約ファイルに置く
