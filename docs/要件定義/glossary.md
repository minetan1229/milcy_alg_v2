# 用語集・物理記号単一正本・状態タグ対応表（`glossary`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md)

## 1. 用語定義

| term | definition |
| --- | --- |
| `Phase 0 / 3 層境界（案 B-2 改）` | 本流実装前に最小機械ガードレールを敷く **Phase 0**、実機 0 投で全機能を垂直スライス段階検収する **境界 1（`provisional`）**、定番 4 機 12〜24 投で構造異常だけ確認する **境界 2（`Smoke Gate` / `smoke_only`）**、厳密 6 機体本計測・本探索・独立ホールドアウト＆対決を集約する **境界 3（3-a/3-b/3-c、`calibrated`）** の進行構造。 |
| `多層封じ込めハーネス（Containment Harness）` | 実行主体（人間・任意 AI・サブエージェント・スクリプト・計算プロセス）の規約無視や暴走を前提に、Layer 1（ローカル即時遮断・非権威）→ Layer 2（サーバ/CI 強制遮断・Trusted Base 自己改ざん耐性）→ Layer 3（実行時・物理・研究・予算封じ込め契約）→ Layer 4（隔離故障注入自己検証）の多段で機械的に受け止める Phase 0 先行構築基盤（`REQ-OPS-008`）。個別検証仕様の正本である機械的ガードレール（`REQ-OPS-007`）を包含・統合して運用する。 |
| `全体横断監査（Whole-Repository Holistic Audit）` | PR 差分単位の局所検査とは独立に、リポジトリ全体スナップショットに対して肥大化バジェット 5 指標・構造分離（`REQ-SCP-004`）・規範文書整合・物理保護対象非退行を Trusted Base 側ロジックで決定論的に監査する仕組み（`REQ-OPS-009`）。Tier 1（`docs` 高速）・Tier 2（PR 増分）・Tier 3（`master` push/定期/境界出口フル監査）で運用する。 |
| `肥大化バジェット（Bloat Budget）` | 単一ファイル規模・関数規模/複雑度・領域別/リポジトリ累積規模・直接依存数・重複/デッドコード/孤児ファイルの 5 指標について、Trusted Base 単一設定で管理する領域別ハード天井と `(metric, scope_or_path)` 単位ラチェット（非退行基準）および 2 層免除（恒久構造免除・期限付き一時例外）の総称（`REQ-OPS-009`）。 |
| `C++20/CUDA・GPU 封じ込めハーネス` | Public リポの self-hosted GPU runner 非信頼トリガ接続禁止前提のもと、GitHub CPU CI（単一ジョブ内 Untrusted 側静的検査・最小 C++20 スモーク・DI モック故障注入）、手元実機 GPU（`nvcc` 実効フラグ・物理カーネル限定 PTX 検査・`compute-sanitizer`・out-of-band JSON 証跡マニフェスト・実 CUDA 故障注入）、およびクラウド GPU 2 段プリフライトを段階発効で接続する拡張ハーネス（`REQ-OPS-010`）。 |
| `Gate A / Gate A+ / Gate B` | **Gate A**（FP64 無空力保存則・散逸仕事・短時間対称性）、**Gate A+**（実機前必須の古典解析解 4 点・単一要素感度符号マトリクス・独立縦 2D 剛体 3DoF 検算）、**Gate B**（探索時 FP32 発散/エネルギー超過棄却＋代表機 FP64 パリティ）の 3 段階数値検証ゲート。 |
| `cal_set_hash` | 境界 3-a で確定凍結した `CAL-001`〜`003` および外部校正定数ファイルの統合 SHA-256 ハッシュ。RFC 8785 JCS（§3.2.3：ASCII キー限定時は非 ASCII キーを Fail Fast 拒否、非限定時は UTF-16 コード単位順ソート必須；§3.2.2.3：IEEE 754 最短ラウンドトリップ・`-0.0`→`0`・`NaN`/`±Infinity` 拒否）準拠シリアライザを用い、重複 JSON キーを Fail Fast 拒否する。UTF-8 テキスト形式の外部校正ファイルはデコード前生バイト列で先頭 UTF-8 BOM（`0xEF 0xBB 0xBF`）を Fail Fast 拒否したうえで LF 正規化（`\r\n`→`\n`、単独 `\r` 拒否）後の小文字 64 桁 hex SHA-256 ダイジェストを JCS 対象オブジェクトへ格納し、Windows/Linux ゴールデン一致テストで担保する。 |
| `mivio` | 60fps 以上 CFR 動画から PTS 昇順で滞空時間（11 列 TSV/CSV）およびサイドカー JSON（`schema_version`, `cfr_valid`, `pts_anomaly_frames`, `scale_px_per_m`, SAR 補正済生クリック座標 $(x_{\text{img}}, y_{\text{img}})$・$\theta_0$ 算出元・PTS）を出力する独立外部計測ツール（Python 本体側で 2 次 OLS を正本算出）。 |
| `cvar_10` / $\text{CVaR}_{10}$ | Conditional Value at Risk（下位 10% 平均）。昇順ソート＋非整数端数の線形補間による直接平均で定義し（$N \ge 10$ 前提・本体非クランプ）、Stage 1 では 5 速度別 $\text{CVaR}_{10}$ を重み付き平均する。データ/ログキーは `cvar_10` を使用する。 |
| `RQMC / CRN` | Randomized Quasi-Monte Carlo（スクランブル Sobol 列等の低食い違い点列）および Common Random Numbers（比較ペア・世代内で共通摂動を適用して比較ノイズを除去する手法；無期限固定禁止・有限周期更新必須）。 |
| `TOST / Wasserstein 距離` | 同等性検定（Two One-Sided Tests：同一乱数系列では設計単位 paired、別シードでは unpaired）および 2 分布間のズレ量を物理単位（秒）で測る参考記録指標。 |
| `Morris 法 / Sobol S_Ti` | 連続パラメータの大域的感度分析手法。離散的な物理項の採否には用いず、外部シナリオ JSON による独立アブレーションと明確分離する。 |
| `出力ノイズフロア` | 実機の手折り・投射バラつき（$\boldsymbol{\sigma}_{\text{input}}$）により出力滞空時間 `[s]` に不可避に生じる観測限界 $\sigma_{t,\text{floor}}$。 |
| `CFR / PTS` | Constant Frame Rate（固定フレームレート）および Presentation Timestamp（各フレーム表示時刻）。 |
| `スカイキング（Sky King）` | 定番 6 機体の 3 番枠固定かつ境界 3-c の最終対決ライバル機。直線折りエレボンは固定 `design_id` の折り図仕様のみ許容する。 |
| `可搬データルート / 端末固有設定` | コピーだけで別 OS・別端末へ引き継ぐ不変・可搬データ領域（4 隔離領域を含む）と、端末ごとに分離保持する設定（認証鍵・`.env`・プロファイル）の境界。 |
| `絶対安全床` | どのロールプロファイルでも解除できないハード保護下限（GPU 熱保護 `85°C`/`75°C`・OOM 床・SSD 停止床・AC 抜去安全停止）。 |
| `RPO / RTO` | **RPO 3 階層**: (1) 同一ストレージ残存時の高速探索バッチ `15 分` 以内、(2) クラウドバースト外部同期 上限 `30 分`・目標 `15 分`（強制 `destroy` 時未同期分のチェックポイント・アーカイブ進捗は損失許容；`usd_spent`・評価カウンタは巻き戻り禁止）、(3) PC・ストレージ全損時は日次退避により最大 `24 時間`。**RTO**: クラッシュ再開 `5 分` 以内・動画除外軽量コピーによる別端末再開 `30 分` 以内。 |
| `2-Way FSI / URANS` | 双方向流体構造連成および非定常レイノルズ平均ナビエ・ストークス解析。Stage 2 では探索ループ内フル 2-Way FSI を除外し、上位候補の裏付けに URANS を用いる。 |
| `Category B` | 事前確定が検証基準を歪めるため境界 3-a 実測まで正式確定を保留する 3 項目（`CAL-001`〜`003`）。 |

## 2. 単一座標規約・物理記号正本

| symbol | meaning | convention_or_unit |
| --- | --- | --- |
| 機体座標系 **FRD** | 右手機体固定座標（`+x` 機首・`+y` 右翼・`+z` 腹側下向き） | ピッチ上げ角速度 $q > 0$；小迎え角・$C_{L\alpha} > 0$・$\Delta z_{\text{CG}} = 0$ で $\Delta x_{\text{CG}} > 0 \Rightarrow \Delta C_{m\alpha} < 0$ |
| ワールド座標系 **NED** | 右手地上固定 3D 座標（`+X_N` 進行・`+Y_E` 右手/画面手前［左→右飛行時］・`+Z_D` 鉛直下向き） | 重力は $+Z_D$ 方向；高度 $h_{\text{CG}} = -Z_D$ |
| `(x_img, +y_img)` | `mivio` 2D 側面計測座標（SAR 補正済） | `(x_img, +y_img) ↦ (X_N, -Z_D)`（鉛直上向き $y_{\text{img}}$） |
| $\gamma, \gamma_{\text{desc}}, \theta, \alpha$ | 飛行経路仰角・降下角・ピッチ姿勢角・迎角 | $\gamma$ は上向き正、降下時 $\gamma_{\text{desc}} = -\gamma > 0$、無風・2D 縦運動前提で $\alpha = \theta - \gamma$（有風時は対気経路角 $\gamma_{\text{air}}$） |
| $q_{\text{dyn}}, q_{\text{dyn,max}}$ vs $q$ | 動圧（最大動圧） vs ピッチ角速度 | $q_{\text{dyn}} = \frac{1}{2}\rho V^2$ `[Pa]` vs $q$ `[rad/s]` |
| $T_i, \hat{T}_i, T_{\text{obs}}, T_{\text{floor}}$ | 実測/予測滞空時間・分母ゼロ割ガード定数 | `[s]`；$T_{\text{floor}} = 0.05\text{ s}$（`REQ-SCP-001`・`REQ-DOM-006`・`REQ-EXP-002` 分母共通） |
| $T_{\text{ph}}$ vs $T_{\text{air}}$ | Phugoid 周期 vs 気温 | $T_{\text{ph}}$ `[s]` vs $T_{\text{air}}$ `[K]` または `[°C]` |
| $\Delta t_{\text{step}}$ vs $\Delta t_{\text{ols}}$ vs $\Delta T_{\max}$ | 積分刻み vs OLS 計測窓幅 vs 滞空時間差最大値 | `[s]` |
| $\nu_{\text{air}}$ vs $\boldsymbol{\nu}$ vs $\nu_{\text{eff}}, \nu_{\text{sim}}$ | 空気動粘度 vs 6D 速度ベクトル vs 近似自由度・RQMC 自由度 | $\nu_{\text{air}}$ `[m²/s]` vs $\boldsymbol{\nu} = [\mathbf{v}^T, \boldsymbol{\omega}^T]^T$ vs $\nu_{\text{eff}}$, $\nu_{\text{sim}} = R - 1$ |
| $L$ vs $L_{\text{wing}}$ | 揚力 vs 片持ち梁代表長 | $L$ `[N]` vs $L_{\text{wing}}$ `[m]` |
| $h/b$ vs $b_{\text{strip}}, h_{\text{paper}}$ | 地面効果比（対地高さ/翼幅） vs 梁試験片幅・紙厚 | $h/b$ 無次元 vs $b_{\text{strip}}, h_{\text{paper}}$ `[m]` |
| $\delta_{\text{tip}}$ vs $\delta_L, \delta_R$ | 片持ち梁先端たわみ vs 左右開き角 | $\delta_{\text{tip}}$ `[m]` vs $\delta_L, \delta_R$ `[rad]` |
| $\mathbf{v}_{\text{rel}}$ | 相対対気速度ベクトル | `[m/s]`（抗力仕事 $\mathbf{v}_{\text{rel}}^T\mathbf{F}_{\text{drag}} \le 0$） |
| $p_{\text{obs}}, p_{\text{design}}$ | 観測収束次数 vs 積分器設計次数 | $p_{\text{obs}} = \log_2(e(\Delta t)/e(\Delta t/2))$（$L_\infty$ 相対誤差 $e(\Delta t) = \|x(\Delta t)-x_{\text{ref}}\|_\infty/\max(\|x_{\text{ref}}\|_\infty, 1)$、$\log_2$ 前に `isfinite`・非負を必須検査し $\min(e(\Delta t), e(\Delta t/2)) > 10^{-12}$ 域で評価） |

## 3. `data_zone` × `phase_tag` × `scenario_mode` 対応表

| boundary | data_zone | phase_tag | scenario_mode | cloud_burst |
| --- | --- | --- | --- | --- |
| 境界 1（Offline / Provisional） | `provisional` | `provisional` | `provisional` | 禁止（実行拒否） |
| 境界 2（Smoke Gate） | `smoke_only` | `smoke_checked` | `smoke_provisional` | 禁止（実行拒否） |
| 境界 3-a（Calibrated 確立） | `calibrated_fit` | `calibrated` | `calibrated` | 未解禁（Unlock 準備） |
| 境界 3-b（本探索） | `calibrated_fit` | `calibrated` | `calibrated` | Unlock 4/4 で解禁 |
| 境界 3-c（独立検証・対決） | `holdout_final` | `calibrated` | `calibrated` | 不要（実機・最終評価） |
