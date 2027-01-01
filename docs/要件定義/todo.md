# プロジェクト進捗ダッシュボード＆アーキテクチャ検証 ToDo（非規範）

- `document_version`: `0.2.0`
- `created_at`: `2027-01-01T01:37:00Z`
- `updated_at`: `2027-01-01T09:50:00Z`
- `normative`: `false`
- `status`: `active`
- `binding_role`: `guidance`（ユーザー明示指示による `AGENTS.md` L25 例外配置の非規範トラッカー。通常計画は `docs/plans/` 配置、`handoff_*.md` のような TBD 免除対象外。規範正本は [main.md](./main.md) 配下の `01`〜`06`・[traceability_matrix.md](./traceability_matrix.md)・[acceptance_checklist.md](./acceptance_checklist.md)）
- `baseline_commit`: `d930ce4`（`master` 基準＋本 PR で追加する `tools/setup_local.py` を反映）
- `data_zone`: `provisional`（設計・進捗管理メモ。実測データおよび `holdout_final` 非含有）
- `source_requirements`: `REQ-SCP-001`〜`008`, `REQ-DOM-001`〜`007`, `REQ-PHY-001`〜`005`, `REQ-EXP-001`〜`006`, `REQ-PRT-001`〜`002`, `REQ-ENV-001`〜`002`, `REQ-RES-001`〜`006`, `REQ-DAT-001`〜`005`, `REQ-OPS-001`〜`008`, `REQ-SEC-001`, `CAL-001`〜`003`

## 1. 目的・前提・検証基準（Why / What / How Verify）

- **why**: 新規参加者・レビューア・AI エージェントが「何が完了し、何が未着手で、次に何から手を付けるべきか」を 1 ページで誤解なく把握し、要件定義の肥大化を防いで Phase 0 出口〜境界 1 実装へ移行するため。
- **what**: `master`（`d930ce4`）時点の実在成果物および本 PR 追加の初期セットアップ CLI（[tools/setup_local.py](../../tools/setup_local.py)）を基準に、アーキテクチャ検証 18 項目（ASR・境界/データ・信頼性/安全・運用/可観測性・ガバナンス）の達成状況、優先順位付き ToDo、および個人研究バッチ基盤としての YAGNI 線引きを可視化する（規範仕様の再定義は行わず、`AGENTS.md` L25 の明示指示に基づき非規範トラッカーとして配置する）。
- **how_verify**: LF・UTF-8（BOM なし）・NFC 正規化・箇条書き最大 2 階層・相対リンク実在・禁止プレースホルダ 0 件・Public 衛生（秘密情報・絶対パス 0 件）を機械検証し、リポジトリのファイル実態と 1 対 1 一致することを確認する。

## 2. 現状の全体像（60 秒サマリ）

現在は **「Phase 0 機械的ガードレール（`tools/verify.py`・`verify-ci`・`merge_guard`、および本 PR 追加の `tools/setup_local.py`）の整備完了・人間側 Ruleset (`RS-1`/`RS-2`) とローカル確認待ち」** の段階です。要件定義 53 ID（50 `REQ-*`＋3 `CAL-*`）と自動検証ゲートは `master` へ統合済みですが、下流の **基本設計（`docs/基本設計/main.md` 空）・ADR（`docs/adr/` 未マージ）・本体実装（`src/` 未作成）** は未着手です。

```mermaid
flowchart LR
  P0A["Phase 0a: 要件・規約・機械ガード<br/>完了: 要件53ID / verify.py / verify-ci / merge_guard<br/>本PR追加: setup_local / 残: 人間側 RS-1・RS-2・ローカル確認"] --> P0B["Phase 0 出口ゲート<br/>src/ マージ解禁条件"]
  P0B --> B1["境界 1: Offline / Provisional<br/>Sync-1契約・PoC・基本設計・6DoF最小実装"]
  B1 --> B2["境界 2: Smoke Gate<br/>定番 4 機 12-24 投 / smoke_only（CAL 混入禁止）"]
  B2 --> B3A["境界 3-a: Calibrated 確立<br/>定番 6 機本計測・CAL-001 凍結"]
  B3A --> B3B["境界 3-b: 本探索<br/>単機 / 任意クラウドバースト"]
  B3B --> B3C["境界 3-c: 独立検証・対決<br/>holdout_final・Sky King 対決"]
  style P0A fill:#d1e7dd,stroke:#198754,stroke-width:2px
  style P0B fill:#fff3cd,stroke:#d39e00,stroke-width:2px
```

※要件定義・規約・自動検証ゲート（`verify-ci`）・マージ拒否ガードは整備済みです。下図は「設計図・実装・CI テストまで完備した状態」を `完了` と定義したアーキテクチャ検証 18 項目の内訳（完了 0 件・一部完了 13 件・未着手 5 件）を示します。

```mermaid
pie showData
  title アーキテクチャ検証 18 項目の達成状況（master: d930ce4＋本PR / 完了 0・一部完了 13・未着手 5）
  "一部完了（要件・CI 基盤・ガードまで）" : 13
  "未着手（図・ADR・PoC 0 件）" : 5
```

## 3. 終わっているところ（実在成果物）

- **要件定義・追跡・引き継ぎ（`docs/要件定義/`）**: [main.md](./main.md)（v1.2.2 `in_review`）、規範 6 分冊（[01](./01_scope_and_roadmap.md)〜[06](./06_data_operations_security.md)）、[traceability_matrix.md](./traceability_matrix.md)（全 53 ID 非循環 DAG）、[calibration_parameters.md](./calibration_parameters.md)（`CAL-001`〜`003`）、[glossary.md](./glossary.md)、[acceptance_checklist.md](./acceptance_checklist.md)、[handoff_basic_design.md](./handoff_basic_design.md)、[handoff_experiment_protocol.md](./handoff_experiment_protocol.md)。
- **開発規約・文書ガイド・テンプレート**: [AGENTS.md](../../AGENTS.md)、[CONTRIBUTING.md](../../CONTRIBUTING.md)、[.agents/projects.md](../../.agents/projects.md)、[docs/documentation_guide.md](../documentation_guide.md)、[ADR テンプレート](../templates/adr.md)、[設計・計画テンプレート](../templates/design_or_plan.md)、[pyproject.toml](../../pyproject.toml)、[.coderabbit.yaml](../../.coderabbit.yaml)、[.gitattributes](../../.gitattributes)。
- **機械的ガードレール・自動検証・開発補助 CLI（`tools/`・`.github/workflows/`）**: [tools/verify.py](../../tools/verify.py)・[.github/workflows/verify.yml](../../.github/workflows/verify.yml)（`verify-ci`・`fetch-depth: 0`・`permissions: contents: read`・`python3 -I`）、[tools/pr_ops.py](../../tools/pr_ops.py)＋[tools/github_pr/merge_guard.py](../../tools/github_pr/merge_guard.py)（評価系・ロック対象パス自動マージ fail-closed 拒否）、[tools/setup_local.py](../../tools/setup_local.py)（本 PR 追加：Git 改行設定・`REQ-DAT-001` 4 領域初期化・`--doctor` 診断）、[tools/README.md](../../tools/README.md)・`tests/tools/`。

## 4. アーキテクチャ検証 18 項目の進捗マトリクス

判定は「根拠となるドキュメント・図・実装・テストが実在するか」を基準とし、`完了` / `一部完了` / `未着手` の 3 段階で評価しています。

| ID | 検証項目 | 状態 | 実在する根拠（要件・設定） | 主な不足（未完了） |
| --- | --- | --- | --- | --- |
| 1-1 | SLO（応答・稼働率・スループット） | 一部完了 | RTO 5分/30分・RPO 3階層・1か月/60秒目安（[05](./05_runtime_and_compute.md)） | 単機排他ベンチ実測基準・3資源カウンタ実装（※Web型p95/稼働率は非適用） |
| 1-2 | 運用・法規制・コスト上限 | 一部完了 | 1アカウント運用・SPDX許可リスト・課金安全弁枠組（[01](./01_scope_and_roadmap.md), [05](./05_runtime_and_compute.md)） | SPDX CI検査・一次防波堤検証未実装（6上限具体値は Unlock 4/4 で遅延） |
| 1-3 | 品質特性の優先順位（トレードオフ） | 一部完了 | KISS/YAGNI 優先（[AGENTS.md](../../AGENTS.md)）・課金停止/再現性優先の局所記述 | プロジェクト横断の品質特性優先順位表・初回 ADR の `master` 確定 |
| 2-1 | コンテキスト図・コンテナ構成図 | 未着手 | 外部連携・構成のテキスト記述のみ | C4 コンテキスト図・コンテナ構成図 0 件（`docs/基本設計/main.md` は空） |
| 2-2 | 単一方向依存・循環依存なし | 一部完了 | 単方向分離（`REQ-SCP-004`）・要件 DAG（[traceability_matrix.md](./traceability_matrix.md)）・`tools/verify.py` 基盤 | 本体 `src/` 未作成・`src/` 発生時の静的依存グラフ検査有効化 |
| 2-3 | データの正とライフサイクル | 一部完了 | 4隔離領域（[tools/setup_local.py](../../tools/setup_local.py) 本 PR 追加）・SQLite WAL（`REQ-DAT-002` `should`）・4階層ID・追記専用/削除2区分・診断500MB/200件（[06](./06_data_operations_security.md)） | 最小 SQLite DDL・`schema_version` 移行戦略・バックアップ保持世代数確定・実装 |
| 2-4 | 公開 API・契約とバージョニング | 一部完了 | CLI 9操作・`mivio`契約・3点一致・Stage 2枠・非互換 Fail Fast（[04](./04_experiment_and_print.md), [05](./05_runtime_and_compute.md)） | 機械可読スキーマ（JSON Schema等）・バンプ時移行/廃止手順・契約テスト |
| 3-1 | 外部通信タイムアウト・リトライ・冪等性 | 一部完了 | Webhook 2秒/429尊重（`REQ-OPS-005`）・チャンク `sha256` 冪等キー（`REQ-RES-003`） | 本体（Vast.ai `destroy`/請求API・Webhook）のバックオフ・冪等性設計と実装 |
| 3-2 | SPOF と縮退動作 | 一部完了 | 1台完結方針・温度センサ/2台目iPad/Webhook遮断時の縮退要件（[04](./04_experiment_and_print.md), [05](./05_runtime_and_compute.md)） | 意図的受容 SPOF と緩和策・縮退動作の集約一覧表および障害注入テスト |
| 3-3 | 脅威モデル・認証認可・暗号化・秘密管理 | 一部完了 | AI バイパス防壁（`REQ-OPS-008`）・`merge_guard.py`・秘密スキャン・`.env` 分離 | 軽量脅威対策一覧（Public漏洩/AIバイパス/クラウド鍵）・失効手順・マスク正規表現正本 |
| 3-4 | RPO/RTO 復旧手順・リストア検証 | 一部完了 | RPO 3階層・RTO 5分/30分・週次ハッシュ照合・月次復元テスト要件（[06](./06_data_operations_security.md)） | 障害シナリオ別復旧ランブック・リストア検証スクリプト・記録様式 |
| 4-1 | 可観測性（ログ・メトリクス・追跡） | 一部完了 | 構造化ロガー・監査ログ6項目・秘密マスク・既存相関ID群（`run_id`/`chunk_id`/`crn_epoch_id`等） | 全ログ統一スキーマ・主要メトリクス一覧（頻度/保存先）・実装 |
| 4-2 | SLO 違反アラート・初動ランブック | 一部完了 | 自動停止閾値（GPU 85°C・連続5回エラー・定常100棄却等）・30分クールダウン | アラート種別ごとの原因切り分け・再開/破棄判断の簡易初動ランブック |
| 4-3 | 安全デプロイ・ロールバック（IaC/DB） | 未着手 | ロックファイル再現・3点一致検証要件・`verify-ci` のみ（`REQ-ENV-001`, `REQ-RES-003`） | 環境再現定義（`uv.lock`/`CMakeLists.txt`/クラウド起動）・ロールバック/移行手順 |
| 5-1 | ADR（設計判断と不採用案の記録） | 未着手 | 運用規約（[AGENTS.md](../../AGENTS.md)）および [ADR テンプレート](../templates/adr.md) のみ（`master` 基準） | `docs/adr/`・`docs/adr/README.md`・初回 ADR 群の `master` マージ |
| 5-2 | PoC 実測検証（高リスク技術要素） | 未着手 | Gate A/A+/B・単機ベンチ・`mivio` 1クリップ疎通の計画要件のみ | PoC コード・ベンチマーク・実測ログが 0 件（`src/`・`CMakeLists.txt` 未存在） |
| 5-3 | 反証レビュー（負荷・障害・要件変更） | 未着手 | 無知サブエージェント規約・[.coderabbit.yaml](../../.coderabbit.yaml)（`chill`）・研究反証条件 | シナリオ別反証レビュー記録・破綻点追跡表が 0 件（[KNOWLEDGE.md](../../KNOWLEDGE.md) は記録フォーマットのみで知見エントリ 0 件） |
| 5-4 | Fitness Functions（CI 自動検証） | 一部完了 | [tools/verify.py](../../tools/verify.py)・[.github/workflows/verify.yml](../../.github/workflows/verify.yml)（`verify-ci`）・[tools/github_pr/merge_guard.py](../../tools/github_pr/merge_guard.py)・[pyproject.toml](../../pyproject.toml) | GitHub Ruleset `RS-1`/`RS-2` 有効化、`src/` 発生時の物理依存・はりぼて・SPDX 検査段階有効化 |

## 5. 優先順位付き ToDo（次にやること）

### P0：Phase 0 出口ブロッカー（本流 `src/` マージ前の必須ゲート／タイムボックス目安：3〜5 PR または 1 週間）

- [x] `[AI/実装・人間プッシュ]` `tools/verify.py` と `.github/workflows/verify.yml`（`verify-ci`、`fetch-depth: 0`、`permissions: contents: read`）を実装し `master` へ統合する（`REQ-OPS-007`, `REQ-OPS-008`。マージ済；リモート初回 green は GitHub Actions で確認）
- [ ] `[人間]` `verify-ci` 稼働確認後、GitHub Ruleset で `master` 保護および必須ステータスチェック `verify-ci`（`RS-1`/`RS-2`）を有効化する（[.agents/projects.md](../../.agents/projects.md)）
- [x] `[AI/実装]` `tools/pr_ops.py` の `merge` に変更ファイル検査（`tools/github_pr/merge_guard.py`）を追加し、評価系・ロック対象パス変更時の自動マージを fail-closed 拒否する＋単体テストを追加する（`REQ-OPS-007` (2), `REQ-OPS-008` (1)。マージ済）
- [ ] `[人間]` [acceptance_checklist.md](./acceptance_checklist.md) の Phase 0 移行項目（人間承認による `AGENTS.md` 整合確認、[tools/setup_local.py](../../tools/setup_local.py) による `holdout_final` 物理分離・Git 設定、`git worktree` 稼働確認）を完了する

### P1：`Sync-1` 最小契約ロック・初回 ADR・極小 PoC 実測（机上設計の手戻り防止）

- [ ] `[AI/実装]` `Sync-1` 最小契約・環境再現骨格（`uv.lock`・`CMakeLists.txt` 骨格、`4-3`）および初回 ADR 群（`docs/adr/`・`docs/adr/README.md`、[ADR テンプレート](../templates/adr.md) 準拠）を先行固定する（横断品質特性の優先順位、Python 3.12＋C++20/CUDA 12.x 単一ソース［`tf32_enabled: false`・FMA 縮約禁止］、Eigen 直接依存禁止、付加質量方式 (b) 固定［無空力 Gate A は全 $\mathbf{C}_a$ 有効・有空力時のみ並進 Munk 項除外］、フル 2-Way FSI/MCTS 除外、4 階層 ASCII ID 化、3 資源カウンタ schema・停滞判定エポック不変条件・統一停止式［`!isfinite` 即時停止］・RQMC/CRN/OOS 予算設計［`REQ-SCP-005`, `REQ-DOM-006`, `REQ-RES-004`］）
- [ ] `[AI/実装]` 最小 PoC ①（`REQ-PHY-001`, `REQ-DOM-005`, `REQ-ENV-001`, `REQ-RES-005`）：Python 3.12–C++20/CUDA 最小バインディング＋6×6 ソルバを実装し、Gate A 全項目（保存則・$\Delta t/2$ 収束・慣性テンソル FAIL Fast）・FRD/NED/`mivio` 4 象限座標規約テスト（$I_{xz}=-\int xz\,dm$ 含む）・Gate A+（解析解 4 点・感度符号・独立 2D 剛体 3DoF 検算）・Gate B（FP32/FP64 パリティ＋方式 (b) 非保存仕事分離監視）を実測し、Gate 報告 4 点（実測/閾値/誤差定義/合否）と再現メタデータ（`cal_set_hash`/`git_sha`/`rng_seed`/積分器・`dt`・精度）を記録する
- [ ] `[AI/実装・人間撮影]` 最小 PoC ②（`REQ-EXP-006`）：白 A4 紙片 1 クリップ（4K 60fps HEVC・実背景・検証用領域隔離）の `mivio` 実出力取込（`schema_version`・単位規約・CFR/実 PTS 単調増加・`scale_px_per_m > 0`・`+y_img = -Z_D`）と Python 側 2 次 OLS（中点正規化 $u \in [-1,1]$・鉛直自由フィット・4 区分判定）＋異常注入 100% 隔離テストを検証する

### P2：基本設計・契約確定・境界 1 出口前運用整備（PoC 実測反映）

- [ ] `[AI/実装]` PoC 実測を踏まえ `docs/基本設計/main.md` を [設計・計画テンプレート](../templates/design_or_plan.md) に沿って確定する（C4 コンテキスト/コンテナ Mermaid 図、レイヤー単方向依存図、意図的受容 SPOF 表、統一構造化ログ＆メトリクス表、アラート初動チェックリスト、1 ページ復旧ランブック、`REQ-DAT-002`［`should`］最小 SQLite WAL DDL＋追記専用チャンク中心の移行/ロールバック方針）
- [ ] `[AI/実装]` CLI・`mivio` サイドカー JSON・チェックポイント・監査ログの機械可読スキーマ（JSON Schema 等）と `schema_version` バンプ時の移行・廃止ルール、および軽量脅威対策一覧（Public 漏洩・AI バイパス・クラウド鍵悪用）・手動失効手順・秘密マスク正規表現正本を確定する
- [ ] `[AI/実装]` 単機 GPU 排他スロット（`dedicated`＋熱クールダウン）で 4 段結合（① `provisional` 参考スループット → ② `REQ-RES-002` 固定チャンク `<= 60 s` 確定 → ③ `REQ-OPS-003` 誤発火校正 → ④ `REQ-DOM-006` 試行探索・分散実測・FP64 OOS 結合）を実施し、境界 1 出口前必須の復旧検証（`REQ-DAT-005` 月次リストア検証スクリプト/記録様式・`REQ-RES-006` RTO 5 分/30 分実測訓練）を完了する
- [ ] `[人間・AI]` 実験設備・記録容量の事前点検（iPad 第 10 世代 2 台の光学・照明チェック［`REQ-EXP-005`: チェッカーボード `< 1%`・RSS 不確かさ表・DC フリッカーレス照明・AF/AWB/EIS OFF］、外付け SSD 容量確保［`REQ-DAT-005`: 4K 60fps 約 400 MB/分/台・2 世代 0.36〜2.72 TB］）と、代表シナリオ反証レビュー記録・[KNOWLEDGE.md](../../KNOWLEDGE.md) 反映を実施する

### P3：境界 2〜3 実機検証・`CAL-*` 確定・条件付きクラウドバースト

- [ ] `[人間]` A4 100% 印刷パック検品（`REQ-PRT-001`/`002`, `100.0 mm ± 0.5 mm`）→ 境界 2 Smoke Gate（定番 4 機 12〜24 投、`smoke_only` 隔離）→ 境界 3-a 本計測（24 時間順化・定番 6 機）を実施する
- [ ] `[AI/実装・人間]` 境界 3-a 実測解析（`REQ-PHY-002`: 2 層/4 層 $n \ge 3$ の $I_{\text{eff}}$ 校正・地面効果 3 成分オフライン感度、`REQ-PHY-004`: Morris→Sobol・$\sigma_{t,\text{floor}}$ 打ち切り、`REQ-PHY-005`: $k_{\text{fit}} \le 2$・リークなし 6-fold LOAO・レバレッジ $h_{ii}$/条件数検査・正式再オープン $N_{\text{specimen}} \ge 5$）を実行し、`CAL-001`（3-a 凍結時）・`CAL-002`（3-a 完了〜3-b 開始前：SESOI 整合の相対改善率目標＋最小絶対秒ガード）・`CAL-003`（3-a/3-c 各実機テスト完了時）を確定する（[calibration_parameters.md](./calibration_parameters.md)）
- [ ] `[AI/実装・人間]` **境界 3-b 条件付き（`REQ-RES-004` クラウドバースト発動時のみ。単機完走時はスキップ可）**：`calibrated` 再ベンチマークで `usd_cap` 等 6 上限（Unlock 4/4 ③）を確定し、一次防波堤（プリペイド残高/課金ハード上限/デッドマン TTL）・最短 TTL 自動 `destroy` 実動作スモーク（Unlock 4/4 ④）・`usd_spent`/資源カウンタ巻き戻り防止テスト・Vast.ai `destroy`/請求 API および Webhook（`REQ-OPS-005`）のバックオフ/冪等性/障害注入テスト・クラウド起動定義（`4-3`）を整備する

## 6. 個人研究・物理バッチ基盤としての YAGNI 線引きと未検証事項

- **意図的に軽量化・非適用とする Web サービス向け項目（および残す必須代替）**: 常時稼働率（99.9% 等）・Web API 型 p95/p99 SLA・24/7 オンコール（自動停止＋非ブロッキング Webhook で代替）、分散サーキットブレーカー（一次防波堤［プリペイド上限・デッドマン TTL］＋統一停止式［`!isfinite` 即時停止］＋連続 100 棄却停止で代替）、OpenTelemetry 的 `trace_id`・エンドユーザー PII 保護（`run_id`/`chunk_id`/`crn_epoch_id`/`cal_set_hash` 等の研究系相関 ID で代替）、Terraform 等の本格 IaC・カナリアデプロイ（`uv.lock`/`CMakeLists.txt` 必須フラグ・CUDA 12.x 固定の決定論再現で代替）、計算 PC/運用者の HA 冗長化・フル STRIDE・KMS/保存時暗号化・自動鍵ローテーション・SLO バーンレート型ページング（1 台完結・`.env` 分離・手動失効手順で代替）。
- **未検証事項（ローカルクローン確認範囲外）**: GitHub サーバ側の Ruleset（`RS-1`/`RS-2`）、Secret Scanning / Push Protection、および AI 用 fine-grained PAT の実権限スコープ（`workflows:write = None` 等）はリモート管理画面での人間確認が必要。
