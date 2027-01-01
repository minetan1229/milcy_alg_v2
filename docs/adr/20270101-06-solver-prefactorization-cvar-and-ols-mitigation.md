# ADR-20270101-06: 質量行列事前 Cholesky 分解・CVaR10 推定安定化・2 次 OLS 端点分散緩和方針

- `adr_id`: `20270101-06`
- `created_at`: `2027-01-01T13:06:00Z`
- `status`: `accepted`
- `binding_role`: `adr`
- `supersedes`: `none`
- `source_requirements`: `REQ-PHY-001, REQ-PHY-005, REQ-DOM-006, REQ-EXP-006, REQ-ENV-001, CAL-001`

## 1. 背景・課題（Why）

- `ADR-02`（`-prec-div=true -prec-sqrt=true --fmad=false`）および `ADR-03`（$\dot{\mathbf{M}}_a = \mathbf{0}$ による定数 SPD 質量行列 $\mathbf{M} = \mathbf{M}_b + \mathbf{M}_a$）のもと、RK4 の各段ごとに 6×6 線形系を分解・求解すると高精度除算・平方根命令が GPU スループットのボトルネックとなる（[REQ-PHY-001](../要件定義/01_要件本体/03_物理モデルと検証ゲート.md#req-phy-001), [REQ-ENV-001](../要件定義/01_要件本体/05_計算環境とクラウド制御.md#req-env-001)）。
- 探索評価（[REQ-DOM-006](../要件定義/01_要件本体/02_紙飛行機ルールと評価指標.md#req-dom-006)）で小標本ブロック（$N_{\text{block}} = 16$）単位の $\text{CVaR}_{10}$ を平均すると有限標本バイアスが大きく、かつ $B_{\text{num}} = 2$（自由度 1）の SE 推定が不安定となる。また固定 640 軌道の一律投入には 2 段階 CRN レーシングによる高速化余地がある。
- 実機計測（[REQ-EXP-006](../要件定義/01_要件本体/04_実機実験と印刷手順.md#req-exp-006)）の 2 次 OLS 左端点（$u_0 = -1$）微分は窓中央点比で分散が `13.00–14.09` 倍に膨張し、`CAL-001` の入力摂動分散 $\boldsymbol{\sigma}_{\text{input}}$ およびノイズフロア $\sigma_{t,\text{floor}}$ を過大評価するリスクがある。

## 2. 決定内容（What）

- **6×6 定数 SPD 質量行列の時間ループ外事前分解（`H-B2`）**:
  - 剛体＋付加質量行列 $\mathbf{M} = \mathbf{M}_b + \mathbf{M}_a$ は時間不変 SPD であるため、時間積分ループ開始前に FP64 で 1 回だけ対角スケーリング付き Cholesky 分解（$\mathbf{D}^{-1}\mathbf{M}\mathbf{D}^{-1} = \mathbf{L}\mathbf{L}^T$、条件数 $\kappa(\mathbf{M})$ 監視・対角逆数事前計算付き）を実行して保持し、RK4 各段では乗加算中心の前進・後退代入のみを行う。
  - 明示的逆行列 $\mathbf{M}^{-1}$ の直接 FP32 キャストは薄板機体の大慣性比で条件数劣化リスクがあるため標準方式としては不採用とし、Gate A/B の FP64/FP32 パリティ検査で許容条件数上限を確定する。
- **$\text{CVaR}_{10}$ 統合標本推定・SE 安定化と 2 段階 CRN レーシングの段階導入（`H-B1`）**:
  - **即時採用（基本設計反映）**: $\text{CVaR}_{10}$ 点推定は小ブロック平均ではなく全 $N = 128$ 統合サンプルで算出し、SE 推定は $R \ge 8$ のスクランブル複製（またはジャックナイフ）で安定化する（`REQ-PHY-005` の規範下限 $R \ge 8$ と完全整合）。
  - **段階導入（境界 3-b 前ゲート付き）**: 拡張可能 Sobol 列を用いた 2 段階 CRN レーシング（$N_1 = 32 \to N_2 = 128$）は、境界 1 で固定 640 軌道ベースラインを確立した後、定番 6 機体＋LHS サンプル群で偽陰性率と順位相関を実証した場合のみ新 ADR 起票（`ADR-05` 改訂）を経て導入する。
- **2 次 OLS 端点微分分散膨張の緩和検証プロトコル（`H-B3`）**:
  - 境界 2（Smoke Gate）の 12〜24 投データを用いて、①シミュレーション初期状態評価時刻の窓中央 $t_{\text{mid}}$（$u=0$）シフト、②$t_0$ 維持＋OLS 残差に基づく Errors-in-Variables デコンボリューション補正（各軸独立分散は $\sigma_{\text{true}}^2 = \max(\sigma_{\text{obs}}^2 - \sigma_{\text{meas}}^2, 0)$、共分散行列は固有値クリッピング $\lambda_i \leftarrow \max(\lambda_i, 0)$ による半正定値射影 $\Pi_{\text{PSD}}(\Sigma_{\text{obs}} - \Sigma_{\text{meas}})$）の 2 案を比較検証し、境界 3-a 計測開始前に [handoff_experiment_protocol.md](../要件定義/03_今後の申し送りとTODO/実機実験への申し送り.md) 第 1 節へ事前登録凍結する（なお案 ① を正式採用する場合は、離手点評価を規定する規範文書 `REQ-EXP-006` の改訂 PR および人間承認を別途必須とする）。

## 3. 影響範囲と検証基準（How Verify）

- **影響範囲**: [docs/基本設計/main.md](../基本設計/main.md)、[docs/plans/req_and_alg_improvement_plan.md](../plans/req_and_alg_improvement_plan.md)、[handoff_experiment_protocol.md](../要件定義/03_今後の申し送りとTODO/実機実験への申し送り.md)、および境界 1 以降に実装する `src/milcy/physics/kernel/`・`src/milcy/search/`・`src/milcy/experiment/`。
- **検証手段**:
  - `H-B2`: Gate A（FP64 保存則・収束次数）および Gate B（FP32/FP64 パリティ・条件数 $\kappa(\mathbf{M})$ 境界テスト）の 100% 合格と、ループ内分解比の GPU 評価スループット計測。
  - `H-B1`: 統合 $N=128$ 推定と小ブロック平均のバイアス比較単体テスト、および 2 段階レーシング導入前の偽陰性率・Spearman $\rho$ 劣化なし検証。
  - `H-B3`: 境界 2 Smoke Gate 実測データでの案 ① / 案 ② による $\boldsymbol{\sigma}_{\text{input}}$・$\sigma_{t,\text{floor}}$ 推定誤差比較レポート。
- **再検討トリガー**: 境界 1 ベンチマークで条件数 $\kappa(\mathbf{M})$ 超過機体が出現した場合、または境界 3-b 前に 2 段階 CRN レーシングの正式導入を決定する場合に新 ADR を起票する。
