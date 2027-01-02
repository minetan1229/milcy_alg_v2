# 要件追跡マトリクス（種別・優先度・Stage・出口境界・依存関係 DAG）

上位目次: [main.md](./main.md) / 校正項目: [calibration_parameters.md](./calibration_parameters.md) / 受入チェック: [acceptance_checklist.md](./acceptance_checklist.md)

- **対象範囲**: 全 50 `REQ-*` および 3 `CAL-*`（計 53 ノード）
- **`req_type` の略号**: RES＝研究要件（論文の判定に直結）、FR＝機能要件、NFR＝非機能要件、CON＝制約（守るべき前提と規則）、CAL＝実測で決める校正項目
- **`priority` 許容 enum（単一値）**: `must` | `should` | `could` | `conditional_must`（条件補足や部分拡張は `notes` 列へ分離）
- **`priority` の判定基準**: `must` は、欠けると Stage 1 の判定（MVP・論文ゲート・優越性検定）、研究課題（`REQ-SCP-001` (1a)）に答えるための比較、データの保全、安全と費用の歯止めのどれかが成り立たないもの。`should` は、ほかの手段でしのげるが、ないと手間か見落としが増えるもの。`could` は、なくても支障がないもの（要件単位では 0 件）。`conditional_must` は、`notes` の条件に当てはまる場合だけ必須のもの
- **遅れたときに縮小・延期する順番**: ①`should` の 3 件（`REQ-DAT-002`、`REQ-OPS-005`［クラウドを使う場合を除く］、Stage 2 への備えである `REQ-PHY-003` の (2)〜(4)）、②`should` とした枝番（次の項目の順）、③標本数を目標値から最低値へ（ホールドアウト 15→10 設計、1 設計あたり 10→8 機、1 機あたり有効 4→3 投。結果を見て減らすことを防ぐため、各計測の事前登録の前に限る）。ここまでで足りなければ期限を延ばし、論文ゲートの基準、データの保全、安全と費用の歯止めは縮小しない。縮小はオーナーが決めて `notes` に記録する。計算時間が足りないときに削る順番は、別に `REQ-RES-003` (6) で定める。`[仮定/要確認]`（`OI-10`）
- **`should` とする枝番**（要件そのものは `must`。見送るときは、上から順に、かっこ内の代わりの方法とともに記録する）: ①`REQ-OPS-006` (1)(4) の README とテンプレートの更新（境界の判定を止めず、次の変更のときに直す）、②`REQ-PRT-001` の両面印刷（片面だけで印刷する）、③`REQ-RES-001` の `dedicated` と、もう一方の OS での確認（`interactive` だけで動かし、確かめていない OS を記録する）、④`REQ-OPS-001` (3) のライブ進捗確認（ログとチェックポイントを直接読む）、⑤`REQ-OPS-002` (1) のうち、探索の実行中の印刷・取込・閲覧（探索を一時停止してから行う）、⑥`REQ-RES-006` (2) の 30 分の時間目標（再開できることだけを確かめ、かかった時間を記録する）、⑦`REQ-PHY-004` (5) の製造公差の感度表（製造公差の影響を見積もっていないことを、論文の限界に書く）、⑧`REQ-PHY-004` (4) の探索のアブレーション（計算時間が足りないときは、ほかより先に見送る。要素ごとの効き目を確かめていないと報告する）。`[仮定/要確認]`（`OI-10`）
- **`exit_boundary` 許容 enum（単一値・初回必須通過境界）**: `phase_0a` | `phase_0b` | `boundary_1` | `boundary_2` | `boundary_3a` | `boundary_3b` | `boundary_3c`（順序: `phase_0a < phase_0b < boundary_1 < boundary_2 < boundary_3a < boundary_3b < boundary_3c`。初回の境界だけでは確かめきれない要件は、[acceptance_checklist.md](./acceptance_checklist.md) の「複数の境界で確かめる要件」の表で範囲を分け、初回の境界ではその表の初回の範囲を満たせば合格とする）
- **`depends_on` 記載基準**: 実装・検証順序を拘束する非循環のハード依存のみを記載する（既存逆辺と循環を生じる参照関係は含めない。トポロジカルソート循環 0 件、およびすべての `depends_on` 辺 `u -> v`［前提 `u` → 依存元 `v`］について境界単調性 `rank(exit_boundary(u)) <= rank(exit_boundary(v))` を必須とする。本文で参照していてもここに載せない ID は、説明のための参照とみなす。要件を変えたときは本文の参照と照合し、前提として使う ID の漏れがないことをレビューで確かめる）
- **`cal_depends_on` 記載基準**: 境界 3-a 以降の実測確定・校正凍結に依存する `CAL-*` 参照を `depends_on` から分離記載する（境界単調性チェック対象外。[calibration_parameters.md](./calibration_parameters.md) の `target_req` と 1 対 1 双方向一致を必須とする。`CAL-*` 自体は実測入力ノードのため `depends_on` / `cal_depends_on` とも `-` とする）

| req_id | req_type | priority | stage | exit_boundary | depends_on | cal_depends_on | notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `REQ-SCP-001` | RES | `must` | `stage_1` | `boundary_3a` | `REQ-PHY-001`, `REQ-EXP-001`, `REQ-EXP-002`, `REQ-EXP-003`, `REQ-EXP-004`, `REQ-EXP-005`, `REQ-EXP-006`, `REQ-DAT-001`, `REQ-PHY-002`, `REQ-DOM-006`, `REQ-DOM-007`, `REQ-PRT-002` | `CAL-001` | 第 1 貢献・RQ/反証条件・初期単一進化的/QD 族（境界 3-a MVP、3-c 論文ゲート再検証） |
| `REQ-SCP-002` | RES | `must` | `stage_1` | `boundary_3c` | `REQ-SCP-001`, `REQ-DOM-006`, `REQ-EXP-002`, `REQ-EXP-004`, `REQ-PHY-005` | `-` | 比較相手と主張の範囲・未達時の扱い・方向性 $\Delta_{\text{HL}} > 0$・ITT 主解析固定・`structural_unreliable` 除外・Blinded SSR 有限標本補正 |
| `REQ-SCP-003` | CON | `must` | `both` | `phase_0a` | `-` | `-` | Phase 0a/0b＋3 層境界ロードマップ・出口判定・事前登録（全境界で継続適用） |
| `REQ-SCP-004` | CON | `must` | `both` | `phase_0a` | `-` | `-` | 構造分離 5 原則（境界 1 以降で実コード静的検査有効化） |
| `REQ-SCP-005` | CON | `must` | `stage_1` | `boundary_3b` | `REQ-SCP-001`, `REQ-DOM-006`, `REQ-RES-003` | `CAL-001`, `CAL-002` | 2 系統予算カウンタ（記録と手元の上限は境界 1 から `REQ-RES-003` (5)）・同一エポック停滞不変条件・高度手法解禁 |
| `REQ-SCP-006` | CON | `must` | `both` | `phase_0a` | `-` | `-` | v1 クリーンルーム移行境界 |
| `REQ-SCP-007` | CON | `must` | `both` | `phase_0a` | `-` | `-` | SPDX 許可リスト・Eigen 直接依存禁止・全 TU `-DEIGEN_MPL2_ONLY` |
| `REQ-SCP-008` | FR | `must` | `stage_1` | `boundary_3c` | `REQ-SCP-001`, `REQ-SCP-002`, `REQ-SCP-007`, `REQ-DAT-003` | `-` | 論文再現パッケージ二段階公開（3-c 再現＋秘密スキャン＋個人情報・権利の確認必須、投稿時ライセンス/DOI） |
| `REQ-DOM-001` | CON | `must` | `both` | `boundary_1` | `-` | `-` | ISO A4・80 g/m² 隔離・無切断 |
| `REQ-DOM-002` | FR | `must` | `both` | `boundary_1` | `REQ-DOM-001` | `-` | 直線折り・対称・曲面カール禁止 |
| `REQ-DOM-003` | FR | `must` | `both` | `boundary_1` | `REQ-DOM-002`, `REQ-EXP-001` | `-` | 製作性上限・機首 15 mm 12 層例外 |
| `REQ-DOM-004` | CON | `must` | `both` | `boundary_1` | `REQ-DOM-002` | `-` | スプリングバック設計空間分離 |
| `REQ-DOM-005` | FR | `must` | `stage_1` | `boundary_1` | `REQ-DOM-001` | `CAL-001` | FRD/NED/`mivio` 単一座標規約（境界 3-a で 5 点初速ロック） |
| `REQ-DOM-006` | FR | `must` | `stage_1` | `boundary_1` | `REQ-DOM-003`, `REQ-DOM-005`, `REQ-PHY-001`, `REQ-PHY-002` | `CAL-001` | 5 速度別 `cvar_10`・OOS 再評価・計算機内ベースライン比較（境界 3-b 本探索適用） |
| `REQ-DOM-007` | CON | `must` | `stage_1` | `boundary_1` | `REQ-DOM-006` | `-` | CG/AC 目標ペナルティ禁止 |
| `REQ-PHY-001` | FR | `must` | `both` | `boundary_1` | `REQ-DOM-002`, `REQ-SCP-004` | `CAL-001` | Gate A（並進/全角インパルス保存・慣性乗積規約）/ Gate A+ / Gate B・方式 (b) |
| `REQ-PHY-002` | FR | `must` | `stage_1` | `boundary_1` | `REQ-DOM-004`, `REQ-PHY-001`, `REQ-EXP-001` | `CAL-001` | Stage 1 IN/OUT・大気・計算の条件と終了・2 軸剛性（2/4 層 $I_{\text{eff}}$ 補間校正・地面効果感度確定） |
| `REQ-PHY-003` | NFR | `should` | `both` | `boundary_1` | `REQ-PHY-001` | `-` | Stage 2 への備え（見送れるのは (2)〜(4)。(1) シナリオ入力は `REQ-PHY-004` が使う） |
| `REQ-PHY-004` | FR | `must` | `stage_1` | `boundary_1` | `REQ-PHY-002`, `REQ-PHY-003`, `REQ-DOM-007` | `CAL-001` | Morris→Sobol・アブレーション・計算内探索アブレーション＆簡易製造公差 UQ（(4)(5) は `should`） |
| `REQ-PHY-005` | CON | `must` | `stage_1` | `boundary_3a` | `REQ-PHY-001`, `REQ-PHY-004`, `REQ-SCP-001` | `CAL-001`, `CAL-003` | 2 段階凍結・登録した 1 組での逆推定（$k_{\text{fit}} \le 2$）＆6-fold LOAO・正式再オープン $N_{\text{specimen}} \ge 5$ |
| `REQ-EXP-001` | CON | `must` | `both` | `boundary_1` | `REQ-DOM-001`, `REQ-DAT-003` | `-` | 定番 6 機体・境界 2 対象 4 機固定（境界 1 台帳・設計データの登録。検査・計算・印刷は `REQ-DOM-003`, `REQ-PHY-002`, `REQ-PRT-001` で確認） |
| `REQ-EXP-002` | CON | `must` | `stage_1` | `boundary_2` | `REQ-EXP-001`, `REQ-EXP-005`, `REQ-DAT-003`, `REQ-PRT-002` | `-` | 反復試行・別枠トリム・2 回平均ドリフト引退・補填の対象と数え方・+50% 予備機上限＆ITT 主解析 |
| `REQ-EXP-003` | CON | `must` | `stage_1` | `boundary_2` | `REQ-DOM-005`, `REQ-EXP-002` | `-` | 24h 静置・繊維/気流/温湿度ドリフト中断・SMD 離手バランス（境界 2 は 24h 免除） |
| `REQ-EXP-004` | CON | `must` | `stage_1` | `boundary_2` | `REQ-EXP-002`, `REQ-EXP-003`, `REQ-EXP-005`, `REQ-EXP-006`, `REQ-DAT-004` | `-` | 無効試行・ブラインド判定・`specimen_id` 直接スレート（二重別名廃止） |
| `REQ-EXP-005` | NFR | `must` | `stage_1` | `boundary_1` | `REQ-DOM-005` | `-` | iPad 2 台 4K 60fps CFR・2 台の時刻の結合・投射ごとの必須記録項目・動画の保管は `REQ-DAT-005` の規則（着手の順序は縛らない）・歪み`< 1%`/RSS・層化再ラベリング $t_0/t_1$＆`ICC(A,1)` |
| `REQ-EXP-006` | FR | `must` | `stage_1` | `boundary_1` | `REQ-EXP-005`, `REQ-DOM-005`, `REQ-DAT-003`, `REQ-PRT-002` | `-` | `mivio` 契約・Python 2 次 OLS 4 区分・手で記録した値の取込（境界 1 白紙片疎通） |
| `REQ-PRT-001` | FR | `must` | `both` | `boundary_1` | `REQ-DOM-001`, `REQ-DAT-003`, `REQ-EXP-001` | `-` | A4 100% 実寸 PDF 印刷パック（両面印刷は `should`） |
| `REQ-PRT-002` | FR | `must` | `both` | `boundary_1` | `REQ-PRT-001` | `-` | 一意手順書・検品寸法表（$d_{\text{CG}} \ge 0 \to x_{\text{CG}} = -d_{\text{CG}}$、左右開き角 $\delta_L, \delta_R$ 含む）・3D ビューアのみ `could` |
| `REQ-ENV-001` | CON | `must` | `both` | `boundary_1` | `REQ-SCP-007` | `-` | Python 3.12＋C++20/CUDA 単一ソース・ビルド定義必須フラグ＆丸め差回帰 |
| `REQ-ENV-002` | CON | `must` | `both` | `boundary_1` | `REQ-SCP-004`, `REQ-ENV-001` | `-` | CPU 互換単一ソース境界 |
| `REQ-RES-001` | NFR | `must` | `both` | `boundary_1` | `REQ-ENV-001` | `-` | 汎用ロール（`interactive`/`dedicated`；`dedicated` は `should`） |
| `REQ-RES-002` | NFR | `must` | `both` | `boundary_1` | `REQ-RES-001` | `-` | 絶対安全床 4 項目（固定チャンク簡易バッテリーポーリング） |
| `REQ-RES-003` | NFR | `must` | `both` | `boundary_1` | `REQ-DAT-001`, `REQ-DAT-003` | `-` | 1 台完結・単一ライター・3 点一致と設定の一致・手元の計算予算と停止・本探索 30 日以内 |
| `REQ-RES-004` | NFR | `conditional_must` | `stage_1` | `boundary_3b` | `REQ-RES-003`, `REQ-SCP-005`, `REQ-PHY-005`, `REQ-OPS-005`, `REQ-SEC-001` | `CAL-002` | 境界 3-b 任意クラウドバースト時のみ発火 |
| `REQ-RES-005` | NFR | `must` | `both` | `boundary_1` | `REQ-RES-003`, `REQ-PHY-001` | `-` | 再現性 4 ルール・TOST 許容基準 |
| `REQ-RES-006` | NFR | `must` | `both` | `boundary_1` | `REQ-OPS-004`, `REQ-DAT-001` | `-` | RTO（クラッシュ 5 分・軽量コピー 30 分） |
| `REQ-DAT-001` | NFR | `must` | `both` | `boundary_1` | `-` | `-` | 可搬データルート・4 領域隔離・リンクとルート脱出の拒否 |
| `REQ-DAT-002` | NFR | `should` | `both` | `boundary_1` | `REQ-DAT-001`, `REQ-DAT-003` | `-` | オフラインのカタログ照会（保存先は `REQ-DAT-003` の ID 台帳と同じ） |
| `REQ-DAT-003` | NFR | `must` | `both` | `boundary_1` | `REQ-DAT-001` | `-` | 4 階層小文字固定 ASCII ID 正規表現（全体一致）・ID 台帳・`design_id` の採番対象・設計と評価の記録の必須項目 |
| `REQ-DAT-004` | NFR | `must` | `both` | `boundary_1` | `REQ-DAT-003` | `-` | 追記専用・安全削除 2 区分・旧版データの読込（`REQ-OPS-002` は逆辺回避） |
| `REQ-DAT-005` | NFR | `must` | `both` | `boundary_1` | `REQ-DAT-001`, `REQ-DAT-004` | `-` | PC 外の 2 つの写し・保管先の区分・iPad 退避（2〜4 TB 級 × 2 目安）・復元テスト |
| `REQ-OPS-001` | FR | `must` | `both` | `boundary_1` | `REQ-PRT-001`, `REQ-EXP-006`, `REQ-RES-003`, `REQ-DAT-001`, `REQ-DAT-005`, `REQ-OPS-003` | `-` | CLI 15 操作・終了コード 3 区分（(10) は `REQ-DAT-002` を採用した場合） |
| `REQ-OPS-002` | NFR | `must` | `both` | `boundary_1` | `REQ-OPS-001`, `REQ-DAT-004` | `-` | 同時実行制御・危険操作・監査ログ 6 項目・役割と人間専用の判断・AI に渡さないデータ |
| `REQ-OPS-003` | FR | `must` | `both` | `boundary_1` | `REQ-PHY-001`, `REQ-PHY-002`, `REQ-DOM-007` | `-` | 異常 3 レーン・暫定 `L/D > 18`（$Re, AR$ 連動）・定数出力退化・`pending_max_count` |
| `REQ-OPS-004` | NFR | `must` | `both` | `boundary_1` | `REQ-OPS-003`, `REQ-DAT-004`, `REQ-DAT-005` | `-` | RPO 3 階層・エラー分離・簡易全滅ガード（初期 1,000/10 分・定常連続 100） |
| `REQ-OPS-005` | NFR | `should` | `both` | `boundary_1` | `REQ-OPS-003`, `REQ-OPS-004` | `-` | 外部 Webhook 通知・秘密マスク（クラウドバースト時は `conditional_must`） |
| `REQ-SEC-001` | NFR | `must` | `both` | `boundary_1` | `REQ-DAT-001` | `-` | ISO8601 UTC・論理クロック・暗号化転送・クラウドに置くデータの範囲と鍵の失効 |
| `REQ-OPS-006` | CON | `must` | `both` | `phase_0a` | `REQ-SCP-007` | `-` | リポジトリ運用基盤ドキュメント |
| `REQ-OPS-007` | NFR | `must` | `both` | `phase_0a` | `REQ-OPS-006`, `REQ-SCP-004`, `REQ-SCP-007` | `-` | Phase 0a 機械的ガードレール・CI ゲート・1 アカウント運用防壁（Phase 0b 追補・境界 1/3 段階ロック） |
| `REQ-OPS-008` | NFR | `must` | `both` | `phase_0a` | `REQ-OPS-007`, `REQ-SCP-004` | `-` | Phase 0 最小 AI バイパス防壁（Stage 1 必須）＋完全封じ込めハーネス（Stage 2 送り） |
| `CAL-001` | CAL | `must` | `stage_1` | `boundary_3a` | `-` | `-` | 境界 3-a 実測入力（入力摂動・初速グリッド・$\sigma_{t,\text{floor}}$） |
| `CAL-002` | CAL | `must` | `stage_1` | `boundary_3a` | `-` | `-` | 境界 3-a 実測入力（スカイキング比相対改善率目標＋最小絶対秒ガード） |
| `CAL-003` | CAL | `must` | `stage_1` | `boundary_3a` | `-` | `-` | 境界 3-a / 3-c 実測入力（正式再オープン $N_{\text{specimen}} \ge 5$ 標準誤差、境界 3-c 再検証） |
