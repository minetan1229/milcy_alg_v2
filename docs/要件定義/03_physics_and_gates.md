# 3. 物理モデリング・不変条件・フリーズ統治要件（`physics`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 用語・記号正本: [glossary.md](./glossary.md)

## 3.1 物理不変条件・数値検証ゲート（`REQ-PHY-001`）

### REQ-PHY-001

- **ipa_area**: `n/a`
- **why**: 物理バグ（特に v1 で誤差 96.5% を占めたピッチングモーメント符号・モーメント腕・付加質量欠落や AI 実装特有の単位/座標ミス）が最適化に悪用されるのを実機テスト前に機械的に遮断するため。
- **what**: **物理不変条件・3 段階数値検証ゲート（Gate A / Gate A+ / Gate B）** を規定する。
  - **剛体 6DoF 基礎定式**: 特異点のない姿勢表現（クォータニオン正規化維持）を用い、重心基準 6D 速度 $\boldsymbol{\nu} = [\mathbf{v}^T, \boldsymbol{\omega}^T]^T$・剛体質量行列 $\mathbf{M}_b \succ 0$（同一外形・均一坪量変更時のみ一様質量スケーリング適用、$\mathbf{M}_a$ は非スケーリング）・Kirchhoff 付加質量行列 $\mathbf{M}_a \succeq 0$ による全機械的エネルギー $E = \frac{1}{2}\boldsymbol{\nu}^T(\mathbf{M}_b + \mathbf{M}_a)\boldsymbol{\nu} + mgh_{\text{CG}}$（基準高度は床面 $Z_D = 0$・$h_{\text{CG}} = -Z_D \ge 0$ 固定、無重力検証時は運動エネルギーのみで評価）を満たすこと。
  - **二重計上禁止（方式 (b) 固定）**: 無空力 Gate A では全 $\mathbf{C}_a(\boldsymbol{\nu})\boldsymbol{\nu}$ を有効とする。有空力時は CG 基準の機体固定・全対称付加質量（$\dot{\mathbf{M}}_a = \mathbf{0}$、連成ブロック $\mathbf{M}_{a,12} = \mathbf{M}_{a,21}^T$ 保持）のもと、静的風洞データ $C_m(\alpha)$ に既包含のトルク側並進 Munk 項 $\mathbf{v}\times(\mathbf{M}_{a,11}\mathbf{v})$ のみを除外し、$\mathbf{M}_a\dot{\boldsymbol{\nu}}$・並進コリオリ項 $\boldsymbol{\omega}\times(\mathbf{M}_{a,11}\mathbf{v})$・$\boldsymbol{\omega}$ 連成コリオリ 3 項（力側 $\boldsymbol{\omega}\times(\mathbf{M}_{a,12}\boldsymbol{\omega})$・トルク側 $\boldsymbol{\omega}\times(\mathbf{M}_{a,21}\mathbf{v}) + \mathbf{v}\times(\mathbf{M}_{a,12}\boldsymbol{\omega})$）・回転ジャイロ項 $\boldsymbol{\omega}\times(\mathbf{M}_{a,22}\boldsymbol{\omega})$ は維持する。
  - **連成ブロック $\mathbf{M}_{a,12}$ 簡略化条件と非保存仕事監視**: 境界 1 暫定凍結時は $\mathbf{M}_{a,12}$ を保持したまま定番 6 機体に対するあり vs `0` の試行感度確認を 1 回必須実施し、簡略化採否の正式判定は境界 3-a で $\sigma_{t,\text{floor}}$（`CAL-001`）確定後に `REQ-PHY-004` (2)(3) の外部シナリオ JSON アブレーション（定番 6 機体＋LHS 多様サンプル群）で $\Delta T_{\max} < \sigma_{t,\text{floor}}$ かつ順位逆転なしを実証した場合のみ許容する。方式 (b) は非保存仕事率 $P_{\text{nc}} = +\boldsymbol{\omega}^T[\mathbf{v}\times(\mathbf{M}_{a,11}\mathbf{v})]$ を生じるため、厳密エネルギー保存検証は Gate A 無空力全 $\mathbf{C}_a$ 有効または $\mathbf{M}_a = \mathbf{0}$ 基準で行い、有空力 Gate B では無次元非保存仕事 $|\int P_{\text{nc}}\,dt|/E_0$（$E_0 > 0$ 前提）を数値誤差 $\Delta E_{\text{num}}/E_0$ と分離して別途有界監視する。
  - **(1a) Gate A 保存則（CI・単体、FP64・$\Delta t_{\text{step}} = 0.002\text{–}0.005\text{ s}$）**: 無空力時 $\lvert\Delta E\rvert/E_0 \le 10^{-6}$（$E_0 > 0$ 前提）、無重力無空力時の並進インパルス $\mathbf{P}_{\text{NED}} = \mathbf{R}\mathbf{p}$ および慣性系固定原点 $O$ まわり全角インパルス $\mathbf{L}_{O,\text{NED}} = \mathbf{R}\mathbf{h} + \mathbf{r}_{\text{CG}}^{\text{NED}} \times \mathbf{P}_{\text{NED}}$ の相対保存（$\mathbf{p}, \mathbf{h}$ は $\mathbf{M}_b + \mathbf{M}_a$ 基準、$\|\Delta \mathbf{P}_{\text{NED}}\|/\max(\|\mathbf{P}_{\text{NED},0}\|, 1) \le \epsilon_P$・$\|\Delta \mathbf{L}_{O,\text{NED}}\|/\max(\|\mathbf{L}_{O,\text{NED},0}\|, 1) \le \epsilon_L$；許容値 $\epsilon_P, \epsilon_L$ は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲；$\mathbf{M}_a = \mathbf{0}$ 剛体極限のみ CG まわり $\mathbf{R}\mathbf{h}$ 単独保存）を満たすこと。
  - **(1b) Gate A 収束次数**: $\Delta t_{\text{step}}/2$ 収束は 4 状態ブロック別相対 $L_\infty$ 誤差 $e_b(\Delta t) = \|x_b(\Delta t)-x_{b,\text{ref}}\|_\infty/\max(\|x_{b,\text{ref}}\|_\infty, 1)$（クォータニオンは $\mathbf{q}\cdot\mathbf{q}_{\text{ref}} < 0$ 時に $-\mathbf{q}$ へ符号整合）に対し `isfinite`・非負事前検査（違反即 FAIL）のうえ $\min(e_b(\Delta t), e_b(\Delta t/2)) > 10^{-12}$ 域で全ブロック $p_{\text{obs},b} = \log_2(e_b(\Delta t)/e_b(\Delta t/2)) = p_{\text{design}} \pm 0.2$（無重力無空力・重力あり無空力双方）を満たすこと。
  - **(1c) Gate A 行列性質・慣性テンソル**: $\mathbf{M}_a$ の対称性・半正定値性および坪量変更時非スケーリング、$\mathbf{M}_b$ と $(\mathbf{M}_b+\mathbf{M}_a)$ の正定値性、主慣性モーメント下限 $I_{\min} \ge \epsilon_{\min} I_{\max} > 0$ および三角不等式 $I_i + I_j \ge I_k - \epsilon_{\text{tol}} I_{\max}$（FP64 評価・薄体向け $\epsilon_{\text{tol}} \in [10^{-12}, 10^{-9}]$ のみ許容、**クランプ/射影補正禁止・違反時無条件 FAIL Fast**）、慣性乗積 $I_{xz} = -\int xz\,dm$（$\mathbf{I}_b$ の $(x,z),(z,x)$ へ $+I_{xz}$ 格納、航空標準 $+\int xz\,dm$ 混用禁止）を満たすこと。
  - **(1d) Gate A 散逸・安定微係数符号**: 有空力時の抗力仕事 $\mathbf{v}_{\text{rel}}^T\mathbf{F}_{\text{drag}} \le 0$（抗力＝$\mathbf{v}_{\text{rel}}$ 逆向き）・回転減衰仕事 $\boldsymbol{\omega}^T\mathbf{M}_{\text{damp}} \le 0$・横方向動的安定/減衰微係数の符号整合（$C_{lp} < 0, C_{nr} < 0, C_{n\beta} > 0, C_{l\beta} < 0$）、および単ステップ〜短時間での対称時ロール/ヨー残差 $\le 10^{-10}$ を満たすこと。
  - **(2a) Gate A+ 古典解析解 4 点（実機前必須・FP64）**: 円盤/楕円体の $\mathbf{M}_a$ 解析解一致、定常直線滑空平衡解（$\gamma$ 上向き正・降下角 $\gamma_{\text{desc}} = -\gamma > 0$ で $L = mg\cos\gamma_{\text{desc}} = mg\cos\gamma$, $D = mg\sin\gamma_{\text{desc}} = -mg\sin\gamma > 0$, CG まわり $M = 0$）、合成高揚抗比条件（$\mathbf{M}_a = \mathbf{0}$・$L/D \ge 20$・地上衝突なし・縦静安定十分・微小速度撹乱 $\lvert\Delta V/V_0\rvert \le 0.05$・2 周期以上）での Phugoid 周期 $T_{\text{ph}} \approx \sqrt{2}\pi V_0/g$ 相対誤差 $\le 5\%$、真空放物線・終端落下速度一致。
  - **(2b) Gate A+ 単一要素感度符号マトリクス（実機前必須・FP64）**: FRD 座標系・小迎え角（$C_{L\alpha} > 0, \beta = 0, \Delta z_{\text{CG}} = 0$）で $\Delta x_{\text{CG}} > 0 \Rightarrow \Delta C_{m\alpha} < 0$ 一致、および左右翼の上反角／エレボン舵角差 $\Delta\delta = \delta_L - \delta_R$ に対するロール応答符号一致（ヨー応答は誘導抗力モデル依存性を明記して照合、ピッチは 2 次効果として注記）。
  - **(2c) Gate A+ 独立リファレンス検算（実機前必須・FP64）**: 同一空力ポーラー・$\mathbf{M}_a$ 数値定義のみ共有し、6DoF 本体ソース・会話履歴を遮断した別セッションで Pure Python（FP64）＋別手法積分器により独立実装した縦 2D 剛体 3DoF 運動方程式（共通コード import 禁止）との定常滑空角・沈下率・ピッチ振動一致。
  - **(3) Gate B（探索時 FP32・$\Delta t_{\text{step}} = 0.005\text{–}0.01\text{ s}$）**: NaN/Inf・軌道異常時の $\Delta t_{\text{step}}/2$ 再実行乖離・無風受動滑空での初期基準エネルギー超過 $\Delta E_{\text{pos}} = \max_t(E(t)-E_0)/E_0 \le 10^{-3}$（$E_0 > 0$ 前提、FP64 時 $10^{-4}$）および方式 (b) 無次元非保存仕事 $|\int P_{\text{nc}}\,dt|/E_0$ 上限超過を分離監視して自動棄却する（不変仕様部 `physics_invariants.json` は基本設計時に先行凍結、経験閾値部 `gate_tuning_provisional.json` は境界 1 実測確定後に凍結）。代表 3〜6 機体および数値境界（失速近傍・高角速度・低速長時間）で FP64 対比の滞空時間誤差上限・順位相関下限（`REQ-RES-005` 整合、具体値は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲）を満たすこと。
- **how_verify**: Test: Gate A（4 状態ブロック別 $e_b(\Delta t)$［クォータニオン符号整合含む］・無重力無空力 $\mathbf{P}_{\text{NED}}, \mathbf{L}_{O,\text{NED}}$ 保存・慣性テンソル無条件 FAIL Fast・$I_{xz}$ および横静安定/減衰微係数符号整合・`isfinite`/非負事前チェック含む）・Gate A+・Gate B（$|\int P_{\text{nc}}\,dt|/E_0$ 分離監視含む）の全自動テスト 100% 合格、独立 2D 剛体 3DoF 検算レポート、および FP64/FP32 パリティ比較ログで確認する。
- **updated_at**: `2026-12-31T16:30:00Z`

## 3.2 物理現象境界・感度分析・フリーズ統治（`REQ-PHY-002`〜`005`）

### REQ-PHY-002

- **ipa_area**: `n/a`
- **why**: Stage 1 に必要な物理現象（低 Re 薄板空力・スプリングバック・MD/CD 異方性・大気条件・地面効果要否）を最小実装で漏れなく検証し、過剰モデル化を防ぐため。
- **what**: **Stage 1 物理現象の IN / OUT 境界** を規定する。
  - **大気条件**: 基準大気は室温 $T_{\text{air}} = 25^\circ\text{C}$・大気圧 $P$ 明記（標準 `1013.25 hPa` または実測 $P$）から、乾燥空気密度正本（$R_d = 287.058\text{ J/(kg}\cdot\text{K)}$、湿潤空気は比較切替明示）および Sutherland 粘度式 $\mu(T_{\text{air}})$（$T_{\text{ref}} = 273.15\text{ K}$, $\mu_{\text{ref}} = 1.716\times 10^{-5}\text{ Pa}\cdot\text{s}$, $S = 110.4\text{ K}$；絶対温度 `[K]` 代入、例 $25^\circ\text{C} = 298.15\text{ K}$）により $\rho, \nu_{\text{air}}$ を算出する。紙物性へ影響する相対湿度（RH）は実験記録・管理対象に含める。
  - **IN 対象 (1)〜(3)**: (1) 付加質量、(2) 低 Re 準定常剥離・前縁渦・失速（$Re \sim 10^4\text{–}10^5$・低 AR/高後退角適合の既存風洞薄板 $C_L/C_D/C_m$ 固定参照データセットへの回帰検証＋全迎え角域 $\alpha \in [-\pi, \pi]$ 連続性および $V \to 0$ 有界性）、(3) スプリングバック平均開き角オフセット（対称成分）＋左右非対称折り誤差（個体差 $\sigma_{\text{asym}}$；外部設定・`CAL-001` 同梱）。
  - **IN 対象 (4) MD/CD 2 軸静的剛性スクリーニング**: 片持ち梁 1 回実測 $E_{\text{MD}}, E_{\text{CD}}$ を用い、定常滑空たわみは圧力統一荷重 $p_{\text{trim}} = q_{\text{trim}} C_{N,\text{trim}}$ または $n\,mg/S$（$n \in [1, 2]$）で評価しつつ射出時 $V_{\max}$ の軽量座屈/折損ガードを併設する。多層部の有効断面二次モーメント $I_{\text{eff}}$ は **境界 3-a で代表折り返し試験片（2 層・4 層、各 $n \ge 3$ の中央値・ばらつき）を片持ち梁実測して有界補間経験係数を校正** し、8〜12 層等への外挿時は $\sum I_i \le I_{\text{eff}} \le I_{\text{bonded}}$ にクランプ、6 層超への外挿時は無接着下界側の保守的適用または外挿不確かさ注記を付す（全層数網羅実測は Non-Goal；具体算定式および許容たわみ比 $\delta_{\text{tip}}/L_{\text{wing}}$ は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲）。
  - **OUT 対象と地面効果昇格分岐**: 非線形空力弾性、非定常ポストストール渦放出、風外乱、湿度疲労個別モデル化、および地面効果を OUT とする。ただし地面効果は境界 3-a で既定 6DoF を 1 回オフライン感度実行し、$h/b \le 1.0$ での **$C_{Di}$ 低減・$\Delta C_L$ 増加・$\Delta C_m$ の 3 成分** 文献レンジによる $\Delta T_{\max} < \sigma_{t,\text{floor}}$ かつ順位逆転なしを確認して OUT 確定する。未達時は鏡像法ベースの簡易地面効果モデルを IN 昇格し、`REQ-PHY-005` に従う新版数発行・`cal_set_hash` 更新（暗黙インプレース変更禁止）を行う。
- **how_verify**: Analysis / Inspection: 低 Re 固定参照ポーラー回帰レポート・全迎え角連続性テスト・片持ち梁 2 軸剛性（圧力統一荷重・射出座屈ガード・2 層/4 層代表試験片 $n \ge 3$ の $I_{\text{eff}}$ 実測校正および上下界クランプ）テスト・地面効果 3 成分オフライン感度レポートおよび昇格分岐判定記録で確認する。
- **updated_at**: `2026-12-31T16:30:00Z`

### REQ-PHY-003

- **ipa_area**: `migration`
- **why**: Stage 1 から Stage 2（全力上投げ・空力弾性・動的座屈・風）へ移行する際、データ形式や評価インターフェースの全面作り直しを防ぐため。
- **what**: **Stage 2 への拡張境界契約** として、Stage 1 時点から (1) 投射条件・大気条件の外部シナリオ入力化、(2) 材料特性・折り目剛性・動的座屈／フラッター限界指標を追加できるバージョン付きメタデータ拡張枠、(3) 全評価結果への適用範囲タグ（剛体仮定・最大動圧 $q_{\text{dyn,max}}$・失速マージン）付与を必須とする。Stage 2 の URANS 裏付け対象には上昇頂点の姿勢反転フェーズを含め、信頼参照データが必要となる横 3DoF 固有値一致および動的安定微係数のフル検証は Stage 2 拡張検証へ位置づける。
- **how_verify**: Test: スキーマバリデーション合格および Stage 2 拡張フィールド付きダミーシナリオの読込互換テスト 100% 合格で確認する。
- **updated_at**: `2026-12-31T13:00:00Z`

### REQ-PHY-004

- **ipa_area**: `operations`
- **why**: 連続パラメータの分散寄与と離散物理項の系統バイアスを混同せず、出力空間の実測限界未満の過剰精緻化を強制停止するため。
- **what**: **連続パラメータ感度分析と離散物理項アブレーションの分離・打ち切り基準** を規定する。定番 6 機体＋設計空間 LHS 多様サンプル群を対象に（境界 1 では `provisional` 仮設定で試行確認、境界 3-a 実測確定後に正式判定）以下を実施する。
  - **(1) 連続パラメータ固定化**: Morris 法で上位 6〜8 軸へスクリーニング後に Sobol 全効果指数 $S_{T_i}$ を算出し、全評価機体の最大値 $\max_j S_{T_i}^{(j)} < 0.05$ のパラメータを公称値固定とする。
  - **(2) 離散物理項の採否**: 外部シナリオ JSON（3〜5 ケース）による独立アブレーションで各物理項 ON/OFF の最大バイアス $\Delta T_{\max}$・$\Delta\text{MAE}$・$\Delta\rho$・順位逆転有無を検証する。
  - **(3) 打ち切り基準**: 比較尺度を出力空間の実測ノイズフロア $\sigma_{t,\text{floor}}$ `[s]`（`CAL-001`）に一本化し、$\Delta T_{\max} < \sigma_{t,\text{floor}}$ かつ順位逆転なしの近似誤差はモデル化しない。
  - **(4) 計算内探索アブレーションと簡易製造公差 UQ**: 計算内探索構成のアブレーション（多様性アーカイブ・主要探索演算子 ON/OFF）を必須実施する。製造公差 UQ は `CAL-001` 実測摂動幅に基づく簡易感度表（$\pm 1\sigma / \pm 2\sigma$）＋上位 2 変数同時コーナーケース確認（`REQ-DOM-006` と整合する $\pm 2\sigma$ または $\pm 3\sigma$ の 4 頂点明示）とし、未評価の変数間相関誤差は論文 Limitation へ明記する。
- **how_verify**: Analysis: Morris→Sobol 感度レポート（$\max_j S_{T_i}^{(j)}$ 表）、離散物理項アブレーション比較表（$\Delta T_{\max} < \sigma_{t,\text{floor}}$・順位逆転 0 件）、計算内探索アブレーション比較表、および簡易製造公差感度表（$\pm 1\sigma/\pm 2\sigma$）＋上位 2 変数 4 頂点コーナーケース結果で確認する。
- **updated_at**: `2026-12-31T16:30:00Z`

### REQ-PHY-005

- **ipa_area**: `operations`
- **why**: 探索途中の恣意的なモデル改変と境界 3-a/3-b 間の凍結矛盾を防ぎつつ、小標本での自由度未定義・両分散ゼロ除算・偽再オープンを排除するため。
- **what**: **2 段階物理カーネルフリーズと再オープン条件** を規定する。
  - **(1) 暫定構造凍結（境界 1 完了時）**: `REQ-PHY-001`（Gate A・Gate A+ 100%）合格をもって物理カーネルの構造・数式インターフェースを暫定凍結する。
  - **(2a) ベースライン凍結（境界 3-a 完了時）**: `REQ-SCP-001`（定番 6 機体 MVP ゲート）通過および `CAL-001`, `CAL-003` 確定をもって Stage 1 物理カーネル＋校正定数セット（`physics_version`, `cal_set_hash`）をベースライン凍結する（`CAL-002` は境界 3-b 開始前に確定）。
  - **(2b) 過学習防止（$k_{\text{fit}} \le 2$）**: 直接実測値（自由度 0）と逆推定パラメータを分離し、高抗力機 #6 過学習（3 パラメータ時 $h_{66} = 0.940\text{–}0.999$）を防ぐため **切片込み逆推定の総自由パラメータ数を $k_{\text{fit}} \le 2$** に制限する。
  - **(2c) 6-fold LOAO とレバレッジ診断**: **fold 内閉鎖（各 fold で全逆推定パラメータ・前処理をゼロから再適合するリーク禁止）の 6-fold LOAO 交差検証** を必須実施し、通常機 #1–#5（内挿）と高抗力機 #6（外挿）の誤差分離報告、各機体レバレッジ $h_{ii}$（線形回帰時は計画行列 $\mathbf{X}$、非線形校正時は最適点ヤコビアン $\mathbf{J}$ による $\mathbf{H} = \mathbf{W}^{1/2}\mathbf{J}(\mathbf{J}^T\mathbf{W}\mathbf{J})^{-1}\mathbf{J}^T\mathbf{W}^{1/2}$ 対角成分；重み $\mathbf{W}$ 有無明記、各 fold でフルランク・条件数上限検査、悪条件 fold へ不安定フラグ付与）、および #6 有無による係数感度を必須併記する。
  - **(3) 再オープン判定の標本要件（2 段設計）**: $N = 2$（$df = 1$）の検出力崩壊を避けるため、正式再オープン判定には **各群 $N_{\text{specimen}} \ge 5$（事前固定標本数・任意停止禁止；$N = 2\text{–}4$ の結果を見て標本を継ぎ足すピーキング拡張を禁止し独立標本集合を使用）** を必須とし、$N_{\text{specimen}} = 2\text{–}4$ は **`exploratory_insufficient_n`**（非意思決定・参考記録のみ）へ隔離する。
  - **(3a) 再オープン許可条件 — 系統的順位逆転**: 正式判定（$N_{\text{specimen}} \ge 5$）で 2 順位以上の逆転かつ当該逆転ペアの実機代表値間で Holm-Bonferroni 補正後 MWU または Welch $t$ 検定 $p < 0.05$、または連続 2 ラン以上で $\rho$ が `0.15` 超低下した場合。
  - **(3b) 再オープン許可条件 — 小標本 $t$ 検定**: 合成標準誤差 $\text{SE}_{\text{total}} = \sqrt{\text{SE}_{\text{sim}}^2 + \text{SE}_{\text{real}}^2}$ と Welch-Satterthwaite 近似自由度 $\nu_{\text{eff}}$ による両側小標本 $t$ 検定（$H_0: \mu_{T,\text{sim}} = \mu_{T,\text{real}}$、$t = (\bar{T}_{\text{sim}} - \bar{T}_{\text{real}}) / \text{SE}_{\text{total}}$、Holm-Bonferroni 補正後 $p < 0.05$、ファミリー $m$＝当該評価バッチ内の全比較機体数×比較指標数）を満たす場合。
  - **(3c) 自由度 $\nu_{\text{eff}}$ 正規化と併記統計量**: 両分散ゼロ時はゼロ割せず判定除外・記録、片側分散ゼロ時は非ゼロ側自由度 $\nu_{\text{nonzero}}$ を適用する。両側非ゼロ時は $s_{\max} = \max(\text{SE}_{\text{sim}}, \text{SE}_{\text{real}})$ で正規化した $r_i = \text{SE}_i / s_{\max},\ u_i = r_i^2$ により $\nu_{\text{eff}} = (u_{\text{sim}} + u_{\text{real}})^2 / (u_{\text{sim}}^2/\nu_{\text{sim}} + u_{\text{real}}^2/\nu_{\text{real}})$ を算出し、`isfinite(ν_eff)` ガード（非有限時は除外・記録）のうえ `max(1, floor(ν_eff))` 規約へ固定する。非有意は物理同等性の証明ではないため、95% CI・$s_{\text{real}}$ 基準効果量（Glass's $\Delta$ 相当、$s_{\text{real}} > 0$ 時）・参考 Hedges' $g$（分母定義明記）・効果量 `[s]`・検出力 80% 基準 MDE を必須併記する。
  - **(4) 改訂時の隔離と $\text{SE}$ 定義**: 改訂時は **新版数発行＋`cal_set_hash` 更新＋旧チェックポイント引き継ぎ禁止（アーカイブ隔離）** とする。$\text{SE}_{\text{sim}}$ は独立スクランブル RQMC レプリケート数 $R \ge 8$（$\nu_{\text{sim}} = R - 1 \ge 7$）間の標本標準誤差のみ、$\text{SE}_{\text{real}}$ は正式再オープン判定では $N_{\text{specimen}} \ge 5$ の機体単位標準誤差（`CAL-003`）と一意定義する。
- **how_verify**: Inspection / Analysis: 2 段階凍結バージョンタグ・`cal_set_hash`・6 機体校正（$k_{\text{fit}} \le 2$・6-fold LOAO 誤差分離・ヤコビアンレバレッジ $h_{ii}$・条件数検査）・RQMC $R \ge 8$・正式判定 $N_{\text{specimen}} \ge 5$（$N = 2\text{–}4$ 隔離・ピーキング拡張／任意停止禁止）・順位逆転ペア補正検定および Welch-Satterthwaite 自由度（スケール不変正規化・`isfinite(ν_eff)` ガード・`max(1, floor(ν_eff))`・片側/両側分散ゼロ分岐含む）・95% CI/$s_{\text{real}}$ 基準効果量/参考 Hedges' $g$/MDE・再オープン監査ログで確認する。
- **updated_at**: `2026-12-31T16:30:00Z`
