# 基本設計 Phase 3：幾何 AST・最小 6DOF/VLM・実験/`mivio` 契約（T-10）

* `document_version`: `1.0.0`
* `updated_at`: `2026-12-25T07:55:00Z`
* `status`: `approved_v1_0_0`
* `source_requirements`: `要件定義.md` v1.2.1（`frozen_v1_2_1`）
* `source_adrs`: `基本設計/ADR.md`（ADR-2, ADR-3, ADR-4, ADR-5）
* `target_reqs`: `REQ-DOM-001..007`, `REQ-PHY-001..002`（および `REQ-PHY-003` 拡張枠）, `REQ-EXP-001..006`, `REQ-PRT-001..002`
* `out_of_scope`: M4（T-21a）の高次物理項（座屈 `gamma=0.85`・`sigma_asym` フル非対称・地面効果鏡像法・Morris/Sobol）の詳細実装設計、M5（T-22a）の探索アルゴリズム（MCTS/サロゲート）詳細設計

## 1. 幾何 AST・製作性バリデータ・目的関数境界（`REQ-DOM-001..007`）

### 1.1 用紙・製作の絶対固定制約（`REQ-DOM-001`）

Stage 1・Stage 2 を通じて以下を不変制約として全バリデータへ組み込む。

* **用紙**：ISO A4（`210 × 297 mm`、公称坪量 `80 g/m²`、**紙の目＝Y 目［長辺平行］同一ロット固定**、理論公称質量 $m_{\text{nom}} = 4.9896 \times 10^{-3}\text{ kg}$、実機検品目安 `4.99 ± 0.20 g`）。
* **製作制約**：無切断（ハサミ・カッター不使用）、のり・テープ不使用、おもり `0.0 g`、人間の手折りで再現可能であること。

### 1.2 ゼロ厚み中立面 AST と構成的折り遷移文法（`REQ-DOM-002`, `REQ-DOM-004`）

* **AST 表現（`ast_schema_version: "1.0"`）**：直線折り・左右完全対称（対称面 $y_b = 0$ 上の折り線は二重生成防止の単一正規化）に限定した **ゼロ厚み中立面 AST** を採用する。
  * **論理 2 層構造**：(a) **構成的折り手順列（Fold Sequence）**（山折り・谷折り・蛇腹折り・ウィングレット・エレボン・層貫通のないガセット折りのパラメータ化操作列）と、(b) 決定論的コンパイルで生成される **2D 展開図グラフ＋3D 中立面パネルメッシュ＆層スタック順序**。
  * **物理摂動との分離（`REQ-DOM-004`）**：紙の自然反り・折り目のスプリングバックは設計空間 AST スキーマへ一切含めない（スキーマ検査で 0 件を保証し、物理評価・`CAL-001` 摂動入力側のみで扱う）。
* **内容アドレス連結（T-09 整合）**：AST パラメータオブジェクト（`ast_schema_version` 含む、SI 単位固定、`1e-9` round-half-even 量子化）を RFC 8785 正規 JSON 化し、`design_id`（12+1 Crockford Base32 Luhn mod 32）を一意導出する。

### 1.3 自動トポロジー・製作性バリデータとタイブレーク辞書式順序（`REQ-DOM-002`, `REQ-DOM-003`）

すべての生成候補および基準 7 機体に対し、GPU 投入前の CPU 事前ゲート（不合格設計が GPU バッチスロットを消費しない compaction 構成）として同一の自動バリデータを適用する（T-16 で正常・不正各 20 ケース以上の単体テストを必須化）。

1. **トポロジー健全性検査（平坦折り工程と 3D 完成形状を厳密分離・違反 0 件必須）**：
   * **平坦折り中間工程（二面角 $\pm\pi$）**：各内点での局所平坦折り条件（川崎の定理 $\sum \alpha_{\text{odd}} = \pi$、前川の定理 $|M - V| = 2$）および層順序スタック整合性。
   * **3D 非平坦完成形状（二面角 $\in (-\pi, \pi)$：主翼上反角・ウィングレット・胴体等）**：川崎/前川定理は適用せず、**可展性条件（全内点の扇形角総和 $\sum \alpha_i = 2\pi$）**・剛体非貫通性・3D 面同士の自己交差 0 件・層順序非貫通・非可展変形（パネル面積/辺長歪み許容超過）0 件を検証する。
2. **手折り製作性の定量上限**：
   * 最小折り幅：**`>= 5.0 mm`**（ゼロ厚み中立面上の幅。実紙厚みによる外周膨らみは手折りマージンで吸収）。
   * 翼面・胴体主要部の最大重なり層数：**`<= 8 層`**。
   * **機首先端 `15.0 mm` 以内ロック折り例外（暫定上限確定）**：組立後 3D 機首先端から機体軸後方 `x_b <= 15.0 mm` 領域に限り最大 **`<= 12 層`** を暫定上限とし、Phase 1A 開始前の基準 7 機体監査で最終上限を凍結する。
   * 折り工程数：**`<= 20 ステップ`**。
3. **非推移性を排除したタイブレーク辞書式順序（付録 B-1 確定事項）**：比較対象グループ内の **最良 `CVaR_10` スコアから `<= 0.05 s` 以内** の候補群を単一の同着バケットとして切り出し（ペアワイズ連鎖を禁止）、バケット内を以下の厳密な辞書式順序で整列する。
   1. 折り工程数（昇順）
   2. 翼面・胴体主要部の最大重なり層数（昇順）
   3. 最小折り幅（降順：手折り余裕大優先）
   4. `design_id`（昇順：完全決定論保証）

### 1.4 統一右手座標規約・投射条件・目的関数＆CG/AC 方針（`REQ-DOM-005..007`）

* **統一右手座標系（6DOF・VLM・`mivio`・Python 3D 共通）**：
  * **慣性系（NED 右手系）**：`+x` 投射前方水平、`+y` 投射右方水平、`+z` 鉛直下向き（高度 $h = -z$、重力加速度 $\mathbf{g} = [0, 0, +g]^T$、$g = 9.80665\text{ m/s}^2$）。
  * **機体固定系（FRD 右手系）**：原点＝実測または AST 算出 CG、`+x_b` 機首前方、`+y_b` 右翼方向、`+z_b` 機体腹側下向き。
  * **姿勢・角度の一般 3D 定義（記号衝突解消）**：クォータニオンは **`q_bi = [w, x, y, z]`**（機体固定系 → 慣性系回転）、機体角速度は **`omega_b = [p, q, r]^T`**（右ねじ正）と明確分離する。機体速度 $\mathbf{v}_b = [u_b, v_b, w_b]^T$ に対し一般 3D 迎角・横滑り角・経路角を $\alpha = \operatorname{atan2}(w_b, u_b)$、$\beta = \arcsin(v_b / \max(\|\mathbf{v}_b\|, \varepsilon))$、$\gamma = \operatorname{atan2}(-v_z, \max(v_h, \varepsilon))$（上昇正 $v_z < 0$）と定義する。$\alpha = \theta - \gamma$ は対称縦運動（$\beta = 0, \phi = 0$）の **4 象限符号一致テスト条件** としてのみ使用する。
* **投射条件・目的関数・CG/AC**：
  * 投射高 `1.50 m ± 0.02 m`、無風静止大気、意図的旋回最適化禁止。5 点初速グリッド（想定 `3.0–7.0 m/s`）と重みは `CAL-001` 完了時に 1 回だけロックする。
  * 主目的関数（M5 投入）：速度別 $\text{CVaR}_{10}$ 線形補間直接平均（$N=128$：下位 12 点＋13 番目 `0.8`、$N=512$：下位 51 点＋52 番目 `0.2`；単体テスト誤差 $\le 10^{-12}$）、RQMC＋CRN（`crn_key`）＋$\pm 3\sigma$ 切断正規。Top 50 は別シード $N_{\text{oos}} \ge 512$ で劣化 $\le 3\%$ を必須通過とする。
  * **CG/AC 方針**：目的関数への CG/AC 目標値ペナルティは **0 件** とし、(1) 自明な物理破綻の事前足切り（実際の飛行可否はトリム近傍 $\partial C_m / \partial \alpha < 0$ と 6DOF 早期発散で判定）、および (2) 多様性アーカイブ特徴量軸のみに使用する。

## 2. 最小 6DOF＋対称 VLM 物理契約・SM89 並列設計・数値比較ポリシー（`REQ-PHY-001..003`, ADR-2/3）

### 2.1 単一 `<typename Real>` Kirchhoff 6DOF と対称/反対称 VLM・SM89 性能契約

* **単一テンプレートソース＆暗黙 FP64 昇格ゼロ規約**：CPU FP64（Gate A：`Real = double`）と CUDA FP32（Gate B：`Real = float`）を `native/` の単一 `<typename Real>` 実装から生成する。すべての数値リテラルを `Real(...)` 経由とし、数学関数は CUDA 対応 `<Real>` ラッパー経由で呼び出す（bare リテラル・非修飾 `std::sin`/`std::sqrt` 禁止、`__host__ __device__` 指定）。
* **Kirchhoff 6×6 結合 6DOF 運動方程式（Munk モーメント含む）**：
  * 紙飛行機のような低面密度体では非等方な付加質量 $\mathbf{M}_a \succeq 0$ が機体質量と同オーダーになり得るため、6×6 結合質量行列 $\mathbf{M}_{\text{tot}} = \mathbf{M}_{rb} + \mathbf{M}_a$（AST パネル面密度から $\mathbf{I}_b$［`I_xx, I_yy, I_zz, I_xz`］を算出し実機比較時は実測質量/CG で校正）による **Kirchhoff 形式の運動方程式**（コリオリ＋Munk モーメント連成項 $\boldsymbol{\nu} \times_6 (\mathbf{M}_{\text{tot}}\boldsymbol{\nu})$ を含み、無粘性付加質量仕事 $\boldsymbol{\nu}^T (\boldsymbol{\nu} \times_6 (\mathbf{M}_a \boldsymbol{\nu})) = 0$ を厳密満足）を正本仕様とする。$\mathbf{M}_{rb} \succ 0$ および $\mathbf{M}_{\text{tot}}$ の正定値性・三角不等式を初期化時に検証する。
  * 状態ベクトル 13 成分 $(\mathbf{p}_I, \mathbf{v}_b, \mathbf{q}_{bi}, \boldsymbol{\omega}_b)$、固定刻み低ストレージ RK4（SM89 レジスタ圧迫回避）、毎フルステップ末尾および RK4 各段（`k2..k4`）RHS 評価前に $\mathbf{q}_{bi} \leftarrow \mathbf{q}_{bi}/\|\mathbf{q}_{bi}\|$ を正規化する（$\|\mathbf{q}_{bi}\| < \varepsilon$ 時は `rigid_body_valid = 0`）。
* **Stage P0 対称/反対称モード分解 VLM と `AeroModel` Concept**：
  * 一般 6DOF（$\beta, p, r \ne 0$）での横力・ロール/ヨー減衰を正しく扱うため、左右対称形状の半翼パネル数 $N$ に対し **対称モード $N\times N$ と反対称モード $N\times N$ の 2 系統鏡像分解** を行う（またはフル $2N\times 2N$）。
  * **パネル数上限と設計単位事前計算（RHS 内 $O(N^3)$ 求解禁止）**：RTX 4060（SM89, 100 KB smem/SM）上で Local Memory スピルと $O(N^3)$ 爆発を防ぐため、**Stage P0 半翼パネル数は $N \le 32$ 推奨・ハード上限 $N \le 64$**（P2 フル非対称は $2N \le 64\text{–}96$）とする。剛体・地面効果なしの P0 では AIC は幾何形状のみに依存するため、設計単位で 1 回だけ **6 自由度基底線形循環演算子 $K_\Gamma \in \mathbb{R}^{N\times 6}$**（対称＋反対称モード合成、$6N$ floats ≒ 192–384 floats、部分ピボット LU＋条件数 $\kappa(A)$ 監視付）を事前計算し、各 RHS では $6N$ 積和＋各制御点局所速度 $\mathbf{V} + \boldsymbol{\omega}\times\mathbf{r}_i$＋**$C^1$ 連続高迎角失速ブレンド（sigmoid / 3 次エルミート）**＋剥離抗力フロア（$\sim \sin^2\alpha$）＋層流スケーリング対応 $C_{D0}(\text{Re})$ を評価する。
  * **SoA 並列レイアウト・ABI・2 パス `dt/2` 契約**：M5 の 640 軌道/設計は **`design_major` SoA レイアウト** で同一 Warp/CTA 群へ集約し、$K_\Gamma$ を smem/L2 に常駐させる。`AeroModel` は `nanobind` 経由のゼロコピー SoA `ndarray` 境界とし、`Diagnostics` のフラグ類（`rigid_body_valid` 等）は ABI 差を避けるため `uint8_t`（`0`/`1`）で保持する。探索時の `dt/2` 再実行はワープ分岐を避けるため、初回パスで異常ビットマスクのみ記録し、stream compaction した **別カーネル（2 パス目）** で再実行する（P3 地面効果鏡像渦は設計不変キャッシュが無効になるため、初期は高度別解析補正でキャッシュを維持し直接鏡像渦は上位リランキング専用とする）。
* **Stage 2 拡張境界契約（`REQ-PHY-003`）**：外部シナリオ JSON・バージョン付き材料/剛性メタデータ枠・適用範囲タグ（`rigid_body_valid`, `q_max_pa`, `stall_margin_deg`）を P0 出力 DTO に標準搭載する。

### 2.2 Gate A（CPU FP64）物理 5 検証と Gate A vs Gate B 数値比較ポリシー（付録 B-1 確定）

全 L1〜L3 比較にはゼロ除算安全な **`abs(a - b) <= atol + rtol * max(abs(a), abs(b))`** を統一適用する。

* **Gate A（CPU FP64・T-17・$\Delta t = 0.002\text{–}0.005\text{ s}$）必須 5 物理検証＋`nvcc` 互換**：
  1. **無空気極限（$\rho = 0$）**：初期全機械的エネルギー $E_0$ 基準の相対誤差 $\lvert\Delta E\rvert / E_0 \le 10^{-6}$ および解析放物運動・剛体トルクフリー回転一致。
  2. **散逸系の仕事-エネルギー収支**：純粋散逸項の非正性（$\mathbf{u}^T\mathbf{F}_{\text{drag}} \le 0$, $\boldsymbol{\omega}^T\mathbf{M}_{\text{damp}} \le 0$）と、全系収支 $\Delta E = \int (\mathbf{u}^T\mathbf{F}_{\text{aero}} + \boldsymbol{\omega}^T\mathbf{M}_{\text{aero}})\,dt$（CG 基準）の数値積分一致を分離検証（Trefftz 面 / コア半径 $\epsilon$ 感度確認併用）。
  3. **左右対称性（$\beta = 0$, FP64 専用）**：対称形状・対称初期条件でロール/ヨーモーメント $\le 10^{-10}\text{ N}\cdot\text{m}$。
  4. **定常滑空トリム解**：$\gamma_{\text{trim}} < 0$ の平衡条件（$L = W\cos\gamma_{\text{trim}}$, $D = -W\sin\gamma_{\text{trim}}$, $M_{\text{pitch}} = 0$）および静的縦安定性 $\partial C_m / \partial \alpha < 0$ 維持。
  5. **時間刻み収束次数**：丸め誤差支配域を避けた $\Delta t$ vs $\Delta t/2$ vs $\Delta t/4$ で RK4 理論次数（実測傾き $\ge 3.5$、$C^1$ 滑らかさ前提）＋Compute PC OCI での `nvcc` build-only 警告ゼロ。
* **Gate A（CPU FP64）vs Gate B（CUDA FP32・T-18）チャンネル別 `atol`/`rtol` 合格基準**：

| 検証レベル | 対象量（単位） | `rtol` 上限 | `atol` 上限 | 備考 |
| :--- | :--- | :--- | :--- | :--- |
| L1：単発 RHS・AIC | VLM 循環解残差・無次元空力係数・力 `[N]` / モーメント `[N·m]` | `1e-4` | `1e-6` | 部分ピボット LU・$\kappa(A)$ 健全設計 |
| L2：1 ステップ RK4 | 位置 `[m]`・速度 `[m/s]`・角速度 `[rad/s]`・クォータニオン `[無次元]` | `1e-4` | `1e-6` | 再正規化前の `|‖q_bi‖ - 1| <= 1e-6` を検査 |
| L3：多ステップ累積 | 代表滑空（$T = 2\text{–}5\text{ s}$, $\Delta t = 0.005\text{ s}$）：滞空時間 `[s]`（位置 `[m]`） | `5e-3` | `0.01 s`（位置 `0.05 m`） | $\sigma_{t,\text{floor}}$ より十分小 |
| L4：探索時常時監視 | 初期全エネルギー基準の相対超過 $\Delta E_{\text{pos}} = \max_t(E(t)-E_0)/E_0$ | — | `1e-3`（FP64：`1e-4`） | 超過・NaN/Inf・2 パス目 $\Delta t/2$ 乖離時は自動棄却 |

* **M4（T-21a）LOO アブレーション採否ゲート基準枠（付録 B-1 参照）**：固定 Calibration-6 LOO 上で (1) 平均 MAE 改善 $\ge \max(0.02\text{ s},\ 0.25\,\sigma_{t,\text{floor}})$ かつ (2) 最悪 fold 退行 $\le \max(0.05\text{ s},\ 0.50\,\sigma_{t,\text{floor}})$、$\Delta t_{\max} < \sigma_{t,\text{floor}}$ かつ順位逆転なしの項は不採用。

## 3. A4 100% 実寸印刷パック DTO と検品寸法表（`REQ-PRT-001..002`）

### 3.1 L2 → L3 凍結エクスポート DTO 契約

L3（`src/milcy_tools/`）は L1 内部を直接参照せず、L2（`src/milcy/`）が出力する凍結 JSON DTO のみを受け取って A4 100% PDF を生成する。

* **必須フィールド**：`schema_version` (`"1.0"`), `design_id`, `split` (`"calibration" | "held_out_readonly" | "generated"`), `ast_schema_version`, `print_batch_id`, `specimen_ids[]`, **`template_hash`**（PDF 生成前正規化 RFC 8785 DTO の小文字 64 桁 hex SHA-256）, `paper_spec`（`ISO_A4`, `210.0 x 297.0 mm`, `gsm: 80.0`, `thickness_mm`, `grain_direction: "Y_long_edge"`）, `fold_lines[]`（左上原点 `(0,0)` 単位 `mm`・始点/終点・`fold_type ∈ {"mountain", "valley", "crease"}`・工程番号）, `steps[]`（一意手順＋折り角度）, `nominal_inspection`（翼幅・全長・上反角・予想 CG［機首基準 mm］・質量許容 `4.99 ± 0.20 g`・スケール許容 `100.0 ± 0.5 mm`・初期後縁高さ差上限 `3.0 mm`）。

### 3.2 A4 100% 実寸 PDF・スキュー/両面検品・露出 ID ラベル規約

* **寸法・スキュー・両面レジストレーション**：PDF ページサイズ `210 × 297 mm`（100% 拡大縮小禁止メタデータ付）、`3–5 mm` 非印刷余白復元用内側延長ガイド線、X/Y 両方向の **`100.0 mm` 校正スケールバー（許容 $\pm 0.5\text{ mm}$）**、平行四辺形歪み検品用の **対角線校正寸法**、および両面印刷時の **表裏位置合わせマーカー（レジストレーション誤差上限 $\pm 1.0\text{ mm}$、超過時は破棄）**＋長辺/短辺とじ指定を印字する。
* **折畳後露出 ID ラベル＆検品寸法表**：`design_id` / `print_batch_id` / `specimen_id` の **4-4-4-1 大文字＋QR/バーコード** は、**折畳後に機体を開かず外側からスキャン可能な露出面** へ自動配置する。検品寸法表には印刷後（折畳前）質量・完成後質量（`0.01 g` 級）・実測 CG（エッジ/バランサ法・先端基準 $\pm 1.0\text{ mm}$）・定盤平置き時の左右後縁翼端高さ差・調湿時刻・温湿度記録欄を必須同梱する（ブラウザ 3D ビューアは `Could` としてコア外）。

## 4. 実験プロトコル境界・`mivio` Tier 4 スキーマ・Python 3D 再構成契約（`REQ-EXP-001..006`, ADR-4）

### 4.1 基準 7 機体（Calibration-6 ＋ Held-Out Sky King）と 1 人運用プロトコル（`REQ-EXP-001..004`）

* **基準 7 機体の厳格分離**：基準 7 機体は **(a) Calibration-6（6 機体・`split: calibration`・RCBD ブロック対象）** と **(b) Held-Out Sky King（1 機体・`split: held_out_readonly`・RCBD 対象外・T-21a 凍結まで物理抜去）** で構成される。
* **標本数・トリム/疲労/引退の干渉解消**：
  * 本番計測は Calibration-6 各機体 `n_specimen >= 8`（＋予備 `n_spare`）× `k_valid = 4` 有効投射（$n=5$ パイロット凍結不可）。
  * **トリムと疲労・引退基準の明確化**：計測前トリム（最大 `3` 回・検品寸法表への歪み復元のみ・設計改変禁止）の試投は本計測投射（無効込み上限 `8` 投射）とは別コードで記録し、**通算疲労上限を `10` 投射（トリム `<= 3`＋本計測 `<= 8`）** に拘束する。相対引退基準（機首潰れ `> 2 mm`・後縁高さ差 $\Delta > 2\text{ mm}$ または絶対値 `> 5 mm`・上反角左右差 `> 5°`・折り目開き `> 5 mm`）のベースライン（$\Delta = 0$）は **トリム確定後の再検品値** とする（再検品時点で初期後縁差 `<= 3.0 mm` を満たさない個体は不採用）。早期引退時は引退前データを保持・破損率計上し、補填個体（新 `specimen_id`）は 24h 調湿を経て次セッション（最短 24h 後）の追試ブロックで実施する。
* **1 人運用現実化（調湿・無空調サブブロック・2 段階検品）**：24 時間ローリング調湿は自重クリープを防ぐため **印刷後・折畳前の平置きシート状態（または簡易水平保持スタンド）** で実施する。無空調 RCBD セッションは温湿度・投射疲労ドリフトを防ぐため **1 サブブロック最大 20–24 投射または 30 分** で区切り換気・再静置（10 分）を挟む。検品は **毎投射＝目視＋簡易定規、異常時/セッション末＝定盤精密計測** の 2 段階とする。無効試行（`wall_ceiling_hit`, `bad_release`, `video_missing`, `sync_error`, `damage_retired`）は欠番ゼロで追記専用記録し、`bad_release` は着地非参照の事後匿名 `0.2 s` クリップまたは 2-cam 初期運動学しきい値で判定する。

### 4.2 `mivio` Tier 4 出力スキーマ契約（`EXT-mivio` / `T-11` / `T-14` 境界）

`mivio`（Windows Rust+egui+FFmpeg）は単眼 60fps 2D 計測とメタデータ出力のみを担当し、`milcy_alg_v2` コアへ FFmpeg を持ち込まない。1 クリップにつき **サイドカー JSON（`.json`）＋タブ区切り 2D トラック TSV（`.tsv`、UTF-8 BOM なし・LF 固定）** の 2 ファイルを出力する。

* **サイドカー JSON 必須フィールド（`mivio_tier4_sidecar.json`）**：

| フィールド | 型 | 制約・検証ルール（T-11 バリデータ） |
| :--- | :--- | :--- |
| `schema_version` | `string` | `"1.0"` 固定（未知バージョン即拒否） |
| `flight_trial_id` | `string` | 小文字 13 文字 Crockford Base32 Luhn mod 32（厳格検証） |
| `camera_id` | `string` | `[a-z0-9_]{1,8}`（例：`cam1`, `cam2`） |
| `dataset_tier` | `string` | `"production" \| "smoke"`（パス `^smoke/` と二重一致強制） |
| `conditioning_24h` | `string` | `"verified" \| "omitted"`（`CAL-001` は `"verified"` 必須） |
| `camera_mode` | `string` | `"2cam_led_sync" \| "1cam"`（`CAL-001`/3D は `"2cam_led_sync"` 必須） |
| `pixel_origin` | `string` | `"top_left_center_0.0"` 固定（左上ピクセル中心原点、右 `+u`・下 `+v`） |
| `avg_frame_rate_num` / `den` | `int` | `num > 0`, `den > 0`, `num / den >= 59.0`（NTSC `60000/1001` 許容） |
| `shutter_speed_den` | `int` | 正整数（例：`500`＝`1/500 s`、2-cam 本番は `>= 500` 推奨・フリッカー非発生） |
| `is_cfr` | `bool` | `false` の場合は自動 `quarantine` |
| `pts_delta_jitter_ms` | `float` | 非欠損フレーム間の `max(|Δpts_ms - Δt_nom|)`（$\Delta t_{\text{nom}} = 1000\cdot\text{den}/\text{num}$）。許容幅 $\max(0.5\text{ ms},\ 0.05\cdot\Delta t_{\text{nom}})$ 超過時は `is_cfr=false` 扱い |
| `dropped_frames` | `int` | `>= 0` |
| `led_sync_subframe` / `led_sync_pts_ns` | `float \| null` / `int \| null` | `2cam_led_sync` 時必須非 null（`>= 50–100 ms` 矩形波 LED の立ち上がり/立ち下がりエッジのサブフレーム位置・対応 PTS ナノ秒） |
| `pts_to_monotonic_anchor` | `object` | `{pts_ns: i64, monotonic_ns: i64, captured_at_utc: RFC3339Z}`（64-bit 整数厳密保持・float64 変換禁止） |
| `t0_frame` / `t1_frame` | `int` | `0 <= t0_frame < t1_frame < N_frames` |
| `flight_time_s` | `float` | **Single Source of Truth = `(pts_ns[t1] - pts_ns[t0]) * 1e-9`（`> 0`・有限値必須）** |
| `video_sha256` | `string` | 小文字 64 桁 hex `^[0-9a-f]{64}$` |

* **2D トラック TSV（`.tsv`）必須列**：`frame_idx`（厳密単調増加整数）, `pts_ns`（厳密単調増加 `i64`、`Δpts > 0`）, `landmark_id`（`"cg"` または `"nose"` / `"tail"`）, `u_px`（`occluded == 1` 時は空文字 `""`）, `v_px`（同左）, `confidence`（`[0.0, 1.0]`）, `occluded`（`0 | 1` 整数）。`occluded == 1` または `confidence < c_min` は欠損区間として統一判定する。

### 4.3 Python 3D 再構成・3D 2 次 OLS・`theta_0` 観測契約・1-cam fail-closed（`REQ-EXP-005..006`）

* **2-cam LED サブフレーム同期＆空間較正（T-15 で数値ロック）**：
  * `>= 50–100 ms` 矩形波 LED 点灯エッジ（`1/500 s` シャッター＋ローリングシャッター走査での露出抜けを構造的に防止）から両カメラの同期残差 `sync_residual_ms` を算出し、`|sync_residual_ms| <= 2.0 ms` を fail-closed ゲートとする。
  * 外部パラメータ向きを **`T_cam_from_ned`**（$\det(R) = +1$ 右手系厳守）に固定し、セッション前後の静的較正バーで 3D スケール復元誤差・エピポーラ再投影誤差 RMS・カメラ光線交差角下限（平行退化防止）を検証する。
* **3D 2 次 OLS と `theta_0` 観測契約（非可観測性の解消）**：
  * 2 カメラの `(u, v)` から DLT 三角測量で 3D 軌道 $(x(t), y(t), z(t))$（NED 右手系）を再構成し、$\tau = t - t_0$ で原点シフトした初期窓 $\Delta t_{\max} = 0.20\text{ s}$ に対して **3D 位置 $(x, y, z)$ の 2 次 OLS**（鉛直は既知重力 $+g$ 参照、相異なる有効点 **`>= 4`［最低 `3`］** かつ `rcond` 健全性必須）を実行して $(v_0, \gamma_0)$ および水平加速度 `a_x_mps2`（および重力除去後 3D 加速度 $\|\mathbf{a} - \mathbf{g}\|$）を算出する。
  * **$\theta_0$ 観測契約**：単一 CG 点軌道からは $(v_0, \gamma_0)$ のみが可観測であり $\theta_0$ は数学的に非可観測である。よって、(1) **2-cam 本番標準**：`mivio` で **機首＋尾部（2 点以上）の剛体ランドマーク** を抽出し NED 上の機軸ベクトルから $\theta_0$ を直接観測する（`theta_0_source: "observed_2pt_axis"`）、(2) **1 点 CG フォールバック時**：`theta_0_source: "assumed_trim_alpha"`（$\theta_0 = \gamma_0 + \alpha_{\text{trim}}$）をメタデータへ明示刻印し `CAL-001` の事前不確かさ幅を拡張する。
  * **自動隔離ゲート**：有効点数不足、`rcond` 退化、計測区間内欠損 `> 0.20 s`、PTS 非単調、`is_cfr == false`、`|sync_residual_ms| > 2.0 ms`、`|a_x_mps2| > 50 m/s^2` または $\|\mathbf{a} - \mathbf{g}\| > 50\text{ m/s}^2$ のいずれかを検知した場合は自動 `quarantine` とする。
* **1-cam vs 2-cam 適用境界（fail-closed）**：`camera_mode == "1cam"` は `T-14` 2D 疎通確認および Phase 1C 滞空デュエル（$t_{\min,\text{rel}} = 0.25\text{ s}$）限定とし、`CAL-001` / 3D 同定ローダーは `camera_mode != "2cam_led_sync"` を非ゼロ終了コードで即拒否する。

## 5. 要件トレーサビリティ対応表（T-10 対象全要件）

| 要件 ID | 本書対応章 | 主な検証ゲート（T-11 / T-14 / T-15 / T-16 / T-17 / T-18 / T-19 / T-20a） |
| :--- | :--- | :--- |
| `REQ-DOM-001`, `REQ-DOM-004` | 1.1, 1.2 | A4 80 g/m²・Y 目・無切断/無接着検査・設計空間スプリングバック 0 件監査 |
| `REQ-DOM-002`, `REQ-DOM-003` | 1.2, 1.3 | 平坦折り（川崎/前川）＋3D 可展性（$\sum\alpha_i=2\pi$）分離テスト（正誤各 20 件）・機首 15 mm 例外 `<=12` 層・バケット式 `0.05 s` タイブレークテスト |
| `REQ-DOM-005`, `REQ-DOM-006`, `REQ-DOM-007` | 1.4 | 統一 NED/FRD 右手座標（`q_bi`・`omega_b`・3D `alpha`/`beta`）4 象限一致テスト・$\text{CVaR}_{10}$ 補間テスト・CG/AC ペナルティ 0 件監査 |
| `REQ-PHY-001`, `REQ-PHY-002`, `REQ-PHY-003` | 2.1, 2.2 | Kirchhoff 6×6 付加質量・対称/反対称 VLM（$N\le 64$, $K_\Gamma$ 事前計算, `design_major` SoA）・Gate A 5 物理検証・Gate B SM89 SASS＋L1〜L4 チャンネル別 `atol`/`rtol`・Stage 2 DTO 互換テスト |
| `REQ-PRT-001`, `REQ-PRT-002` | 3.1, 3.2 | A4 100% PDF（X/Y スケール $\le 0.5\text{ mm}$・対角スキュー・両面 $\le 1.0\text{ mm}$・折畳後露出 ID ラベル）・一意手順書＆検品寸法表監査 |
| `REQ-EXP-001..004` | 4.1 | 基準 7 機体（Calibration-6 RCBD＋Sky King 隔離）・トリム/疲労/引退基準分離・シート/スタンド 24h 調湿・無空調 20–24 投射サブブロック・無効試行＆`bad_release` ブラインド監査 |
| `REQ-EXP-005`, `REQ-EXP-006` | 4.2, 4.3 | `mivio` Tier 4 JSON＋TSV バリデータ（T-11）・有理数 CFR・矩形波 LED サブフレーム同期（`<=2.0 ms`）・3D 2 次 OLS＆2 点ランドマーク $\theta_0$ 観測・`1cam` fail-closed 拒否 |
