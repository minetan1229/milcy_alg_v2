# milcy_alg_v2 要件定義書（v1.2.2）

- `document_version`: `1.2.2`
- `created_at`: `2026-12-21T15:54:00Z`
- `updated_at`: `2027-01-02T11:45:00Z`
- `status`: `in_review`
- `scope`: 要件定義のみ（内部クラス設計・データストア実装・数値ソルバ詳細設計・実験手順細則は非規範の引き継ぎ文書へ分離。実行環境制約・機械的検証境界・外部連携契約のみ規範文書に含める）
- `target_repository`: `https://github.com/minetan1229/milcy_alg_v2`
- `reference_repository`: `https://github.com/minetan1229/Milcy-algorithm`（コード流用禁止・参考文献のみ）
- `external_measurement_tool`: `https://github.com/minetan1229/mivio`（実機動画フレーム・生座標/PTS/CFR 検査用・独立外部ツール連携）
- `conventions`: [CONTRIBUTING.md](../../CONTRIBUTING.md) / [AGENTS.md](../../AGENTS.md) / [.agents/rules.md](../../.agents/rules.md) 準拠（流暢な日本語・2W1H 徹底・フラット構造・`snake_case`・ISO8601 UTC・LF 改行）

## 本書の目的・読み方・表記規約

本書は ISO/IEC/IEEE 29148 および IPA 非機能要求グレード 6 分野（`availability`・`performance`・`operations`・`migration`・`security`・`environment`）に基づき、`milcy_alg_v2` の全要件（50 `REQ-*`＋3 `CAL-*`）を **1 要件＝1 テスト単位** の粒度で定義する目次ハブである（複合要件 7 件［`OI-04` 承認済］は既存 53 ID 体系を維持し、テスト・受入管理側でサブチェック項目番号により 1 テスト単位へ分解管理する）。

- 各要件は 2W1H（`why`＝理由・背景、`what`＝検証可能な必須仕様、`how_verify`＝検証手段と定量的合格基準）のフラットな見出し＋箇条書き形式で記述する（原則 1 項目 1 行、3 サブ項目以上のみ 2 段目展開、最大ネスト 2 段）。
- 非機能要件（`NFR`）には IPA 6 分野のいずれかを必須付与する。機能要件（`FR`）・研究制約（`CON`）は原則 `ipa_area: n/a` とし、品質特性（`security`・`migration`・`operations`・`environment`・`performance` 等）の横断管理上分類が有用な項目に限り該当 IPA 分野の付与を許容する。種別・優先度・対象 Stage・初回必須通過境界（`exit_boundary`）・実装依存 DAG（`depends_on`）・校正凍結依存（`cal_depends_on`）は [traceability_matrix.md](./traceability_matrix.md) に集約する。
- プロパティ名・設定キー・ログフィールドは `snake_case` を原則とする。ただし **要件 ID（`REQ-*`）・校正項目 ID（`CAL-*`）・標準物理/数式記号（例：$\text{CVaR}_{10}$, $C_{m\alpha}$, $L/D$, $T_{\text{floor}}$）および固有名詞** は表記上の例外とする（JSON/ログ上のキー名は `cvar_10` 等の `snake_case` を使用）。
- ツール名やハードウェア名に「例：〜」と記した箇所は非義務の推奨参照例（informative）とする。
- 実測前に机上で確定すると検証基準そのものが歪む 3 項目は Category B（意図的 `TBD`）として [calibration_parameters.md](./calibration_parameters.md) に分離する。

## 文書構成インデックス（規範文書）

| file | role | contents |
| --- | --- | --- |
| [01_scope_and_roadmap.md](./01_scope_and_roadmap.md) | 要件（スコープ） | `REQ-SCP-001`〜`008`（8 件）：学術貢献・Phase 0＋3 層境界・構造分離・予算カウンタ・クリーンルーム移行・ライセンス・二段階公開パッケージ（`must`。`REQ-SCP-005` のみ `should`：`OI-03`） |
| [02_aircraft_domain.md](./02_aircraft_domain.md) | 要件（機体ドメイン） | `REQ-DOM-001`〜`007`（7 件）：A4 80 g/m² 固定・直線折りトポロジー・製作性上限・スプリングバック分離・単一座標規約・主目的 $\text{CVaR}_{10}$・CG/AC 方針 |
| [03_physics_and_gates.md](./03_physics_and_gates.md) | 要件（物理・ゲート） | `REQ-PHY-001`〜`005`（5 件）：Gate A/A+/B・Stage 1 IN/OUT 境界・Stage 2 拡張契約・感度分析/アブレーション・2 段階フリーズ |
| [04_experiment_and_print.md](./04_experiment_and_print.md) | 要件（実機・印刷） | `REQ-EXP-001`〜`006`, `REQ-PRT-001`〜`002`（8 件）：定番 6 機体・反復試行/引退・環境統制・無効試行/最小スレート・iPad 撮影・`mivio`＋2 次 OLS・A4 印刷パック |
| [05_runtime_and_compute.md](./05_runtime_and_compute.md) | 要件（環境・計算） | `REQ-ENV-001`〜`002`, `REQ-RES-001`〜`006`（8 件）：Python 3.12＋C++20/CUDA 単一ソース・汎用ロール・絶対安全床・チェックポイント引き継ぎ・クラウドバースト・再現性・RTO |
| [06_data_operations_security.md](./06_data_operations_security.md) | 要件（データ・運用・安全） | `REQ-DAT-001`〜`005`, `REQ-OPS-001`〜`008`, `REQ-SEC-001`（14 件）：可搬データルート・カタログ・ID 規約・追記専用・バックアップ・CLI・監査・異常隔離・RPO・通知・セキュリティ・リポジトリ基盤・Phase 0 CI・最小 AI バイパス防壁（Stage 2 完全封じ込め拡張） |
| [traceability_matrix.md](./traceability_matrix.md) | 横断管理（追跡） | 全 50 `REQ-*`＋3 `CAL-*` の種別・単一 enum `priority`・`stage`・初回必須通過境界 `exit_boundary`・非循環実装依存 `depends_on`（境界単調性）・校正凍結依存 `cal_depends_on`・`notes` |
| [calibration_parameters.md](./calibration_parameters.md) | 横断管理（校正） | Category B 意図的 `TBD` 3 項目（`CAL-001`〜`003`）と凍結契約 |
| [glossary.md](./glossary.md) | 横断管理（用語・記号） | 用語定義・物理記号単一正本・`data_zone`×`phase_tag`×`scenario_mode` 対応表・RPO 3 階層 |
| [acceptance_checklist.md](./acceptance_checklist.md) | 横断管理（受入） | Phase 0＋Stage 1 ゲート別 ID 参照チェックリスト（全 50 `REQ-*`＋3 `CAL-*` 100% 網羅） |
| [open_issues.md](./open_issues.md) | 横断管理（未決・リスク） | 未決事項・仮定事項・リスク管理台帳（分類 B `[仮定/要確認]`・分類 C `[人間判断必須]` の `OI-01`〜`OI-11`・`OI-51`〜`OI-53` 一元管理） |

## 文書構成インデックス（非規範・引き継ぎ退避文書）

以下 3 ファイルは `normative: false` であり、要件定義の凍結ロック対象外とする。引き継ぎ 2 ファイル（`status: deferred_handover`）は後続の基本設計および実験計画フェーズで参照・確定し、`todo.md` は進捗管理ダッシュボードとして運用する。

| file | role | contents |
| --- | --- | --- |
| [handoff_basic_design.md](./handoff_basic_design.md) | 非規範（基本設計退避） | リファレンス検証環境例、物理・最適化・ソフトウェア・CI・運用詳細の基本設計申し送り事項 |
| [handoff_experiment_protocol.md](./handoff_experiment_protocol.md) | 非規範（実験計画退避） | 計測開始前事前登録凍結項目（統計検定・初速レンジ・共分散等）および現場運用参考手順 |
| [todo.md](./todo.md) | 非規範（進捗管理） | アーキテクチャ検証 18 項目の達成状況、優先順位付き ToDo、および YAGNI 線引きトラッカー |
