# milcy_alg_v2

紙飛行機の滞空時間最大化に向けた 6DoF 物理シミュレーション・探索・実機検証基盤（クリーンルーム再設計版）。

## 開発ステージ概要

- **Stage 1（基盤整備・物理コア検証）**: 要件定義・基本設計・検証ハーネス（`tools/verify.py` / `verify-ci`）・CPU/CUDA 単一ソース 6DoF 物理コアおよび実験計測パイプラインの確立。
- **Stage 2（探索・実機検証ループ）**: 多目的探索（CMA-ES 等）・印刷用設計図生成・実機飛行計測とホールドアウト検証による反復改善。

## ドキュメント

- [要件定義書](./docs/要件定義/main.md)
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
