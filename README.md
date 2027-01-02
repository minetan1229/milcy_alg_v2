# milcy_alg_v2

紙飛行機の滞空時間最大化に向けた 6DoF 物理シミュレーション・探索・実機検証基盤（クリーンルーム再設計版）。

## 現在の開発ステータス

現在は **要件定義〜Phase 0（機械的ガードレール整備）** の段階です。

- 稼働中: 要件定義・基本設計・ADR ドキュメント整備、Python 検証ツール（`tools/verify.py`）、PR 運用 CLI（`tools/pr_ops.py`）、基本 CI（`.github/workflows/verify.yml`）
- 未実装（境界 1 以降で構築予定）: C++20 / CUDA 物理計算コア、CMake ビルド定義および C++ 向け静的解析・テストゲート

## 開発ステージ概要

- **Stage 1（1.50 m 穏やか手投げ・第 1 論文完成）**: Phase 0（機械的ガードレール）→ 境界 1（CPU/CUDA 単一ソース 6DoF 物理コア・Gate A/A+/B）→ 境界 2/3（定番 6 機体実測校正・5 速度重み付き平均 `CVaR_10` 単一スカラー最大化探索・独立ホールドアウト検証）。
- **Stage 2（全力上投げ `15–22 m/s`・仰角 `45–80°`）**: 低次元準静的空力弾性＋経験的非定常失速＋上位候補の非定常 CFD（URANS）裏付けハイブリッド（探索ループ内フル 2-Way FSI は除外）。

## 技術構成

- **Python 3.12.x（稼働中）**: オーケストレーション・検証ツール（`ruff` / `mypy --strict` / `pytest`）
- **C++20 / CUDA 12.x（境界 1 で導入予定）**: CPU/CUDA 単一ソース物理計算コア

## リポジトリ構成

- `docs/`: 要件定義書（`docs/要件定義/`）、基本設計（`docs/基本設計/`）、ADR（`docs/adr/`）、ドキュメント制作ガイド
- `tools/`: 単一検証エントリポイント（`tools/verify.py`）、PR 運用 CLI（`tools/pr_ops.py`）、知見管理 CLI（`tools/knowledge.py`）
- `tests/`: 自動テスト（Tier 別サブディレクトリ構成）
- `.github/`: GitHub Actions ワークフロー（`verify.yml`）および Issue/PR テンプレート
- `.agents/`: エージェント運用コンテキスト・ルール
- `pyproject.toml`: Python 3.12 および `ruff` / `mypy` / `pytest` 設定

## ローカル検証

CI（`.github/workflows/verify.yml`）と同じ単一検証エントリポイントをローカルで実行できます。

```bash
uv run --no-cache --python 3.12 \
  --with "ruff==0.17.6" --with "mypy==2.4.1" --with "pytest==9.2.0" \
  python -I tools/verify.py
```

途中停止（fail-fast）せず全チェックを通しで実行する場合は末尾に `--all` を付与します。

## ドキュメント

- [要件定義書](./docs/要件定義/main.md)
- [ドキュメント制作ガイド](./docs/documentation_guide.md)（非規範：配置・検証・テンプレート／仕様正本は `docs/要件定義/`）
- [プロジェクト運用コンテキスト](./.agents/projects.md)
- [コーディングルール](./CONTRIBUTING.md)
- [エージェント運用規約](./AGENTS.md)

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
