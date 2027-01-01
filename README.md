# milcy_alg_v2

紙飛行機の滞空時間最大化に向けた 6DoF 物理シミュレーション・探索・実機検証基盤（クリーンルーム再設計版）。

## クイックスタート（初回セットアップ 3 ステップ）

Python 3.12・Git・`uv`（または `ruff` / `mypy` / `pytest`）が入った環境では、次の 3 ステップで初期設定と検証ゲート疎通を完了できます（Windows PowerShell では `python3` を `py -3.12`、データパスを `C:\milcy_data` 等に読み替え、必要に応じて `$env:MILCY_DATA_ROOT = "C:\milcy_data"` を設定してください）。

```bash
# 1. リポジトリ固有の Git 設定（LF/日本語パス）と可搬データ 4 領域の初期化（リポジトリ外・クラウド同期外を指定）
python3 -I tools/setup_local.py --apply-git-config --init-data-root --data-root /path/to/milcy_data

# 2. ローカル環境の読み取り専用診断（MILCY_DATA_ROOT を環境変数設定した場合は --data-root 省略可）
python3 -I tools/setup_local.py --doctor --data-root /path/to/milcy_data

# 3. リポジトリ横断検証ゲート（CI と同一構成。ruff/mypy/pytest 導入済み環境では python3 -I tools/verify.py も可）
uv run --no-cache --python 3.12 --with "ruff==0.17.6" --with "mypy==2.4.1" --with "pytest==9.2.0" python -I tools/verify.py
```

## 開発ステージ概要

- **Stage 1（1.50 m 穏やか手投げ・滞空時間での第 1 論文完成）**: Phase 0（機械的ガードレール）→ 境界 1（CPU/CUDA 単一ソース 6DoF 物理コア・Gate A/A+/B）→ 境界 2/3（定番 6 機体実測校正・5 速度重み付き平均 `CVaR_10` 単一スカラー最大化探索・独立ホールドアウト検証）。
- **Stage 2（全力上投げ `15–22 m/s`・仰角 `45–80°`）**: 低次元準静的空力弾性＋経験的非定常失速＋上位候補の非定常 CFD（URANS）裏付けハイブリッド（探索ループ内フル 2-Way FSI は除外）。

## ドキュメント

- [要件定義書](./docs/要件定義/main.md)
- [プロジェクト進捗・検証 ToDo](./docs/要件定義/todo.md)
- [ドキュメント制作ガイド](./docs/documentation_guide.md)（非規範：配置・検証・テンプレート／仕様正本は `docs/要件定義/`）
- [プロジェクト運用コンテキスト](./.agents/projects.md)
- [コーディングルール](./CONTRIBUTING.md)
- [エージェント運用規約](./AGENTS.md)

## 技術構成（予定）

- Python 3.12.x（オーケストレーション・検証）
- C++20 / CUDA（単一ソース物理計算コア）

## ブランチ・PR・セキュリティ運用

デフォルトブランチは `master` です。作業は短命の作業ブランチ（`feature/*`, `fix/*`, `docs/*`, `chore/*` 等）を切り、`master` へ PR を作成してマージします。本リポジトリは Public 運用のため、トークン・鍵・環境固有パスをコミットせず、GitHub の Secret Scanning / Push Protection を有効化します。

### コミットメッセージの接頭辞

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

## ライセンス

All Rights Reserved.
