# 3. 物理モデリング・不変条件・フリーズ統治要件（`physics`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 用語・記号正本: [glossary.md](./glossary.md)


## 全体構成図（視覚ガイド）

本節の図は全体把握のための非規範視覚ガイドであり、条件・数値の単一正本は各 `REQ-PHY-*` 本文とする。

### 図 1: 3 段階数値検証ゲート（Gate A → Gate A+ → Gate B）とモデル境界（`REQ-PHY-001`〜`003`）

```mermaid
flowchart LR
  IN["REQ-PHY-002: 低Re薄板空力・付加質量方式(b)・2軸片持ち梁剛性 (2-Way FSI除外)"] --> GA["Gate A (CI / FP64): 保存則・収束次数・慣性Fail Fast・対称残差"]
  GA --> GAP["Gate A+ (実機前必須 / FP64): 古典解析解4点・感度符号・独立2D 3DoF検算"]
  GAP --> GB["Gate B (探索時 / FP32): NaN/Inf・数値エネルギー超過・非保存仕事有界監視・FP64パリティ"]
  GB --> S2["REQ-PHY-003: Stage 2 拡張メタデータ枠 (q_dyn,max / mu_aero / k_max)"]
```

### 図 2: 感度分析・離散アブレーション・2 段階フリーズ統治（`REQ-PHY-004`, `REQ-PHY-005`）

```mermaid
flowchart TD
  SA["REQ-PHY-004: Morris法スクリーニング -> Sobol S_Ti (<0.05固定化)"] --> CUT["打ち切り基準: 出力ノイズフロア sigma_t,floor (CAL-001)"]
  ABL["外部シナリオJSON 離散物理項アブレーション"] --> CUT
  CUT --> FRZ1["REQ-PHY-005 Phase(1): 境界1 暫定構造凍結"]
  FRZ1 --> FRZ2["REQ-PHY-005 Phase(2): 境界3-a 実測校正 (k_fit<=2, 6-fold LOAO) -> cal_set_hash確定"]
  FRZ2 --> REOPEN{"正式再オープン判定 (N_specimen>=5 & R>=8 Welch-Satterthwaite)"}
  REOPEN -- "有意乖離あり" --> NEWV["新版数発行 + cal_set_hash更新 (暗黙変更禁止)"]
  REOPEN -- "乖離なし" --> KEEP["現行凍結モデル維持"]
```

### REQ-PHY-001

- **ipa_area**: `n/a`
- **why**: 物理バグ（特に v1 で誤差 96.5% を占めたピッチングモーメント符号・モーメント腕・付加質量欠落や AI 実装特有の単位/座標ミス）が最適化に悪用されるのを実機テスト前に機械的に遮断するため。
- **what**: **物理不変条件・3 段階数値検証ゲート（Gate A / Gate A+ / Gate B）** を規定する。剛体 6DoF は特異点のない姿勢表現（Hamilton 規約スカラー先行単位クォータニオン $\mathbf{q} = [q_w, q_x, q_y, q_z]^T$（$\|\mathbf{q}\|_2 = 1$、変換方向 $\mathbf{R}_{\text{FRD}\to\text{NED}}(\mathbf{q})$、運動学 $\dot{\mathbf{q}} = \frac{1}{2}\mathbf{q} \otimes [0, \boldsymbol{\omega}_{\text{FRD}}^T]^T$、二重被覆 $\mathbf{q} \equiv -\mathbf{q}$、ピッチ角速度 $q$・動圧 $q_{\text{dyn}}$ と記号分離、正規化維持；正本規約は [glossary.md](./glossary.md)））を用い、重心基準の 6D 速度ベクトル $\boldsymbol{\nu} = [\mathbf{v}^T, \boldsymbol{\omega}^T]^T$・剛体質量行列 $\mathbf{M}_b \succ 0$（同一外形・均一坪量変更時のみ一様質量スケーリング適用、$\mathbf{M}_a$ は非スケーリング）・Kirchhoff 付加質量行列 $\mathbf{M}_a \succeq 0$ による全機械的エネルギー $E = \frac{1}{2}\boldsymbol{\nu}^T(\mathbf{M}_b + \mathbf{M}_a)\boldsymbol{\nu} + mgh_{\text{CG}}$（基準高度は床面 $Z_D = 0$・$h_{\text{CG}} = -Z_D \ge 0$ に固定し、無重力検証時は位置エネルギー項を除外して運動エネルギーのみで評価）に対し以下を満たすこと。
  - **二重計上禁止（方式 (b) 固定）**: 無空力 Gate A では全 $\mathbf{C}_a(\boldsymbol{\nu})\boldsymbol{\nu}$ を有効とする。有空力時は CG 基準の機体固定・全対称付加質量（$\dot{\mathbf{M}}_a = \mathbf{0}$、連成ブロック $\mathbf{M}_{a,12} = \mathbf{M}_{a,21}^T$ を保持）のもと、静的風洞データ $C_m(\alpha)$ に既に含まれるトルク側の並進 Munk 項 $\mathbf{v}\times(\mathbf{M}_{a,11}\mathbf{v})$ のみを除外し、$\mathbf{M}_a\dot{\boldsymbol{\nu}}$・並進コリオリ項 $\boldsymbol{\omega}\times(\mathbf{M}_{a,11}\mathbf{v})$・$\boldsymbol{\omega}$ 連成コリオリ 3 項（力側 $\boldsymbol{\omega}\times(\mathbf{M}_{a,12}\boldsymbol{\omega})$・トルク側 $\boldsymbol{\omega}\times(\mathbf{M}_{a,21}\mathbf{v}) + \mathbf{v}\times(\mathbf{M}_{a,12}\boldsymbol{\omega})$）・回転ジャイロ項 $\boldsymbol{\omega}\times(\mathbf{M}_{a,22}\boldsymbol{\omega})$ は維持する（境界 1 の暫定凍結時点では $\mathbf{M}_{a,12}$（$= \mathbf{M}_{a,21}^T$）を保持したまま定番 6 機体に対するあり vs `0` の試行感度確認を 1 回必須実施し、簡略化採否の正式判定は境界 3-a で $\sigma_{t,\text{floor}}$（`CAL-001`）を確定後に `REQ-PHY-004` (2)(3) の外部シナリオ JSON アブレーション（定番 6 機体＋LHS 多様サンプル群）で $\Delta T_{\max} < \sigma_{t,\text{floor}}$ かつ順位逆転なしを実証した場合のみ許容）（方式 (b) は $\mathbf{C}_a$ の反対称性を崩し非保存仕事率 $P_{\text{nc}} = +\boldsymbol{\omega}^T[\mathbf{v}\times(\mathbf{M}_{a,11}\mathbf{v})]$ を生じるため、厳密なエネルギー保存検証は Gate A の無空力全 $\mathbf{C}_a$ 有効条件または $\mathbf{M}_a = \mathbf{0}$ 基準で行い、有空力 Gate B では無次元非保存仕事 $|\int P_{\text{nc}}\,dt|/E_0$（$E_0 > 0$ 前提）を数値誤差 $\Delta E_{\text{num}}/E_0$ と分離して別途有界監視し、物理的 Munk 発散を黙殺しない）。
  - **(1) Gate A（CI・単体、FP64・$\Delta t_{\text{step}} = 0.002\text{–}0.005\text{ s}$）**: 無空力時 $\lvert\Delta E\rvert/E_0 \le 10^{-6}$（$E_0 > 0$ 前提）、無重力無空力時の並進インパルス $\mathbf{P}_{\text{NED}} = \mathbf{R}\mathbf{p}$ および慣性系固定原点 $O$ まわりの全角インパルス $\mathbf{L}_{O,\text{NED}} = \mathbf{R}\mathbf{h} + \mathbf{r}_{\text{CG}}^{\text{NED}} \times \mathbf{P}_{\text{NED}}$ の相対保存検査（FP64 評価；$\mathbf{p}, \mathbf{h}$ は剛体＋付加質量 $\mathbf{M}_b + \mathbf{M}_a$ 基準、$\|\Delta \mathbf{P}_{\text{NED}}\|/\max(\|\mathbf{P}_{\text{NED},0}\|, 1) \le \epsilon_P$・$\|\Delta \mathbf{L}_{O,\text{NED}}\|/\max(\|\mathbf{L}_{O,\text{NED},0}\|, 1) \le \epsilon_L$［許容値 $\epsilon_P, \epsilon_L$ の具体値は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲］；$\mathbf{M}_a = \mathbf{0}$ の剛体極限のみ CG まわり角運動量 $\mathbf{R}\mathbf{h}$ 単独保存）、および $\Delta t_{\text{step}}/2$ 収束（並進位置・並進速度・姿勢・角速度の 4 状態ブロック別に正規化した成分別相対 $L_\infty$ 誤差 $e_b(\Delta t) = \|x_b(\Delta t)-x_{b,\text{ref}}\|_\infty/\max(\|x_{b,\text{ref}}\|_\infty, 1)$［姿勢クォータニオンは二重被覆のため $\mathbf{q}\cdot\mathbf{q}_{\text{ref}} < 0$ 時に $-\mathbf{q}$ へ符号整合して評価］に対し $\log_2$ 算出前に `isfinite(e_b(Δt)) && isfinite(e_b(Δt/2)) && e_b(Δt) >= 0 && e_b(Δt/2) >= 0` を必須検査（非有限・負値は即 FAIL）したうえで、誤差下限ガード $\min(e_b(\Delta t), e_b(\Delta t/2)) > 10^{-12}$ 域で全ブロックの観測収束次数 $p_{\text{obs},b} = \log_2(e_b(\Delta t)/e_b(\Delta t/2)) = p_{\text{design}} \pm 0.2$；無重力無空力［Munk/コリオリ・$\mathbf{P}_{\text{NED}}$ および $\mathbf{L}_{O,\text{NED}}$ 保存］・重力あり無空力［回転行列整合］）、$\mathbf{M}_a$ の対称性・半正定値性および同一外形・坪量変更時の $\mathbf{M}_a$ 非スケーリング、有空力時の抗力仕事 $\mathbf{v}_{\text{rel}}^T\mathbf{F}_{\text{drag}} \le 0$・回転減衰仕事 $\boldsymbol{\omega}^T\mathbf{M}_{\text{damp}} \le 0$（散逸成分単体検証）および横方向動的安定・減衰微係数の符号整合（$C_{lp} < 0, C_{nr} < 0, C_{n\beta} > 0, C_{l\beta} < 0$；慣性乗積は行列成分定義 $I_{xz} = -\int xz\,dm$［$\mathbf{I}_b$ の $(x,z),(z,x)$ 成分を $+I_{xz}$ として格納、航空標準 $+\int xz\,dm$ との混用禁止］に固定保持）、抗力＝相対対気速度 $\mathbf{v}_{\text{rel}}$ 逆向き、$\mathbf{M}_b$ と $(\mathbf{M}_b+\mathbf{M}_a)$ の正定値性・主慣性モーメントの正定値下限 $I_{\min} \ge \epsilon_{\min} I_{\max} > 0$（$\epsilon_{\min}$ の具体値は未確定のため [handoff_basic_design.md](./handoff_basic_design.md) へ委譲；決定条件：薄板機体の最小主慣性比および FP64 数値条件数評価に基づき `physics_invariants.json` へ凍結、担当：物理検証担当［Track P］、期限：境界 1 暫定構造凍結前）および三角不等式 $I_i + I_j \ge I_k - \epsilon_{\text{tol}} I_{\max}$（FP64 評価・薄体向け $\epsilon_{\text{tol}} \in [10^{-12}, 10^{-9}]$ のみ許容、**クランプ/射影による補正を禁止し違反時は無条件 FAIL Fast**）、単ステップ〜短時間での対称時ロール/ヨー残差 $\le 10^{-10}$。
  - **(2a) Gate A+ 古典解析解 4 点（実機前必須・FP64）**: 円盤/楕円体形状入力時の $\mathbf{M}_a$ 解析解一致、定常直線滑空平衡解（飛行経路仰角 $\gamma$ は上向き正、降下角 $\gamma_{\text{desc}} = -\gamma > 0$ で $L = mg\cos\gamma_{\text{desc}} = mg\cos\gamma$, $D = mg\sin\gamma_{\text{desc}} = -mg\sin\gamma > 0$、CG まわり $M = 0$）、合成高揚抗比条件（$\mathbf{M}_a = \mathbf{0}$・$L/D \ge 20$・地上衝突なし・縦静安定十分・微小速度撹乱 $\lvert\Delta V/V_0\rvert \le 0.05$・2 周期以上；探索時の `REQ-OPS-003` 自動棄却対象外となる専用合成プロファイル）での Phugoid 周期 $T_{\text{ph}} \approx \sqrt{2}\pi V_0/g$ との相対誤差 $\le 5\%$、真空放物線・終端落下速度一致（Phugoid 周期以外の 3 点における FP64 定量許容誤差の具体値は未確定のため [handoff_basic_design.md](./handoff_basic_design.md) へ委譲；決定条件：基本設計時の積分器・形状離散化精度に基づき `physics_invariants.json` へ凍結、担当：物理検証担当［Track P］、期限：境界 1 暫定構造凍結前）。
  - **(2b) Gate A+ 単一要素感度符号マトリクス（実機前必須・FP64）**: FRD 座標系・試験条件（小迎え角・$C_{L\alpha} > 0, \beta = 0, \Delta z_{\text{CG}} = 0$、glossary.md 整合）で $\Delta x_{\text{CG}} > 0 \Rightarrow \Delta C_{m\alpha} < 0$ 一致、および左右翼の上反角／エレボン舵角の符号付き差 $\Delta\delta = \delta_L - \delta_R$ に対するロール応答符号一致（ヨー応答符号は誘導抗力モデル依存性を明記して照合、ピッチは 2 次効果として注記）。
  - **(2c) Gate A+ 独立リファレンス検算（実機前必須・FP64）**: 同一空力ポーラー・$\mathbf{M}_a$ 数値定義のみを共有し、6DoF 本体ソース・会話履歴を遮断した別セッションで Pure Python（FP64）＋別手法積分器により独立実装した縦 2D 剛体 3DoF 運動方程式（共通コード import 禁止）との定常滑空角・沈下率・ピッチ振動一致（3 指標の比較量定義および FP64 定量許容誤差の具体値は未確定のため [handoff_basic_design.md](./handoff_basic_design.md) へ委譲；決定条件：基本設計時の独立 2D 3DoF 積分器選定・基準機検証に基づき `physics_invariants.json` へ凍結、担当：物理検証担当［Track P］、期限：境界 1 暫定構造凍結前）。
  - **(3) Gate B（探索時 FP32・$\Delta t_{\text{step}} = 0.005\text{–}0.01\text{ s}$）**: NaN/Inf・軌道異常時の $\Delta t_{\text{step}}/2$ 再実行乖離・無風受動滑空条件での方式 (b) 非保存仕事 $W_{\text{nc}}(t) = \int_0^t P_{\text{nc}}\,d\tau$ 補正後の数値エネルギー超過 $\Delta E_{\text{pos,num}} = \max_t(E(t) - W_{\text{nc}}(t) - E_0)/E_0 \le 10^{-3}$（$E_0 > 0$ 前提、FP64 時 $10^{-4}$）および無次元非保存仕事 $|\int P_{\text{nc}}\,dt|/E_0$ の上限超過（上限値は未確定のため [handoff_basic_design.md](./handoff_basic_design.md) へ委譲；決定条件：境界 1 の定番 6 機体・代表軌道ベンチマーク実測に基づき物理的 Munk 発散を検知可能な経験閾値として確定し `gate_tuning_provisional.json` へ凍結、担当：物理検証担当［Track P］、期限：境界 1 出口前）を分離監視して自動棄却し（不変仕様部 `physics_invariants.json` は基本設計時に先行凍結、経験閾値部 `gate_tuning_provisional.json` は境界 1 実測確定後に凍結）、代表 3〜6 機体および数値境界（失速近傍・高角速度・低速長時間）で FP64 対比の滞空時間誤差上限・順位相関下限（`REQ-RES-005` 整合、具体値は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲）を満たすこと。
- **how_verify**: Test: Gate A（4 状態ブロック別相対 $L_\infty$ 誤差 $e_b(\Delta t)$［クォータニオン符号整合含む］・無重力無空力 $\mathbf{P}_{\text{NED}}, \mathbf{L}_{O,\text{NED}}$ 保存・慣性テンソル無条件 FAIL Fast・$I_{xz}$ および横静安定／減衰微係数［$C_{lp}, C_{nr}, C_{n\beta}, C_{l\beta}$］符号整合・`isfinite`/非負事前チェック含む）・Gate A+・Gate B（$\Delta E_{\text{pos,num}}$・$|\int P_{\text{nc}}\,dt|/E_0$ 分離監視含む）の全自動テスト 100% 合格、独立 2D 剛体 3DoF 検算レポート、および FP64/FP32 パリティ比較ログで確認する。
- **updated_at**: `2027-01-01T12:43:00Z`

### REQ-PHY-002

- **ipa_area**: `n/a`
- **why**: Stage 1 に必要な物理現象（低 Re 薄板空力・スプリングバック・MD/CD 異方性・大気条件・地面効果要否）を最小実装で漏れなく検証し、過剰モデル化を防ぐため。
- **what**: **Stage 1 物理現象の IN / OUT 境界** を規定する。
  - **大気条件**: シミュレータ基準大気は室温 $T_{\text{air}} = 25^\circ\text{C}$・大気圧 $P$ 明記（標準 `1013.25 hPa` または実測 $P$）から、乾燥空気密度正本（$R_d = 287.058\text{ J/(kg}\cdot\text{K)}$、湿潤空気は比較切替を明示）および Sutherland 粘度式 $\mu(T_{\text{air}})$（$T_{\text{ref}} = 273.15\text{ K}$, $\mu_{\text{ref}} = 1.716\times 10^{-5}\text{ Pa}\cdot\text{s}$, $S = 110.4\text{ K}$；いずれも $T_{\text{air}}$ は絶対温度 `[K]`、例：$25^\circ\text{C} = 298.15\text{ K}$ で代入）により $\rho, \nu_{\text{air}}$ を算出する。紙物性へ影響する相対湿度（RH）は実験記録・管理対象に含める。
  - **IN 対象**: (1) 付加質量、(2) 低 Re 準定常剥離・前縁渦・失速（紙飛行機実飛行帯 $Re \sim 10^4\text{–}10^5$・低 AR/高後退角に適合する既存風洞データの薄板 $C_L/C_D/C_m$ 固定参照データセットに対する回帰検証［参照データセットの選定・凍結仕様および回帰検証の誤差指標・定量合格基準は未確定のため [handoff_basic_design.md](./handoff_basic_design.md) へ委譲；決定条件：文献調査による適合風洞データ選定と基本設計時のポーラーモデル検証に基づき凍結、担当：物理検証担当［Track P］、期限：境界 1 暫定構造凍結前］＋全迎え角域 $\alpha \in [-\pi, \pi]$ 連続性および $V \to 0$ 有界性；なお滑空末期・翼端の局所低 $Re$（$\sim 3\times 10^3$）・多層折り目段差（$0.8\text{–}1.2\text{ mm}$ 級）による遷移/寄生抗力および 3D 渦効果の簡略化は Stage 1 の近似限界として検証誤差へ明示計上する）、(3) スプリングバックの平均開き角オフセット（対称成分）＋左右非対称折り誤差（個体差 $\sigma_{\text{asym}}$）（外部設定・`CAL-001` へ同梱）、(4) MD/CD 2 軸静的剛性下限スクリーニング（片持ち梁 1 回実測 $E_{\text{MD}}, E_{\text{CD}}$ を用い、定常滑空たわみ評価は圧力統一荷重 $p_{\text{trim}} = q_{\text{trim}} C_{N,\text{trim}}$ または $n\,mg/S$（$n \in [1, 2]$）で評価しつつ、射出時 $V_{\max}$ の軽量座屈/折損ガードを併設する。多層部の有効断面二次モーメント $I_{\text{eff}}$ は無接着滑り下界 $\sum I_i$ 〜 剛体接着上界（8 層で 64 倍・12 層で 144 倍幅）の単純境界のみではスクリーニング不能なため、**境界 3-a 時に代表折り返し試験片（2 層・4 層、各 $n \ge 3$ 試験片の中央値・ばらつき）の片持ち梁実測により有界補間経験係数を校正する**（8〜12 層等への外挿時は必ず $\sum I_i \le I_{\text{eff}} \le I_{\text{bonded}}$ にクランプし、6 層超への外挿時は剛性過大評価防止のため無接着下界側の保守的適用または外挿不確かさ注記を付す；全層数網羅実測は Non-Goal；具体算定式および許容たわみ比 $\delta_{\text{tip}}/L_{\text{wing}}$ の確定値は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲）。
  - **OUT 対象**: 非線形空力弾性、非定常ポストストール渦放出、風外乱、湿度疲労個別モデル化、および地面効果とする。ただし地面効果は境界 3-a で既定 6DoF を 1 回オフライン感度実行し、$h/b \le 1.0$ での **$C_{Di}$ 低減・$\Delta C_L$ 増加・$\Delta C_m$ の 3 成分** 文献レンジによる滞空時間差 $\Delta T_{\max} < \sigma_{t,\text{floor}}$ かつ順位逆転なしを確認したうえで OUT 確定する。$\Delta T_{\max} \ge \sigma_{t,\text{floor}}$ または順位逆転が生じた場合は鏡像法ベースの簡易地面効果モデルを IN 昇格し、`REQ-PHY-005` に従う新版数発行・`cal_set_hash` 更新（暗黙のインプレース変更禁止）を行う。
- **how_verify**: Analysis / Inspection: 低 Re 固定参照ポーラー回帰レポート・全迎え角連続性テスト・片持ち梁 2 軸剛性（圧力統一荷重・射出座屈ガード・2 層/4 層代表試験片 $n \ge 3$ の $I_{\text{eff}}$ 実測校正および上下界クランプ）テスト・地面効果 3 成分（$C_{Di}, \Delta C_L, \Delta C_m$）オフライン感度レポートおよび昇格分岐判定記録で確認する。
- **updated_at**: `2027-01-01T02:21:00Z`

### REQ-PHY-003

- **ipa_area**: `migration`
- **why**: Stage 1 から Stage 2（全力上投げ・空力弾性・動的座屈・風）へ移行する際、データ形式や評価インターフェースの全面作り直しを防ぐため。
- **what**: **Stage 2 への拡張境界契約** として、Stage 1 時点から (1) 投射条件・大気条件の外部シナリオ入力化、(2) 材料特性・折り目剛性・動的座屈／フラッター限界指標を追加できるバージョン付きメタデータ拡張枠、(3) 全評価結果への適用範囲タグ（剛体仮定・最大動圧 $q_{\text{dyn,max}}$・失速マージン・無次元質量比 $\mu_{\text{aero}} = m/(\rho S\bar{c})$（$\rho, S, \bar{c} > 0$）・最大換算振動数 $k_{\max} = \max_{t:\,V(t) \ge V_{\min}} [\|\boldsymbol{\omega}(t)\|_2 \bar{c}/(2V(t))]$（$V_{\min} > 0$；低速 $V < V_{\min}$ はゼロ割回避のため除外・記録し、対象時刻集合が空の場合は未評価として記録））付与を必須とする。Stage 2 の URANS 裏付け対象には上昇頂点の姿勢反転フェーズを含め、信頼参照データが必要となる横 3DoF 固有値一致および動的安定微係数のフル検証は Stage 2 拡張検証へ位置づける。
- **how_verify**: Test: スキーマバリデーション合格および Stage 2 拡張フィールド付きダミーシナリオの読込互換テスト 100% 合格で確認する。
- **updated_at**: `2026-12-31T13:00:00Z`

### REQ-PHY-004

- **ipa_area**: `operations`
- **why**: 連続パラメータの分散寄与と離散物理項の系統バイアスを混同せず、出力空間の実測限界未満の過剰精緻化を強制停止するため。
- **what**: **連続パラメータ感度分析と離散物理項アブレーションの分離・打ち切り基準** を規定する。定番 6 機体＋設計空間 LHS 多様サンプル群を対象に（境界 1 では `provisional` 仮設定で試行確認し、境界 3-a 実測確定後に正式判定）以下を実施する。
  - **(1) 連続パラメータ固定化**: Morris 法で上位 6〜8 軸へスクリーニング後に Sobol 全効果指数 $S_{T_i}$ を算出し、全評価機体の最大値 $\max_j S_{T_i}^{(j)} < 0.05$ のパラメータを公称値固定とする。
  - **(2) 離散物理項の採否**: 外部シナリオ JSON（3〜5 ケース）による独立アブレーションで各物理項 ON/OFF の最大バイアス $\Delta T_{\max}$・$\Delta\text{MAE}$・$\Delta\rho$・順位逆転有無を検証する。
  - **(3) 打ち切り基準**: 比較尺度を出力空間の実測ノイズフロア $\sigma_{t,\text{floor}}$ `[s]`（`CAL-001`）に一本化し、$\Delta T_{\max} < \sigma_{t,\text{floor}}$ かつ順位逆転なしの近似誤差はモデル化しない。
  - **(4) 計算内探索アブレーション（必須）と簡易製造公差 UQ**: 論文検証用に計算内探索構成のアブレーション（多様性アーカイブ・主要探索演算子 ON/OFF）を必須実施する。製造公差の不確かさ定量化（UQ）はフル高次元 UQ ではなく `CAL-001` 実測摂動幅に基づく簡易感度表（$\pm 1\sigma / \pm 2\sigma$）＋上位 2 変数の同時コーナーケース確認（`REQ-DOM-006` と整合する $\pm 2\sigma$ または $\pm 3\sigma$ の 4 頂点を明示）とし、未評価の変数間相関誤差は論文の Limitation へ明記する。
- **how_verify**: Analysis: Morris→Sobol 感度レポート（$\max_j S_{T_i}^{(j)}$ 表）、離散物理項アブレーション比較表（$\Delta T_{\max} < \sigma_{t,\text{floor}}$・順位逆転 0 件）、計算内探索アブレーション比較表、および簡易製造公差感度表（$\pm 1\sigma/\pm 2\sigma$）＋上位 2 変数 4 頂点コーナーケース結果で確認する。
- **updated_at**: `2026-12-31T13:00:00Z`

### REQ-PHY-005

- **ipa_area**: `operations`
- **why**: 探索途中の恣意的なモデル改変と境界 3-a/3-b 間の凍結矛盾を防ぎつつ、小標本での自由度未定義・両分散ゼロ除算・偽再オープンを排除するため。
- **what**: **2 段階物理カーネルフリーズと再オープン条件** を規定する。
  - **(1) 暫定構造凍結（境界 1 完了時）**: `REQ-PHY-001`（Gate A・Gate A+ 100%）合格をもって物理カーネルの構造・数式インターフェースを暫定凍結する。
  - **(2) ベースライン凍結（境界 3-a 完了時）**: `REQ-SCP-001`（定番 6 機体 MVP ゲート）通過および `CAL-001`, `CAL-003` 確定をもって Stage 1 物理カーネル＋校正定数セット（`physics_version`, `cal_set_hash`）をベースライン凍結する（`CAL-002` は境界 3-b 本探索開始前に確定）。定番 6 機体校正では直接実測値（自由度 0）と逆推定パラメータを明確分離し、高抗力機 #6 への過学習（3 パラメータ時に Hat 行列レバレッジ $h_{66} = 0.940\text{–}0.999$）を防ぐため **切片を含む逆推定の総自由パラメータ数を $k_{\text{fit}} \le 2$** に制限する。併せて **fold 内閉鎖（各 fold 内で全逆推定パラメータ・前処理をゼロから再適合するリーク禁止）の 6-fold LOAO（Leave-One-Aircraft-Out）交差検証** を必須実施し、通常機 #1–#5（内挿）と高抗力機 #6（外挿）の誤差分離報告、各機体のレバレッジ $h_{ii}$（線形回帰時は計画行列 $\mathbf{X}$、非線形校正時は最適点でのヤコビアン $\mathbf{J}$ による $\mathbf{H} = \mathbf{W}^{1/2}\mathbf{J}(\mathbf{J}^T\mathbf{W}\mathbf{J})^{-1}\mathbf{J}^T\mathbf{W}^{1/2}$ の対角成分；重み $\mathbf{W}$ 有無を明記し、各 fold でフルランクおよび条件数上限を検査（条件数上限の具体値は未確定のため [handoff_basic_design.md](./handoff_basic_design.md) へ委譲；決定条件：基本設計時の定番 6 機体校正行列の数値条件評価に基づき事前登録凍結、担当：物理検証担当［Track P］、期限：境界 3-a ベースライン凍結前）、悪条件 fold には不安定フラグを付与）、および #6 有無による係数感度を必須併記する。
  - **(3) 再オープン・改訂条件（2 段設計）**: 境界 3-b 以降の正式な再オープン判定は、$N = 2$（$df = 1$）の検出力崩壊（$t_{0.975,1} = 12.71$、$d = 1.0$ 検出力約 9%）を避けるため **各群 $N_{\text{specimen}} \ge 5$（事前固定標本数・任意停止禁止；$N = 2\text{–}4$ の探索結果を見てそのまま追加標本を継ぎ足して正式検定へ昇格するピーキング拡張を禁止し、正式判定には事前固定した独立標本集合を用いる）を必須** とし、$N_{\text{specimen}} = 2\text{–}4$ は **`exploratory_insufficient_n`**（非意思決定・参考記録のみ）に隔離する。正式判定（$N_{\text{specimen}} \ge 5$）で (a) **系統的順位逆転**（2 順位以上の逆転かつ当該逆転ペアの実機代表値間で Holm-Bonferroni 補正後 MWU または Welch $t$ 検定 $p < 0.05$、または連続 2 ラン以上で $\rho$ が `0.15` 超低下）、または (b) **合成標準誤差** $\text{SE}_{\text{total}} = \sqrt{\text{SE}_{\text{sim}}^2 + \text{SE}_{\text{real}}^2}$ **と Welch-Satterthwaite 近似自由度** $\nu_{\text{eff}}$ **による両側小標本 $t$ 検定（帰無仮説 $H_0: \mu_{T,\text{sim}} = \mu_{T,\text{real}}$、検定統計量 $t = (\bar{T}_{\text{sim}} - \bar{T}_{\text{real}}) / \text{SE}_{\text{total}}$、Holm-Bonferroni 補正後 $p < 0.05$、検定ファミリー $m$＝当該評価バッチ内の全比較機体数×比較指標数；両分散ゼロ時はゼロ割せず判定除外・記録、片側分散ゼロ時は非ゼロ側自由度 $\nu_{\text{nonzero}}$ を適用し、両側非ゼロ時はオーバーフロー／アンダーフロー防止のため二乗前の最大標準誤差 $s_{\max} = \max(\text{SE}_{\text{sim}}, \text{SE}_{\text{real}})$ で正規化した $r_i = \text{SE}_i / s_{\max},\ u_i = r_i^2$ により $\nu_{\text{eff}} = (u_{\text{sim}} + u_{\text{real}})^2 / (u_{\text{sim}}^2/\nu_{\text{sim}} + u_{\text{real}}^2/\nu_{\text{real}})$ を算出し、`isfinite(ν_eff)` ガード（非有限時は判定除外・記録）のうえ保守的な `max(1, floor(ν_eff))` 規約に固定；なお非有意は物理同等性の証明ではないため 95% 信頼区間・実機個体標準偏差 $s_{\text{real}}$ 基準の効果量［Glass's $\Delta$ 相当、$s_{\text{real}} > 0$ 時］および参考 Hedges' $g$［分母定義を明記］・効果量 `[s]`・検出力 80% 基準 MDE を必須併記する）** が発生した場合のみ許可する。
  - 改訂時は必ず **新版数発行＋`cal_set_hash` 更新＋旧チェックポイント引き継ぎ禁止（アーカイブ隔離）** とする。$\text{SE}_{\text{sim}}$ は独立スクランブル RQMC レプリケート数 $R \ge 8$（$\nu_{\text{sim}} = R - 1 \ge 7$）間の標本標準誤差のみ、$\text{SE}_{\text{real}}$ は正式再オープン判定では $N_{\text{specimen}} \ge 5$（$N = 2\text{–}4$ は `exploratory_insufficient_n` 参考記録）の機体単位標準誤差（`CAL-003`）と一意定義する。
- **how_verify**: Inspection / Analysis: 2 段階凍結バージョンタグ・`cal_set_hash`・6 機体校正（$k_{\text{fit}} \le 2$・6-fold LOAO 誤差分離・ヤコビアンレバレッジ $h_{ii}$・条件数検査）・RQMC $R \ge 8$・正式判定 $N_{\text{specimen}} \ge 5$（$N = 2\text{–}4$ の `exploratory_insufficient_n` 隔離・ピーキング拡張／任意停止禁止確認）・順位逆転ペア補正検定および Welch-Satterthwaite 自由度（スケール不変正規化・`isfinite(ν_eff)` ガード・`max(1, floor(ν_eff))`・片側/両側分散ゼロ分岐含む）・95% CI/$s_{\text{real}}$ 基準効果量/参考 Hedges' $g$/MDE および両側補正後 $p$ 値算出ログ・再オープン監査ログで確認する。
- **updated_at**: `2027-01-01T02:36:00Z`
