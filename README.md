# milcy_alg_v2

紙飛行機の滞空時間最大化に向けた 6DoF 物理シミュレーション・探索・実機検証基盤（クリーンルーム再設計版）。

## 目次

- [コーディングルール](#コーディングルール)
- [開発構成の概要](#開発構成の概要)
- [使用技術](#使用技術)
- [環境構築の手順](#環境構築の手順)
- [ディレクトリ構造](#ディレクトリ構造)
- [コンポーネントの責務早見表](#コンポーネントの責務早見表)
- [Git と GitHub の運用方法](#git-と-github-の運用方法)
- [プロジェクトを進めるうえでの参考記事](#プロジェクトを進めるうえでの参考記事)
- [ライセンス](#ライセンス)

## コーディングルール

- コーディング規約・設計前提は [CONTRIBUTING.md](./CONTRIBUTING.md) を参照してください。
- AI エージェントおよび開発プロセスの運用規約は [AGENTS.md](./AGENTS.md)、プロジェクト固有の運用設定は [.agents/projects.md](./.agents/projects.md) を参照してください。
- 改行コードは LF（`.gitattributes` 定義の `*.bat`・`*.cmd` を除く）、文字コードは UTF-8（BOM なし）で統一します。

## 開発構成の概要

本プロジェクトは 2 段階ロードマップで開発を進めます（詳細: [要件定義書](./docs/要件定義/main.md)）。

- **Stage 1（1.50 m 穏やか手投げ・滞空時間での第 1 論文完成）**: Phase 0（機械的ガードレール）→ 境界 1（CPU/CUDA 単一ソース 6DoF 物理コア・Gate A/A+/B）→ 境界 2/3（定番 6 機体実測校正・5 速度重み付き平均 `CVaR_10` 単一スカラー最大化探索・独立ホールドアウト検証）。
- **Stage 2（全力上投げ `15–22 m/s`・仰角 `45–80°`）**: 低次元準静的空力弾性＋経験的非定常失速＋上位候補の非定常 CFD（URANS）裏付けハイブリッド（探索ループ内フル 2-Way FSI は除外）。

## 使用技術

- **Python `3.12.x`**: オーケストレーション・実験取込・自動検証（`ruff` / `pytest` / CI 実行用 `uv`、設定は [pyproject.toml](./pyproject.toml)）
- **C++20 / CUDA（`12.4` 以上予定）**: 単一ソース 6DoF 物理計算コア（`FP64` Gate A/A+・`FP32` Gate B 切替、Eigen 直接依存禁止）
- **外部疎結合ツール**: 実機動画 2D 計測は `mivio`、非定常 CFD（Stage 2）は独立外部プロセスとして呼出

## 環境構築の手順

現在は Phase 0（要件定義・ガードレール整備段階、`pyproject.toml` は `version = "0.0.0"`・依存未追加）です。

1. リポジトリを取得し、`.gitattributes` に従い改行コードを LF（`*.bat`・`*.cmd` を除く）に統一します（Windows 環境では `git clone -c core.autocrlf=false <repo-url>` または `git config core.autocrlf false` を設定）。
2. Python `3.12.x` を用意します。
3. CI-1（`tools/verify.py` および `.github/workflows/verify.yml`）導入後は、単一検証コマンド `python tools/verify.py`（CI では `uv run --no-cache python tools/verify.py`）で検証を実行します。
4. 可搬データルートはクラウド同期対象外のディレクトリ（Windows では OneDrive 同期対象外など）に配置します（詳細: [.agents/projects.md](./.agents/projects.md)）。

## ディレクトリ構造

```text
milcy_alg_v2/
├── .agents/                 # プロジェクト固有の運用コンテキスト・返信/ラベル規約
│   ├── projects.md
│   └── rules.md
├── .github/                 # Issue / PR テンプレート
│   ├── ISSUE_TEMPLATE/
│   └── PULL_REQUEST_TEMPLATE.md
├── docs/
│   ├── 要件定義/            # 要件定義書（正本）・追跡マトリクス・用語集・チェックリスト
│   └── 基本設計/            # 基本設計書（スタブ配置済み・Phase 0 完了後に整備）
├── .gitattributes           # 改行コード（LF / *.bat・*.cmd 例外）定義
├── .gitignore               # Git 追跡除外定義
├── AGENTS.md                # エージェント運用規約
├── CONTRIBUTING.md          # コーディング・設計ルール
├── KNOWLEDGE.md             # 非規範の再発防止メモ
├── README.md                # 本ファイル
└── pyproject.toml           # Python 3.12 / ruff / pytest 設定
```

## コンポーネントの責務早見表

| パス | 役割・責務 |
| :--- | :--- |
| [`docs/要件定義/main.md`](./docs/要件定義/main.md) | 要件・制約・受け入れ基準・物理記号規約の単一正本 |
| [`docs/基本設計/main.md`](./docs/基本設計/main.md) | 基本設計の正本（スタブ配置済み・Phase 0 完了後に整備） |
| [`CONTRIBUTING.md`](./CONTRIBUTING.md) | コーディング規約・命名規則・改行コード・型/単位契約 |
| [`AGENTS.md`](./AGENTS.md) | 開発原則・PR/レビュー・worktree・ADR 運用規約 |
| [`.agents/projects.md`](./.agents/projects.md) | デフォルトブランチ・検証コマンド・GitHub 運用方針 |
| [`KNOWLEDGE.md`](./KNOWLEDGE.md) | 一度犯したミス・環境固有の罠を記録する非規範メモ |
| [`pyproject.toml`](./pyproject.toml) | Python 3.12 制約および `ruff` / `pytest` の設定 |

## Git と GitHub の運用方法

### ブランチについて

デフォルトブランチは `master` です（`master` への direct / force push は禁止）。作業は短命の作業ブランチを切り、`master` へ PR を作成してマージします。タスク・PR 単位で `git worktree`（`../worktrees/<branch>`、ブランチ名に `/` を含む場合は `-` に置換。詳細は [AGENTS.md](./AGENTS.md)）による分離開発を行います。

| ブランチ名 | 役割 | 派生元 | マージ先 |
| :--- | :--- | :--- | :--- |
| `master` | デフォルトブランチ（確定版） | - | - |
| `feature/*` | 新機能開発 | `master` | `master` |
| `fix/*` | バグ修正 | `master` | `master` |
| `docs/*` | ドキュメント・要件定義更新 | `master` | `master` |
| `chore/*` | 設定・CI・ツール整備 | `master` | `master` |

### コミットメッセージの記法

- `fix:` バグ修正
- `hotfix:` クリティカルなバグ修正
- `add:` 新規機能・ファイル追加
- `update:` 既存機能の改善
- `change:` 仕様変更
- `clean:` リファクタリング・整理
- `chore:` 設定・CI・ツール整備
- `docs:` ドキュメント更新
- `remove:` ファイル・機能削除
- `revert:` 変更取り消し

### Issue・PR・セキュリティ運用

- Issue・PR 作成時は `.github/ISSUE_TEMPLATE/` および `.github/PULL_REQUEST_TEMPLATE.md` を利用し、適切なラベル（`bug` / `enhancement` / `documentation` / `chore`）を付与します。
- 本リポジトリは Public 運用のため、トークン・鍵・環境固有の絶対パスをコミットせず、GitHub の Secret Scanning / Push Protection を有効化する方針です（詳細: [.agents/projects.md](./.agents/projects.md)）。

## プロジェクトを進めるうえでの参考記事

- [要件定義書（目次・正本）](./docs/要件定義/main.md)
- [要件追跡マトリクス](./docs/要件定義/traceability_matrix.md)
- [用語集・物理記号単一正本](./docs/要件定義/glossary.md)
- 旧リポジトリ（コード流用禁止・物理知見参照のみ、`REQ-SCP-006` 準拠）: [minetan1229/Milcy-algorithm](https://github.com/minetan1229/Milcy-algorithm)
- 実機動画 2D 計測ツール: [minetan1229/mivio](https://github.com/minetan1229/mivio)

## ライセンス

Copyright (c) 2026 minetan1229. All Rights Reserved.

現フェーズは閲覧のみ・無断利用不可です（ソースコードおよび文書の無断複製・改変・再配布・利用は許可していません。将来の査読論文公開・OSS 化に向けた依存ライセンス管理方針は [要件定義書 `REQ-SCP-007`](./docs/要件定義/01_scope_and_roadmap.md#req-scp-007) を参照してください）。
