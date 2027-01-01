# アーキテクチャ決定記録（ADR）一覧

- `document_version`: `1.0.0`
- `created_at`: `2027-01-01T09:30:00Z`
- `updated_at`: `2027-01-01T13:06:00Z`
- `status`: `active`
- `binding_role`: `adr_index`

本ディレクトリは `milcy_alg_v2` における設計上の重要な意思決定（なぜその方式を採用し、どの代替案を退けたか）を記録する append-only 履歴である。運用規約は [AGENTS.md](../../AGENTS.md) および [docs/documentation_guide.md](../documentation_guide.md)、雛形は [docs/templates/adr.md](../templates/adr.md) を正本とする。

## 運用ルール

- **採番規則**: `YYYYMMDD-NN-<kebab-case>.md`（UTC 日付、`01` 始まり連番）。並行ブランチで同日連番が衝突した場合はマージ前にリベースして再採番し、本一覧および関連参照パスを更新する。
- **append-only**: `master` マージ済みの ADR は `status` 欄を含め変更禁止とする。方針変更時は新 ADR の `supersedes` 欄に旧 ADR ID を明記し、本ファイルの状態列のみ更新する。
- **規範正本との関係**: 要件・数値閾値・詳細数式・外部契約の単一正本は [docs/要件定義/main.md](../要件定義/main.md) 配下の規範文書に置き、ADR は設計判断の根拠・却下代替案・影響境界を記録する（詳細定数や正規表現の複製は避け、正本アンカーを参照する）。

## 有効 ADR 一覧

| ADR ID | タイトル | 状態 | 置換対象 | 根拠要件（`source_requirements` 完全一致） | ファイル |
| --- | --- | --- | --- | --- | --- |
| `20270101-01` | 横断品質特性の優先順位とトレードオフ基準 | `accepted` | `none` | `REQ-SCP-003`, `REQ-SCP-004`, `REQ-PHY-001`, `REQ-RES-004`, `REQ-RES-005`, `REQ-OPS-004`, `REQ-OPS-008` | [20270101-01-quality-attribute-priorities.md](./20270101-01-quality-attribute-priorities.md) |
| `20270101-02` | 実行基盤・決定論ビルド・依存境界・クリーンルーム移行 | `accepted` | `none` | `REQ-ENV-001`, `REQ-ENV-002`, `REQ-SCP-004`, `REQ-SCP-006`, `REQ-SCP-007`, `REQ-RES-005` | [20270101-02-runtime-stack-and-deterministic-build.md](./20270101-02-runtime-stack-and-deterministic-build.md) |
| `20270101-03` | 物理モデル境界・付加質量方式 (b) 固定・Stage 1 除外範囲 | `accepted` | `none` | `REQ-PHY-001`, `REQ-PHY-002`, `REQ-PHY-003`, `REQ-DOM-005`, `REQ-SCP-003`, `REQ-SCP-005` | [20270101-03-physics-model-boundary-and-added-mass.md](./20270101-03-physics-model-boundary-and-added-mass.md) |
| `20270101-04` | 4 階層小文字 ASCII ID・盲検性・不変永続化契約 | `accepted` | `none` | `REQ-DAT-003`, `REQ-DAT-004`, `REQ-EXP-004` | [20270101-04-four-tier-ascii-id-and-immutability.md](./20270101-04-four-tier-ascii-id-and-immutability.md) |
| `20270101-05` | 3 資源カウンタ・停滞不変条件・統一停止式・RQMC/CRN/OOS 予算契約 | `accepted` | `none` | `REQ-SCP-005`, `REQ-DOM-006`, `REQ-RES-004`, `REQ-OPS-003`, `REQ-OPS-004` | [20270101-05-budget-counters-stop-contract-and-oos.md](./20270101-05-budget-counters-stop-contract-and-oos.md) |
| `20270101-06` | 質量行列事前 Cholesky 分解・CVaR10 推定安定化・2 次 OLS 端点分散緩和方針 | `accepted` | `none` | `REQ-PHY-001`, `REQ-PHY-005`, `REQ-DOM-006`, `REQ-EXP-006`, `REQ-ENV-001`, `CAL-001` | [20270101-06-solver-prefactorization-cvar-and-ols-mitigation.md](./20270101-06-solver-prefactorization-cvar-and-ols-mitigation.md) |
