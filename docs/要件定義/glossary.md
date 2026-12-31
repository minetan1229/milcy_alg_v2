# 用語集・物理記号単一正本・状態タグ対応表（`glossary`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md)

## 1. 用語定義

| term | definition |
| --- | --- |
| `Phase 0 / 3 層境界（案 B-2 改）` | 本流実装前に最小機械ガードレールを敷く **Phase 0（境界 0）**、実機 0 投で全機能を垂直スライス段階検収する **境界 1（`provisional`）**、定番 4 機 12〜24 投で構造異常だけ確認する **境界 2（`Smoke Gate` / `smoke_only`）**、厳密 6 機体本計測・本探索・独立ホールドアウト＆対決を集約する **境界 3（3-a/3-b/3-c、`calibrated`）** の進行構造。 |
| `多層封じ込めハーネス（Containment Harness）` | 実行主体（人間・任意 AI・サブエージェント・スクリプト・計算プロセス）の規約無視や暴走を受け止める段階的防壁基盤（`REQ-OPS-008`）。Stage 1 Phase 0 では最小 AI バイパス防壁を必須稼働させ、サーバ側強制承認・二重隔離 `git archive`・SSH `allowed_signers` 照合・Layer 4 フル 6 系統故障注入は Stage 2 へ分離する。個別検証仕様の正本は `REQ-OPS-007`。 |
| `Gate A / Gate A+ / Gate B` | **Gate A**（FP64 無空力保存則・散逸仕事・短時間対称性）、**Gate A+**（実機前必須の古典解析解 4 点・単一要素感度符号マトリクス・独立縦 2D 剛体 3DoF 検算）、**Gate B**（探索時 FP32 発散/エネルギー超過棄却＋代表機 FP64 パリティ）の 3 段階数値検証ゲート。 |
| `cal_set_hash` | 境界 3-a で確定凍結した `CAL-001`〜`003` および外部校正定数ファイルの統合 SHA-256 ハッシュ。RFC 8785 JCS 準拠（ASCII キー限定時は非 ASCII キーを Fail Fast 拒否、非限定時は UTF-16 コード単位順ソート；IEEE 754 最短ラウンドトリップ表現・`-0.0`→`0` 正規化・`NaN`/`±Infinity` 拒否）かつ重複 JSON キーを Fail Fast 拒否する。UTF-8 外部校正ファイルは先頭 UTF-8 BOM・単独 `\r` を Fail Fast 拒否し、LF 正規化後の小文字 64 桁 hex ダイジェストを JCS 対象へ格納して Windows/Linux ゴールデン一致を担保する（実装細則は [handoff_basic_design.md](./handoff_basic_design.md) 参照）。 |
| `mivio` | 60fps 以上 CFR 動画から PTS 昇順で滞空時間（11 列 TSV/CSV）およびサイドカー JSON（`schema_version`, `cfr_valid`, `pts_anomaly_frames`, `scale_px_per_m`, SAR 補正済生クリック座標 $(x_{\text{img}}, y_{\text{img}})$・$\theta_0$ 算出元・PTS）を出力する独立外部計測ツール（Python 本体側で 2 次 OLS を正本算出）。 |
| `cvar_10` / $\text{CVaR}_{10}$ | Conditional Value at Risk（下位 10% 平均）。昇順ソート＋非整数端数の線形補間による直接平均で定義し（$N \ge 10$ 前提・本体非クランプ）、Stage 1 では 5 速度別 $\text{CVaR}_{10}$ を重み付き平均する。データ/ログキーは `cvar_10` を使用する。 |
| `RQMC / CRN` | Randomized Quasi-Monte Carlo（スクランブル Sobol 列等の低食い違い点列）および Common Random Numbers（比較ペア・世代内で共通摂動を適用して比較ノイズを除去する手法；無期限固定禁止・有限周期更新必須）。 |
| `crn_epoch_id` | 有限周期で更新される CRN シード世代の識別子。停滞判定ローリング窓（`REQ-SCP-005`）および要確認検知・定数出力退化窓（`REQ-OPS-003`）は同一 `crn_epoch_id` 内で評価する。 |
| `seed_final_cert` | 探索・Top 50 選定・拡大補填のいずれにも関与しない第 3 の独立検証シード。最終優勝候補および実機製作対象の単発確定評価、ならびに計算機内 3 手法比較の共通評価に用いる（`REQ-DOM-006`）。 |
| `TOST / Wasserstein 距離` | 同等性検定（Two One-Sided Tests：同一乱数系列では設計単位 paired、別シードでは unpaired）および 2 分布間のズレ量を物理単位（秒）で測る参考記録指標。 |
| `Blinded SSR` | Blinded Sample Size Re-estimation（盲検のプール分散再推定）。効果量を参照せずプール分散のみから必要機体数を再計算する適応的 $n$ 手法（`REQ-SCP-002`）。 |
| `SESOI` | Smallest Effect Size of Interest（最小実用効果）。Stage 1 実機比較では $+10\%$ または $+0.5\text{ s}$ の大きい方に固定する（`REQ-SCP-002`, `CAL-002`）。 |
| `LOAO` | Leave-One-Aircraft-Out 交差検証。各 fold 内で全逆推定パラメータ・前処理をゼロから再適合するリーク禁止評価（`REQ-PHY-005`）。 |
| `SMD` | Standardized Mean Difference（標準化平均差）。単一投射者バイアス診断における設計群間の離手共変量バランス主指標（目安 $|\text{SMD}| < 0.25$、`REQ-EXP-003`）。 |
| `ICC(A,1)` | 絶対一致型の級内相関係数。層化再ラベリング検証（`REQ-EXP-005`）の評価者内一致度指標（点推定＋95% CI 下限、目安 `>= 0.90`）。 |
| `Morris 法 / Sobol S_Ti` | 連続パラメータの大域的感度分析手法。離散的な物理項の採否には用いず、外部シナリオ JSON による独立アブレーションと明確分離する。 |
| `出力ノイズフロア` | 実機の手折り・投射バラつき（$\boldsymbol{\sigma}_{\text{input}}$）により出力滞空時間 `[s]` に不可避に生じる観測限界 $\sigma_{t,\text{floor}}$。 |
| `CFR / PTS` | Constant Frame Rate（固定フレームレート）および Presentation Timestamp（各フレーム表示時刻）。 |
| `スカイキング（Sky King）` | 定番 6 機体の 3 番枠固定かつ境界 3-c の最終対決ライバル機。表記規約として各要件の初出および正本定義では `スカイキング（Sky King）` を用い、同要件内 2 回目以降は `スカイキング` の略記を許容する。直線折りエレボンは固定 `design_id` の折り図仕様のみ許容する。 |
| `structural_unreliable` | 予備機投入上限（`+50%`：`floor(0.5 * 計画機体数)`）超過により規定有効投射（8 機×3 有効投射）を完遂不能となった設計へ付与するフラグ。`REQ-SCP-002` の優位性主張から除外し、構造的失敗として報告のうえ bounds 感度解析で評価する（`REQ-EXP-002`）。 |
| `imbalanced_block` | セッション中断・ブロック内温湿度ハード中断等により比較ペア完了前に打ち切ったブロックへ付与する隔離タグ。追記専用生ログと試行連番は保持しつつ主比較解析から除外する（`REQ-EXP-003`）。 |
| `exploratory_insufficient_n` | 境界 3-b 以降の再オープン検証で $N_{\text{specimen}} = 2\text{–}4$ の小標本データを隔離する非意思決定・参考記録タグ。正式な再オープン判定には事前固定標本数 $N_{\text{specimen}} \ge 5$（ピーキング拡張・任意停止禁止）を必須とする（`REQ-PHY-005`, `CAL-003`）。 |
| `degenerate_constant_output` / `insufficient_samples` | 同一 `crn_epoch_id` の直近 200 評価窓で全監視出力成分が定数退化した際に自動一時停止を発火する異常コード（`degenerate_constant_output`）、および $N < 200$ で判定保留を記録する状態コード（`insufficient_samples`、`REQ-OPS-003`）。 |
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
| $d_{\text{CG}}$ vs $x_{\text{CG}}$ | 機首先端からの後方重心距離 vs FRD 機軸重心座標 | `[mm]` または `[m]`；$d_{\text{CG}} \ge 0$、機首先端原点 FRD 取込時は $x_{\text{CG}} = -d_{\text{CG}}$ へ符号変換（`REQ-PRT-002`） |
| $\gamma, \gamma_{\text{desc}}, \theta, \alpha$ | 飛行経路仰角・降下角・ピッチ姿勢角・迎角 | $\gamma$ は上向き正、降下時 $\gamma_{\text{desc}} = -\gamma > 0$、無風・2D 縦運動前提で $\alpha = \theta - \gamma$（有風時は対気経路角 $\gamma_{\text{air}}$） |
| $\mathbf{M}_b, \mathbf{M}_a, \mathbf{C}_a, P_{\text{nc}}$ | 剛体質量行列・Kirchhoff 付加質量行列・付加質量コリオリ行列・方式 (b) 非保存仕事率 | $\mathbf{M}_b \succ 0$, $\mathbf{M}_a \succeq 0$, $P_{\text{nc}} = +\boldsymbol{\omega}^T[\mathbf{v}\times(\mathbf{M}_{a,11}\mathbf{v})]$ `[W]`（`REQ-PHY-001`） |
| $I_{xz}$ | 剛体慣性テンソルの $(x, z)$ 成分（慣性乗積） | 行列成分定義 $I_{xz} = -\int xz\,dm$（$\mathbf{I}_b$ の $(x,z),(z,x)$ へ $+I_{xz}$ を格納；航空標準 $+\int xz\,dm$ との混用禁止、`REQ-PHY-001`） |
| $q_{\text{dyn}}, q_{\text{dyn,max}}$ vs $q$ | 動圧（最大動圧） vs ピッチ角速度 | $q_{\text{dyn}} = \frac{1}{2}\rho V^2$ `[Pa]` vs $q$ `[rad/s]` |
| $T_i, \hat{T}_i, T_{\text{obs}}, T_{\text{floor}}$ | 実測/予測滞空時間・分母ゼロ割ガード定数 | `[s]`；$T_{\text{floor}} = 0.05\text{ s}$（`REQ-SCP-001`・`REQ-EXP-002` 分母ゼロ割ガードおよび `REQ-DOM-006` Fail-Safe 下限判定で共通） |
| $T_{\text{ph}}$ vs $T_{\text{air}}$ | Phugoid 周期 vs 気温 | $T_{\text{ph}}$ `[s]` vs $T_{\text{air}}$ `[K]` または `[°C]` |
| $\Delta t_{\text{step}}$ vs $\Delta t_{\text{ols}}$ vs $\Delta T_{\max}$ | 積分刻み vs OLS 計測窓幅 vs 滞空時間差最大値 | `[s]` |
| $\Delta_{\text{HL}}, \delta_{\text{Cliff}}, k_{\text{fit}}$ | Hodges-Lehmann 位置ずれ推定量・Cliff's 効果量・逆推定総自由パラメータ数 | $\Delta_{\text{HL}}$ `[s]`（探索優勝機 $-$ スカイキング、`REQ-SCP-002`）、$\delta_{\text{Cliff}} \in [-1, 1]$、$k_{\text{fit}} \le 2$（`REQ-PHY-005`） |
| $\nu_{\text{air}}$ vs $\boldsymbol{\nu}$ vs $\nu_{\text{eff}}, \nu_{\text{sim}}$ | 空気動粘度 vs 6D 速度ベクトル vs 近似自由度・RQMC 自由度 | $\nu_{\text{air}}$ `[m²/s]` vs $\boldsymbol{\nu} = [\mathbf{v}^T, \boldsymbol{\omega}^T]^T$ vs $\nu_{\text{eff}}$, $\nu_{\text{sim}} = R - 1$ |
| $L$ vs $L_{\text{wing}}$ | 揚力 vs 片持ち梁代表長 | $L$ `[N]` vs $L_{\text{wing}}$ `[m]` |
| $h/b$ vs $b_{\text{strip}}, h_{\text{paper}}$ | 地面効果比（対地高さ/翼幅） vs 梁試験片幅・紙厚 | $h/b$ 無次元 vs $b_{\text{strip}}, h_{\text{paper}}$ `[m]` |
| $\delta_{\text{tip}}$ vs $\delta_L, \delta_R$ | 片持ち梁先端たわみ vs 左右開き角 | $\delta_{\text{tip}}$ `[m]` vs $\delta_L, \delta_R$ `[rad]` |
| $\mathbf{v}_{\text{rel}}$ | 相対対気速度ベクトル | `[m/s]`（抗力仕事 $\mathbf{v}_{\text{rel}}^T\mathbf{F}_{\text{drag}} \le 0$） |
| $p_{\text{obs},b}, p_{\text{design}}$ | ブロック別観測収束次数 vs 積分器設計次数 | $p_{\text{obs},b} = \log_2(e_b(\Delta t)/e_b(\Delta t/2))$（4 状態ブロック別 $L_\infty$ 相対誤差；姿勢クォータニオン符号整合・`isfinite`/非負検査・$\min > 10^{-12}$ 域評価、`REQ-PHY-001`） |

## 3. `data_zone` × `phase_tag` × `scenario_mode` 対応表

| boundary | data_zone | phase_tag | scenario_mode | cloud_burst |
| --- | --- | --- | --- | --- |
| Phase 0（境界 0：検証基盤・防壁） | `n/a`（データ領域未稼働） | `n/a` | `n/a` | 禁止（本流コード未着手） |
| 境界 1（Offline / Provisional） | `provisional` | `provisional` | `provisional` | 禁止（実行拒否） |
| 境界 2（Smoke Gate） | `smoke_only` | `smoke_checked` | `smoke_provisional` | 禁止（実行拒否） |
| 境界 3-a（Calibrated 確立） | `calibrated_fit` | `calibrated` | `calibrated` | 未解禁（Unlock 準備） |
| 境界 3-b（本探索） | `calibrated_fit` | `calibrated` | `calibrated` | Unlock 4/4 で解禁 |
| 境界 3-c（独立検証・対決） | `holdout_final` | `calibrated` | `calibrated` | 不要（実機・最終評価） |
