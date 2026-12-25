# milcy_alg_v2 基本設計書 目次（Index）

本書は凍結版 `要件定義.md`（v1.2.1 / `frozen_v1_2_1`）および `基本設計/ADR.md`（M0 確定 ADR-1〜5）に基づき、`milcy_alg_v2` の基本設計を Just-in-Time 方式で分冊管理する。

## ドキュメント一覧

| ファイル | 対応 ToDo | 対象フェーズ・領域 | ステータス |
| :--- | :--- | :--- | :--- |
| `基本設計/ADR.md` | T-01〜T-05 | M0 設計方針（ADR-1〜ADR-5） | 確定（6/6 PASS） |
| `基本設計/TODO.md` | 全体 | 監査ゲート付き実行トラッカー（M0〜M6） | 運用中 |
| `基本設計/01_システム境界_2PCトポロジ_ビルド安全ガード.md` | T-08 | Phase 1：システム境界・2PC トポロジ・ビルド/安全ガード | 確定（6/6 PASS） |
| `基本設計/02_Phase1Aデータ契約.md` | T-09 | Phase 2：Phase 1A データ契約（ID・パス・manifest・隔離） | 確定（6/6 PASS） |
| `基本設計/03_幾何AST_最小6DOFVLM_実験mivio契約.md` | T-10 | Phase 3：幾何 AST・最小 6DOF/VLM・実験/`mivio` 契約 | 確定（6/6 PASS） |
