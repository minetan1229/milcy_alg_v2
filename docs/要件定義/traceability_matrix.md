# 要件追跡マトリクス（種別・優先度・Stage・依存関係 DAG）

上位目次: [main.md](./main.md) / 校正項目: [calibration_parameters.md](./calibration_parameters.md) / 受入チェック: [acceptance_checklist.md](./acceptance_checklist.md)

- **対象範囲**: 全 52 `REQ-*` および 3 `CAL-*`（計 55 ノード）
- **`priority` 許容 enum（単一値）**: `must` | `should` | `could` | `conditional_must`（条件補足や部分拡張は `notes` 列へ分離）
- **`depends_on` 記載基準**: 実装・検証順序を拘束する非循環のハード依存のみを記載する（既存逆辺と循環を生じる参照関係は含めない。`CAL-*` は実測入力ノードのため `depends_on` は `-` とし算出手順は [calibration_parameters.md](./calibration_parameters.md) で管理する。トポロジカルソート循環 0 件を必須とする）

| req_id | req_type | priority | stage | depends_on | notes |
| --- | --- | --- | --- | --- | --- |
| `REQ-SCP-001` | RES | `must` | `stage_1` | `REQ-PHY-001`, `REQ-EXP-001`, `REQ-EXP-005` | 第 1 貢献（MVP / 論文ゲート） |
| `REQ-SCP-002` | RES | `must` | `stage_1` | `REQ-SCP-001`, `REQ-EXP-002`, `REQ-EXP-004`, `REQ-PHY-005` | 未達時物理改訂ルート整合 |
| `REQ-SCP-003` | CON | `must` | `both` | `-` | Phase 0＋3 層境界ロードマップ |
| `REQ-SCP-004` | CON | `must` | `both` | `-` | 構造分離 5 原則 |
| `REQ-SCP-005` | CON | `must` | `stage_1` | `REQ-SCP-001`, `REQ-DOM-006`, `CAL-002` | 2 系統予算カウンタ・高度手法解禁 |
| `REQ-SCP-006` | CON | `must` | `both` | `-` | v1 クリーンルーム移行境界 |
| `REQ-SCP-007` | CON | `must` | `both` | `-` | SPDX 許可リスト・Eigen 直接依存禁止 |
| `REQ-SCP-008` | FR | `should` | `stage_1` | `REQ-SCP-007`, `REQ-DAT-003` | 将来論文公開パッケージ |
| `REQ-DOM-001` | CON | `must` | `both` | `-` | ISO A4・80 g/m² 隔離・無切断 |
| `REQ-DOM-002` | FR | `must` | `both` | `REQ-DOM-001` | 直線折り・対称・曲面カール禁止 |
| `REQ-DOM-003` | FR | `must` | `both` | `REQ-DOM-002`, `REQ-EXP-001` | 製作性上限・機首 15 mm 12 層例外 |
| `REQ-DOM-004` | CON | `must` | `both` | `REQ-DOM-002` | スプリングバック設計空間分離 |
| `REQ-DOM-005` | FR | `must` | `stage_1` | `REQ-DOM-001`, `CAL-001` | FRD/NED/`mivio` 単一座標規約 |
| `REQ-DOM-006` | FR | `must` | `stage_1` | `REQ-DOM-005`, `CAL-001` | 5 速度別 `cvar_10`・OOS 再評価 |
| `REQ-DOM-007` | CON | `must` | `stage_1` | `REQ-DOM-006` | CG/AC 目標ペナルティ禁止 |
| `REQ-PHY-001` | FR | `must` | `both` | `REQ-DOM-002`, `REQ-SCP-004` | Gate A / Gate A+ / Gate B・方式 (b) |
| `REQ-PHY-002` | FR | `must` | `stage_1` | `REQ-DOM-004`, `REQ-PHY-001`, `CAL-001` | Stage 1 IN/OUT・大気・2 軸剛性 |
| `REQ-PHY-003` | NFR | `must` | `both` | `REQ-PHY-001` | Stage 2 拡張メタデータ契約 |
| `REQ-PHY-004` | FR | `must` | `stage_1` | `REQ-PHY-002`, `CAL-001` | Morris→Sobol・アブレーション |
| `REQ-PHY-005` | CON | `must` | `stage_1` | `REQ-PHY-001`, `REQ-SCP-001`, `CAL-001`, `CAL-002`, `CAL-003` | 2 段階凍結・ベースライン凍結で全 `CAL-*` 確定 |
| `REQ-EXP-001` | CON | `must` | `both` | `REQ-DOM-001` | 定番 6 機体・境界 2 対象 4 機固定 |
| `REQ-EXP-002` | CON | `must` | `stage_1` | `REQ-EXP-001`, `REQ-DAT-003` | 反復試行・別枠トリム・相対引退 |
| `REQ-EXP-003` | CON | `must` | `stage_1` | `REQ-DOM-005`, `REQ-EXP-002` | 24h 静置・複数日ブロック管理 |
| `REQ-EXP-004` | CON | `must` | `stage_1` | `REQ-EXP-002`, `REQ-DAT-004` | 無効試行・ブラインド判定・`slate_alias` |
| `REQ-EXP-005` | NFR | `must` | `stage_1` | `REQ-DOM-005` | iPad 2 台・背面 4K 60fps CFR |
| `REQ-EXP-006` | FR | `must` | `stage_1` | `REQ-EXP-005`, `REQ-DOM-005`, `REQ-DAT-003` | `mivio` 契約・Python 2 次 OLS 4 区分 |
| `REQ-PRT-001` | FR | `must` | `both` | `REQ-DOM-001`, `REQ-DAT-003` | A4 100% 実寸 PDF 印刷パック |
| `REQ-PRT-002` | FR | `must` | `both` | `REQ-PRT-001` | ブラウザ 3D ビューア拡張のみ `could` |
| `REQ-ENV-001` | CON | `must` | `both` | `REQ-SCP-007` | Python 3.12＋C++20/CUDA 単一ソース |
| `REQ-ENV-002` | CON | `must` | `both` | `REQ-SCP-004`, `REQ-ENV-001` | CPU 互換単一ソース境界 |
| `REQ-RES-001` | NFR | `must` | `both` | `REQ-ENV-001` | 汎用ロール（`interactive`/`dedicated`） |
| `REQ-RES-002` | NFR | `must` | `both` | `REQ-RES-001` | 絶対安全床 4 項目 |
| `REQ-RES-003` | NFR | `must` | `both` | `REQ-DAT-001`, `REQ-DAT-003` | 1 台完結・単一ライター・3 点一致 |
| `REQ-RES-004` | NFR | `conditional_must` | `stage_1` | `REQ-RES-003`, `REQ-PHY-005`, `REQ-SEC-001` | 境界 3-b 任意クラウドバースト時のみ発火 |
| `REQ-RES-005` | NFR | `must` | `both` | `REQ-RES-003`, `REQ-PHY-001` | 再現性 4 ルール・TOST 許容基準 |
| `REQ-RES-006` | NFR | `must` | `both` | `REQ-OPS-004`, `REQ-DAT-001` | RTO（クラッシュ 5 分・軽量コピー 30 分） |
| `REQ-DAT-001` | NFR | `must` | `both` | `-` | 可搬データルート・4 領域隔離・全パス走査 |
| `REQ-DAT-002` | NFR | `should` | `both` | `REQ-DAT-001`, `REQ-DAT-003` | オフラインカタログ 2 秒照会 SLA |
| `REQ-DAT-003` | NFR | `must` | `both` | `REQ-DAT-001` | 12+1 Crockford Base32＋Damm order 32 |
| `REQ-DAT-004` | NFR | `must` | `both` | `REQ-DAT-003` | 追記専用・安全削除 2 区分（`REQ-OPS-002` は逆辺回避） |
| `REQ-DAT-005` | NFR | `must` | `both` | `REQ-DAT-001`, `REQ-DAT-004` | PC 外 2 世代・iPad 退避・復元テスト |
| `REQ-OPS-001` | FR | `must` | `both` | `REQ-PRT-001`, `REQ-DAT-001` | CLI 9 操作・終了コード 3 区分 |
| `REQ-OPS-002` | NFR | `must` | `both` | `REQ-OPS-001`, `REQ-DAT-004` | 同時実行制御・危険操作・監査ログ 6 項目 |
| `REQ-OPS-003` | FR | `must` | `both` | `REQ-PHY-001` | 異常 3 レーン・`L/D > 25`・`pending_max_count` |
| `REQ-OPS-004` | NFR | `must` | `both` | `REQ-OPS-003`, `REQ-DAT-004`, `REQ-DAT-005` | RPO 3 階層・エラー分離・2 段階全滅ガード |
| `REQ-OPS-005` | NFR | `should` | `both` | `REQ-OPS-003`, `REQ-OPS-004` | 外部 Webhook 通知・秘密マスク（クラウドバースト時は `conditional_must`） |
| `REQ-SEC-001` | NFR | `must` | `both` | `REQ-DAT-001` | ISO8601 UTC・論理クロック・暗号化転送 |
| `REQ-OPS-006` | CON | `must` | `both` | `REQ-SCP-007` | リポジトリ運用基盤ドキュメント（別 PR） |
| `REQ-OPS-007` | NFR | `must` | `both` | `REQ-OPS-006`, `REQ-SCP-004`, `REQ-SCP-007` | Phase 0 機械的ガードレール・CI ゲート |
| `REQ-OPS-008` | NFR | `must` | `both` | `REQ-OPS-007`, `REQ-SCP-004` | Phase 0 多層封じ込めハーネス・Trusted Base 自己改ざん耐性・故障注入検証・本流着手前ゲート（Layer 3 接続先 9 件は境界 1〜3 で段階有効化するため直接前提依存に含めない） |
| `REQ-OPS-009` | NFR | `must` | `both` | `REQ-OPS-007`, `REQ-OPS-008`, `REQ-SCP-004`, `REQ-SCP-007` | Phase 0 肥大化防止バジェット・項目別ラチェット・2 層免除・全体横断監査ゲート（Tier 1〜3・Layer 4 追加故障注入・境界 1 C++20/CUDA 段階有効化） |
| `REQ-OPS-010` | NFR | `must` | `both` | `REQ-OPS-008`, `REQ-ENV-001`, `REQ-ENV-002` | C++20/CUDA・GPU 封じ込めハーネス（3 環境分離・境界 1 手元 GPU MVP・境界 3-b クラウド 2 段プリフライト；Phase 0 完了を非阻害、`REQ-PHY-001`・`REQ-RES-001/002/004/005`・`REQ-SCP-004` は DRY 参照・段階接続先のため直接前提依存に含めない） |
| `CAL-001` | CAL | `must` | `stage_1` | `-` | 境界 3-a 実測入力（入力摂動・初速グリッド・$\sigma_{t,\text{floor}}$） |
| `CAL-002` | CAL | `must` | `stage_1` | `-` | 境界 3-a 実測入力（高度手法解禁用絶対滞空時間目標） |
| `CAL-003` | CAL | `must` | `stage_1` | `-` | 境界 3-a / 3-c 実測入力（再オープン判定用標準誤差） |
