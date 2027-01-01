# milcy_alg_v2 ドキュメント制作ガイド

- `document_version`: `1.0.0`
- `created_at`: `2026-12-30T16:45:00Z`
- `updated_at`: `2026-12-30T16:45:00Z`
- `status`: `active`
- `binding_role`: `guidance`（非規範ガイド。正本と矛盾する場合は常に正本を優先する）
- `conventions`: [AGENTS.md](../AGENTS.md) / [.agents/rules.md](../.agents/rules.md) / [CONTRIBUTING.md](../CONTRIBUTING.md) / [.agents/projects.md](../.agents/projects.md) / [docs/要件定義/main.md](./要件定義/main.md) 準拠

## 30 秒クイックリファレンス（DOC-QUICK）

| 目的 | 配置先 | 参照正本 / テンプレート | 適用検証 |
| --- | --- | --- | --- |
| 要件の追加・改訂（規範） | `docs/要件定義/` | [要件定義ハブ](./要件定義/main.md) | ロック対象・横断 ID/DAG 検証 |
| 設計・実験の申し送り（非規範） | `docs/要件定義/handoff_*.md` | [要件定義ハブ](./要件定義/main.md) | 非ロック例外・未定項目許可リスト対象（リンク/衛生必須） |
| 現行設計の記述 | `docs/基本設計/`（`main.md` は現在空） | [設計・計画テンプレート](./templates/design_or_plan.md) | 非ロック `docs/` 検証 |
| 重要な設計判断の記録 | `docs/adr/`（初回作成時に `README.md` 併設） | [ADR テンプレート](./templates/adr.md) / [AGENTS.md](../AGENTS.md) | 非ロック `docs/` 検証（append-only） |
| 実装計画・作業計画 | `docs/plans/` | [設計・計画テンプレート](./templates/design_or_plan.md) | 非ロック `docs/` 検証 |
| 再発防止メモ（非規範） | [KNOWLEDGE.md](../KNOWLEDGE.md) | [記録フォーマット](../KNOWLEDGE.md#記録フォーマット) | `docs/` 外変更（`CI-1` 後は `full`） |

## 1. 目的と正本優先順位（DOC-PURPOSE）

- **why**: 人間と複数 AI エージェントが、`milcy_alg_v2` の Phase 0 機械的ガードレール（ハーネス）に抵触せず、迷わず一貫したドキュメントを制作・更新できるようにするため。
- **what**: ディレクトリ単位の配置判断、ハーネス準拠の制作手順、機械ゲート直結チェック、物理・実験ドメイン記述境界、テンプレートへの入口のみを提供する（規範値・閾値・数式の再定義は行わない）。
- **how_verify**: 本ガイドに従って作成した文書が、ローカル検証（`CI-1` 導入後は `python tools/verify.py`）を通過し、PR 作成後の無知サブエージェントレビューの指摘を解消（または人間が判断・承認）することで確認する。
- **正本優先順位（衝突時の勝敗）**:
  - 仕様・物理・要件定義: [docs/要件定義/main.md](./要件定義/main.md) 配下の規範文書が最優先。
  - 開発規約・承認境界: [AGENTS.md](../AGENTS.md) > [.agents/rules.md](../.agents/rules.md) > [CONTRIBUTING.md](../CONTRIBUTING.md)。
  - プロジェクト固有値（ブランチ・検証コマンド等）: [.agents/projects.md](../.agents/projects.md)（`AGENTS.md` 規定の役割分担に準拠）。
  - 本ガイド（`binding_role: guidance`）は常に最下位とし、本文中の要約と正本が矛盾した場合は正本を優先する。

## 2. ディレクトリ責務と配置判断（DOC-MAP）

- 個別ファイル一覧は列挙せず、ディレクトリ単位の責務のみで判断する（既存ファイル探索はディレクトリ走査または `rg` を使用）。
- **追記 vs 新設**: ADR を除き、まず既存文書への追記で足りるかを確認する。新規作成時は役割が一目でわかるファイル名をつける（[AGENTS.md](../AGENTS.md) 準拠）。
- **命名規則と例外**: 既存日本語ディレクトリ（`docs/要件定義/`, `docs/基本設計/`）はリネームしない。新規ファイル・新規英語ディレクトリは原則 `snake_case` とし、例外は `README.md`（`docs/adr/README.md` 等）および ADR の `YYYYMMDD-NN-<kebab-case>.md` のみとする。
- **編集ロック境界**: 保護対象パスの単一正本は [06_data_operations_security.md](./要件定義/06_data_operations_security.md) の `REQ-OPS-007`（将来 `REQ-OPS-008` マージ後は併せて参照）とし、`AGENTS.md`・`.agents/**`・`CONTRIBUTING.md`・`.github/workflows/**`・規範要件文書（`handoff_*.md` 例外を除く）は明示的な依頼・承認なしに編集しない。

## 3. ハーネス準拠の制作ワークフロー（DOC-FLOW）

1. **対象分類と PR 境界**: 変更対象が非ロック `docs/` 内か確認する。`docs_fast` 判定はコミット単位ではなく **PR 差分全体** で行われるため、`README.md` 等 `docs/` 外ファイルを 1 件でも含む PR は `CI-1` 導入後に `full` モード対象となる（`docs_fast` に収める場合は `docs/` のみで PR を分離する）。
2. **`git worktree` 分離と検証基準の固定**: `master`（依存 PR がある場合は前 PR ブランチ）から OneDrive 同期対象外の短い ASCII パス `../worktrees/<branch>`（`/` は `-` に置換）へ分離し、執筆前に受け入れ条件と検証コマンドを固定する。
3. **執筆**: 第 4 章のフォーマット・衛生規約、物理・実験文書の場合は第 5 章の正本ポインタに従って記述する。
4. **コミット・push 前のローカル機械検証（段階適用）**:
   - **【現行 `master`（`CI-1` 未導入）】**: 個別チェックで LF 統一・UTF-8（BOM なし）・NFC・相対リンク/アンカー実在・未定プレースホルダ・Public 衛生（秘密情報/ローカル絶対パス/ホスト名）・箇条書き階層数を確認する。一時検証スクリプトはコミット前に削除し、検査条件と結果サマリを PR 本文へ残す。
   - **【`CI-1` 導入後（PR #13 マージ時に切替）】**: [.agents/projects.md](../.agents/projects.md) 定義の `python tools/verify.py` を実行する。
5. **コミット分割と PR 作成**: `docs:` 接頭辞を用い、1 コミット = 1 変更理由（現行目安は [AGENTS.md](../AGENTS.md) 準拠の 5 ファイル以下・150 行以下、超過時は分割または理由明記）で明示的にステージングして積む。`README.md`・`KNOWLEDGE.md` 更新は別コミットに分離する。PR は `documentation` ラベルを付与し、`.github/PULL_REQUEST_TEMPLATE.md` に沿って検証基準・実行ログ・依存 PR を記載する。
   - AI 用 fine-grained PAT の権限境界（[.agents/projects.md](../.agents/projects.md) 準拠、`workflows:write` なし）により、`.github/workflows/` 変更時は人間が push する。
6. **PR 作成後の無知サブエージェントレビューと後始末**: 実装時の会話履歴を持たない別セッション/サブエージェントへ差分と変更目的のみを渡し、投稿前に PR タイトル・本文・コメントの Public 衛生をサニタイズしたうえでコメント投稿する（[AGENTS.md](../AGENTS.md) 準拠、`approve` / `request-changes` 不可）。完了後はシェル・エディタを解放し `git worktree remove`（必要に応じ `git worktree prune`）で削除する。

## 4. 共通フォーマット・機械ゲート規約（DOC-GATE）

- **文字コード・改行・OS 移植性**: UTF-8（BOM なし）・LF 改行統一（[.gitattributes](../.gitattributes) 準拠、バイナリ拡張子保護、`.bat`/`.cmd` のみ CRLF 例外）。Windows ローカルでは `core.autocrlf=false`（既存クローンは `git add --renormalize .`）・`core.quotepath=false`・UTF-8 入出力（`PYTHONUTF8=1`）を前提とし、NFC 正規化・大小文字衝突なし・Windows 予約名/末尾ドット/禁則文字禁止を守る。
- **構造・日時・命名**: 2W1H（`why` / `what` / `how_verify`）・フラット構造（箇条書き最大 2 階層：トップレベル `-` と 1 段字下げ `  -` まで）・メタデータ/プロパティキーは `snake_case`・日時は ISO8601 UTC（`YYYY-MM-DDTHH:MM:SSZ`）。
- **相対リンクとアンカー**: リポジトリ内リンクは生 UTF-8 の相対パスかつ追跡ファイルとの大文字小文字・NFC 完全一致とする。未作成ディレクトリ（`docs/adr/` 等）や空ファイル内アンカーへリンクを張らない。外部 URL は非ブロッキング扱い。
- **未定項目・プレースホルダ厳密ルール**: 機械検査はメタデータ/frontmatter を参照せず、厳密パス許可リスト（`docs/要件定義/handoff_*.md` 全文、および [calibration_parameters.md](./要件定義/calibration_parameters.md) の `CAL-*` 構造化未定欄）のみ免除する（正本は `REQ-OPS-007`）。それ以外の文書（テンプレート含む）ではインラインコード内であっても禁止プレースホルダを書かず、禁止例は必ずフェンスドコードブロック内に隔離する。

```text
禁止される記載例（フェンスドコードブロック外での使用不可）:
[TBD], [TODO], [FIXME], [要記入], [未記入], TODO:, FIXME:, XXX:
```

- **Public リポジトリ衛生**: トークン（PAT 等）・秘密鍵・ローカル絶対パス（Windows/POSIX/OneDrive/実ユーザー名/ローカルホスト名）・実メールアドレス・ファイル URI スキームによるローカルリンク・未サニタイズのローカルログを一切含めない。パス例示は相対パスまたは `<REPO_ROOT>/...` を使う。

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

## 6. テンプレート参照（DOC-TPL）

- 一般設計・実装計画書: [docs/templates/design_or_plan.md](./templates/design_or_plan.md)
- アーキテクチャ決定記録（ADR・append-only）: [docs/templates/adr.md](./templates/adr.md)
- 再発防止メモ（1 行記録）: [KNOWLEDGE.md（記録フォーマット）](../KNOWLEDGE.md#記録フォーマット)
- 要件定義（規範文書）: 既存構造を優先し [docs/要件定義/main.md](./要件定義/main.md) に従う
