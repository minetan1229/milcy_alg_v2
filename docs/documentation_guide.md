# milcy_alg_v2 ドキュメント制作ガイド

- `document_version`: `1.1.1`
- `created_at`: `2026-12-30T16:45:00Z`
- `updated_at`: `2027-01-01T02:22:07Z`
- `status`: `active`
- `binding_role`: `guidance`（非規範ガイド。正本と矛盾する場合は常に正本を優先する）
- `conventions`: [AGENTS.md](../AGENTS.md) / [.agents/rules.md](../.agents/rules.md) / [CONTRIBUTING.md](../CONTRIBUTING.md) / [.agents/projects.md](../.agents/projects.md) / [docs/要件定義/main.md](./要件定義/main.md) 準拠

## 1. 目的・適用範囲と正本優先順位（DOC-PURPOSE）

- **why**: 人間と複数 AI エージェントが、`milcy_alg_v2` の Phase 0 機械的ガードレール（ハーネス）および規範文書体系に抵触せず、配置判断・執筆・検証・レビューを一貫した品質で遂行できるようにするため。
- **what**: 文書種別ごとの配置・編集ロック・検証要件の体系的リファレンス、ハーネス準拠の制作ワークフロー、機械ゲート直結のフォーマット規約、物理・実験ドメインの記述境界、提出前レビュー観点、およびテンプレート運用手順を提供する（規範値・閾値・数式の再定義は行わない）。
- **how_verify**: 本ガイドに従って制作・改訂した文書が、ローカル機械検証（`CI-1` 導入後は `python tools/verify.py`）を全項目通過し、独立した無知サブエージェントレビューの指摘を解消（または人間が判断・承認）することで確認する。
- **執筆品質原則（簡易・時短優先の禁止）**:
  - 短時間で読了・設定できることを優先した簡易な早見表・省略版・表層的な要約は作成しない。
  - 読了や設定に相応の時間がかかっても、前提条件・判断基準・例外境界・検証手順・承認要件まで実務で迷わず完結できる十分な具体性と体系性を備えた記述を原則とする（規範値・閾値・数式は複製せず正本へリンクする）。
- **参照タイミングと運用前提**:
  - **着手前（配置・権限確認）**: 第 2 章で対象文書の配置先・編集ロック境界・必要な承認要件を確認する。
  - **執筆中（構造・規約適用）**: 第 3 章〜第 5 章に沿って、2W1H・フラット構造・機械ゲート規約・ドメイン正本ポインタを適用する。
  - **提出・レビュー前（品質検証）**: 第 6 章のレビュー観点とローカル機械検証を通過したうえで PR を作成・送信する。
- **正本優先順位（衝突時の勝敗）**:
  - 仕様・物理・要件定義: [docs/要件定義/main.md](./要件定義/main.md) 配下の規範文書が最優先。
  - 開発規約・承認境界: [AGENTS.md](../AGENTS.md) > [.agents/rules.md](../.agents/rules.md) > [CONTRIBUTING.md](../CONTRIBUTING.md)。
  - プロジェクト固有値（ブランチ・検証コマンド等）: [.agents/projects.md](../.agents/projects.md)（[AGENTS.md](../AGENTS.md) 規定の役割分担に準拠）。
  - 本ガイド（`binding_role: guidance`）は常に最下位とし、本文中の要約と正本が矛盾した場合は正本を優先する。

## 2. 文書種別・配置・運用リファレンス（DOC-MAP）

リポジトリ内のドキュメントは役割・規範性・編集ロック境界ごとに配置先を分離する。個別ファイル一覧は本書に固定列挙せず、ディレクトリ単位の責務と実ディレクトリの走査（`rg` 等）で判断する。

| 文書種別 | 配置先 | 位置づけ | 編集ロック・承認境界 | 参照正本 / テンプレート | 適用検証 |
| --- | --- | --- | --- | --- | --- |
| 要件定義（仕様・制約） | `docs/要件定義/`（`01_*.md`〜`06_*.md`・横断管理表） | 規範（SSoT） | ロック対象（明示的依頼・人間専用承認必須） | [要件定義ハブ](./要件定義/main.md) | ロック対象・横断 ID/DAG・チェックリスト 100% 照合 |
| 設計・実験の申し送り | `docs/要件定義/handoff_*.md` | 非規範（退避） | 非ロック例外（未定項目許可リスト対象） | [要件定義ハブ](./要件定義/main.md) | リンク・LF・UTF-8・Public 衛生必須 |
| 現行設計書 | `docs/基本設計/`（`main.md` は現在空） | 現行設計の正 | 非ロック `docs/`（仕様変更時は要件定義と整合確認） | [設計・計画テンプレート](./templates/design_or_plan.md) | 非ロック `docs/` 検証（`docs_fast` 対象） |
| アーキテクチャ決定記録（ADR） | `docs/adr/`（初回作成時に `README.md` 併設） | 設計判断履歴（append-only） | マージ済み過去 ADR は改変禁止（置換時は新 ADR の `supersedes` で記録） | [ADR テンプレート](./templates/adr.md) / [AGENTS.md](../AGENTS.md) | 非ロック `docs/` 検証（append-only 整合） |
| 実装計画・作業計画 | `docs/plans/` | 実装・作業方針 | 非ロック `docs/`（仕様変更時は要件定義・基本設計と整合確認） | [設計・計画テンプレート](./templates/design_or_plan.md) | 非ロック `docs/` 検証（`docs_fast` 対象） |
| ガイド・テンプレート | `docs/` 直下・`docs/templates/` | 非規範ガイド・雛形 | 非ロック `docs/`（正本優先順位を遵守） | [AGENTS.md](../AGENTS.md) / [CONTRIBUTING.md](../CONTRIBUTING.md) | 非ロック `docs/` 検証（`docs_fast` 対象） |
| 再発防止メモ | [KNOWLEDGE.md](../KNOWLEDGE.md) | 非規範（ミス一覧） | `docs/` 外（変更時は別コミット分離） | [記録フォーマット](../KNOWLEDGE.md#記録フォーマット) | `docs/` 外変更（`CI-1` 後は `full` 対象） |

- **配置境界の判定指針**:
  - **規範要件 vs 申し送り**: システム全体で検証必須の仕様・数値ゲート・外部契約は `docs/要件定義/` に置き、後続フェーズで詳細化・確定する設計詳細や実験運用参考手順は `docs/要件定義/handoff_*.md` に分離する。
  - **基本設計 vs ADR vs 実装計画**: 現在のシステム構成・インターフェース・データ契約は `docs/基本設計/`、なぜその方式を選び代替案を退けたかという重要な設計判断は `docs/adr/`、特定タスクの作業手順・コミット分割・ロールバック計画は `docs/plans/` に記述する。
  - **再発防止メモとの分離**: 一度発生したミスや環境固有の罠は [KNOWLEDGE.md](../KNOWLEDGE.md) に 1 行形式で追記し、恒久的な仕様や検証基準は [KNOWLEDGE.md](../KNOWLEDGE.md) ではなく正本（`docs/要件定義/`・契約ファイル）へ反映する。
- **追記 vs 新設の判断と目次ハブ同期**: ADR を除き、まず既存文書への追記・改訂で責務を収められるかを確認する。新規作成する場合は役割が一目でわかるファイル名をつける（[AGENTS.md](../AGENTS.md) 準拠）。`docs/要件定義/` 配下（および今後目次ハブ `main.md` を運用するディレクトリ）でファイルを追加・リネーム・削除する場合は、新規作成・変更タスクに該当 `main.md` の目次インデックス更新を必ず含める（規範／非規範の区分と役割・内容を明記し、`docs/要件定義/main.md` は `python tools/verify.py` の `docs_gate` で網羅性を機械検証する）。
- **命名規則とディレクトリ保護**: 既存日本語ディレクトリ（`docs/要件定義/`, `docs/基本設計/`）はリネームしない。新規ファイル・新規英語ディレクトリは原則 `snake_case` とし、例外は `README.md`（`docs/adr/README.md` 等）および ADR の `YYYYMMDD-NN-<kebab-case>.md` のみとする。
- **編集ロック境界と承認要件**: 保護対象パスの単一正本は [06_data_operations_security.md](./要件定義/06_data_operations_security.md) の `REQ-OPS-007`（および段階拡張を規定する `REQ-OPS-008`）とする。`AGENTS.md`・`.agents/**`・`CONTRIBUTING.md`・`.github/workflows/**`・規範要件文書（`handoff_*.md` 例外を除く）は明示的な依頼・人間専用承認なしに編集しない。AI と同一権限で付与可能な PR ラベル・本文・コミットメッセージ単独での承認は認められない。

## 3. ハーネス準拠の制作・レビュー・提出ワークフロー（DOC-FLOW）

1. **対象分類と PR 境界の確定**: 変更対象が非ロック `docs/` 内か、ロック対象または `docs/` 外ファイルを含むかを確認する。`docs_fast` 判定はコミット単位ではなく **PR 差分全体**（rename 前後・削除パス含む）で行われるため、`README.md` や `KNOWLEDGE.md` 等 `docs/` 外ファイルを 1 件でも含む PR は `CI-1` 導入後に `full` モード対象となる（`docs_fast` に収める場合は `docs/` のみで PR を分離する）。
2. **`git worktree` 分離と検証基準の事前固定**: `master`（依存 PR がある場合は前 PR ブランチ）から OneDrive 同期対象外の短い ASCII パス `../worktrees/<branch>`（`/` は `-` に置換）へ分離し、執筆開始前に受け入れ条件と検証コマンドを固定する（執筆後に結果へ合わせて基準を緩和しない）。
3. **執筆・目次同期・正本整合の確認**: 第 4 章のフォーマット・衛生規約、物理・実験文書の場合は第 5 章の単一正本ポインタに従って記述する。`docs/要件定義/` 配下でファイルを追加・リネーム・削除した場合は、作業タスク内で [docs/要件定義/main.md](./要件定義/main.md) の目次インデックスも同期更新する。既存記述とコード・正本の乖離を発見した場合は独断で書き換えず、根拠（相対パス・行番号）を添えて報告・確認する。
4. **コミット・push 前のローカル機械検証（段階適用）**:
   - **【現行 `master`（`CI-1` 未導入）】**: 個別チェックで LF 改行統一・UTF-8（BOM なし）・NFC 正規化・相対リンク/アンカー実在・禁止プレースホルダ不在・Public 衛生（秘密情報・ローカル絶対パス・実ユーザー名・ホスト名）・箇条書き最大 2 階層を確認する。一時検証スクリプトはコミット前に削除し、検査条件と結果サマリを PR 本文へ残す。
   - **【`CI-1` 導入後】**: [.agents/projects.md](../.agents/projects.md) 定義の単一検証コマンド `python tools/verify.py` を実行し、全項目通過を確認する。
5. **コミット分割と PR 作成**: `docs:` 接頭辞を用い、1 コミット = 1 変更理由（目安は [AGENTS.md](../AGENTS.md) 準拠の 5 ファイル以下・150 行以下、超過時は分割または理由明記）で明示的にステージングする。`README.md`・`KNOWLEDGE.md` 更新は別コミットに分離する。PR は `documentation` ラベルを付与し、[.github/PULL_REQUEST_TEMPLATE.md](../.github/PULL_REQUEST_TEMPLATE.md) に沿って検証基準・実行ログ・依存 PR を記載する。
   - GitHub 操作は [tools/README.md](../tools/README.md) に従い `python3 tools/pr_ops.py` を使用する。AI 用 fine-grained PAT の権限境界（[.agents/projects.md](../.agents/projects.md) 準拠、`workflows:write` なし）により、`.github/workflows/` 変更時は人間が push する。
6. **独立レビューと後始末**: 実装時の会話履歴を持たない別セッション/無知サブエージェントへ差分と変更目的のみを渡してレビューを受け、投稿前に PR タイトル・本文・コメントの Public 衛生をサニタイズしたうえでコメント投稿する（[AGENTS.md](../AGENTS.md) 準拠、`approve` / `request-changes` 不可）。完了後はシェル・エディタを解放し `git worktree remove`（必要に応じ `git worktree prune`）で削除する。

## 4. 共通フォーマット・機械ゲート規約（DOC-GATE）

- **文字コード・改行・OS 移植性**: UTF-8（BOM なし）・LF 改行統一（[.gitattributes](../.gitattributes) 準拠、バイナリ拡張子保護、`.bat`/`.cmd` のみ CRLF 例外）。Windows ローカルでは `core.autocrlf=false`（既存クローンは `git add --renormalize .`）・`core.quotepath=false`・UTF-8 入出力（`PYTHONUTF8=1`）を前提とし、NFC 正規化・大小文字衝突なし・Windows 予約名/末尾ドット/禁則文字禁止を守る。
- **構造・メタデータ・日時・命名**:
  - 文書冒頭に `document_version`・`created_at`・`updated_at`・`status`・`binding_role` 等のメタデータを `snake_case` キーで配置し、日時は ISO8601 UTC（`YYYY-MM-DDTHH:MM:SSZ`）で記録する（改訂時は `created_at` を保持し、`updated_at` と必要に応じて `document_version` を更新する）。
  - 本文は 2W1H（`why` / `what` / `how_verify`）とフラット構造（箇条書き最大 2 階層：トップレベル `-` または `1.` と、1 段字下げ `  -` / `   -` まで）を徹底し、3 段目以降のネストを作らない。
- **相対リンク・アンカー・目次網羅性**: リポジトリ内リンクは生 UTF-8 の相対パスかつ追跡ファイルとの大文字小文字・NFC 完全一致とする。未作成ディレクトリ（`docs/adr/`・`docs/plans/` 等）や空ファイル内アンカーへリンクを張らない。外部 URL は非ブロッキング扱いとする。`docs/要件定義/` 配下の全 Markdown ファイル（`main.md` 自身を除く）は [docs/要件定義/main.md](./要件定義/main.md) から相対リンクで参照されていることを `python tools/verify.py` で機械検証する。
- **未定項目・プレースホルダ厳密ルール**: 機械検査はメタデータ/frontmatter の自己申告を参照せず、厳密パス許可リスト（`docs/要件定義/handoff_*.md` 全文、および [calibration_parameters.md](./要件定義/calibration_parameters.md) の `CAL-*` 構造化未定欄）のみ免除する（正本は `REQ-OPS-007`）。それ以外の文書（テンプレート含む）ではインラインコード内であっても禁止プレースホルダを書かず、禁止例は必ずフェンスドコードブロック内に隔離する。

```text
禁止される記載例（フェンスドコードブロック外での使用不可）:
[TBD], [TODO], [FIXME], [要記入], [未記入], TODO:, FIXME:, XXX:
```

- **Public リポジトリ衛生**: トークン（PAT 等）・秘密鍵・ローカル絶対パス（Windows・POSIX・OneDrive・実ユーザー名・ローカルホスト名）・実メールアドレス・ファイル URI スキームによるローカルリンク・未サニタイズのローカルログを一切含めない。パス例示は相対パスまたは `<REPO_ROOT>/...` を用いる。

## 5. 物理・数値・実験ドメイン文書の記述境界（DOC-PHYS）

既存規約（[CONTRIBUTING.md](../CONTRIBUTING.md) 等）と記述境界が競合した場合、物理記号・座標・校正定義は下表の単一正本（SSoT）を優先し、本ガイドは記述手続きのみを補完する。数式・係数・座標変換図は本書へ複製しない。

| 対象領域（参照条件） | 単一正本（SSoT） | 文書執筆時の必須境界 |
| --- | --- | --- |
| 物理記号・変数・単位（数式・指標記載時） | [glossary.md](./要件定義/glossary.md) | SI 単位（内部式/コードは `rad`、図表 `deg` は単位明示）、無次元係数は参照量（$S, c, b, \rho$）を正本リンク、`CVaR_10` は単位 `s` と 5 速度重み参照を併記 |
| 座標系・符号・機体前提（物理モデル記載時） | [02_aircraft_domain.md](./要件定義/02_aircraft_domain.md) | FRD/NED 単一規約・回転順序・重力軸・$C_{m\alpha}$ 符号・カメラ座標変換は正本参照とし、符号が曖昧な定性表現を禁止 |
| Gate A/A+/B・Stage 境界（検証・モデル記載時） | [03_physics_and_gates.md](./要件定義/03_physics_and_gates.md) | Stage 1 / Stage 2 適用範囲・除外現象（フル 2-Way FSI 除外等）および Gate 報告の 4 点（実測/閾値/誤差定義/合否）を明記 |
| 実機実験・`mivio` 計測（実験データ記載時） | [04_experiment_and_print.md](./要件定義/04_experiment_and_print.md) | `mivio` 由来データは生座標/PTS/CFR 検査ステータス・除外基準、および標本数 $n$・不確かさ指標を併記 |
| 再現性・数値解法条件（定量結果記載時） | [05_runtime_and_compute.md](./要件定義/05_runtime_and_compute.md) | `cal_set_hash`・`git_sha`・`rng_seed`・数値解法条件（積分器/`dt`/精度）を記録またはアーティファクト参照で明記 |
| 意図的 TBD（校正項目参照時） | [calibration_parameters.md](./要件定義/calibration_parameters.md) | `CAL-001`〜`003` は他文書では ID 参照のみ許可し、仮数値の複製・埋め込みを禁止 |
| データ隔離・JSON/ログ契約（データ扱い時） | [06_data_operations_security.md](./要件定義/06_data_operations_security.md) | JSON/ログキーは `snake_case`、データゾーン分離と `holdout_final` 遮断を遵守 |

- **データゾーン運用**: 数値・表・図には `[provisional]` / `[calibrated]` / `[holdout_final]` を明示し、混在派生結果は最弱ゾーン（`provisional` 優先）を継承する。`holdout_final` は最終合否など最小サマリのみ許可し、探索・調整に転用可能な生誤差や失敗傾向の記載を禁止する。

## 6. 提出前セルフチェック・独立レビュー観点（DOC-REVIEW）

機械ゲート（第 4 章）で自動検出できる項目に加え、提出前のセルフチェックおよび無知サブエージェントレビューでは以下の意味論的・運用観点を重点確認する。

- **記述品質と具体性（簡易・時短要約の排除）**: 短時間での読了や設定を優先した簡易な早見表・省略版・表層的な要約へ逃げておらず、前提・判断基準・例外・検証手順まで実務でそのまま運用できる密度と具体性が確保されているか確認する。
- **正本整合と非複製**: 規範文書（`docs/要件定義/`）・開発規約（[AGENTS.md](../AGENTS.md) / [CONTRIBUTING.md](../CONTRIBUTING.md)）・プロジェクト設定（[.agents/projects.md](../.agents/projects.md)）と矛盾する記述や、閾値・数式・係数の無断複製がないか確認する。
- **目次ハブ同期**: `docs/要件定義/` 配下でファイルの追加・リネーム・削除がある PR において、[docs/要件定義/main.md](./要件定義/main.md) の目次インデックスが抜け漏れなく更新され、規範／非規範の区分と役割説明が実態と一致しているか確認する。
- **スコープとロック遵守**: 依頼範囲外のファイルやロック対象パスへの無断変更が混入していないか、`docs_fast` 対象を維持すべき PR に `docs/` 外ファイルが紛れ込んでいないかを `git diff --name-status` で確認する。
- **2W1H と検証可能性**: 目的（`why`）・範囲（`what`）・合格条件（`how_verify`）が具体的かつ検証可能な表現になっており、未確認の事実を「確認済み」と断定していないか確認する。
- **PR・コミット品質**: コミット粒度が 1 コミット = 1 変更理由になっており、PR 本文に検証基準・実行ログ・依存 PR・残課題が [.github/PULL_REQUEST_TEMPLATE.md](../.github/PULL_REQUEST_TEMPLATE.md) に沿って記載されているか確認する。

## 7. テンプレート参照と保守運用（DOC-TPL）

- **テンプレート・正本入口**:
  - 一般設計・実装計画書: [docs/templates/design_or_plan.md](./templates/design_or_plan.md)
  - アーキテクチャ決定記録（ADR・append-only）: [docs/templates/adr.md](./templates/adr.md)
  - 再発防止メモ（1 行記録）: [KNOWLEDGE.md（記録フォーマット）](../KNOWLEDGE.md#記録フォーマット)
  - 要件定義（規範文書）: 既存構造を優先し [docs/要件定義/main.md](./要件定義/main.md) に従う
- **テンプレート複製時の必須処理**: 複製時はテンプレート内の案内用 HTML コメントブロックを削除し、`<...>` 形式の未記入箇所をすべて実内容へ置換する。ADR は `master` マージ前に `status` を `accepted` または `rejected` へ確定させる。
- **本ガイドの保守方針**: 正本（[AGENTS.md](../AGENTS.md)・[CONTRIBUTING.md](../CONTRIBUTING.md)・[.agents/projects.md](../.agents/projects.md)・`docs/要件定義/`）の変更により手順・配置・ゲート条件が変わった場合は、本ガイドも追従更新し、`document_version` と `updated_at`（ISO8601 UTC）を更新する。
