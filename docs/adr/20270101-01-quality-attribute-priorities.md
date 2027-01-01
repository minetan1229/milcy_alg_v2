# ADR-20270101-01: 横断品質特性の優先順位とトレードオフ基準

- `adr_id`: `20270101-01`
- `created_at`: `2027-01-01T09:30:00Z`
- `status`: `accepted`
- `binding_role`: `adr`
- `supersedes`: `none`
- `source_requirements`: `REQ-SCP-003, REQ-SCP-004, REQ-PHY-001, REQ-RES-004, REQ-RES-005, REQ-OPS-004, REQ-OPS-008`

## 1. 背景・課題（Why）

- 個人研究・単機完結（条件付き単一ノードクラウドバースト）という運用制約のもとで、旧 v1 では 4 重の 6DoF バックエンドや 80 箇所以上の互換・実験フラグが蓄積し、物理バグの波及と保守破綻を招いた（[01_scope_and_roadmap.md](../要件定義/01_scope_and_roadmap.md#req-scp-003)）。
- 実装フェーズで「計算速度を優先して決定論・安全弁を緩める」「将来拡張を先回りして抽象層やフラグを増やす」判断のブレを防ぐため、プロジェクト横断の品質特性優先順位を実装前に固定する。

## 2. 決定内容（What）

- 設計・実装・運用上のトレードオフが生じた場合、次の 4 段階の優先順位で判断を固定する。
  - **第 1 優先（安全弁・破壊防止・Public 衛生）**: 課金暴走防止（一次防波堤＋統一停止式）、ハードウェア安全床、エラー隔離・自動一時停止、秘密情報漏洩防止、および Phase 0 最小 AI バイパス防壁（[05_runtime_and_compute.md](../要件定義/05_runtime_and_compute.md#req-res-004), [06_data_operations_security.md](../要件定義/06_data_operations_security.md#req-ops-004), [06_data_operations_security.md](../要件定義/06_data_operations_security.md#req-ops-008)）。これらを犠牲にする高速化や利便性変更は却下する。
  - **第 2 優先（科学的再現性・物理妥当性）**: 決定論ビルド・Gate A/A+/B 合格・シード空間分離・追記専用証跡（[03_physics_and_gates.md](../要件定義/03_physics_and_gates.md#req-phy-001), [05_runtime_and_compute.md](../要件定義/05_runtime_and_compute.md#req-res-005)）。数値誤差や非決定論を黙殺する近似・サイレントフォールバックを禁止する。
  - **第 3 優先（KISS / YAGNI・単一責任・疎結合）**: モノリポ単方向分離・単一評価器・互換/実験フラグ常設禁止・はりぼて禁止（[01_scope_and_roadmap.md](../要件定義/01_scope_and_roadmap.md#req-scp-004)）。Web サービス向け過剰冗長化や未実証の高度探索器は採らない。
  - **第 4 優先（計算スループット・実行効率）**: 上位 3 原則をすべて満たした範囲内で、GPU バッチ化・単一パス I/O・チャンク最適化を追求する。
- **不採用とした代替案**:
  - **スループット最優先案（fast-math / 非決定リダクション / フラグ切替許容）**: 再現性と Gate B 監視が崩壊し、査読可能な科学的比較が成立しないため不採用。
  - **将来拡張先回り案（プラグイン機構・複数バックエンド・分散基盤）**: v1 肥大化の直接原因であり、Stage 1 第 1 論文完成を阻害するため不採用。

## 3. 影響範囲と検証基準（How Verify）

- **影響範囲**: [docs/基本設計/main.md](../基本設計/main.md) の構成判断、後続の全 ADR、`src/`・`tools/` の設計レビュー基準、および [docs/要件定義/todo.md](../要件定義/todo.md) の YAGNI 線引き（項目 1-3）。
- **検証手段**: 新規設計・PR レビューおよび 6 視点監査で上位優先特性（安全弁・再現性・KISS/YAGNI）を下位目的で侵害していないかを検査する。単一検証コマンド `python tools/verify.py`（[.agents/projects.md](../../.agents/projects.md) 正本、CI は `-I` 隔離モード実行）の全ゲート通過および `REQ-OPS-008` Phase 0 出口ゲート達成を本流 `src/` マージの前提とする。
- **再検討トリガー**: Stage 2 移行時、または複数人開発・常時稼働サービス運用へ前提が変わる場合のみ新 ADR で見直す。
