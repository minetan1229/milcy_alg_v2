# Category B：境界 3-a 実測で確定凍結する項目（意図的 `TBD`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 用語・記号正本: [glossary.md](./glossary.md)

**Category B の位置づけ**: 仕様上の曖昧さではなく、実機計測前に机上で確定すると検証基準そのものが歪むため、意図的に確定を境界 3-a 実測へ先送りした 3 項目である。境界 1〜2 では `provisional` / `smoke_provisional` 仮設定を用いて全機能構築・ローカル試行探索を完結させ、境界 3-a 実測で正式確定して `cal_set_hash`（対象は `CAL-001` と外部校正定数ファイル）を凍結する。各 `target_req` は [traceability_matrix.md](./traceability_matrix.md) の `cal_depends_on` 逆引きと 1 対 1 で一致させる。

### CAL-001

- **target_req**: `REQ-SCP-001`, `REQ-SCP-005`, `REQ-DOM-005`, `REQ-DOM-006`, `REQ-PHY-001`, `REQ-PHY-002`, `REQ-PHY-004`, `REQ-PHY-005`
- **updated_at**: `2027-01-02T09:29:56Z`
- **what_tbd**: (a) 入力摂動ベクトル $\boldsymbol{\sigma}_{\text{input}}$（初速 $v_0$・経路角 $\gamma_0$・姿勢角 $\theta_0$・スプリングバック平均開き角オフセット＋折りの左右非対称の標準偏差 $\sigma_{\text{asym}}$、公称 $\gamma_0, \theta_0$、および確定 5 点初速グリッド＋重み $w_k$）、(b) 出力ノイズフロア $\sigma_{t,\text{floor}}$ `[s]`。
- **locked_contract**: 速度別 $\text{CVaR}_{10}$ 重み付き平均（RQMC $N=128$, 有限周期 CRN, $\pm 3\sigma$）、出力空間打ち切り則、iPad 第 10 世代側面 4K 60fps 背面カメラ撮影＋Python 側 2 次 OLS（実 PTS 差分基準・`7 <= n <= 13` 採用・`4 <= n <= 6` 除外）契約、境界 1〜2 は仮設定隔離。
- **why_deferred**: 会場・投射者・紙ロットに強く依存する実測値のため。実機ゼロでのシステム構築を阻害せず、本探索前（境界 3-a）で正確に確定するため。
- **calibration_method**: 境界 3-a で定番 6 機体の厳密本計測（24h 室内静置・各 8〜10 機×3〜4 有効投射）を iPad 第 10 世代側面 4K 60fps CFR で撮影し、(1) `mivio` 滞空時間ログから $\sigma_{t,\text{floor}}$（定番 6 機体それぞれについて $s_{\text{specimen}}/\sqrt{8}$ を求め、その中央値とする［$s_{\text{specimen}}$ は `CAL-003` と同じ個体間の標準偏差。実際の機体数によらず最低機体数の 8 で割り、機体数を減らしても判定が甘くならないようにする］；式と集計範囲は計測前に事前登録する。`[仮定/要確認]`［`OI-27`］）、(2) `mivio` 生座標＋PTS から Python 側 2 次 OLS で $v_0, \gamma_0, \theta_0$ 分布および確定 5 点初速グリッド・重み $w_k$（分布から求める規則は計測前に登録する；`DV-43`）、(3) トリム後検品寸法表（`REQ-PRT-002`）の左右開き角 $\delta_L, \delta_R$ から、設計角との差の平均をスプリングバック平均角、$\delta_L - \delta_R$ の標準偏差 `[rad]` を $\sigma_{\text{asym}}$ として算出確定する（境界 2 の `smoke_only` 実測値は混入禁止；逆推定パラメータは `REQ-PHY-005` (2b)(2c) に従い、計測前に登録した 1 組・目的関数・重み（`DV-41`）だけを使い、切片込み総自由パラメータ $k_{\text{fit}} \le 2$ および 6-fold リークなし LOAO 検証・条件数検査を必須とする；投射条件の相関の扱いは `DV-36`）。
- **freeze_timing**: 境界 3-a 完了・物理ベースライン凍結時（`cal_set_hash` 確定）

### CAL-002

- **target_req**: `REQ-SCP-005`, `REQ-RES-004`
- **updated_at**: `2027-01-02T08:02:13Z`
- **what_tbd**: MCTS・軽量サロゲート導入判定に併用する「基準機（スカイキング（Sky King））比の相対改善率目標＋最小絶対秒ガード」（`REQ-SCP-002` の実機最小実用効果 SESOI［$+10\%$ または $+0.5\text{ s}$ の大きい方］と整合する探索側マイルストーン）。改善率は、主目的の値（5 速度の `cvar_10` の重み付き平均）を、同じ `crn_epoch_id`・同じ標本数で計算したスカイキングの主目的の値と比べて求める（最小実用効果は実機の平均滞空時間で定めた値なので、目標の大きさを決める目安にだけ使う）。
- **locked_contract**: 境界 3-a MVP 通過済み・通算資源上限未達（`eval_total_global`・`eval_total_cloud`［クラウド実行時のみ適用、`eval_total_global` に包含］・軌道換算 `trajectory_equiv_count`・`gpu_wall_hours` の論理和上限契約は `REQ-SCP-005` / `REQ-RES-004` と同一）を前提とした `25,000` 評価後停滞ルール（同一 `crn_epoch_id` 窓）および `100,000` 評価未達ゲート（境界 1〜2 は未設定/無効；環境差で破綻する単独絶対秒目標ではなく基準機比相対改善率＋最小絶対秒ガードで判定）。
- **why_deferred**: 定番 6 機体の実測天井とベースライン凍結版 Stage 1 シミュレータの基準機スコアを測る前に目標を決めると環境差やモデル尺度に対して非現実的な目標になるため。
- **calibration_method**: 境界 3-a の定番 6 機体実測（特にスカイキング（Sky King））およびベースライン凍結版の初期基準ラン結果から、`REQ-SCP-002` の SESOI と整合する基準機比相対改善率目標と最小絶対秒ガードを確定記録する。
- **freeze_timing**: 境界 3-a 完了・境界 3-b 本探索開始前（`cal_set_hash` には含めず、版と日時を付けて記録する）

### CAL-003

- **target_req**: `REQ-PHY-005`
- **updated_at**: `2027-01-01T18:48:53Z`
- **what_tbd**: 再オープン判定式に代入する各検証機体の機体単位平均滞空時間の標準誤差 $\text{SE}_{\text{real}}$（正式再オープン検定は $N_{\text{specimen}} \ge 5$ 必須、$N = 2\text{–}4$ は `exploratory_insufficient_n` 参考記録；および独立スクランブル RQMC レプリケート数 $R \ge 8$ の $\text{SE}_{\text{sim}}$）。
- **locked_contract**: $\text{SE}_{\text{total}} = \sqrt{\text{SE}_{\text{sim}}^2 + \text{SE}_{\text{real}}^2}$ と Welch-Satterthwaite 近似自由度 $\nu_{\text{eff}}$（片側分散ゼロ時は $\nu_{\text{nonzero}}$・保守的な `floor` 規約に固定）による両側小標本 $t$ 検定＋Holm-Bonferroni 補正＋95% CI/$s_{\text{real}}$ 基準効果量/参考 Hedges' $g$ 併記（両分散ゼロ時除外、正式判定 $N_{\text{specimen}} \ge 5$・$R \ge 8$ 必須・ピーキング拡張／任意停止禁止）。
- **why_deferred**: 設計者が事前に選ぶ閾値ではなく、実機テストの結果から定まる観測値そのものであるため。
- **calibration_method**: 境界 3-a / 3-c の各検証機体の `specimen_id` 算術平均間の不偏標準偏差 $s_{\text{specimen}}$ から $\text{SE}_{\text{real}} = s_{\text{specimen}} / \sqrt{N_{\text{specimen}}}$ を自動算出し生ログへ紐づけて記録する。
- **freeze_timing**: 境界 3-a / 3-c 各実機テスト完了時（`cal_set_hash` には含めず、版と日時を付けて記録する）
