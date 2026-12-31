# Stage 1 完了受入チェックリスト（全 50 要件＋3 CAL 100% 網羅）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 校正項目: [calibration_parameters.md](./calibration_parameters.md)

各チェック項目の詳細仕様・定量的合格基準は対応する規範要件ファイル（`01`〜`06`）および [calibration_parameters.md](./calibration_parameters.md) を単一正本（DRY）とする。本書は各ゲートでの完了確認ポインタとして用いる。

## Phase 0 移行チェックリスト（53 ID 外の 1 回限りセットアップゲート）

- [ ] 人間承認による現行 `AGENTS.md` と `.agents/projects.md` の参照整合維持確認
- [ ] `tools/verify.py`（3 点編集ロック空疎通・単方向依存・はりぼて・軽量ネガティブテスト骨格）および `REQ-OPS-008` Phase 0 最小 AI バイパス防壁 4 柱の本流着手前稼働確認

## Must（第 1 論文提出の必須ゲート）

- [ ] `REQ-SCP-001`（[01](./01_scope_and_roadmap.md#req-scp-001)）: RQ/仮説/反証条件・初期探索族固定、境界 3-a MVP および境界 3-c ホールドアウト論文ゲート達成
- [ ] `REQ-SCP-002`（[01](./01_scope_and_roadmap.md#req-scp-002)）: 探索優勝機 vs スカイキング（Sky King）の `specimen_id` 単位 MWU・$\Delta_{\text{HL}} > 0$・ITT 主解析・Blinded SSR・副次 LMM 完了
- [ ] `REQ-SCP-003`（[01](./01_scope_and_roadmap.md#req-scp-003)）: Phase 0＋3 層境界ロードマップ遵守・状態タグ隔離・スコープ外機能未混入確認
- [ ] `REQ-SCP-004`（[01](./01_scope_and_roadmap.md#req-scp-004)）: 単方向依存・単一評価器・フラグ 0 件・校正定数外部化＆Fail Fast・本番はりぼて 0 件監査合格
- [ ] `REQ-SCP-005`（[01](./01_scope_and_roadmap.md#req-scp-005)）: 分離予算カウンタ・停滞エポック起動時 Fail Fast・3-a 通過後同一 `crn_epoch_id` 窓解禁ゲート確認
- [ ] `REQ-SCP-006`（[01](./01_scope_and_roadmap.md#req-scp-006)）: 旧 `Milcy-algorithm`（v1）からのクリーンルーム非複製確認・引用出典記録完了
- [ ] `REQ-SCP-007`（[01](./01_scope_and_roadmap.md#req-scp-007)）: Python＋C++20/CUDA 推移的 SPDX・Eigen 直接依存 0 件・全翻訳単位での非 MPL2 成分無条件遮断・例外台帳合格
- [ ] `REQ-SCP-008`（[01](./01_scope_and_roadmap.md#req-scp-008)）: 論文再現パッケージ二段階公開（境界 3-c 通し再現＋秘密スキャン 0 件、投稿時ライセンス切替＆DOI 付与）合格
- [ ] `REQ-DOM-001`（[02](./02_aircraft_domain.md#req-dom-001)）: ISO A4・`80 g/m²` 隔離・Y 目・無切断・おもり `0.0 g`・全個体 0.01 g 質量検品ログ合格
- [ ] `REQ-DOM-002`（[02](./02_aircraft_domain.md#req-dom-002)）: 直線折り・対称・後縁カール禁止・自動トポロジー/自己交差/層貫通/2D→3D 投影バリデータ 100% 合格
- [ ] `REQ-DOM-003`（[02](./02_aircraft_domain.md#req-dom-003)）: 製作性上限（`5.0 mm`・8 層/機首 12 層・20 ステップ）・6 機体適合・`0.05 s` タイブレーク合格
- [ ] `REQ-DOM-004`（[02](./02_aircraft_domain.md#req-dom-004)）: 設計空間と物理評価摂動（スプリングバック）の分離監査合格
- [ ] `REQ-DOM-005`（[02](./02_aircraft_domain.md#req-dom-005)）: FRD/NED/`mivio` 単一座標規約 4 象限検証および境界 3-a 5 点初速グリッド 1 回ロック確認
- [ ] `REQ-DOM-006`（[02](./02_aircraft_domain.md#req-dom-006)）: 5 速度 `cvar_10`・RQMC $N=128$・有限周期 CRN・Top 50 OOS 検証（`seed_final_cert` 含む）・計算機内比較ベースライン合格
- [ ] `REQ-DOM-007`（[02](./02_aircraft_domain.md#req-dom-007)）: CG/AC 目標ペナルティ 0 件および多様性軸仕様確認
- [ ] `REQ-PHY-001`（[03](./03_physics_and_gates.md#req-phy-001)）: 方式 (b) 二重計上禁止・Gate A / Gate A+（Phugoid $\le 5\%$ 含む） / Gate B（FP64 パリティ等）100% 合格
- [ ] `REQ-PHY-002`（[03](./03_physics_and_gates.md#req-phy-002)）: 乾燥空気＋Sutherland・参照ポーラー回帰・全迎え角連続性・スプリングバック・片持ち梁 $I_{\text{eff}}$ 校正・地面効果確認完了
- [ ] `REQ-PHY-003`（[03](./03_physics_and_gates.md#req-phy-003)）: Stage 2 拡張メタデータ枠および互換シナリオ読込テスト合格
- [ ] `REQ-PHY-004`（[03](./03_physics_and_gates.md#req-phy-004)）: Morris→Sobol 感度分析・物理項アブレーション・$\sigma_{t,\text{floor}}$ 打ち切り・計算内探索アブレーション＆簡易製造公差 UQ 完了
- [ ] `REQ-PHY-005`（[03](./03_physics_and_gates.md#req-phy-005)）: 2 段階フリーズ・`cal_set_hash`・6 機体校正（$k_{\text{fit}} \le 2$・6-fold LOAO）・RQMC $R \ge 8$・再オープン判定ログ検証完了
- [ ] `REQ-EXP-001`（[04](./04_experiment_and_print.md#req-exp-001)）: 定番 6 機体（3 番＝スカイキング（Sky King）、6 番＝高抗力機）および境界 2 対象 4 機の固定 `design_id` 台帳登録完了
- [ ] `REQ-EXP-002`（[04](./04_experiment_and_print.md#req-exp-002)）: 境界 2/3 試行数・別枠トリム・相対引退・`+50%` 予備機上限＆`structural_unreliable`・早期引退保持＆3 系統解析監査合格
- [ ] `REQ-EXP-003`（[04](./04_experiment_and_print.md#req-exp-003)）: 24h 静置・繊維方向・気流/調湿・温湿度記録（`imbalanced_block` / LMM）・同一ブロック割付・SMD バランス表＆直線折り制限確認
- [ ] `REQ-EXP-004`（[04](./04_experiment_and_print.md#req-exp-004)）: 無効試行欠番ゼロ・`0.2 s` ブラインド `bad_release`・`specimen_id` 直接スレート提示（盲検限界記載含む）確認
- [ ] `REQ-EXP-005`（[04](./04_experiment_and_print.md#req-exp-005)）: iPad 2 台＋DC フリッカーレス照明・光学固定・歪み `< 1%`＆RSS 表・視覚クラップ同期・層化再ラベリング・欠損ブロック隔離確認
- [ ] `REQ-EXP-006`（[04](./04_experiment_and_print.md#req-exp-006)）: 白 A4 紙片 `mivio` 疎通（`schema_version` Fail Fast）・Python 2 次 OLS 4 区分・切り出し後 $\Delta t_{\text{ols}}$ 再検証＆異常 6 パターン隔離合格
- [ ] `REQ-PRT-001`（[04](./04_experiment_and_print.md#req-prt-001)）: 探索機・定番 6 機体の A4 100% 実寸 PDF 印刷パック（スケール実測 $\le 0.5\text{ mm}$）検品合格
- [ ] `REQ-PRT-002`（[04](./04_experiment_and_print.md#req-prt-002)）: 一意手順書・検品寸法表（$d_{\text{CG}} \ge 0$ 実測欄および $x_{\text{CG}} = -d_{\text{CG}}$ 変換注記含む）同梱確認（3D ビューア任意）
- [ ] `REQ-ENV-001`（[05](./05_runtime_and_compute.md#req-env-001)）: Python 3.12＋C++20/CUDA 単一ソース・CUDA 12.x・`tf32_enabled: false`・必須フラグ検査＆丸め差回帰テスト合格
- [ ] `REQ-ENV-002`（[05](./05_runtime_and_compute.md#req-env-002)）: 単一ソース物理評価バックエンド・CPU 専用重複物理実装 0 件監査合格
- [ ] `REQ-RES-001`（[05](./05_runtime_and_compute.md#req-res-001)）: 汎用ロール（`interactive` / `dedicated`）・`boot_default_profile` 再起動復帰テスト合格
- [ ] `REQ-RES-002`（[05](./05_runtime_and_compute.md#req-res-002)）: 絶対安全床 4 項目（GPU 温度・OOM 床・SSD 停止床・固定チャンク境界 AC 抜去停止）模擬テスト合格
- [ ] `REQ-RES-003`（[05](./05_runtime_and_compute.md#req-res-003)）: 1 台完結・単一ライター・チェックポイント 3 点一致検証＆`provisional` クラウド投入拒否テスト合格
- [ ] `REQ-RES-005`（[05](./05_runtime_and_compute.md#req-res-005)）: 基準軌道誤差（同一ビルド bit-exact/`<= 4 ULP`・FP32/FP64）・シード空間分離・`cvar_10`・paired/unpaired TOST 検証合格
- [ ] `REQ-RES-006`（[05](./05_runtime_and_compute.md#req-res-006)）: RTO 計測合格（クラッシュ再開 $\le 5\text{ 分}$・別端末軽量コピー再開 $\le 30\text{ 分}$）
- [ ] `REQ-DAT-001`（[06](./06_data_operations_security.md#req-dat-001)）: 可搬データルート・4 領域隔離・パス解決前リンク/ルート脱出拒否・二層マニフェスト・パス長上限・別 OS 再開合格
- [ ] `REQ-DAT-003`（[06](./06_data_operations_security.md#req-dat-003)）: 4 階層小文字固定 ASCII ID 正規表現・DB/アプリ層制約・非上書き排他作成・盲検性・衝突 0 件テスト合格
- [ ] `REQ-DAT-004`（[06](./06_data_operations_security.md#req-dat-004)）: 永久追記専用（`holdout_final` 含む）保護テストおよび外部退避検証済み動画の安全削除テスト合格
- [ ] `REQ-DAT-005`（[06](./06_data_operations_security.md#req-dat-005)）: PC 外 2 世代バックアップ・RPO 3 階層・iPad セッション退避・週次ハッシュ照合・月次復元テスト記録確認
- [ ] `REQ-OPS-001`（[06](./06_data_operations_security.md#req-ops-001)）: ユーザー操作 9 種 CLI 結合テスト・ドライラン非汚染・終了コード 3 区分テスト合格
- [ ] `REQ-OPS-002`（[06](./06_data_operations_security.md#req-ops-002)）: 同時実行制御・クラッシュ耐久性・危険操作 5 種ガード＆`agent:*` 拒否・監査ログ 6 項目出力・秘密マスクテスト合格
- [ ] `REQ-OPS-003`（[06](./06_data_operations_security.md#req-ops-003)）: 異常 3 レーン・ハード $L/D$ 棄却・ロバスト要確認検知・`degenerate_constant_output`（`insufficient_samples` 含む）・`pending` バックプレッシャ合格
- [ ] `REQ-OPS-004`（[06](./06_data_operations_security.md#req-ops-004)）: RPO 3 階層原子保存復旧・エラー種別分離・簡易全滅ガード（再開時リセット＆復元時保持）テスト合格
- [ ] `REQ-SEC-001`（[06](./06_data_operations_security.md#req-sec-001)）: ISO8601 UTC・論理クロック順序保証・クラウド暗号化通信・資格情報分離テスト合格
- [ ] `REQ-OPS-006`（[06](./06_data_operations_security.md#req-ops-006)）: `README.md` / `CONTRIBUTING.md` / `.gitignore` / テンプレート / `.agents/projects.md` 整合監査合格
- [ ] `REQ-OPS-007`（[06](./06_data_operations_security.md#req-ops-007)）: `tools/verify.py` 横断ゲート・3 点編集ロック＆1 アカウント運用防壁・テスト健全性/退役契約・AI サーキットブレーカー・CI グリーン確認
- [ ] `REQ-OPS-008`（[06](./06_data_operations_security.md#req-ops-008)）: Phase 0 最小 AI バイパス防壁 4 柱（本流着手前マージ禁止ゲート）稼働合格（完全封じ込め拡張は Stage 2 送り）
- [ ] `CAL-001`（[CAL](./calibration_parameters.md#cal-001)）: 境界 3-a 実測による入力摂動・5 点初速グリッド・$\sigma_{t,\text{floor}}$ 確定（$k_{\text{fit}} \le 2$・6-fold LOAO）および `cal_set_hash` 凍結完了
- [ ] `CAL-002`（[CAL](./calibration_parameters.md#cal-002)）: 境界 3-a 実測および基準ランによるスカイキング（Sky King）比相対改善率目標＋最小絶対秒ガードの確定記録完了
- [ ] `CAL-003`（[CAL](./calibration_parameters.md#cal-003)）: 境界 3-a / 3-c 実測 $\text{SE}_{\text{real}}$（$N_{\text{specimen}} \ge 5$）および RQMC $R \ge 8$ の $\text{SE}_{\text{sim}}$ 自動算出・生ログ紐づけ完了

## Conditional Must / Should（条件発火または任意拡張ゲート；単独 `could` 要件は 0 件）

- [ ] `REQ-RES-004`（`conditional_must` / [05](./05_runtime_and_compute.md#req-res-004)）: 境界 3-b 任意クラウドバースト時の Unlock 4/4・課金防波堤・巻き戻り防止・統一停止式検証合格（単機完走時は正当スキップ記録）
- [ ] `REQ-DAT-002`（`should` / [06](./06_data_operations_security.md#req-dat-002)）: オフラインカタログ永続化・インデックス定義・ID 一致および複合フィルタ照会テスト合格
- [ ] `REQ-OPS-005`（`should`［クラウドバースト時は `conditional_must`］ / [06](./06_data_operations_security.md#req-ops-005)）: 外部 Webhook 通知・非ブロッキング・429 バックオフ・秘密分離・日次サマリテスト合格
