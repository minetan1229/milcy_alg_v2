# ADR-20270101-02: 実行基盤・決定論ビルド・依存境界・クリーンルーム移行

- `adr_id`: `20270101-02`
- `created_at`: `2027-01-01T09:30:00Z`
- `status`: `accepted`
- `binding_role`: `adr`
- `supersedes`: `none`
- `source_requirements`: `REQ-ENV-001, REQ-ENV-002, REQ-SCP-004, REQ-SCP-006, REQ-SCP-007, REQ-RES-005`

## 1. 背景・課題（Why）

- GPU 探索のスループットと GPU 非搭載 CI（`ubuntu-latest`）での Gate A/A+ 検証を両立させつつ、旧 v1 で破綻した CPU/GPU 重複物理実装・ライセンス衝突・環境間数値ドリフトを構造的に防ぐ必要がある（[05_runtime_and_compute.md](../要件定義/05_runtime_and_compute.md#req-env-001), [01_scope_and_roadmap.md](../要件定義/01_scope_and_roadmap.md#req-scp-007)）。
- 暗黙の FMA 縮約・TF32 自動有効化・浮動小数点 `atomicAdd` による非決定並列リダクションは、同一環境再現およびクロスプラットフォーム丸め差検証を破壊する。

## 2. 決定内容（What）

- **2 言語・単一ソース構成**: オーケストレーション・実験解析・CLI は **Python 3.12 系**、物理評価カーネルは **C++20 / CUDA 12.x 系単一ソース** へ固定する（正確なバージョン下限・上限は [REQ-ENV-001](../要件定義/05_runtime_and_compute.md#req-env-001) 正本参照）。CPU 実行は同一単一ソースから透過的にビルドし、CPU 専用の別物理実装を禁止する（[REQ-ENV-002](../要件定義/05_runtime_and_compute.md#req-env-002)）。
- **決定論ビルド方針**: 暗黙の `fast-math`・FMA 縮約・浮動小数点 `atomicAdd` を禁止し、実行時 `tf32_enabled: false` およびホスト C++ / `nvcc` 双方の厳密浮動小数点フラグ（具体フラグ一覧は [REQ-ENV-001](../要件定義/05_runtime_and_compute.md#req-env-001) 正本参照）をビルド定義で強制する。Gate A/A+（FP64）と Gate B（FP32）は同一ロジックの精度切替とステートレス乱数で実行する。
- **ライセンス・依存境界（Eigen 直接依存禁止）**: 現フェーズは All Rights Reserved とし、配布・公開時はサードパーティライセンス通知を必須同梱する。直接・推移的依存は [REQ-SCP-007](../要件定義/01_scope_and_roadmap.md#req-scp-007) の寛容型 SPDX 許可リストのみ無条件許可、`MPL-2.0` は未改変推移的依存＋手動例外台帳のみ、`LGPL`/`GPL` は独立外部プロセス呼出のみ、CUDA ランタイム群は配布物非同梱とする。**Eigen への直接依存を禁止** し、ホスト C++ および `nvcc` の全翻訳単位へ `-DEIGEN_MPL2_ONLY` を無条件常時付与する（独自 `.d` / `/showIncludes` ヘッダ走査は不採用）。
- **クリーンルーム移行と単方向依存**: 旧 `Milcy-algorithm`（v1）からのソースファイル複製・流用を全面禁止し、検証済み物理定数・座標規約・Sim-to-Real 分析のみ出典付きで参照する（[REQ-SCP-006](../要件定義/01_scope_and_roadmap.md#req-scp-006)）。また周辺ツールからコア凍結エクスポートへの単方向参照のみ許可し、物理カーネル内の I/O・乱数種生成・探索依存を禁止する（[REQ-SCP-004](../要件定義/01_scope_and_roadmap.md#req-scp-004)）。
- **不採用とした代替案**:
  - **Pure Python / JAX / PyTorch 単独物理実装**: 6×6 固定小行列ソルバの細粒度決定論制御に劣り、依存グラフも肥大化するため不採用。
  - **CPU 用 Python 実装＋GPU 用 CUDA 実装の二重保守**: v1 の多重バックエンド破綻を再発させるため不採用。
  - **Eigen 直接採用＋独自 `compile_commands.json` / `.d` 走査**: 6×6 ソルバに対してライセンス監視・ビルド検査コストが過大なため不採用。

## 3. 影響範囲と検証基準（How Verify）

- **影響範囲**: `pyproject.toml`・`uv.lock`・`CMakeLists.txt`・`src/`・`.github/workflows/verify.yml`・`tools/verify.py`。
- **検証手段**:
  - Linux CPU 互換 CI（Windows 互換はローカル実機または手動トリガへ分離）でロックファイル再現構築、`REQ-ENV-001`・`REQ-SCP-007` 所定の全必須ビルドフラグ（ホスト C++ および `nvcc` 双方の `-DEIGEN_MPL2_ONLY` 含む）検査、Python＋C++20/CUDA SPDX 検査、ライセンス通知生成、静的依存グラフ検査（違反 0 件・CPU 重複実装 0 件）、および旧 v1 非複製検査（コピーファイル 0 件＋設計書出典一覧）を確認する。
  - GPU 環境で CUDA 12.x 範囲・`tf32_enabled: false`・丸め差回帰テスト（同一環境厳密一致［対象精度 ULP 定義含む］とクロスプラットフォーム `rtol`/`atol` 許容差の分離評価、[REQ-RES-005](../要件定義/05_runtime_and_compute.md#req-res-005)）を確認する。
- **再検討トリガー**: CUDA 13.x へのメジャー移行時、または Stage 2 で別ソルバ基盤が必要となった場合に新 ADR を起票する。
