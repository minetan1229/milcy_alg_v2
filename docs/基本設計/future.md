# 基本設計フェーズ引き継ぎ・将来設計要件集（非規範）

- `document_version`: `0.1.0`
- `created_at`: `2027-01-01T13:09:00Z`
- `updated_at`: `2027-01-01T13:09:00Z`
- `status`: `draft`
- `normative`: `false`
- `binding_role`: `design_or_plan`（要件定義の規範正本と基本設計以降の How を分離するための引き継ぎ設計インプット。正本と矛盾する場合は常に [docs/要件定義/main.md](../要件定義/main.md) 配下および [docs/adr/README.md](../adr/README.md) を優先する）
- `source_requirements`: `REQ-SCP-001`〜`008`, `REQ-DOM-001`〜`007`, `REQ-PHY-001`〜`005`, `REQ-EXP-001`〜`006`, `REQ-PRT-001`〜`002`, `REQ-ENV-001`〜`002`, `REQ-RES-001`〜`006`, `REQ-DAT-001`〜`005`, `REQ-OPS-001`〜`008`, `REQ-SEC-001`, `CAL-001`〜`003`

## 1. 目的・前提・スコープ（Why / What / How Verify）

- **why**: 要件定義（`docs/要件定義/`：Why / What の規範正本）と基本設計以降の工程（How：構成・契約・スキーマ・検証設計）を明確に分離し、基本設計フェーズ（`docs/基本設計/main.md` および後続契約群）へ託すべき要求事項・前提 ADR・確定待ち論点・着手条件を `docs/基本設計/` 側で一元管理するため。
- **what**:
  - **In Scope**: [docs/要件定義/todo.md](../要件定義/todo.md) および [docs/要件定義/handoff_basic_design.md](../要件定義/handoff_basic_design.md) に含まれる基本設計・契約設計・PoC 反映・運用設計関連の全項目を設計領域別に整理し、各規範要件 ID・初回 ADR 5 本・境界 1 出口条件と紐づけて基本設計フェーズへ引き継ぐ。
  - **Out of Scope**: 規範要件本文（`docs/要件定義/01`〜`06`・横断管理表）の改定や閾値・数式の再定義、`docs/基本設計/main.md` 本体の確定、コード実装・PoC 実行、および `docs/要件定義/todo.md` のチェック更新。
- **how_verify**: 本ファイルが単一検証コマンド `python3 tools/verify.py`（UTF-8 BOM なし・LF・NFC・箇条書き最大 2 階層・相対リンク実在・禁止プレースホルダ 0 件・Public 衛生 0 件）を全項目通過し、規範要件 53 ID および初回 ADR 5 本との矛盾がないことを独立ブラインドレビューで確認する。

## 2. 要件定義との分離原則および前提正本

- **責務分離**: `docs/要件定義/` は検証可能な要求事項・数値ゲート・受入基準（Why / What）の単一正本（SSoT）として凍結保護し、アーキテクチャ構成・インターフェース・データスキーマ・運用ランブック（How）の策定・改訂は `docs/基本設計/` 配下で完結させる。
- **非複製原則**: 数値閾値・物理定数・数式・ID 正規表現は本書へ複製せず、規範 6 分冊（[01](../要件定義/01_scope_and_roadmap.md)〜[06](../要件定義/06_data_operations_security.md)）・[glossary.md](../要件定義/glossary.md)・[traceability_matrix.md](../要件定義/traceability_matrix.md)・[calibration_parameters.md](../要件定義/calibration_parameters.md) への相対リンクで参照する。
- **前提となる固定済み初回 ADR（5 本）**:
  - [20270101-01](../adr/20270101-01-quality-attribute-priorities.md): 横断品質特性の優先順位（再現性・課金安全弁・KISS/YAGNI）。
  - [20270101-02](../adr/20270101-02-runtime-stack-and-deterministic-build.md): Python 3.12＋C++20/CUDA 12.x 単一ソース・決定的ビルド制約。
  - [20270101-03](../adr/20270101-03-physics-model-boundary-and-added-mass.md): 物理モデル境界・付加質量方式 (b) 固定・フル 2-Way FSI 除外。
  - [20270101-04](../adr/20270101-04-four-tier-ascii-id-and-immutability.md): 4 階層小文字 ASCII ID 体系と追記専用不変性。
  - [20270101-05](../adr/20270101-05-budget-counters-stop-contract-and-oos.md): 3 資源カウンタ・統一停止式・RQMC/CRN/OOS 予算設計。

## 3. 基本設計フェーズへ託す設計領域と要件マッピング

基本設計（`docs/基本設計/main.md` および付随契約ファイル）では、以下 5 領域のすべてを [docs/templates/design_or_plan.md](../templates/design_or_plan.md) 準拠で確定する。詳細メモは [handoff_basic_design.md](../要件定義/handoff_basic_design.md) を参照する。

### 3.1 アーキテクチャ・モジュール境界・環境再現骨格

- **対象要件**: `REQ-SCP-003`, `REQ-SCP-004`, `REQ-SCP-007`, `REQ-ENV-001`, `REQ-ENV-002`（[01](../要件定義/01_scope_and_roadmap.md), [05](../要件定義/05_runtime_and_compute.md)）
- **託す設計項目**:
  - C4 コンテキスト図・コンテナ構成図、および純粋物理カーネルと検証ハーネスを物理分離する単方向依存レイヤー図（循環依存 0 件・静的依存検査の接続先定義）。
  - `Sync-1` 最小契約と環境再現骨格（`uv.lock`・`CMakeLists.txt` 骨格）の設計方針（必須ビルドフラグ検査、Eigen 直接依存禁止、全翻訳単位 `-DEIGEN_MPL2_ONLY` 常時付与、丸め差回帰のクロスプラットフォーム許容差定義）。
  - Python 3.12–C++20/CUDA 単一ソースのバインディング方式、および Eigen 非依存の 6×6 固定サイズ連立方程式ソルバ方式の選定。

### 3.2 物理モデル・数値ゲート・不変条件契約

- **対象要件**: `REQ-DOM-001`〜`005`, `REQ-PHY-001`〜`005`, `REQ-RES-005`（[02](../要件定義/02_aircraft_domain.md), [03](../要件定義/03_physics_and_gates.md), [05](../要件定義/05_runtime_and_compute.md)）
- **託す設計項目**:
  - 不変仕様（`physics_invariants.json`）と経験閾値（`gate_tuning_provisional.json`）のスキーマ分離、および Gate A/A+/B 許容誤差・慣性下限・非保存仕事上限・Spearman $\rho$ 分散下限の確定・凍結手順。
  - 共有定数・FRD/NED/`mivio` 4 象限ゴールデン fixture・バッチ物理評価 ABI（乱数種境界・FP32/FP64 境界・姿勢/安定微分出力）の契約設計。
  - 片持ち梁スクリーニング $I_{\text{eff}}$ 有界補間式・座屈/折損ガード・許容たわみ比の基本設計式、および最小 PoC ①実測結果の基本設計反映。

### 3.3 探索・最適化・資源安全床・クラウド安全弁

- **対象要件**: `REQ-DOM-006`, `REQ-DOM-007`, `REQ-SCP-005`, `REQ-RES-001`〜`004`, `REQ-OPS-003`（[01](../要件定義/01_scope_and_roadmap.md), [02](../要件定義/02_aircraft_domain.md), [05](../要件定義/05_runtime_and_compute.md), [06](../要件定義/06_data_operations_security.md)）
- **託す設計項目**:
  - Stage 1 初期の単一進化的／QD 探索アルゴリズム族、折り紙設計空間の構成的パラメータ化、QD アーカイブ構造、タイブレーク辞書式順序、および Top 50 OOS 劣化超過時のフォールバック詳細。
  - 3 資源カウンタ schema・停滞判定エポック設定スキーマ・統一停止式（`!isfinite` 即時停止）・原因コード enum、および固定チャンクサイズ（目安 60 秒以下）と AC 抜去時安全中断手順。
  - Reward Hacking ソフト閾値・ロバスト統計窓・定数出力退化閾値、ならびに境界 3-b 条件付きクラウドバースト発動時の起動定義・一次防波堤・二次安全弁・異常親凍結 TTL 自動 `destroy`・巻き戻り防止・外部 API バックオフ/冪等性設計。

### 3.4 データ契約・永続化・CLI・`mivio` 連携

- **対象要件**: `REQ-DAT-001`〜`005`, `REQ-EXP-006`, `REQ-OPS-001`, `REQ-PRT-001`〜`002`（[04](../要件定義/04_experiment_and_print.md), [06](../要件定義/06_data_operations_security.md)）
- **託す設計項目**:
  - CLI・`mivio` サイドカー JSON・チェックポイント・監査ログの機械可読スキーマ（JSON Schema 等）と、`schema_version` バンプ時の移行・廃止・Fail Fast ルール（最小 PoC ②の `mivio` 実出力取込・2 次 OLS・異常注入テスト結果を反映）。
  - `REQ-DAT-002`（`should`）最小 SQLite WAL DDL と、追記専用チャンク中心のデータライフサイクル・移行/ロールバック方針。
  - RFC 8785 JCS 正規化シリアライザ選定、4 階層 ASCII ID 採番・検証ユーティリティ、Windows アトミック置換リトライと標準ライブラリ境界検査ヘルパ、および CLI 終了コード 3 区分の具体整数値マッピング。

### 3.5 可観測性・信頼性・セキュリティ・復旧運用

- **対象要件**: `REQ-OPS-002`, `REQ-OPS-004`〜`008`, `REQ-SEC-001`, `REQ-RES-006`, `REQ-DAT-005`（[05](../要件定義/05_runtime_and_compute.md), [06](../要件定義/06_data_operations_security.md)）
- **託す設計項目**:
  - 意図的受容 SPOF と緩和策・縮退動作の集約一覧表、全ログ統一構造化スキーマ・主要メトリクス表（頻度・保存先）、およびアラート種別ごとの初動チェックリスト。
  - 障害シナリオ別 1 ページ復旧ランブック（RTO 5 分/30 分実測訓練・月次リストア検証スクリプトおよび記録様式・PC 外バックアップ冗長構成詳細）。
  - 軽量脅威対策一覧（Public 漏洩・AI バイパス・クラウド鍵悪用）・手動失効手順・秘密マスク正規表現単一正本、3 点編集ロック対象具体パス一覧、本番はりぼて AST 検査除外ルール、および代表シナリオ反証レビュー記録と [KNOWLEDGE.md](../../KNOWLEDGE.md) 反映手順。

## 4. 基本設計着手ゲートと段階的確定順

基本設計は机上固定による手戻りを防ぐため、以下の前提ゲートと段階順で確定する（並列トラック編成と単機 GPU 排他スロット規則は [handoff_basic_design.md](../要件定義/handoff_basic_design.md) 第 4 章を参照）。

1. **前提ゲート（Phase 0 出口完了）**: 人間担当の GitHub Ruleset `RS-2` 有効化、および [acceptance_checklist.md](../要件定義/acceptance_checklist.md) の Phase 0 移行項目（`AGENTS.md` 整合確認・`holdout_final` 物理分離・`git worktree` 稼働確認）の完了。
2. **Step 1（`Sync-1` 骨格＋極小 PoC 実測）**: `uv.lock`・`CMakeLists.txt` 骨格の先行固定、最小 PoC ①（Python–C++20/CUDA＋6×6 ソルバ・Gate A/A+/B 実測）および最小 PoC ②（`mivio` 実出力 1 クリップ＋2 次 OLS・異常注入テスト）の実測記録。
3. **Step 2（基本設計・契約正本の確定）**: PoC 実測結果を踏まえ `docs/基本設計/main.md` を確定し、機械可読スキーマ・`schema_version` 移行ルール・軽量脅威対策一覧・秘密マスク正規表現正本を固定する。
4. **Step 3（境界 1 出口結合・復旧検証）**: 単機 GPU 排他スロットでの 4 段結合、月次リストア検証スクリプト・RTO 実測訓練、実験設備点検、および代表シナリオ反証レビュー記録を完了する。
5. **後続境界への引き渡し（境界 2〜3）**: 実機印刷検品・Smoke Gate・境界 3-a 本計測および実測解析による `CAL-001`〜`003` 確定（[calibration_parameters.md](../要件定義/calibration_parameters.md)）、ならびに境界 3-b 条件付きクラウドバースト検証へ引き継ぐ。

## 5. 物理・数値・実験境界

- `data_zone`: `provisional`（基本設計インプット文書。実測データおよび `holdout_final` 非含有）
- `stage_scope`: Stage 1 を主対象とし、フル 2-Way FSI・MCTS・Stage 2 完全封じ込め拡張等は除外または拡張枠のみ保持（正本は [03_physics_and_gates.md](../要件定義/03_physics_and_gates.md) および [06_data_operations_security.md](../要件定義/06_data_operations_security.md)）
- `reproducibility`: PoC および基本設計に伴う定量実測時は `cal_set_hash`・`git_sha`・`rng_seed`・積分器/`dt`/精度を実測ログおよび `docs/基本設計/main.md` 参照先へ必ず記録する
- `ssot_and_tbd`: 記号・座標系は [glossary.md](../要件定義/glossary.md)・[02_aircraft_domain.md](../要件定義/02_aircraft_domain.md) へ整合させ、`CAL-001`〜`003` は ID 参照のみとし仮数値を埋め込まない
- `uncertainty_and_gate`: Gate A/A+/B 報告時は実測・閾値・誤差定義・合否の 4 点を必須とし、本ファイル単体では実測値を持たない（`none`）
- `mivio_check`: 実機動画利用時は最小 PoC ②以降で生座標・PTS 単調増加・CFR 検査ステータス・除外基準を記録する（本ファイル単体では `none`）

## 6. 検証チェックリスト

- [ ] 文字コード UTF-8（BOM なし）・改行 LF・NFC 正規化・箇条書き最大 2 階層
- [ ] 相対リンク切れ 0 件・禁止プレースホルダ/秘密情報/ローカル絶対パス 0 件
- [ ] 単一検証コマンド `python3 tools/verify.py` 全項目通過（詳細は [docs/documentation_guide.md](../documentation_guide.md) 参照）
