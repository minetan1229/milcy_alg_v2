# Stage 1 完了受入チェックリスト（境界別出口ゲート・全 50 要件＋3 CAL 100% 網羅）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 校正項目: [calibration_parameters.md](./calibration_parameters.md)

各チェック項目の詳細仕様・合格基準は対応する規範要件ファイル（`01`〜`06`）および [calibration_parameters.md](./calibration_parameters.md) を単一正本（DRY）とする。全 53 ID（50 `REQ-*`＋3 `CAL-*`）のチェックボックス（`- [ ]`）は、[traceability_matrix.md](./traceability_matrix.md) の単一 `exit_boundary` に対応する境界節へ 1 回ずつ配置する（重複 0 件・欠落 0 件）。複数境界をまたぐ要件の後続再検証は、各境界節末尾の非チェックボックス `再検証:` ポインタで管理する。

## Phase 0a（`phase_0a`：本流 `src/` マージ前の必須前提ゲート）

### 53 ID 外の 1 回限りセットアップゲート

- [ ] 人間承認による現行 `AGENTS.md` の 1 回修復（存在しない `.agents/projects.md` 参照の整合・未記入実行コマンドプレースホルダの確定）
- [ ] 単一検証エントリポイント（`tools/`）、3 点編集ロック（空疎通）、物理単方向依存検査（違反サンプル FAIL 確認）、はりぼて禁止検査、軽量ネガティブテスト骨格、および `REQ-OPS-008` 多層封じ込めハーネス（Trusted Base 改ざん検知・Phase 0a 必須故障シナリオ 6 系統＋正常系偽陽性 0 件）の本流着手前稼働確認

### 必須通過 ID（7 件）

- [ ] `REQ-SCP-003`（[01](./01_scope_and_roadmap.md#req-scp-003)）: Phase 0a/0b＋3 層境界（垂直スライス段階検収・状態タグ隔離）遵守およびスコープ外機能未混入確認
- [ ] `REQ-SCP-004`（[01](./01_scope_and_roadmap.md#req-scp-004)）: 単方向依存・単一評価器・フラグ 0 件・校正定数外部化＆Fail Fast・モック禁止・本番はりぼて 0 件監査合格
- [ ] `REQ-SCP-006`（[01](./01_scope_and_roadmap.md#req-scp-006)）: 旧 `Milcy-algorithm`（v1）からのクリーンルーム非複製確認・引用出典記録完了
- [ ] `REQ-SCP-007`（[01](./01_scope_and_roadmap.md#req-scp-007)）: Python＋C++20/CUDA 推移的依存 SPDX・Eigen 直接依存 0 件（推移的 Eigen 検出時のみ `-DEIGEN_MPL2_ONLY` 必須）・`MPL-2.0` 例外台帳・ライセンス通知生成合格
- [ ] `REQ-OPS-006`（[06](./06_data_operations_security.md#req-ops-006)）: `README.md` / `CONTRIBUTING.md`（リンク修正・LF 統一） / `.gitignore` / テンプレート / `.agents/projects.md` 整合監査合格
- [ ] `REQ-OPS-007`（[06](./06_data_operations_security.md#req-ops-007)）: Phase 0a `tools/` 横断検証・`handoff_*.md`＋登録済み `CAL-*` TBD 許可・3 点ロック＆`RS-1`/`CI-1`/`RS-2` 段階有効化・LF 統一・AI サーキットブレーカー・CI グリーン確認
- [ ] `REQ-OPS-008`（[06](./06_data_operations_security.md#req-ops-008)）: Phase 0a 多層封じ込めハーネス（主体非依存 Layer 1〜4・Trusted Base 自己改ざん耐性・隔離故障注入 6 系統＋正常系偽陽性 0 件・本流着手前マージ禁止ゲート）稼働合格

## Phase 0b（`phase_0b`：境界 1 出口前の実コード依存補強ゲート）

初回通過 ID は 0 件（Phase 0a で初回通過済みのガードレールを、実コード出現に合わせて境界 1 出口前までに並列補強する）。

- 再検証: `REQ-OPS-007` / `REQ-OPS-008`（実コード依存の `ast`/include 逆依存スキャン・本番はりぼてスキャン・物理カーネル境界ロック①・Layer 1 フック UX 補強を境界 1 出口前までに完了）
- 再検証: `REQ-SCP-004`（実コードに対する構造分離 5 原則の静的検査有効化）

## 境界 1（`boundary_1`：Offline / Provisional — 実機 0 投・垂直スライス段階検収）

### 必須通過 ID（34 件：Must 32 件・Should 2 件）

- [ ] `REQ-DOM-001`（[02](./02_aircraft_domain.md#req-dom-001)）: ISO A4・`80 g/m²` 隔離・Y 目・無切断・おもり `0.0 g`・全個体 0.01 g 質量検品ログ合格
- [ ] `REQ-DOM-002`（[02](./02_aircraft_domain.md#req-dom-002)）: 直線折り・対称・後縁曲面カール禁止・自動トポロジー/自己交差/層貫通/2D→3D 投影バリデータ 100% 合格
- [ ] `REQ-DOM-003`（[02](./02_aircraft_domain.md#req-dom-003)）: 製作性上限（`5.0 mm`・主要部 8 層・機首 `15.0 mm` 12 層例外・20 ステップ）・6 機体適合・`0.05 s` タイブレーク合格
- [ ] `REQ-DOM-004`（[02](./02_aircraft_domain.md#req-dom-004)）: 設計空間と物理評価摂動（スプリングバック）の分離監査合格
- [ ] `REQ-DOM-005`（[02](./02_aircraft_domain.md#req-dom-005)）: FRD/NED/`mivio` 単一座標規約一致テスト（4 象限検証）および境界 3-a 5 点初速グリッド 1 回ロック確認
- [ ] `REQ-DOM-006`（[02](./02_aircraft_domain.md#req-dom-006)）: 5 速度別 `cvar_10`・RQMC $N=128$・有限周期 CRN・Top 50 $N_{\text{oos}} \ge 512$（$T_{\text{floor}}$ 片側劣化 $\le 3\%$・拡大時未使用シード再検証・最終選出前 `seed_final_cert` 確定再評価）合格
- [ ] `REQ-DOM-007`（[02](./02_aircraft_domain.md#req-dom-007)）: CG/AC 目標ペナルティ 0 件および多様性軸仕様確認
- [ ] `REQ-PHY-001`（[03](./03_physics_and_gates.md#req-phy-001)）: 方式 (b) 二重計上禁止・Gate A・Gate A+（Phugoid $\le 5\%$ 含む）・Gate B（FP64 パリティ含む）100% 合格
- [ ] `REQ-PHY-002`（[03](./03_physics_and_gates.md#req-phy-002)）: 乾燥空気 $R_d$＋Sutherland・低 Re 参照ポーラー回帰・全迎え角連続性・スプリングバック・2 軸片持ち梁剛性・地面効果感度確認完了
- [ ] `REQ-PHY-003`（[03](./03_physics_and_gates.md#req-phy-003)）: Stage 2 拡張メタデータ枠および互換シナリオ読込テスト合格
- [ ] `REQ-PHY-004`（[03](./03_physics_and_gates.md#req-phy-004)）: Morris→Sobol 感度分析および離散物理項アブレーション・$\sigma_{t,\text{floor}}$ 打ち切り完了
- [ ] `REQ-EXP-001`（[04](./04_experiment_and_print.md#req-exp-001)）: 定番 6 機体（3 番＝スカイキング（Sky King）、6 番＝高抗力機）および境界 2 対象 4 機の固定 `design_id` 台帳登録完了
- [ ] `REQ-EXP-005`（[04](./04_experiment_and_print.md#req-exp-005)）: iPad 2 台＋DC フリッカーレス照明運用（1 台目背面 4K 60fps CFR・AF/AWB/EIS OFF・PTS `±1 ms`・視覚クラップ開始/終了同期・$\le 0.034\text{ s}$ 再ラベリング・2 台目欠損時画角外ブロック隔離）確認
- [ ] `REQ-EXP-006`（[04](./04_experiment_and_print.md#req-exp-006)）: 白 A4 紙片 1 クリップ `mivio` 疎通（`schema_version` Fail Fast）・Python 2 次 OLS 4 区分（`+y_img = -Z_D` 写像・`scale_px_per_m > 0`・`ols_low_dof_warning`・`n>=14` 窓＋`0 <= frame_idx - t0_idx <= 12` 切り出し＆切り出し後 $\Delta t_{\text{ols}}$ 再検証）＆異常 6 パターン隔離合格
- [ ] `REQ-PRT-001`（[04](./04_experiment_and_print.md#req-prt-001)）: 探索機・定番 6 機体の A4 100% 実寸 PDF 印刷パック（スケール実測 $\le 0.5\text{ mm}$）検品合格
- [ ] `REQ-PRT-002`（[04](./04_experiment_and_print.md#req-prt-002)）: 一意手順書・検品寸法表同梱確認（ブラウザ 3D ビューアは `could` のため任意）
- [ ] `REQ-ENV-001`（[05](./05_runtime_and_compute.md#req-env-001)）: Python 3.12＋C++20/CUDA 単一ソース・Eigen 直接依存禁止・CUDA 12.4 以上・`tf32_enabled: false`・FMA 縮約禁止・CPU 互換 CI＆GPU 回帰合格
- [ ] `REQ-ENV-002`（[05](./05_runtime_and_compute.md#req-env-002)）: 単一ソース物理評価バックエンド・CPU 専用重複物理実装 0 件監査合格
- [ ] `REQ-RES-001`（[05](./05_runtime_and_compute.md#req-res-001)）: 汎用ロール（`interactive` / `dedicated`）・`boot_default_profile` 再起動復帰テスト合格
- [ ] `REQ-RES-002`（[05](./05_runtime_and_compute.md#req-res-002)）: 絶対安全床 4 項目（GPU 85°C/75°C・OOM 床・SSD 停止床・動的チャンク $B \le 10\text{ s}$ ＆AC 抜去 30 秒停止）模擬テスト合格
- [ ] `REQ-RES-003`（[05](./05_runtime_and_compute.md#req-res-003)）: 1 台完結・単一ライター・チェックポイント 3 点一致検証＆`provisional` クラウド投入拒否テスト合格
- [ ] `REQ-RES-005`（[05](./05_runtime_and_compute.md#req-res-005)）: 基準軌道誤差（同一ビルド bit-exact/`<= 4 ULP`・FP32/FP64）・シード空間分離・`cvar_10` 許容差・paired/unpaired TOST 検証合格
- [ ] `REQ-RES-006`（[05](./05_runtime_and_compute.md#req-res-006)）: RTO 計測合格（クラッシュ再開 $\le 5\text{ 分}$・別端末軽量コピー再開 $\le 30\text{ 分}$）
- [ ] `REQ-DAT-001`（[06](./06_data_operations_security.md#req-dat-001)）: 可搬データルート・4 領域隔離・全パス要素リンク非追従拒否・二層マニフェスト・相対パス 120 文字以内・別 OS 再開合格
- [ ] `REQ-DAT-002`（`should` / [06](./06_data_operations_security.md#req-dat-002)）: 想定上限ダミーデータでのオフラインカタログ p95 `2.0 秒` 以内照会テスト合格
- [ ] `REQ-DAT-003`（[06](./06_data_operations_security.md#req-dat-003)）: 不変 ID 階層・12+1 Crockford Base32＋Damm 準群（order 32）単一誤記 100%・隣接入替 100%・正規化順・衝突 0 件テスト合格
- [ ] `REQ-DAT-004`（[06](./06_data_operations_security.md#req-dat-004)）: 永久追記専用（`slate_alias` 写像表・`holdout_final` 含む）保護テストおよび退避検証済み動画安全削除テスト合格
- [ ] `REQ-DAT-005`（[06](./06_data_operations_security.md#req-dat-005)）: PC 外 2 世代バックアップ・RPO 3 階層・iPad 退避・写像表複製・週次ハッシュ照合・月次復元テスト記録確認
- [ ] `REQ-OPS-001`（[06](./06_data_operations_security.md#req-ops-001)）: ユーザー操作 9 種 CLI 結合テスト・ドライラン非汚染・終了コード 3 区分テスト合格
- [ ] `REQ-OPS-002`（[06](./06_data_operations_security.md#req-ops-002)）: 同時実行制御・危険操作 5 種ガード＆`agent:*` 実行拒否・監査ログ 6 項目（`actor` 識別含む）出力・秘密マスクテスト合格
- [ ] `REQ-OPS-003`（[06](./06_data_operations_security.md#req-ops-003)）: 異常 3 レーン・`L/D > 25` ハード自動棄却・`max(robust_upper, 1.25×実機最高値)`・`MAD == 0` フォールバック・直近 200 評価 $\sigma = 0$（`degenerate_constant_output`）自動停止・ローカル停止＆クラウド異常親凍結→TTL 超過 `destroy` 合格
- [ ] `REQ-OPS-004`（[06](./06_data_operations_security.md#req-ops-004)）: RPO 3 階層復旧・エラー種別分離・2 段階全滅ガード（非重複 200 評価 2 連続窓 `>= 191/200`）・窓リセット再開テスト合格
- [ ] `REQ-OPS-005`（`should`［クラウドバースト時は `conditional_must`］ / [06](./06_data_operations_security.md#req-ops-005)）: 外部 Webhook 通知・非ブロッキング・429 バックオフ・秘密分離・日次サマリテスト合格
- [ ] `REQ-SEC-001`（[06](./06_data_operations_security.md#req-sec-001)）: ISO8601 UTC・論理クロック順序保証・クラウド暗号化通信・資格情報分離テスト合格

- 再検証: `REQ-OPS-007` / `REQ-OPS-008`（Phase 0b 追補完了・実コード静的検査グリーン確認）
- 再検証: `REQ-PHY-005`（境界 1 出口での暫定構造凍結）

## 境界 2（`boundary_2`：Smoke Gate — 定番 4 機 12〜24 投・構造異常確認）

### 必須通過 ID（3 件）

- [ ] `REQ-EXP-002`（[04](./04_experiment_and_print.md#req-exp-002)）: 境界 2/3 反復試行数・別枠トリム最大 3 投・本計測 8 投上限・相対引退・早期引退データ保持＆補填ログ監査合格
- [ ] `REQ-EXP-003`（[04](./04_experiment_and_print.md#req-exp-003)）: 境界 3 の 24h 静置（境界 2 は免除）・セッション 10 分静置・温湿度記録・同一ブロック割付・`imbalanced_block` 隔離・直線折りトリム制限確認
- [ ] `REQ-EXP-004`（[04](./04_experiment_and_print.md#req-exp-004)）: 無効試行欠番ゼロ・`0.2 s` ブラインド `bad_release`・`slate_alias` 一意 1 対 1 写像表＆ハッシュ照合確認

- 再検証: `REQ-EXP-005` / `REQ-EXP-006`（定番 4 機本撮影での CFR・PTS・Python 2 次 OLS 実測パイプライン疎通確認）

## 境界 3-a（`boundary_3a`：Calibrated 確立・MVP ゲート・ベースライン凍結）

### 必須通過 ID（5 件）

- [ ] `CAL-001`（[CAL](./calibration_parameters.md#cal-001)）: 境界 3-a 実測による入力摂動・5 点初速グリッド・$\sigma_{t,\text{floor}}$ 確定および `cal_set_hash` 凍結完了
- [ ] `CAL-002`（[CAL](./calibration_parameters.md#cal-002)）: 境界 3-a 実測および基準ランによる絶対滞空時間目標値の確定記録完了
- [ ] `CAL-003`（[CAL](./calibration_parameters.md#cal-003)）: 境界 3-a / 3-c 実測 $\text{SE}_{\text{real}}$ および RQMC $R \ge 8$ の $\text{SE}_{\text{sim}}$ 自動算出・生ログ紐づけ完了
- [ ] `REQ-SCP-001`（[01](./01_scope_and_roadmap.md#req-scp-001)）: 境界 3-a MVP ゲートおよび境界 3-c 独立ホールドアウト論文ゲート（$T_{\text{floor}} = 0.05\text{ s}$ 適用・95% CI・副指標）達成
- [ ] `REQ-PHY-005`（[03](./03_physics_and_gates.md#req-phy-005)）: 2 段階フリーズ・`cal_set_hash` 確定・RQMC $R \ge 8$・Welch-Satterthwaite（`isfinite(ν_eff)` ガード・`max(1, floor(ν_eff))`）再オープン判定ログ検証完了

- 再検証: `REQ-OPS-007` / `REQ-OPS-008`（境界 3-a ベースライン凍結に伴う 3 点ロック②・事前登録ロック成果物③の有効化確認）
- 再検証: `REQ-DOM-005` / `REQ-DOM-006` / `REQ-PHY-002` / `REQ-PHY-004`（`CAL-001` 確定値による 5 点初速ロック・地面効果感度・Morris→Sobol・アブレーション正式判定）
- 再検証: `REQ-EXP-002` / `REQ-EXP-003`（定番 6 機体・24h 静置ありの本計測プロトコル適用確認）

## 境界 3-b（`boundary_3b`：本探索・高度手法・任意クラウドバースト）

### 必須通過 ID（2 件：Must 1 件・Conditional Must 1 件）

- [ ] `REQ-SCP-005`（[01](./01_scope_and_roadmap.md#req-scp-005)）: 分離予算カウンタ（バッチ・軌道換算・GPU 時間論理和）および 3-a MVP 通過後の同一 `crn_epoch_id` 窓解禁ゲート確認
- [ ] `REQ-RES-004`（`conditional_must` / [05](./05_runtime_and_compute.md#req-res-004)）: 境界 3-b 任意クラウドバースト時に Unlock 4/4（最短 TTL 自動 `destroy` 実動作スモークテスト含む）・一次防波堤（プリペイド/ハード上限/デッドマン TTL）＋二次安全弁（ソフトドレイン／ハード即時 `destroy`）・巻き戻り防止・統一停止式（`!isfinite` 即時停止含む）検証合格（単機完走時は正当スキップ記録）

- 再検証: `REQ-PHY-005`（本探索中の物理モデル凍結維持および必要時の統計的再オープン判定適用）
- 再検証: `REQ-DOM-006`（確定 `CAL-001` 下での本探索・Top 50 OOS・`seed_final_cert` 確定再評価）
- 再検証: `REQ-OPS-005`（任意クラウドバースト発火時のみ `conditional_must` として Webhook 通知要件を再検証）

## 境界 3-c（`boundary_3c`：独立ホールドアウト検証・最終対決・公開パッケージ）

### 必須通過 ID（2 件：Must 1 件・Should 1 件）

- [ ] `REQ-SCP-002`（[01](./01_scope_and_roadmap.md#req-scp-002)）: 探索優勝機 vs スカイキング（Sky King）の `specimen_id` 単位タイ補正付き Mann-Whitney U・HL 95% CI・盲検検出力・副次 LMM 完了
- [ ] `REQ-SCP-008`（`should` / [01](./01_scope_and_roadmap.md#req-scp-008)）: 論文公開パッケージ生成・秘密スクラブ・再現スクリプト通し実行合格

- 再検証: `REQ-SCP-001`（`holdout_final` 独立ホールドアウト論文ゲート達成確認）
- 再検証: `CAL-003`（境界 3-c 実機テスト完了時の $\text{SE}_{\text{real}}$ 自動算出・生ログ紐づけ）
- 再検証: `REQ-EXP-002` / `REQ-EXP-003`（最終対決・独立ホールドアウトでの 24h 静置・ブラインド本計測適用確認）
- 再検証: `REQ-OPS-007` / `REQ-OPS-008`（事前登録ロック成果物③の改ざん 0 件・最終ロック状態確認）
