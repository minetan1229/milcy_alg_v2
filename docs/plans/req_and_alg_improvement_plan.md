# 要件定義・前提アルゴリズム改善実装計画（影響度「中」「大」）

- `document_version`: `1.0.0`
- `created_at`: `2027-01-01T13:06:00Z`
- `updated_at`: `2027-01-01T13:06:00Z`
- `status`: `active`
- `binding_role`: `design_or_plan`
- `source_requirements`: `REQ-SCP-005, REQ-DOM-006, REQ-PHY-001, REQ-PHY-005, REQ-EXP-006, REQ-ENV-001, REQ-DAT-001, REQ-OPS-002, CAL-001`

## 1. 目的・前提・スコープ（Why / What / How Verify）

- **why**: 要件定義・前提アルゴリズム客観監査で確定した影響度「中」6 件・影響度「大」1 件について、Phase 0〜境界 3-b の各ゲートへ安全に落とし込む実行計画・PR 分割・検証基準を固定するため（影響度「小」2 件は別 PR にて反映済み）。
- **what**:
  - **In Scope**: カテゴリ A の要件明確化 4 件（`H-A3`, `H-A4`, `H-A5`, `H-A6`）、カテゴリ B の数値・統計・計測アルゴリズム設計 3 件（`H-B1`, `H-B2`, `H-B3`）、および関連 ADR（[ADR-20270101-06](../adr/20270101-06-solver-prefactorization-cvar-and-ols-mitigation.md)）と申し送り文書の整備。
  - **Out of Scope**: 監査で「未確定（要人間判断）」となった `H-B4`（サロゲート解禁閾値 25,000〜100,000 評価の緩和検討）の要件改変（境界 1〜2 の GPU 実測データ取得後に再評価する）、および `src/` 本流コードの早期実装（Phase 0 出口ゲート通過後に着手）。
- **how_verify**:
  - 全文書 PR で `python3 tools/verify.py --base-ref origin/master` 全項目 PASS、および独立ブラインドレビュー（`tools/pr_ops.py review --event COMMENT`）通過。
  - 境界 1〜3-a の各実装 PR で Gate A/A+/B 単体テスト・OLS 異常注入テスト・FP64/FP32 パリティ・境界 2 実測比較レポートにより定量合格を確認する。

## 2. 全体ロードマップと依存関係図

### 2.1 フェーズ別適用マップ（Mermaid）

```mermaid
flowchart LR
  P0["Phase 0: 要件・ADR確定"] --> B1["境界 1: 基本設計・Provisional実装"]
  B1 --> B2["境界 2: Smoke Gate (12-24投)"]
  B2 --> B3a["境界 3-a: Calibrated確立"]
  B3a --> B3b["境界 3-b: 本探索"]

  P0 -. "PR-A (要件4件)" .-> HA["H-A3 / H-A4 / H-A5 / H-A6"]
  P0 -. "PR-B (ADR-06・計画)" .-> HB["H-B1(SE安定化) / H-B2 / H-B3(2案)"]
  B1 -. "物理カーネル実装" .-> B1_T["H-B2 事前Cholesky + Gate A(H-A3) + 停滞式(H-A4)"]
  B2 -. "実測比較" .-> B2_T["H-B3 案1(t_mid) vs 案2(EiV) 選定"]
  B3a -. "ベンチ検証" .-> B3a_T["H-B1 2段階CRNレーシング偽陰性検証"]
  B3a -. "実測取得後判断" .-> HB4["H-B4 サロゲート閾値再評価(保留)"]
```

### 2.2 対象 7 項目＋保留 1 項目の詳細スケジュール

| ID | 影響度 | 適用時期 | 担当トラック | 対象文書・コンポーネント | 定量合格・完了ゲート |
| --- | --- | --- | --- | --- | --- |
| `H-A3` | 中 | Phase 0 → 境界 1 | Track P | `03_physics_and_gates.md`, `handoff_basic_design.md` | Gate A 対称 5 状態量＋力/モーメント無次元残差 $\le 10^{-10}$ を `physics_invariants.json` へ凍結 |
| `H-A4` | 中 | Phase 0 → 境界 1 | Track O | `01_scope_and_roadmap.md`, `handoff_basic_design.md` | `W = clamp(floor(0.25*n), W_min, 10_000)`・`J_best(n) - J_best(n-W)`・`n >= W_min + 1` 単体テスト合格 |
| `H-A5` | 中 | Phase 0 → 境界 1 | Track E | `04_experiment_and_print.md`, `acceptance_checklist.md` | 全区分共通の離手前フレーム除外（`PTS_sec >= PTS_t0_sec`）の異常注入テスト 100% 合格 |
| `H-A6` | 中 | Phase 0 → 境界 1 | Track D | `06_data_operations_security.md`, `acceptance_checklist.md` | `REQ-OPS-002` / `REQ-DAT-001` の What/How 分離と全構成要素 symlink/junction 拒否テスト 100% 合格 |
| `H-B2` | 中 | Phase 0（ADR）→ 境界 1 | Track P | `ADR-06`, `src/milcy/physics/kernel/` | 時間ループ外 1 回対角スケーリング付き Cholesky 事前分解で Gate A/B パリティ合格・速度改善確認 |
| `H-B3` | 中 | Phase 0（ADR/申送）→ 境界 2 | Track E | `ADR-06`, `handoff_experiment_protocol.md` | 境界 2 実測で案 ①（$t_{\text{mid}}$ シフト）vs 案 ②（EiV 補正）を比較し境界 3-a 前に事前登録凍結 |
| `H-B1` | 大 | 段階導入（境界 1 → 3-b 前） | Track O | `ADR-06`, `src/milcy/search/` | 境界 1 で統合 $N=128$ 推定＋$R \ge 8$ SE 導入；境界 3-b 前に 2 段階レーシング偽陰性検証→新 ADR |
| `H-B4` | 未確定 | 境界 1〜2 実測後 | Track O | 保留（本計画では要件変更せず） | GPU 実測スループット・無効形状率ベンチマーク取得後に人間判断 |

## 3. 主要技術パイプライン設計図（Mermaid）

### 3.1 `H-B2` 事前 Cholesky 分解付き RK4 評価パイプライン（Track P）

```mermaid
flowchart TD
  IN["機体入力: 質量行列 M_b, 付加質量 M_a"] --> CHECK["対称性・正定値性・三角不等式検査 (Fail Fast)"]
  CHECK --> SCALE["対角スケーリング D = diag(sqrt(diag(M))) (FP64, 1回のみ)"]
  SCALE --> CHOL["Cholesky分解 L L^T = D^-1 (M_b + M_a) D^-1 および条件数 k(M) 記録"]
  CHOL --> LOOP["RK4 時間積分ループ (4段/step, FP32/FP64)"]
  LOOP --> SOLVE["前進・後退代入 (事前計算逆数による乗加算のみ, sqrt/div ゼロ)"]
  SOLVE --> GATE["Gate A / Gate B パリティ・エネルギー保存監視"]
```

### 3.2 `H-A5`＋`H-B3` 実機 `mivio` 2 次 OLS 前段フィルタ＆分散緩和フロー（Track E）

```mermaid
flowchart TD
  RAW["mivio 出力: PTS_sec, クリック座標 (x_img, y_img), t0"] --> CHK["isfinite(PTS_t0_sec) & 単調増加検査"]
  CHK --> FILT["H-A5 共通前段フィルタ: PTS_sec >= PTS_t0_sec (離手前フレーム除外)"]
  FILT --> CNT{"離手後点数 n_post"}
  CNT -- "0..3" --> ISO1["ols_insufficient_frames 隔離"]
  CNT -- "4..6" --> WARN["ols_low_dof_warning (CAL-001 除外)"]
  CNT -- "7..13" --> SPAN["時間幅 [0.094, 0.212]s 検査"]
  CNT -- ">= 14" --> CUT["先頭最大13点・0.212s以内へ切り出し後 再判定"]
  SPAN --> MIT{"H-B3 境界2で選定する緩和策"}
  CUT --> MIT
  MIT -- "案1" --> MID["窓中央 t_mid (u=0) で初期状態評価・T_obs整合"]
  MIT -- "案2" --> EIV["t0 評価維持 + EiV デコンボリューション補正"]
```

### 3.3 `H-B1` 統合 $\text{CVaR}_{10}$ 推定と 2 段階 CRN レーシング（境界 3-b 前検証ゲート）

```mermaid
flowchart LR
  CAND["候補機体バッチ"] --> S1["Stage 1: 拡張可能 Sobol N1=32 軌道 (CRN)"]
  S1 --> GATE1{"足切り判定 (境界3-b前に偽陰性率実証済の場合のみ有効)"}
  GATE1 -- "劣位棄却" --> DROP["早期終了 (trajectory_equiv_count 計上)"]
  GATE1 -- "上位通過" --> S2["Stage 2: 同一系列継続 N2=128 軌道"]
  S2 --> EST["統合 N=128 サンプルで CVaR_10 点推定 (小ブロックバイアス除去)"]
  EST --> SE["R >= 8 スクランブル複製で SE 安定算出"]
```

## 4. コミット分割・PR 運用とロールバック条件

- **PR 分割方針（コンフリクト回避・保護境界分離）**:
  - **PR-A（`docs/req-audit-medium-fixes`）**: 規範要件定義書 4 件（`H-A3`〜`H-A6`）を 1 コミット = 1 項目で計 4 コミット。保護対象パスを含むため人間手動レビュー・マージ必須。
  - **PR-B（`docs/alg-improvement-plan-and-adr`）**: [ADR-20270101-06](../adr/20270101-06-solver-prefactorization-cvar-and-ols-mitigation.md)・[docs/adr/README.md](../adr/README.md)・[handoff_experiment_protocol.md](../要件定義/03_今後の申し送りとTODO/実機実験への申し送り.md)・本書（`docs/plans/req_and_alg_improvement_plan.md`）を計 3 コミット。PR-A と編集ファイル重複ゼロ。
- **ロールバック条件**:
  - `H-B2`: Gate B の FP32/FP64 パリティ誤差が許容上限を超過した場合、FP64 事前 Cholesky 保持＋前進後退代入のみ FP64 昇格（または対角ピボット LDLT）へ切り戻す。
  - `H-B1`: 2 段階レーシングで定番 6 機体＋LHS サンプル群に順位逆転・偽陰性が生じた場合は固定 $N=128 \times 5$ へ留め、統合 $N=128$ 推定＋$R \ge 8$ の SE 安定化のみを維持する。
  - `H-B3`: 案 ①（$t_{\text{mid}}$ シフト）で投射直後失速機の初期過渡欠落が問題化した場合、案 ②（EiV 補正）を正本として採用する。

## 5. 物理・数値・実験境界

- `data_zone`: `provisional`（境界 1）→ `smoke_only`（境界 2）→ `calibrated_fit`（境界 3-a/3-b）。設計・探索での `holdout_final` 利用禁止。
- `stage_scope`: Stage 1 対象（剛体 6DoF＋付加質量方式 (b)・低 Re 薄板空力・片持ち梁剛性；フル 2-Way FSI 除外）。
- `reproducibility`: `cal_set_hash`・`git_sha`・`rng_seed`・積分器/`dt`/精度条件を全ベンチマーク・比較ログへ記録（正本: [05_runtime_and_compute.md](../要件定義/01_要件本体/05_計算環境とクラウド制御.md)）。
- `ssot_and_tbd`: 記号・座標は [glossary.md](../要件定義/02_管理台帳と辞書/用語と記号の辞書.md) および [02_aircraft_domain.md](../要件定義/01_要件本体/02_紙飛行機ルールと評価指標.md) に準拠し、`CAL-001`〜`003` は ID 参照のみとする。
- `uncertainty_and_gate`: Gate A/A+/B の実測・閾値・誤差定義・合否の 4 点報告を必須とする。
- `mivio_check`: 生座標・PTS 単調性・CFR ステータスおよび `PTS_sec >= PTS_t0_sec` 前段除外ログを記録する。

## 6. 検証チェックリスト

- [x] 文字コード UTF-8（BOM なし）・改行 LF・NFC 正規化・箇条書き最大 2 階層
- [x] 相対リンク切れ 0 件・禁止プレースホルダ/秘密情報/ローカル絶対パス 0 件
- [x] 検証手順通過（`python3 tools/verify.py --base-ref origin/master` 全項目 PASS）
