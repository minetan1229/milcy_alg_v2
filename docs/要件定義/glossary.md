# 用語集・物理記号単一正本・状態タグ対応表（`glossary`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md)

## 1. 用語定義

| term | definition |
| --- | --- |
| `設計` / `個体` | **設計**は折り図 1 種（`design_id`）、**個体**はそれを折った 1 機（`specimen_id`）。「機体」は文脈で使い分ける: 「定番 6 機体」「6 機体校正」は設計を、「8 機」「予備機」「計画機体数」は個体を指す。 |
| `セッション` / `ブロック` | **セッション**は、同じ会場で、片付けと設営をはさまずに続けて行う計測のまとまり。会場の確認、撮影の校正、静置をやり直す単位とする。**ブロック**は、セッションの中で、比べる設計の個体を決まった数ずつ入れて続けて投げる投射のまとまり。投射順はブロックの中で無作為に決め、中断と、中断した分の補填はブロックごとに扱う（`REQ-EXP-003`）。 |
| `比較ペア` | 1 つのブロックの中で比べる設計の組。境界 3-c の主検定では、優勝機とスカイキング（Sky King）（`REQ-SCP-002` (3)）。 |
| `計画機体数` / `計画投射数` | 計測の前に設計ごとに登録する、個体の数（8〜10 機）と、有効投射の合計の数（計画機体数 × 1 機あたりの有効投射数）。予備機の上限（`+50%`）と無効率の割合は、この値を分母にする（`REQ-EXP-002`, `REQ-EXP-004`）。 |
| `事前登録` | 判定に使う手順と値を、結果を見る前に版（コミットまたはタグのハッシュ）で固定すること。対象と時期は `REQ-SCP-003` (10)。 |
| `同期点` | 2 台の動画の時刻を合わせるために、両方のカメラに写す LED の点灯または視覚クラップが、初めて写ったフレーム。1 投につき、投射の前と着地の後の 2 回（`REQ-EXP-005` (3a)）。 |
| `ID 台帳` / `写し（2 世代）` | **ID 台帳**は、採番した 4 階層の ID と親子関係の記録（`REQ-DAT-003` (1)）。**写し**は、PC の外の別々の媒体 2 つに 1 つずつ置く複製で、本書群の「2 世代」はこの 2 つを指す（`REQ-DAT-005`）。 |
| `Phase 0 / 3 層境界` | 本流実装前に最小機械ガードレールを敷く **Phase 0**、実機 0 投で全機能を垂直スライス段階検収する **境界 1（`provisional`）**、定番 4 機 12〜24 投で構造異常だけ確認する **境界 2（`Smoke Gate` / `smoke_only`）**、厳密 6 機体本計測・本探索・独立ホールドアウト＆対決を集約する **境界 3（3-a/3-b/3-c、`calibrated`）** の進行構造。 |
| `多層封じ込めハーネス（Containment Harness）` | 実行主体（人間・任意 AI・サブエージェント・スクリプト・計算プロセス）の規約無視や暴走を受け止める段階的防壁基盤（`REQ-OPS-008`）。Stage 1 Phase 0 では **最小 AI バイパス防壁**（`RS-1`/`RS-2`・AI 用 PAT `workflows:write = None`・評価系パス変更時の `tools/pr_ops.py` 自動マージ拒否＋人間手動レビュー/マージ・基本 CI・`holdout_final` 物理分離・`git worktree` 分離）を必須稼働させ、二重隔離 `git archive` Trusted Base 分離・SSH `allowed_signers` 照合・Layer 4 フル 6 系統故障注入スイートは Stage 2 へ拡張分離する。個別検証仕様の正本は `REQ-OPS-007` とする。 |
| `Gate A / Gate A+ / Gate B` | **Gate A**（FP64 無空力保存則・散逸仕事・短時間対称性）、**Gate A+**（実機前必須の古典解析解 4 点・単一要素感度符号マトリクス・独立縦 2D 剛体 3DoF 検算）、**Gate B**（探索時 FP32 発散/エネルギー超過棄却＋代表機 FP64 パリティ）の 3 段階数値検証ゲート。 |
| `cal_set_hash` | 境界 3-a で確定凍結した `CAL-001` および外部校正定数ファイル（物理計算の結果を変える入力）の統合 SHA-256 ハッシュ。探索の目標 `CAL-002` と実測のばらつき `CAL-003` は含めず、別に版と日時を付けて記録する（`REQ-PHY-005` (2a)）。RFC 8785 JCS（§3.2.3：ASCII キー限定時は非 ASCII キーを Fail Fast 拒否、非限定時は UTF-16 コード単位順ソート必須；§3.2.2.3：IEEE 754 最短ラウンドトリップ・`-0.0`→`0`・`NaN`/`±Infinity` 拒否）準拠シリアライザを用い、重複 JSON キーを Fail Fast 拒否する。UTF-8 テキスト形式の外部校正ファイルはデコード前生バイト列で先頭 UTF-8 BOM（`0xEF 0xBB 0xBF`）を Fail Fast 拒否したうえで LF 正規化（`\r\n`→`\n`、単独 `\r` 拒否）後の小文字 64 桁 hex SHA-256 ダイジェストを JCS 対象オブジェクトへ格納し、Windows/Linux ゴールデン一致テストで担保する。 |
| `mivio` | 60fps 以上 CFR 動画から PTS 昇順で滞空時間（11 列 TSV/CSV）およびサイドカー JSON（`schema_version`, `cfr_valid`, `pts_anomaly_frames`, `scale_px_per_m`、左上原点・下向き・SAR 未補正の生座標、機首と尾端の座標、PTS）を出力する独立外部計測ツール。座標の変換と 2 次 OLS は本体側の取込ツールが正本として行う（`REQ-EXP-006`）。 |
| `凍結エクスポート` | コアが周辺ツール（CLI・印刷・`mivio` 取込）へ渡す唯一の読み取り専用データ。設計の形状と折り図、シナリオ、評価結果、対応する `schema_version`・`physics_version`・`cal_set_hash` を含み、出力した後は書き換えない（直すときは新しい版を出す）。周辺ツールがこれ以外のコア内部を参照すれば `REQ-SCP-004` (1) の違反とする。 |
| `順位逆転` | 物理項を省いてよいかの判定に使う。項を入れた計算で滞空時間の差が $\sigma_{t,\text{floor}}$ を超える 2 設計の順位が、項を省いた計算で入れ替わること（`REQ-PHY-004` (3)）。実機との比較に使う「系統的順位逆転」は `REQ-PHY-005` (3a) の別の基準。 |
| `cvar_10` / $\text{CVaR}_{10}$ | Conditional Value at Risk（下位 10% 平均）。昇順ソート＋非整数端数の線形補間による直接平均で定義し（$N \ge 10$ 前提・本体非クランプ）、Stage 1 では 5 速度別 $\text{CVaR}_{10}$ を重み付き平均する。データ/ログキーは `cvar_10` を使用する。 |
| `RQMC / CRN` | Randomized Quasi-Monte Carlo（スクランブル Sobol 列等の低食い違い点列）および Common Random Numbers（比較ペア・世代内で共通摂動を適用して比較ノイズを除去する手法；無期限固定禁止・有限周期更新必須）。 |
| `TOST / Wasserstein 距離` | 同等性検定（Two One-Sided Tests：同一乱数系列では設計単位 paired、別シードでは unpaired）および 2 分布間のズレ量を物理単位（秒）で測る参考記録指標。 |
| `Morris 法 / Sobol S_Ti` | 連続パラメータの大域的感度分析手法。離散的な物理項の採否には用いず、外部シナリオ JSON による独立アブレーションと明確分離する。 |
| `出力ノイズフロア` | 実機の手折り・投射バラつき（$\boldsymbol{\sigma}_{\text{input}}$）により、設計の代表値（8 機の平均）の滞空時間 `[s]` に残る誤差の大きさ $\sigma_{t,\text{floor}}$。これより小さい差は実測では見分けられないとみなす。算出式は `CAL-001`。 |
| `CFR / PTS` | Constant Frame Rate（固定フレームレート）および Presentation Timestamp（各フレーム表示時刻）。 |
| `スカイキング（Sky King）` | 定番 6 機体の 3 番枠固定かつ境界 3-c の最終対決ライバル機。直線折りエレボンは固定 `design_id` の折り図仕様のみ許容する。 |
| `structural_unreliable` | 予備機投入上限（`+50%`：`floor(0.5 * 計画機体数)`）を使い切っても、有効投射が 3 投以上ある個体を 8 機そろえられなかった設計へ付与するフラグ。`REQ-SCP-002` の優位性主張から除外し、構造的失敗として報告のうえ bounds 感度解析で評価する（`REQ-EXP-002`）。 |
| `exploratory_insufficient_n` | 境界 3-b 以降の再オープン検証で $N_{\text{specimen}} = 2\text{–}4$ の小標本データを隔離する非意思決定・参考記録タグ。正式な再オープン判定には事前固定標本数 $N_{\text{specimen}} \ge 5$（ピーキング拡張・任意停止禁止）を必須とする（`REQ-PHY-005`, `CAL-003`）。 |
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
| 姿勢クォータニオン **$\mathbf{q}$** | Hamilton 規約スカラー先行単位クォータニオン $\mathbf{q} = [q_w, q_x, q_y, q_z]^T$（$\|\mathbf{q}\|_2 = 1$） | 機体→地上回転 $\mathbf{R}_{\text{FRD}\to\text{NED}}(\mathbf{q})$・運動学 $\dot{\mathbf{q}} = \frac{1}{2}\mathbf{q} \otimes [0, \boldsymbol{\omega}_{\text{FRD}}^T]^T$・二重被覆 $\mathbf{q} \equiv -\mathbf{q}$（ピッチ角速度 $q$・動圧 $q_{\text{dyn}}$ と分離） |
| `(x_raw, y_raw)` vs `(x_img, +y_img)` | `mivio` が出力する生座標 vs 取込時に変換した 2D 側面計測座標 | 生座標は左上原点・下向き正・SAR 未補正 `[px]`、変換後は SAR 補正済・床面を 0 とする上向き正で `(x_img, +y_img) ↦ (X_N, -Z_D)`（`REQ-EXP-006` (2)） |
| $d_{\text{CG}}$ vs $x_{\text{CG}}$ | 機首先端からの後方重心距離 vs FRD 機軸重心座標 | `[mm]` または `[m]`；$d_{\text{CG}} \ge 0$、機首先端原点 FRD 取込時は $x_{\text{CG}} = -d_{\text{CG}}$ へ符号変換（`REQ-PRT-002`） |
| $\gamma, \gamma_{\text{desc}}, \theta, \alpha$ | 飛行経路仰角・降下角・ピッチ姿勢角・迎角 | $\gamma$ は上向き正、降下時 $\gamma_{\text{desc}} = -\gamma > 0$、無風・2D 縦運動前提で $\alpha = \theta - \gamma$（有風時は対気経路角 $\gamma_{\text{air}}$） |
| $q_{\text{dyn}}, q_{\text{dyn,max}}$ vs $q$ | 動圧（最大動圧） vs ピッチ角速度 | $q_{\text{dyn}} = \frac{1}{2}\rho V^2$ `[Pa]` vs $q$ `[rad/s]` |
| $T_i, \hat{T}_i, T_{\text{obs}}, T_{\text{floor}}$ | 実測/予測滞空時間・分母ゼロ割ガード定数 | `[s]`；$T_{\text{floor}} = 0.05\text{ s}$（`REQ-SCP-001`・`REQ-EXP-002` 分母ゼロ割ガードと、`REQ-DOM-006` の Fail-Safe 下限判定・最終検証値の判定で共通） |
| $T_{\text{ph}}$ vs $T_{\text{air}}$ | Phugoid 周期 vs 気温 | $T_{\text{ph}}$ `[s]` vs $T_{\text{air}}$ `[K]` または `[°C]` |
| $\Delta t_{\text{step}}$ vs $\Delta t_{\text{ols}}$ vs $\Delta T_{\max}$ | 積分刻み vs OLS 計測窓幅 vs 滞空時間差最大値 | `[s]` |
| $\nu_{\text{air}}$ vs $\boldsymbol{\nu}$ vs $\nu_{\text{eff}}, \nu_{\text{sim}}$ | 空気動粘度 vs 6D 速度ベクトル vs 近似自由度・RQMC 自由度 | $\nu_{\text{air}}$ `[m²/s]` vs $\boldsymbol{\nu} = [\mathbf{v}^T, \boldsymbol{\omega}^T]^T$ vs $\nu_{\text{eff}}$, $\nu_{\text{sim}} = R - 1$ |
| $L$ vs $L_{\text{wing}}$ | 揚力 vs 片持ち梁代表長 | $L$ `[N]` vs $L_{\text{wing}}$ `[m]` |
| $h/b$ vs $b_{\text{strip}}, h_{\text{paper}}$ | 地面効果比（対地高さ/翼幅） vs 梁試験片幅・紙厚 | $h/b$ 無次元 vs $b_{\text{strip}}, h_{\text{paper}}$ `[m]` |
| $\delta_{\text{tip}}$ vs $\delta_L, \delta_R$ | 片持ち梁先端たわみ vs 左右開き角 | $\delta_{\text{tip}}$ `[m]` vs $\delta_L, \delta_R$ `[rad]` |
| $\mathbf{v}_{\text{rel}}$ | 相対対気速度ベクトル | `[m/s]`（抗力仕事 $\mathbf{v}_{\text{rel}}^T\mathbf{F}_{\text{drag}} \le 0$） |
| $p_{\text{obs},b}, p_{\text{design}}$ | ブロック別観測収束次数 vs 積分器設計次数 | $p_{\text{obs},b} = \log_2(e_b(\Delta t)/e_b(\Delta t/2))$（4 状態ブロック別 $L_\infty$ 相対誤差 $e_b(\Delta t) = \|x_b(\Delta t)-x_{b,\text{ref}}\|_\infty/\max(\|x_{b,\text{ref}}\|_\infty, 1)$、姿勢クォータニオンは二重被覆のため $\mathbf{q}\cdot\mathbf{q}_{\text{ref}} < 0$ 時に $-\mathbf{q}$ へ符号整合、$\log_2$ 前に `isfinite`・非負を必須検査し $\min(e_b(\Delta t), e_b(\Delta t/2)) > 10^{-12}$ 域で評価） |

## 3. `data_zone` × `phase_tag` × `scenario_mode` 対応表

| boundary | data_zone | phase_tag | scenario_mode | cloud_burst |
| --- | --- | --- | --- | --- |
| Phase 0（境界 0：`phase_0a`＝機械的ガードレール・CI 基盤整備、`phase_0b`＝境界 1 移行前の追補整備［通過は必須としない］；多層封じ込めハーネスの完全版は Stage 2） | `n/a`（本流データ未生成） | `phase_0` | `n/a` | 禁止（実行拒否） |
| 境界 1（Offline / Provisional） | `provisional` | `provisional` | `provisional` | 禁止（実行拒否） |
| 境界 2（Smoke Gate） | `smoke_only` | `smoke_checked` | `smoke_provisional` | 禁止（実行拒否） |
| 境界 3-a（Calibrated 確立） | `calibrated_fit` | `calibrated` | `calibrated` | 未解禁（Unlock 準備） |
| 境界 3-b（本探索） | `calibrated_fit` | `calibrated` | `calibrated` | Unlock 4/4 で解禁 |
| 境界 3-c（独立検証・対決） | `holdout_final` | `calibrated` | `calibrated` | 不要（実機・最終評価） |

## 4. 略号・略語

| abbreviation | meaning |
| --- | --- |
| `ADR` / `DAG` / `PR` | 設計判断の記録 / 循環のない依存関係の図 / プルリクエスト |
| `AF` / `AWB` / `EIS` | カメラの自動焦点 / 自動ホワイトバランス / 電子式手ぶれ補正 |
| `CI` | 文脈で 2 通り: 継続的インテグレーション（マージ前の自動検査）、または信頼区間（`95% CI` の形で使う） |
| `Fail Fast` / `Fail-Closed` | 異常を見つけた時点で処理を続けず止める / 判断できないときは許可せず拒否する側に倒す |
| `FMA` / `ULP` | 積和演算の一括丸め / 浮動小数点の最小刻み |
| `FP64` / `FP32` | 倍精度 / 単精度の浮動小数点 |
| `ICC(A,1)` | 級内相関係数（絶対一致型）。読み取りの再現性を表す |
| `ITT` / `Per-Protocol` | 途中で引退した個体の有効投射も含め、計測したすべての個体を使う解析（有効投射が 1 投もない個体は、数だけを報告する） / 引退せずに有効 3 投以上を終えた個体だけの解析 |
| `LHS` / `UQ` | ラテン超方格抽出（設計空間を偏りなく抜き出す方法） / 不確かさの定量化 |
| `LMM` / `MWU` | 線形混合効果モデル / Mann-Whitney U 検定 |
| `LOAO` | 定番 6 機体の設計を 1 つずつ除いて校正し、除いた設計で確かめる交差検証 |
| `MAE` / `RMSE` / `MAPE` / `sMAPE` | 平均絶対誤差 / 二乗平均平方根誤差 / 平均絶対パーセント誤差 / 対称型の平均絶対パーセント誤差 |
| `MCTS` / `QD` | モンテカルロ木探索 / 品質多様性探索 |
| `MDE` / `SESOI` | 検出できる最小の差 / 実用上意味のある最小の効果 |
| `MNAR` | 欠測が値そのものに左右される状態（長く飛んだ投射ほど欠ける、など） |
| `MVP` | 境界 3-a で満たすべき最小限の予測精度 |
| `OLS` / `RSS` / `SE` | 最小二乗法 / 二乗和の平方根による不確かさの合成 / 標準誤差 |
| `OOM` / `OOS` | メモリ不足 / 探索に使っていない標本での再評価 |
| `RH` / `SAR` | 相対湿度 / 画素の縦横比 |
| `SMD` / `SSR` | 標準化平均差 / 標本数の再推定（`Blinded SSR` は群を伏せたまま行う） |
| `SPDX` | ソフトウェアライセンスの標準識別子 |
| `TTL` | 自動で停止・破棄するまでの猶予時間 |
| `UNC` / `ADS` | Windows のネットワークパス / NTFS の代替データストリーム |
| `WAL` | 書き込みを先に別ファイルへ記録する SQLite の動作モード |
