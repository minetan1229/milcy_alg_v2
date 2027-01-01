# milcy_alg_v2 要件定義書（v1.3.0）

- `document_version`: `1.3.0`
- `created_at`: `2026-12-21T15:54:00Z`
- `updated_at`: `2027-01-01T18:48:31Z`
- `status`: `in_review`
- `scope`: 要件定義のみ（内部クラス設計・データストア実装・数値ソルバ詳細設計・実験手順細則は非規範の引き継ぎ文書へ分離。実行環境制約・機械的検証境界・外部連携契約のみ規範文書に含める）
- `target_repository`: `https://github.com/minetan1229/milcy_alg_v2`
- `reference_repository`: `https://github.com/minetan1229/Milcy-algorithm`（コード流用禁止・参考文献のみ）
- `external_measurement_tool`: `https://github.com/minetan1229/mivio`（実機動画フレーム・生座標/PTS/CFR 検査用・独立外部ツール連携）
- `conventions`: [CONTRIBUTING.md](../../CONTRIBUTING.md) / [AGENTS.md](../../AGENTS.md) / [.agents/rules.md](../../.agents/rules.md) 準拠（流暢な日本語・2W1H 徹底・フラット構造・`snake_case`・ISO8601 UTC・LF 改行）

## プロジェクトの概要

- **背景**: 旧版（`Milcy-algorithm` v1）は計算上のスコアを伸ばしたが実機で確かめておらず、最適化がシミュレータの欠陥を突いていた（`REQ-SCP-001`）。
- **目的**: A4 コピー用紙 1 枚を切らずに手で折る紙飛行機について、(1) 実機の滞空時間を定量的に予測できる最小限の物理基盤を確立し（第 1 貢献、`REQ-SCP-001`）、(2) その基盤で設計した機体が、滞空時間の長い既存機スカイキング（Sky King）を実機で上回るかを確かめる（第 2 貢献、`REQ-SCP-002`）。
- **成功の判定**: 境界 3-a の MVP ゲートと、境界 3-c の論文ゲート・優越性検定の数値基準で判定する。未達でも基準は緩めず、結果をそのまま報告する。
- **本書で受け入れる範囲**: Phase 0 と Stage 1（高さ 1.50 m からの穏やかな手投げ、屋内・無風）。Stage 2（全力の上投げ）は、後から広げられるようにするための要件だけを含む（`REQ-SCP-003`）。
- **対象外**: 切断・のり・おもりを使う機体、屋外や風のある環境、空力弾性の連成解析、汎用最適化手法の新規発明、一般利用者向けの Web サービスや画面アプリ、複数端末での常時並列計算。

### 関係者と外部システム

| id | 関係者・外部システム | 関わり方 | 主な要件 |
| --- | --- | --- | --- |
| `STK-01` | オーナー（研究者・実験者・承認者を兼ねる 1 名） | 要件の承認、探索の運用、機体の製作・投射・撮影、人間だけに許された判断 | `REQ-OPS-002` |
| `STK-02` | 協力者（必要なときだけ） | 撮影の補助、手順書だけを見て折る確認 | `REQ-EXP-005`, `REQ-PRT-002` |
| `STK-03` | AI エージェント | 実装・文書・分析の案の作成（人間専用の操作はできない） | `REQ-OPS-002`, `REQ-OPS-008` |
| `STK-04` | 論文の査読者・再現者 | 公開された再現パッケージだけで図表と統計を再現する | `REQ-SCP-008` |
| `STK-05` | 撮影に写る可能性のある人、会場の管理者 | 同意と会場の利用条件 | `REQ-EXP-005`, `REQ-SCP-008` |
| `STK-06` | `mivio`（外部の計測ツール） | 動画から時刻と座標を読み取り、ファイルで渡す | `REQ-EXP-006` |
| `STK-07` | クラウド GPU 事業者（任意） | 境界 3-b の本探索を引き継ぐ計算機を貸す | `REQ-RES-004`, `REQ-SEC-001` |
| `STK-08` | Webhook の通知先（任意） | 停止・異常・日次の要約を受け取る | `REQ-OPS-005` |
| `STK-09` | GitHub・GitHub Actions | ソースの管理、マージ前の検査、公開 | `REQ-OPS-007`, `REQ-SCP-008` |
| `STK-10` | 外部記憶媒体・クラウド保管先 | バックアップの保管 | `REQ-DAT-005` |

### 主なユースケース

| id | ユースケース | 行う人 | 入力 → 結果 | 操作（`REQ-OPS-001`）と要件 |
| --- | --- | --- | --- | --- |
| `UC-01` | 手元の PC で探索を始め、止め、再開する | `STK-01`, `STK-03` | 探索の設定と計算予算 → 評価記録とチェックポイント | (1)(2)(3)(9)／`REQ-DOM-006`, `REQ-RES-003`, `REQ-OPS-004` |
| `UC-02` | 要確認の機体を審査する | `STK-01` | 診断エビデンス → 承認・棄却・再評価・保留と理由 | (4)(5)／`REQ-OPS-003` |
| `UC-03` | 候補を再評価し、優勝機を選ぶ | `STK-01`, `STK-03` | 探索の上位候補 → 優勝機と 3 手法の比較レポート | (4)(8)(10)／`REQ-DOM-006`, `REQ-SCP-003` |
| `UC-04` | 折り図を印刷して機体を作り、検品する | `STK-01`, `STK-02` | 採番した設計 → 印刷パック、製作した機体と検品寸法表 | (6)／`REQ-PRT-001`, `REQ-PRT-002`, `REQ-DOM-001` |
| `UC-05` | 投射して撮影し、記録する | `STK-01`, `STK-02` | 検品済みの機体と事前登録 → 動画と投射ごとの記録 | 操作なし（現場の手順）／`REQ-EXP-002`〜`005` |
| `UC-06` | 計測データを取り込む | `STK-01`, `STK-03` | `mivio` の出力 → 検査済みの実機生ログ | (7)／`REQ-EXP-006`, `REQ-DAT-004` |
| `UC-07` | 校正し、予測の精度を判定する | `STK-01`, `STK-03` | 実機生ログ → 校正値、ゲートの判定記録 | (8)／`REQ-PHY-005`, `REQ-SCP-001`, `REQ-SCP-002` |
| `UC-08` | クラウドで本探索を引き継ぐ（任意） | `STK-01` | チェックポイントと予算 → 評価記録、費用の台帳 | (1)(2)(9)(12)／`REQ-RES-004`, `REQ-OPS-005` |
| `UC-09` | バックアップし、別の端末で復元する | `STK-01`, `STK-03` | 可搬データ → 照合済みの複製、再開した探索 | (11)／`REQ-DAT-001`, `REQ-DAT-005`, `REQ-RES-006` |
| `UC-10` | 論文用の再現パッケージを公開する | `STK-01` | 図表のスクリプトと生ログ → 確認済みの公開物 | (8)／`REQ-SCP-008`, `REQ-SCP-007` |

## 本書の目的・読み方・表記規約

本書は ISO/IEC/IEEE 29148 および IPA 非機能要求グレード 6 分野（`availability`・`performance`・`operations`・`migration`・`security`・`environment`）に基づき、`milcy_alg_v2` の全要件（50 `REQ-*`＋3 `CAL-*`）を **1 要件＝1 受入単位** の粒度で定義する目次ハブである。1 つの要件の中で独立に合否が決まる条件は、括弧番号の枝番（例: `REQ-PHY-001` (1a)）で区切り、枝番ごとに合否を記録する。要件は、すべての枝番が合格したときに合格とする。

- 各要件は 2W1H（`why`＝理由・背景、`what`＝検証可能な必須仕様、`how_verify`＝検証手段と定量的合格基準）のフラットな見出し＋箇条書き形式で記述する（原則 1 項目 1 行、3 サブ項目以上のみ 2 段目展開、最大ネスト 2 段）。
- `ipa_area` は、研究要件（RES）と機能要件（FR）には `n/a` を付け、非機能要件（NFR）には IPA 6 分野のいずれかを付ける。制約（CON）には、関係する分野があればその分野を、なければ `n/a` を付ける。種別・優先度・対象 Stage・初回必須通過境界（`exit_boundary`）・実装依存 DAG（`depends_on`）・校正凍結依存（`cal_depends_on`）は [traceability_matrix.md](./traceability_matrix.md) に集約する。
- プロパティ名・設定キー・ログフィールドは `snake_case` を原則とする。ただし **要件 ID（`REQ-*`）・校正項目 ID（`CAL-*`）・標準物理/数式記号（例：$\text{CVaR}_{10}$, $C_{m\alpha}$, $L/D$, $T_{\text{floor}}$）および固有名詞** は表記上の例外とする（JSON/ログ上のキー名は `cvar_10` 等の `snake_case` を使用）。
- ツール名やハードウェア名に「例：〜」と記した箇所は非義務の推奨参照例（informative）とする。
- 実測前に机上で確定すると検証基準そのものが歪む 3 項目は Category B（意図的 `TBD`）として [calibration_parameters.md](./calibration_parameters.md) に分離する。
- `[仮定/要確認]` は、推奨案を仮に採用し、オーナーの確認を待っている内容を示す。選択肢と判断材料は `open_issues.md` の `OI-xx`、後の工程で決める値は同じ文書の `DV-xx` にまとめる。
- **版と承認**: 規範文書のどれかを変えたら、本書の `document_version` と `updated_at` も更新する（要件の意味が変わるときは 2 桁目、字句だけの修正は 3 桁目を上げる）。承認者はオーナーとし、①期限が境界 1 の着手前までの未決事項が決定済み、②検証コマンドが合格、③執筆の経緯を知らない独立レビューで `Critical`・`High` の指摘が 0 件、の 3 つを満たしたときに `status` を `approved` にする。境界 1 の本流実装は、承認の後に始める。`[仮定/要確認]`（`OI-28`）

## 文書構成インデックス（規範文書）

| file | role | contents |
| --- | --- | --- |
| [01_scope_and_roadmap.md](./01_scope_and_roadmap.md) | 要件（スコープ） | `REQ-SCP-001`〜`008`（8 件）：学術貢献・Phase 0＋3 層境界・構造分離・予算カウンタ・クリーンルーム移行・ライセンス・二段階公開パッケージ（`must`） |
| [02_aircraft_domain.md](./02_aircraft_domain.md) | 要件（機体ドメイン） | `REQ-DOM-001`〜`007`（7 件）：A4 80 g/m² 固定・直線折りトポロジー・製作性上限・スプリングバック分離・単一座標規約・主目的 $\text{CVaR}_{10}$・CG/AC 方針 |
| [03_physics_and_gates.md](./03_physics_and_gates.md) | 要件（物理・ゲート） | `REQ-PHY-001`〜`005`（5 件）：Gate A/A+/B・Stage 1 IN/OUT 境界・Stage 2 拡張契約・感度分析/アブレーション・2 段階フリーズ |
| [04_experiment_and_print.md](./04_experiment_and_print.md) | 要件（実機・印刷） | `REQ-EXP-001`〜`006`, `REQ-PRT-001`〜`002`（8 件）：定番 6 機体・反復試行/引退・環境統制・無効試行/最小スレート・iPad 撮影・`mivio`＋2 次 OLS・A4 印刷パック |
| [05_runtime_and_compute.md](./05_runtime_and_compute.md) | 要件（環境・計算） | `REQ-ENV-001`〜`002`, `REQ-RES-001`〜`006`（8 件）：Python 3.12＋C++20/CUDA 単一ソース・汎用ロール・絶対安全床・チェックポイント引き継ぎ・クラウドバースト・再現性・RTO |
| [06_data_operations_security.md](./06_data_operations_security.md) | 要件（データ・運用・安全） | `REQ-DAT-001`〜`005`, `REQ-OPS-001`〜`008`, `REQ-SEC-001`（14 件）：可搬データルート・カタログ・ID 規約・追記専用・バックアップ・CLI・監査・異常隔離・RPO・通知・セキュリティ・リポジトリ基盤・Phase 0 CI・最小 AI バイパス防壁（Stage 2 完全封じ込め拡張） |
| [traceability_matrix.md](./traceability_matrix.md) | 横断管理（追跡） | 全 50 `REQ-*`＋3 `CAL-*` の種別・単一 enum `priority`・`stage`・初回必須通過境界 `exit_boundary`・非循環実装依存 `depends_on`（境界単調性）・校正凍結依存 `cal_depends_on`・`notes` |
| [calibration_parameters.md](./calibration_parameters.md) | 横断管理（校正） | Category B 意図的 `TBD` 3 項目（`CAL-001`〜`003`）と凍結契約 |
| [glossary.md](./glossary.md) | 横断管理（用語・記号） | 用語定義・物理記号単一正本・`data_zone`×`phase_tag`×`scenario_mode` 対応表・RPO 3 階層 |
| [acceptance_checklist.md](./acceptance_checklist.md) | 横断管理（受入） | Phase 0＋Stage 1 の境界別の出口判定と、優先度別の ID 参照チェックリスト（全 50 `REQ-*`＋3 `CAL-*` 100% 網羅） |

## 文書構成インデックス（非規範・引き継ぎ退避文書）

以下 2 ファイルは `normative: false`・`status: deferred_handover` であり、要件定義の凍結ロック対象外とする。後続の基本設計および実験計画フェーズで参照・確定する。

| file | role | contents |
| --- | --- | --- |
| [handoff_basic_design.md](./handoff_basic_design.md) | 非規範（基本設計退避） | リファレンス検証環境例、物理・最適化・ソフトウェア・CI・運用詳細の基本設計申し送り事項 |
| [handoff_experiment_protocol.md](./handoff_experiment_protocol.md) | 非規範（実験計画退避） | 計測開始前事前登録凍結項目（統計検定・初速レンジ・共分散等）および現場運用参考手順 |
