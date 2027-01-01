# `tools/` — 開発補助 CLI

## `tools/pr_ops.py` — GitHub PR・安全Git操作CLI

Python 標準ライブラリ（`urllib.request` 等）のみで動作する、PR 運用プロンプト向けの GitHub API / Git 操作ツールです。外部パッケージ不要で、`GITHUB_TOKEN`（または `GH_TOKEN`）環境変数経由の認証を安全に扱います。

### セキュリティ・安全設計
- **トークンは環境変数のみ**: `--token` 引数は意図的に非実装です（コマンドライン引数・`.git/config` へトークンを残しません）。
- **自動マスキング**: 生トークン・Base64・`x-access-token:<token>` の Base64・URLエンコード形式をエラー出力から自動で `***` に置換します。
- **HTTPS 認証の安全注入**: `git push` / `git fetch` 時は `GIT_CONFIG_COUNT` で `http.https://github.com/.extraheader` を一時注入し、`GIT_TRACE*` 無効化・`GIT_TERMINAL_PROMPT=0` を強制します。
- **破壊的操作のガード**:
  - `push` は `--force` / `+refspec` / `:delete` / 保護ブランチ（`master`, `main`, `develop`）への直接プッシュを拒否します。
  - `close` はリモートブランチ削除を行いません。
  - `merge` は 40 桁 16 進の `--sha`（期待 HEAD SHA）を必須とし、マージ前に PR 変更ファイル一覧を検査して評価系・ロック対象パス変更時は fail-closed で自動マージを拒否します（`REQ-OPS-007` (2) / `REQ-OPS-008` (1)）。

### コマンド一覧

```bash
export GITHUB_TOKEN="<your_pat>"

# Open PR 一覧取得（フラット JSON 配列）
python3 tools/pr_ops.py list-prs --include-files --include-comments --compact

# 単一 PR のメタ情報取得
python3 tools/pr_ops.py list-prs --pr 7 --include-files --include-comments

# 認証付き fetch / push（現在ブランチを安全にプッシュ）
python3 tools/pr_ops.py fetch --remote origin
python3 tools/pr_ops.py push --remote origin --branch feat/my-branch

# コメント投稿（標準入力からも読込可能）
python3 tools/pr_ops.py comment --pr 7 --body "テスト結果ログ..."
cat comment.md | python3 tools/pr_ops.py comment --pr 7 --body-file -

# PR クローズ（任意コメント付き・リモートブランチ非削除）
python3 tools/pr_ops.py close --pr 7 --body "現行優位のためクローズします"

# PR マージ（HEAD SHA 一致検証付き）
python3 tools/pr_ops.py merge --pr 7 --sha <40hex_head_sha> --method merge

# PR 作成＋ラベル付与（非 Draft PR では作成後に `@coderabbitai review` を自動投稿。抑止する場合は `--no-coderabbit-review` を指定）
python3 tools/pr_ops.py create --title "add: ..." --head feat/x --base master --labels enhancement --body-file pr_body.md

# PR レビュー投稿（自己作成 PR に対しては --event COMMENT を使用）
python3 tools/pr_ops.py review --pr 7 --event COMMENT --body-file review.md
```

### プロンプトへの組み込み例

```markdown
- 認証：プロンプト記載の PAT をコマンド実行時の環境変数 `GITHUB_TOKEN` にのみ設定し、値・ログ出力は厳禁
- GitHub / Git 操作：必ず `python3 tools/pr_ops.py` を使用する（`list-prs` / `fetch` / `push` / `comment` / `close` / `merge` / `create` / `review`）
```

## `tools/knowledge.py` — `KNOWLEDGE.md` 管理 CLI

Python 標準ライブラリのみで動作する、`KNOWLEDGE.md` の初期化・追記・読み込み・検証ツールです。秘密情報（PAT・Webhook URL・秘密鍵等）やローカル絶対パスの混入、重複エントリ、不正日付、BOM/CRLF を書き込み前・検証時に拒否します。

### コマンド一覧

```bash
# テンプレートから新規作成（既存時は --force が必要）
python3 tools/knowledge.py init

# 知見を 1 行形式で安全に追記（ID は K-001 から自動採番、日付省略時は UTC 当日）
python3 tools/knowledge.py add --tags tools,git \
  --incident "CRLF 改行が混入した" \
  --cause "autocrlf が有効だった" \
  --prevention "core.autocrlf false を設定する"

# タグ・キーワード・最新件数で絞り込んで読み込み（text / json）
python3 tools/knowledge.py load --tag tools --limit 10
python3 tools/knowledge.py load --query "CRLF" --format json

# フォーマット・ID 重複・BOM/CRLF・秘密情報/絶対パスを検証
python3 tools/knowledge.py validate
```

## 検証コマンド

```bash
python3 tools/verify.py
ruff check tools tests
ruff format --check tools tests
mypy --strict tools tests
python3 -m pytest -v
```
