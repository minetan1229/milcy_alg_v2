# milcy_alg_v2

紙飛行機の幾何 AST・最小 6DOF/VLM 物理評価・実機 `mivio` 2-cam 計測・探索パイプラインをクリーンルーム再設計するモノリポです。

## 4 層アーキテクチャ（単方向依存）

| 層 | 配置 | 主責務 |
| :--- | :--- | :--- |
| L1: 物理コア | `native/` (C++20 / CUDA SM89) | 単一 `<typename Real>` 物理評価器（CPU FP64 / CUDA FP32）・`nanobind` 境界 |
| L2: オーケストレータ | `src/milcy/` (Python 3.12) | ID/パス/`mivio` 契約、幾何 AST、探索制御、安全床監視、`LocalStore` |
| L3: 周辺ツール | `src/milcy_tools/` | A4 100% 印刷パック、`mivio` Tier 4 インジェスト、比較レポート |
| L4: 基盤・CI | `scripts/`, `tests/`, `.github/`, `docker/` | Gate A/B 自動検査、`traceability_dag.json` Kahn 検査、pinned OCI |

## 2 PC トポロジ（Phase 1A）

- **Main PC（Win11 + WSL2 Debian 12）**: 設計・UX・`mivio` 2D 計測・CPU テスト（`replica_readonly`・目安 10–15 GB・CUDA ビルド非実行）。
- **Compute PC（ベアメタル Debian 12 + RTX 4060 SM89）**: Layer 2 pinned OCI での CUDA ビルド/実行・Gate B CI・探索正本・大容量動画保管。

## 開発・検証コマンド（Gate A ローカル実行）

```bash
python3 scripts/check_traceability_dag.py
python3 scripts/check_gate_a.py
ruff check src tests scripts
pytest -v
```

## 設計・運用ドキュメント

- 要件定義: `docs/要件定義/main.md`（`frozen_v1_2_1`）
- 基本設計: `docs/基本設計/main.md`・`docs/基本設計/ADR.md`・`docs/基本設計/01〜03`
- 進捗・監査ゲート: `docs/基本設計/TODO.md`
- 2 PC 運用・バックアップ手順: `docs/ops_2pc_sftp_backup_runbook.md`
- 開発規約: `CONTRIBUTING.md`
