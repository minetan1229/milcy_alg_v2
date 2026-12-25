# milcy_alg_v2 実行 ToDo＆監査トラッカー（v2）

本書は `milcy_alg_v2` の最短クリティカルパス（**初回 Calibration-6 実測 vs GPU 6DOF 縦串比較** → **MVP ゲート** → **Phase 1B 本探索** → **Phase 1C 実機対決・公開**）を 1 項目ずつ監査付きで消化するための実行トラッカーです。

## 1. ステータスと監査ゲート（Audit Gate）ルール

- `[ ]` 未着手
- `[/]` 進行中
- `[x]` **監査合格・完了**

### `[x]` へ進めるための必須 3 条件
1. **前提完了**：記載された「前提」タスクがすべて `[x]` であること。
2. **エビデンス確認**：各タスクの「完了条件（Exit Criteria）」を満たす客観的エビデンス（合意記録・ファイル差分・CI/テスト結果・計測ログ等）が「監査エビデンス」欄に記録されていること。
3. **固定ロール監査 PASS**：6 観点（①全体検証 ②部分検証 ③分野別検証 ④コード検証 ⑤最適化検証 ⑥物理検証）の独立監査で致命的指摘ゼロ（PASS）を確認すること。

## 2. 並列 3 レーン構成

- **レーン A（机上・設計）**：ADR 合意（1行決定＋却下案メモで軽量運用）、`要件定義.md` v1.2.1 凍結、Just-in-Time 基本設計
- **レーン B（Compute PC / Debian 12・800GB・RTX 4060）**：pinned OCI・ビルド基盤・CUDA スモーク・運用ガード・6DOF/VLM 実装・正本データ保全
- **レーン C（実験場＋Main PC Win11 `mivio`・200GB）**：調湿・撮影治具・A4 印刷・製作・`EXT-mivio` 改修・隔離スモーク＆本番計測

凡例：規模 `S`（数時間〜半日） / `M`（1〜2日） / `L`（3日〜1週間）

## 3. 即実行スコープ（M0〜M3）

### M0：方針の軽量合意（ADR 5件 — `要件定義.md` v1.2.1 凍結前の必須ゲート）

- [x] **T-01** `[ADR]` `[S]` `[レーンA]` ADR-1：データ基盤の Phase 1A 最小コア vs Phase 1B 拡張
  - 対象：`REQ-DAT-001..005`
  - 前提：なし
  - やらないこと：SQLite テーブル詳細設計や自動化スクリプト作成
  - 完了条件：Phase 1A 必須（ext4 `0700`/`0600` 3分割・`flight_trial_id` 不変・Sky King 隔離・JSONL・`manifest_core.json` SHA-256）と Phase 1B 先送り（SQLite・`VACUUM INTO`・自動チェーン・月次訓練）の線引きに合意。
  - 監査エビデンス：`基本設計/ADR.md`（ADR-1）確定・ユーザー合意済み・6/6 独立監査反映 PASS

- [x] **T-02** `[ADR]` `[S]` `[レーンA]` ADR-2：物理モデルの段階投入とアブレーション順
  - 対象：`REQ-PHY-001..005`, `REQ-DOM-001..007`
  - 前提：なし
  - やらないこと：詳細数式や係数チューニング
  - 完了条件：初回縦串の最小構成（6DOF＋対称 VLM）と、座屈（`gamma=0.85`）・`sigma_asym`・地面効果・Morris/Sobol の追加順に合意。
  - 監査エビデンス：`基本設計/ADR.md`（ADR-2）確定・ユーザー合意済み・6/6 独立監査反映 PASS

- [x] **T-03** `[ADR]` `[S]` `[レーンA]` ADR-3：`native/` 境界スモークと RK4 本体の切り分け
  - 対象：`REQ-PHY-002`, `REQ-ENV-001`, `REQ-SCP-004/006`
  - 前提：T-02
  - やらないこと：CMakeLists や CUDA カーネル本体の記述
  - 完了条件：Compute PC 専用の最小スモーク合格条件（`float32` 最小カーネル＋`nanobind`＋`-cudart=shared`＋`TF32=off`＋`0-implicit-FP64 SASS`）と RK4 本体の着手ゲートに合意。
  - 監査エビデンス：`基本設計/ADR.md`（ADR-3）確定・ユーザー合意済み・6/6 独立監査反映 PASS

- [x] **T-04** `[ADR]` `[S]` `[レーンA]` ADR-4：隔離 `n=3` スモーク実験と 1-cam / 2-cam 適用範囲
  - 対象：`REQ-EXP-001..006`, `CAL-001`
  - 前提：なし
  - やらないこと：恒久チャンバー造作や詳細マニュアル作成
  - 完了条件：スモーク隔離ルート規約、1-cam 許容範囲（2D `a_x_mps2` 疎通のみ）、本番死守ライン（`n>=8`・24h 調湿・2-cam 同期）に合意。
  - 監査エビデンス：`基本設計/ADR.md`（ADR-4）確定・ユーザー合意済み・6/6 独立監査反映 PASS

- [x] **T-05** `[ADR]` `[S]` `[レーンA]` ADR-5：Vast.ai / マルチノード先送り境界と最小契約
  - 対象：`REQ-RES-004`, `REQ-SEC-001`, `REQ-RES-002/003`
  - 前提：なし
  - やらないこと：Zone B 実行スクリプトや Pre-signed URL 運用詳細
  - 完了条件：初期設計で固定する契約（stateless Philox/Sobol・`eval_eq` 停止条件）と、`>168 rtx4060_eq_gpuh` まで凍結する範囲に合意。
  - 監査エビデンス：`基本設計/ADR.md`（ADR-5）確定・ユーザー合意済み・6/6 独立監査反映 PASS

### M1：要件凍結と Phase 1A 最小基本設計（Just-in-Time）

- [x] **T-06** `[設計]` `[S]` `[レーンA]` `要件定義.md` v1.2.1 反映＆凍結
  - 対象：全49 `REQ-*`, `CAL-001..003`, Ch.7–10, Appendix A/B
  - 前提：T-01, T-02, T-03, T-04, T-05
  - やらないこと：基本設計の詳細（DTO・API 署名）の混入
  - 完了条件：Plan 1 全ロック内容（v1.2.0 からの差分含む）＋ADR-1〜5 が矛盾なく反映・凍結されている。
  - 監査エビデンス：`要件定義.md` v1.2.1（`frozen_v1_2_1`）凍結・機械検証（49 REQ / 3 CAL / Kahn 52/52 0サイクル / 旧値残存0）・6/6 独立監査指摘13点反映 PASS・ユーザー承認済み

- [x] **T-07** `[Quick Win]` `[S]` `[レーンA/B]` `traceability_dag.json`＋Gate A Kahn サイクル検査
  - 対象：Ch.7, `REQ-OPS-006/007`
  - 前提：T-06（T-08/09 と並列可）
  - やらないこと：可視化 UI や重厚な管理ツールの自作
  - 完了条件：全49 `REQ-*` / 3 `CAL-*` の依存 DAG が 0 サイクルで CI を通過する。
  - 監査エビデンス：`traceability_dag.json`（52ノード・72エッジ・0サイクル）・`scripts/check_traceability_dag.py`・`tests/test_traceability_dag.py`（10/10 OK）・`.github/workflows/gate_a_traceability.yml`・`ruff check` PASS・6/6 独立監査反映 PASS・ユーザー承認済み

- [x] **T-08** `[設計]` `[M]` `[レーンA]` 基本設計 Phase 1：システム境界・2PC トポロジ・ビルド/安全ガード
  - 対象：`REQ-ENV-001..002`, `REQ-RES-001..006`, `REQ-OPS-001..007`, `REQ-SEC-001`, `REQ-SCP-006/007`
  - 前提：T-06（完了時に T-07 CI 登録）
  - やらないこと：Phase 1B 以降の Zone B クラウド詳細
  - 完了条件：2PC 責務・pinned OCI・SPDX/MPL-2.0 例外台帳・運用ガード・Main PC 200GB 容量上限の設計書が 6体監査を通過。
  - 監査エビデンス：`基本設計/01_システム境界_2PCトポロジ_ビルド安全ガード.md`（v1.0.0・`approved_v1_0_0`）・6/6 独立監査指摘全反映 PASS・ユーザー承認済み

- [x] **T-09** `[設計]` `[M]` `[レーンA]` 基本設計 Phase 2：Phase 1A データ契約（ID・パス・manifest・隔離）
  - 対象：`REQ-DAT-001..005`（Phase 1A コア）, `CAL-002`
  - 前提：T-06（完了時に T-07 CI 登録）
  - やらないこと：Phase 1B SQLite テーブル詳細・月次リストア自動化
  - 完了条件：ID 規格・ディレクトリ 3 分割・JSONL/`manifest_core.json` スキーマ・Sky King＆スモーク隔離規約が 6体監査を通過。
  - 監査エビデンス：`基本設計/02_Phase1Aデータ契約.md`（v1.0.0・`approved_v1_0_0`）・6/6 独立監査指摘全反映 PASS・ユーザー承認済み

- [x] **T-10** `[設計]` `[M]` `[レーンA]` 基本設計 Phase 3：幾何 AST・最小 6DOF/VLM・実験/`mivio` 契約
  - 対象：`REQ-DOM-001..007`, `REQ-PHY-001..002`, `REQ-EXP-001..006`, `REQ-PRT-001..002`
  - 前提：T-02, T-08, T-09
  - やらないこと：高次物理項（座屈・地面効果・Morris/Sobol）の詳細実装設計
  - 完了条件：幾何 AST・`<typename Real>` 物理契約・数値比較ポリシー（FMA/`fast-math` 禁止・`atol/rtol`）・A4 印刷 DTO・`mivio` Tier 4 出力スキーマが 6体監査を通過。
  - 監査エビデンス：`基本設計/03_幾何AST_最小6DOFVLM_実験mivio契約.md`（v1.0.0・`approved_v1_0_0`）・6/6 独立監査指摘全反映 PASS・ユーザー承認済み

### M2：Quick Wins 先行疎通＆実験セットアップ（依存が解けたものから並列着手）

- [x] **T-11** `[Quick Win]` `[S]` `[レーンB]` 最小 ID・パス契約＆`mivio` 出力バリデータ実装
  - 対象：`REQ-DAT-001`, `REQ-DAT-003`
  - 前提：T-09
  - やらないこと：SQLite インデックスやデータ同期機構
  - 完了条件：Crockford Base32 Luhn mod 32（`0Z`↔`Z0` 例外含む）・`<=120` 文字・Windows 予約語禁止・Tier 4 JSONL スキーマ検証の単体テスト全件通過。
  - 監査エビデンス：`src/milcy/contracts/{ids,paths,mivio}.py`＋`tests/test_contracts.py`（53/53 pytest PASS・Ruff 0 errors）・6/6 独立監査全 Must-Fix 反映 PASS・ユーザー承認済み

- [/] **T-13a** `[Quick Win]` `[S]` `[レーンB]` 2PC 共通ビルド基盤＆データ保全最小セット
  - 対象：`REQ-ENV-001`, `REQ-OPS-006/007`, `REQ-DAT-005`（最小）
  - 前提：T-08
  - やらないこと：月次リストア自動化やクラウド同期の本格運用
  - 完了条件：Compute PC の pinned OCI＋clean temp dir＋Gate A/B CI 枠・2PC 間 RO SFTP/SSH 転送疎通・Main PC 10–15 GB 枠確認・M3 本番動画の PC 外 1 次退避手順が疎通済み。
  - 監査エビデンス：リポジトリ側実装完了（`docker/compute_sm89.Dockerfile`, `docker/oci_pin.json`, `scripts/run_gate_b_oci.sh`, `scripts/check_gate_a.py`, `scripts/backup_verify_local.py`, `docs/ops_2pc_sftp_backup_runbook.md`, `.github/workflows/gate_a.yml`・6/6 独立監査 PASS）。実機待ち：①Compute PC OCI ビルド＆`oci_pin.json` 固定、②2PC RO SFTP/SSH 疎通、③Main PC 10–15 GB 枠確認、④USB/外付け SSD 退避実機確認

- [/] **T-12** `[Quick Win]` `[S]` `[レーンB]` Compute PC 最小 `native/` CUDA 境界スモーク
  - 対象：`REQ-PHY-002`, `REQ-SCP-006`
  - 前提：T-03, T-13a
  - やらないこと：RK4 積分器や VLM 本体の実装
  - 完了条件：pinned OCI 上（Debian 12）で最小 `float32` カーネルが `nanobind`＋`-cudart=shared`＋`TF32=off`＋`0-implicit-FP64 SASS` 検査を通過。
  - 監査エビデンス：リポジトリ側実装完了（`native/cuda/smoke_kernel.{cuh,cu}`, `native/python/bindings.cpp`, `scripts/run_t12_smoke_oci.sh`, `scripts/check_sass_fp64.py`, `scripts/check_native_artifacts.py`, `tests/test_native_boundary_and_sass.py`・6/6 独立監査 PASS）。Compute PC SM89 pinned OCI での `bash scripts/run_gate_b_oci.sh --t12` 実機確認待ち

- [x] **T-13b** `[Quick Win]` `[S]` `[レーンB]` Compute PC 実行時ガード＆異常隔離（最小）
  - 対象：`REQ-OPS-001..004`, `REQ-ENV-002`
  - 前提：T-08, T-13a
  - やらないこと：Webhook 通知や Web ダッシュボード
  - 完了条件：CLI fail-closed・原子チェックポイント（`tmp -> fsync -> rename -> dir fsync`）・温度（`80°C/85°C -> <=75°C & 60s`）/AC/GPU ロック・異常値隔離（`median + 5*MAD`、pending 非削除）の擬似テスト通過。
  - 監査エビデンス：`src/milcy/runtime/{checkpoint,guards,quarantine,cli_guard}.py`＋`tests/test_runtime_guards.py`（Gate A PASS・Ruff 0 errors・68/68 pytest PASS）・6/6 独立監査全 Must-Fix 反映 PASS・ユーザー承認済み

- [ ] **EXT-mivio** `[外部]` `[M]` `[レーンC]` `mivio` 側 Tier 4 契約準拠改修（別リポジトリ）
  - 対象：`REQ-EXP-006`, `REQ-SEC-001`
  - 前提：T-10, T-11
  - やらないこと：`milcy_alg_v2` 側の物理計算・集計ロジックの実装
  - 完了条件：Windows `mivio` が単眼 60fps 2D 座標 TSV（7列）および凍結 20 キー サイドカー JSON（有理数 `avg_frame_rate` CFR 検証・`pts_to_monotonic_anchor` 等、`a_x_mps2` は含めず Python 受入側 `T-14` で算出：`REQ-EXP-006` / `docs/EXT_mivio_contract_v1.md` 準拠）を出力し、T-11 バリデータを通過するタグ版がビルド済み。
  - 監査エビデンス：未記入

- [/] **T-14** `[Quick Win]` `[S]` `[レーンB/C]` `mivio` Tier 4 インジェスト 1サンプル受入疎通
  - 対象：`REQ-EXP-006`, `REQ-DAT-001`
  - 前提：T-11, T-13a, EXT-mivio
  - やらないこと：2カメラ自動同期や 3D 再構成
  - 完了条件：隔離テスト動画1本を RO SFTP pull で受入し、JSONL＋`manifest_core.json` にバリデータ通過状態で格納できる。
  - 監査エビデンス：リポジトリ側実装完了（`src/milcy/ingest/{kinematics_2d,ledger_store,mivio_ingest}.py`・`scripts/ingest_mivio_clip.py`・`docs/EXT_mivio_contract_v1.md`・`tests/test_mivio_ingest.py`・6/6 独立監査全 Must-Fix 反映 PASS・Gate A PASS・Ruff 0）。`EXT-mivio` タグ版＋実機 RO SFTP 1サンプル疎通待ち

- [ ] **T-15** `[実験]` `[M]` `[レーンC]` 撮影・調湿・物性計測環境の最小セットアップ（最速並列可）
  - 対象：`REQ-EXP-002..004`
  - 前提：T-04（本番撮影前に T-10 適合確認）
  - やらないこと：本番6機体の大量製作・恒久チャンバー造作
  - 完了条件：24時間調湿環境（取り出し〜投擲の時間窓と温湿度記録）・0.01g 級の質量/重心計測手順・較正バー（既知長）・2カメラ LED 同期（`Δt_sync` 確認）と再投影誤差確認がテストクリップで完了。
  - 監査エビデンス：未記入

### M3：初回 Calibration-6 実測 vs GPU 6DOF 縦串比較（最初の核心マイルストーン）

- [x] **T-16** `[実装]` `[M]` `[レーンB/C]` 幾何 AST（`REQ-DOM-002`）＋A4 100% 印刷パック＆検査シート
  - 対象：`REQ-DOM-001..007`, `REQ-PRT-001..002`
  - 前提：T-10, T-11
  - やらないこと：自動幾何最適化・新規機体探索
  - 完了条件：Calibration-6 全6機体が AST から A4 100% PDF＋寸法検査シートとして出力され、実寸印刷チェックに合格。
  - 監査エビデンス：`src/milcy/geometry/{ast,calibration6,print_pack}.py`＋`tests/test_geometry_ast_and_print_pack.py`（決定論的 A4 100% ベクタ PDF・寸法検査シート生成・6/6 独立監査 PASS・ユーザー承認済み；`T-19`/`T-20a` 着手前に物理印刷 `±0.5 mm` 実測値を記録）

- [x] **T-17** `[実装]` `[M]` `[レーンB]` 最小 6DOF＋対称 VLM：CPU FP64 基準実装（Gate A＋`nvcc` ビルド互換）
  - 対象：`REQ-PHY-001..002`, `REQ-SCP-004`
  - 前提：T-02, T-10, T-13a, T-16
  - やらないこと：CUDA 最適化・座屈・`sigma_asym`・地面効果
  - 完了条件：単一 `<typename Real>` 実装が (1) 無空気極限（`rho=0`）エネルギー保存・解析解一致、(2) 散逸系の仕事-エネルギー収支一致、(3) `beta=0` 対称性、(4) 定常滑空トリム解、(5) `dt` 収束次数、(6) `nvcc` 警告ゼロビルド（build-only）を全通過。
  - 監査エビデンス：`native/include/milcy/{math_ops,kirchhoff_6dof,vlm_aero}.hpp`・`native/cuda/physics_compile_check.cu`・`native/tests/test_physics_gate_a.cpp`・`src/milcy/physics/{mass_properties,gate_a_runner}.py`・`tests/test_physics_gate_a.py`（Check1〜7 PASS・`ctest` 2/2 PASS・Ruff 0・pytest 137/137 PASS・6/6 独立監査全 Must-Fix 反映 PASS・ユーザー承認済み）

- [/] **T-18** `[実装]` `[M]` `[レーンB]` 最小 6DOF＋対称 VLM：CUDA FP32 実装＆Gate B 整合検証
  - 対象：`REQ-PHY-002`, `REQ-SCP-004/006`
  - 前提：T-12, T-13b, T-17
  - やらないこと：高次物理項・マルチ GPU 分散
  - 完了条件：Compute PC（SM89）で `0-implicit-FP64 SASS` 合格、AIC 残差・クォータニオン正規化誤差・代表滑空時間での Gate A vs Gate B 差分が T-10 の `atol/rtol` 内に収まる。
  - 監査エビデンス：`native/include/milcy/batch_sim_6dof.hpp`・`native/cuda/physics_batch_kernel.{cuh,cu}`・`native/tests/test_physics_gate_b_parity.cpp`・`src/milcy/physics/gate_b_parity.py`・`scripts/run_t18_gate_b_oci.sh`・`tests/test_physics_gate_b_parity.py`（リポジトリ側実装・L1〜L4 CPU FP64 vs FP32 整合＆2-pass `dt/2` 圧縮＆フェイルクローズ検証・Ruff 0・pytest 149/149 PASS・Gate A PASS・6/6 独立監査全 Must-Fix 反映完了；Compute PC SM89 pinned OCI での `bash scripts/run_gate_b_oci.sh --t18`（または一括 `--all`）実行・`0-implicit-FP64 SASS` 実機確認待ち）

- [ ] **T-19** `[実験]` `[S]` `[レーンB/C]` 隔離 `n=3` スモーク実験＆エンドツーエンド疎通
  - 対象：`REQ-EXP-001..006`, `REQ-OPS-002/003`
  - 前提：T-11, T-13b, T-14, T-15, T-16
  - やらないこと：本番 `manifest_core.json` や `CAL-001` 統計への混入
  - 完了条件：代表1機体×`n=3` で「印刷→製作→実測質量/CG→2-cam 撮影→`mivio` 抽出→異常値/欠損検出発火確認→Compute PC 隔離領域保存」が完走し、本番領域への書き込み 0 件。
  - 監査エビデンス：未記入

- [ ] **T-20a** `[実験]` `[L]` `[レーンC]` 本番 Calibration-6 実験＆QC 確定（`n>=8`・24h 調湿・2-cam）
  - 対象：`REQ-EXP-001..006`, `CAL-001..003`
  - 前提：T-19
  - やらないこと：Sky King `held_out_readonly` の開封・参照
  - 完了条件：Calibration-6 全6機体（`n>=8`・24h 調湿・許容時間窓内計測・実測質量/CG・2-cam 同期・無風確認）の生データと PC 外バックアップが確定。
  - 監査エビデンス：未記入

- [ ] **T-20b** `[実装]` `[S]` `[レーンB]` 初回 Sim-vs-Real ベースライン比較＆`phase1a` manifest 出力
  - 対象：`CAL-001..003`, `REQ-SCP-001`
  - 前提：T-18, T-20a
  - やらないこと：比較結果に合わせたモデル即席チューニング
  - 完了条件：初期条件不確かさ伝播（エラーバー）込みの初回 Sim-vs-Real 誤差レポートと `calibration_manifest.phase1a.json` が出力され、M3 出口のトレーサビリティ CI が通過。
  - 監査エビデンス：未記入

## 4. バックログ（M4〜M6：M3 初回比較の結果を見て詳細化・着手）

### M4：物理モデル拡張＆MVP ゲート判定

- [ ] **T-21a** `[実装]` `[L]` `[レーンB]` 物理アブレーション拡張＆Calibration-6 LOO 凍結
  - 対象：`REQ-PHY-003..005`, `CAL-001..003` / 前提：T-20b
  - やらないこと：効果検証なしでの全項一括投入・Sky King 参照
  - 完了条件：固定 Phase 1A 分割上で `gamma=0.85`・`sigma_asym`・地面効果・Morris/Sobol を順次検証し、LOO 内で前処理・パラメータ・評価コードをハッシュ凍結。
  - 監査エビデンス：未記入

- [ ] **T-21b** `[実験+判定]` `[S]` `[レーンB/C]` 1-shot Sky King Held-Out 判定（MVP ゲート）
  - 対象：`REQ-SCP-001`, `REQ-PHY-005` / 前提：T-21a（凍結済み）
  - やらないこと：結果閲覧後の再調整・再実行
  - 完了条件：凍結済みモデルで 1-shot 判定を実施。Reopen Gate（`m=6`）発火時は Sky King を「消費済み（再調整・再利用不可）」として記録。
  - 監査エビデンス：未記入

### M5：Phase 1B 本探索＆データガバナンス拡張

- [ ] **T-22a** `[設計+実装]` `[M]` `[レーンA/B]` 基本設計 Phase 4〜10 完遂（Just-in-Time）＆探索目的関数実装
  - 対象：`REQ-DOM-003/006/007`, `REQ-SCP-005`, `CAL-002` / 前提：T-21b
  - やらないこと：不要フェーズの過剰設計
  - 完了条件：必要な設計章のみ確定し、`CVaR_10`（`R=5..16`）・RQMC・停滞判定（`N_max` / `N_stag_start`）・多様性軸を実装・単体検証済み。
  - 監査エビデンス：未記入

- [ ] **T-22b** `[実装]` `[M]` `[レーンB]` Phase 1B データガバナンス拡張＆条件付き Vast.ai 解放
  - 対象：`REQ-DAT-002..005`, `REQ-RES-004`, `REQ-SEC-001` / 前提：T-01, T-05, T-22a
  - やらないこと：`<= 168 rtx4060_eq_gpuh` の範囲内での Vast.ai 早期構築
  - 完了条件：SQLite 派生 DB・`VACUUM INTO` RO 同期・自動ハッシュチェーン・3-2-1 定期復元訓練が稼働し、発動条件を満たした場合のみ Zone B バーストを解放。
  - 監査エビデンス：未記入

- [ ] **T-22c** `[実装]` `[L]` `[レーンB]` Phase 1B 本探索実行＆Top 50 Out-of-Sample 再評価
  - 対象：`REQ-DOM-006`, `REQ-SCP-005`, `REQ-RES-003/005` / 前提：T-22a, T-22b
  - やらないこと：別シード検証なしでの候補採用
  - 完了条件：本探索を実行し、Top 50 候補の別シード再評価（劣化許容内）と実機対決向け候補設計を確定。
  - 監査エビデンス：未記入

### M6：Phase 1C 実機対決・論文/公開パッケージ

- [ ] **T-23** `[実験+実装]` `[L]` `[レーンB/C]` Phase 1C 実機対決・公開パッケージ作成
  - 対象：`REQ-SCP-001..003`, `REQ-SCP-007/008`, `CAL-003` / 前提：T-22c
  - やらないこと：生動画原本への直接メタデータ上書き・未スクラブ公開
  - 完了条件：事前登録プロトコルに基づく実機対決（`m=1` 置換検定＋Fisher 検定、`n>=8`、`calibration_manifest.phase1c.json`、`SE_real`/`SE_sim`）と、公開用パッケージ（`ffmpeg -map_metadata -1` 公開コピー・秘密スクラブ 0 件・サードパーティライセンス通知）を完遂。
  - 監査エビデンス：未記入

## 5. 監査ログ（Audit Log）

| ToDo ID | 完了日 (UTC) | 監査結果 | 監査エビデンス / 備考 |
| :--- | :--- | :--- | :--- |
| T-01 | 2026-12-25 | 6/6 PASS | `基本設計/ADR.md` ADR-1 確定（1A最小コア＋ローカル1コマンド退避＋Sky King物理オフライン基本＋1B互換エンベロープ予約） |
| T-02 | 2026-12-25 | 6/6 PASS | `基本設計/ADR.md` ADR-2 確定（P0に慣性テンソル・局所角速度減衰・失速/剥離抗力追加、`AeroModel` Strategy+`if constexpr`、P0→Morris→座屈→非対称→地面効果→Sobol順＋LOO採否ゲート） |
| T-03 | 2026-12-25 | 6/6 PASS | `基本設計/ADR.md` ADR-3 確定（CMake 3層分離+`89-real`+`Shared`、`--ftz=false/--prec-div/--prec-sqrt/--fmad`、SASSシンボル単位+ネガティブテスト、`readelf`/`nm`/`.whl`非同梱、`B=1/4096` SoA境界） |
| T-04 | 2026-12-25 | 6/6 PASS | `基本設計/ADR.md` ADR-4 確定（正規12+1 ID維持+メタデータ二重隔離、`mivio`単眼2D限定/Python 3D分離、T-19 2-cam+封印dry-run必須、サブフレーム同期/シャッター基準、RCBD乱塊法+事後ブラインド） |
| T-05 | 2026-12-25 | 6/6 PASS | `基本設計/ADR.md` ADR-5 確定（CRN分離`crn_key`/`design_key`、純粋Worker I/O境界+`pickle`禁止、`eval_eq`来歴、軽量単機パリティ検証、2段階解放+Unlock Checklist） |
| T-06 | 2026-12-25 | 6/6 PASS | `要件定義.md` v1.2.1（`frozen_v1_2_1`）凍結（Plan 1 全6バッチ＋ADR-1〜5反映、機械検証52/52 0サイクル、6体監査指摘13点反映済み） |
| T-07 | 2026-12-25 | 6/6 PASS | `traceability_dag.json`（52ノード・72エッジ・0サイクル）＋Kahn検査・10単体テスト・GHA最小権限常時実行・Ruff PASS |
| T-08 | 2026-12-25 | 6/6 PASS | `基本設計/01_システム境界_2PCトポロジ_ビルド安全ガード.md` v1.0.0 確定（`pending`背圧・AC 3層停止・`flock`・対称FP64/FP32・NaNセーフL/D・WSL2/SFTP境界等 6/6監査全反映） |
| T-09 | 2026-12-25 | 6/6 PASS | `基本設計/02_Phase1Aデータ契約.md` v1.0.0 確定（増分`media_pool`・キャッシュ回避照合・RFC 8785 `design_id`・CSPRNG 60bit・`production`/`smoke` seq分離・閉じたtombstone・Sky King暗号学的結合/`peek=consume`等 6/6監査全反映） |
| T-10 | 2026-12-25 | 6/6 PASS | `基本設計/03_幾何AST_最小6DOFVLM_実験mivio契約.md` v1.0.0 確定（平坦/3D可展性分離・Kirchhoff 6×6・対称/反対称VLM・$N\le 64$/$K_\Gamma$/`design_major` SoA・`mivio` JSON+TSV・3D 2次OLS＆2点$\theta_0$観測等 6/6監査全反映） |
| T-11 | 2026-12-25 | 6/6 PASS | `src/milcy/contracts/{ids,paths,mivio}.py`＋`tests/test_contracts.py`（53/53 pytest PASS・Ruff 0 errors・巨大float/FIFO O_NONBLOCK/1e400/1cam LED排他/整数FPS＆nsギャップ等 6/6監査全反映） |
| T-13b | 2026-12-25 | 6/6 PASS | `src/milcy/runtime/{checkpoint,guards,quarantine,cli_guard}.py`＋`tests/test_runtime_guards.py`（fchmod先実行/センサー欠損タイマーリセット/INVALID_TELEMETRY/200窓境界/resolved優先退避/O_NOFOLLOW+fstat監査ログ等 6/6監査全反映・68/68 pytest PASS） |
| T-16 | 2026-12-25 | 6/6（①〜⑥） | 対称性抜け道・型・負歪み・露出ID後部移設・対角線非干渉化・L3独立検証・invariant=1決定性・自動改ページ反映、Gate A PASS・Ruff 0・pytest 132/132 PASS | 承認済（`go`） |
| T-17 | 2026-12-25 | 6/6 PASS | CPU FP64 Kirchhoff 6DOF + 対称 VLM 基準実装（Check1〜7全合格・FP32 L2パリティ・`nvcc`互換TU・6/6独立監査全Must-Fix反映・Gate A/Ruff/ctest/pytest全合格・ユーザー承認済） |
| 2026-12-25 | T-18（リポジトリ側実装） | 6/6 独立監査完了（全 Must-Fix 反映・再検証 PASS） | 2026-12-25（実機 SM89 OCI 実行待ち・`[/]` 維持） |
