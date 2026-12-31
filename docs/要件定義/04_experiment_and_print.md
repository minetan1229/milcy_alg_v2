# 4. 実機テスト・計測・印刷要件（`experiment_and_print`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 用語・記号正本: [glossary.md](./glossary.md)

### REQ-EXP-001

- **ipa_area**: `n/a`
- **why**: 検証対象の途中差し替え（チェリーピッキング）を防ぎ、低抗力〜高抗力まで幅広い飛行領域で物理モデルを検証し、滞空時間の明確な王者と競うため。
- **what**: **定番検証ベンチマーク 6 機体固定と境界 2 対象 4 機** を規定する。
  - 物理検証用ベンチマークを以下の **6 機体固定** とする：(1) 基本ダート、(2) 広翼グライダー、(3) **スカイキング（Sky King）**（3 番枠固定・最終対決ライバル機兼任）、(4) へそ飛行機、(5) イカ飛行機、(6) **高抗力コントロール機**（平頭＋大型スポイラー等の直線折り固定で低滞空アンカーを構成）。
  - 境界 2（Smoke Gate）はうち **4 機（基本ダート・広翼グライダー・スカイキング（Sky King）・高抗力コントロール機）** を固定使用する。
- **how_verify**: Inspection: 事前登録 Issue と固定 `design_id` 台帳の 6 機体（および境界 2 対象 4 機）の 1 対 1 一致で確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

### REQ-EXP-002

- **ipa_area**: `operations`
- **why**: 独立標本数と検出力を確保しつつ、紙の疲労・トリム投射と本計測上限の曖昧さ・早期破損機の生存バイアスを防ぐため。
- **what**: **反復試行数・別枠トリム・疲労上限・相対引退基準・早期引退補填** を規定する。
  - 境界 3-a / 3-c の本計測は 1 設計あたり独立して折った **`8〜10 機 × 3〜4 有効投射`**（最低完了基準 `8 機 × 有効 3 投＝24 投`、目標 30 投前後/設計、`quality_tier == "tier_a_gold"` 基準）とする。境界 3-c で複数候補を実機スクリーニングする場合は `REQ-SCP-002` の非プール 2 段階評価に従い、生ログへ `eval_stage ∈ {"stage_a_screen", "stage_b_confirm"}` を必須記録し、Stage B（確証対決）では新規 `specimen_id` のみで本計測を独立実施する（Stage A データの Stage B 主検定への合算禁止）。
  - 境界 2（Smoke Gate）は **定番 4 機 × 各 1〜2 機 × 有効 3 投＝計 `12〜24` 投**（大差ペア［高抗力コントロール機 vs 広翼グライダー／スカイキング（Sky King）］の代表値序列逆転なし・全入力 `isfinite()` かつ $T_{\text{floor}} = 0.05\text{ s} > 0$ 前提の相対誤差 $\frac{\lvert\hat{T}-T_{\text{obs}}\rvert}{\max(\lvert T_{\text{obs}}\rvert, T_{\text{floor}})} \le 0.50$・初速レンジ確認）とする。
  - **本計測前トリム投射（最大 `3` 投）は本計測 8 投上限と別枠**（1 機体の最大総投射数 11 投）とし、トリム完了直後にフラットな基準定盤・無荷重・規定位置で計測した値を初期ベースラインとする（初期検品合格上限：主指標の符号付き後縁高さ差 $h_{\text{base}} = h_L - h_R$ の絶対値 $|h_{\text{base}}| \le 3.0\text{ mm}$［機体後方視の左右定義および計測手順は [handoff_experiment_protocol.md](./handoff_experiment_protocol.md) 第 2 節に記載］、正面治具または写真計測による上反角左右差（絶対値）を代替・併用指標として採用する場合は上反角左右差 $\le 3.0^\circ$［併用時は両方合格で通過］；3 投終了時点で姿勢未収束または初期検品不合格の機体は本計測へ進まず引退）。
  - 本計測は 1 機体につき無効試行込み最大 **`8` 投射** を疲労上限とし、それ以前でも (1) 機首潰れ $> 2.0\text{ mm}$、(2) 符号付き後縁高さ差 $h_{\text{cur}} = h_L - h_R$ がトリム後初期ベースラインから両側ドリフト $\Delta = \lvert h_{\text{cur}} - h_{\text{base}}\rvert > 2.0\text{ mm}$（$\Delta \le 2.0\text{ mm}$ は継続、全値 `isfinite()` 必須・符号付き $\Delta_{\text{signed}} = h_{\text{cur}} - h_{\text{base}}$ も併記）または $|h_{\text{cur}}| > 5.0\text{ mm}$（正面治具・写真計測による上反角左右差（絶対値）を代替・併用指標として採用する場合は上反角左右差 $> 5.0^\circ$［併用時はいずれか超過で即引退］）、(3) 折り目開き・剥離 $> 5.0\text{ mm}$ で即引退させる。
  - 早期引退時は **引退前データを保持し破損率へ計上したうえで新造予備機（同一ロット・ランダム化折り順・同一 24h 調湿済みの新 `specimen_id`）で不足有効投射数を補填** する。生ログに `throw_order_on_specimen` を必須記録する。
- **how_verify**: Inspection: 実機生ログ監査で全 `specimen_id` の `eval_stage`（境界 3-c の Stage A / Stage B 非プール分離）・トリム後初期検品値（後縁高さ差および代替・併用時の上反角左右差）・$\Delta_{\text{signed}}$・`throw_order_on_specimen`・引退理由・予備機同条件・早期引退データ保持（削除 0 件）を確認する。
- **updated_at**: `2026-12-31T13:10:00Z`

### REQ-EXP-003

- **ipa_area**: `operations`
- **why**: 含水率・繊維方向・気流・投射者疲労・過度なトリム・壁接触多発・複数日ブロック間の環境ドリフトによる実験バイアスを排除しつつ、個人運用で実現可能な環境統制とするため。
- **what**: **用紙静置調湿・環境統制・複数日ブロック管理・ランダム化投射・トリム制限** を規定する。
  - 用紙は同一銘柄・同一ロット・`80 g/m²`・繊維方向統一とする。境界 3-a / 3-c の本計測では **計測を実施する同じ室内空間に用紙（折り済み未投射機体を含む）を `24 時間` 平置き静置** し（急激な空調変化を回避）、境界 2（Smoke Gate）は 24h 静置を免除してデータを `smoke_only` 隔離する。
  - 複数日にまたがるセッション運用時は、各セッションで空調・換気扇停止後 **`10 分` 静置** および **開始・終了時の温度（℃）および相対湿度（%RH）記録** を必須とし、比較ペアは同一ブロック内へ割り付ける。
  - 同一セッション内で予備の新造機（新 `specimen_id`）に差し替えて比較ペアの投射数を完了できる単機早期引退は `imbalanced_block` 非該当とし、セッション中断等で比較ペア完了前に打ち切ったブロックのみを `imbalanced_block`（`tier_c_quarantine`）隔離対象とする。途中中断ブロックの既投射データは追記専用生ログおよび破損率・試行連番へ欠番なく保持しつつ主比較解析から除外し、必要機体数は別 `session_id` の新規ブロックで補填する（異セッション間の暗黙つぎはぎ再開は禁止）。境界 3-c の Stage A（選定スクリーニング）と Stage B（独立確証対決）は別ブロック・別 `session_id` として分離管理し、同一ブロック内への混在を禁止する。
  - 屋内会場は想定初速と滑空比から逆算した最小クリアランスを確保し、設計間の投射順は `specimen_id` 単位またはラウンドロビン（ブロック化＋休憩間隔）でランダム化する。
  - 本計測前トリムは最大 `3` 回の試験投射まで・直線折り範囲での検品寸法表への歪み復元のみ（設計改変・後縁曲面カール禁止；スカイキング（Sky King）の直線折りエレボンも固定 `design_id` の折り図角からの改変・新規追加を禁止）、本計測中の再調整は禁止（全件記録）とする。
- **how_verify**: Inspection: 実験ログ監査で 24h 室内静置（境界 3）・会場実測寸法・セッション単位 10 分静置・開始/終了温湿度（℃・%RH）・同一ブロック割付・Stage A/B ブロック分離・`imbalanced_block` 隔離記録・ランダム化投射順・トリム 3 回以内記録の全件充足を確認する。
- **updated_at**: `2026-12-31T13:10:00Z`

### REQ-EXP-004

- **ipa_area**: `operations`
- **why**: 不利な試行だけを結果を見てから捨てる選択バイアスと、個人 1 名撮影での動画・機体 ID 取り違え事故を防ぐため。
- **what**: **無効試行の定義・ブラインド判定・最小スレート規約・全件記録** を規定する。
  - 無効試行（`wall_ceiling_hit`, `bad_release`, `video_missing`, `damage_retired`）を削除せず理由コード付きで追記専用ログへ全件記録する。
  - `bad_release` の主除外判定は **事前定義した OLS 定量閾値（投射角・初速範囲外）のみを決定論的規則** とし、1 台目側面映像の離手直後 `0.2 s` 以内のみを確認するブラインド目視（翼への手接触等）は感度解析用ラベル記録に限定して選択バイアスを防ぐ。
  - 投射直前にカメラ前で **最小スレート（`slate_alias`＋種別 `T`=トリム/`M`=本計測＋連番）の口頭宣言またはカード提示** を必須化する。`slate_alias` は写像表主キーおよびサイドカー JSON に `session_id` を必須付与した `(session_id, slate_alias)`（または全データセット）で一意・追記専用とし、正本 13 文字 `specimen_id`（`REQ-DAT-003`）との 1 対 1 写像表を `REQ-DAT-004` / `REQ-DAT-005` の永久追記専用・2 箇所複製＋ハッシュ照合対象へ含める。
- **how_verify**: Inspection: 生ログの試行連番欠番 0 件、`bad_release` 主除外の OLS 定量根拠コードおよび目視感度ラベル分離記録、全動画先頭のスレート突合記録、および 1 対 1 写像表のハッシュ照合ログで確認する。
- **updated_at**: `2026-12-29T08:00:00Z`

### REQ-EXP-005

- **ipa_area**: `performance`
- **why**: 個人所有の iPad 第 10 世代 2 台制約のもとで光学的歪み・モーションブラー・暗黙 VFR 化・同期崩れによる計測破綻を防ぐため。
- **what**: **iPad 第 10 世代 2 台撮影条件・CFR 60fps・滞空時間定義・投射高さ制御** を規定する。Stage 1 標準投射は手投げとし、撮影機材は iPad 第 10 世代 2 台構成を標準とする。
  - **(1) 1 台目（Must 正本・側面固定）**: 三脚固定・横向き（左→右飛行を標準向きとする）・**背面カメラ必須**（前面カメラ禁止）・**4K `60 fps` CFR・1x 固定・画面中央 60% 域**・$D_{\text{cam}} = 4\text{–}5\text{ m}$（境界 1 完了前に実画角と有効計測区間長・最低フレーム数を実測確定）・床面ガイド線＋飛行面 `1.0 m` 校正バー・事後 CFR 変換禁止とする。DC 駆動フリッカーレス照明を併用し、露出・シャッター速度（`1/500–1/1000 s` 目安、外光遮断下での境界 1 フリッカー非発生確認済）・AF ロック・AWB ロック・手ぶれ補正（EIS）OFF・CFR 維持の光学固定制御を必須とする（実装例: `AVCaptureDevice` 手動制御アプリ［informative］）。
  - **(2) 2 台目（条件付き Must／補助・正面/俯瞰）**: 背面カメラを用い、**視覚 LED フラッシュまたは画面内視覚クラップ同期**（音速遅延を避けるため音響同期禁止；ブロック開始・終了時および 10〜15 投または 5〜10 分ごとの早い方（上限 15 投・10 分以内）で実施し、隣接クラップ間の相対ドリフトが `<= 16.7 ms`［60fps CFR 基準 ±1 フレーム］以内であることを検証する）により横ズレ・着地時刻 $t_1$ を確認する。全投擲が 1 台目画角内に着地するブロックは 2 台目非依存のため 2 台目ドリフト・VFR 落ち・同期失敗の有無にかかわらず 1 台目正本単独で採用（`tier_a_gold` 適格）とする一方、**画角外着地を含むブロック**では、(i) 2 台目ドリフト `> 16.7 ms` かつ中間フレーム欠損がない区間のみ線形ドリフト補正を適用し `REQ-EXP-006` の `tier_b_silver`（副次感度解析限定）へ分類し、(ii) 中間フレーム欠損・VFR 落ち・同期不能が発生したブロックは生存バイアス（MNAR）防止のため部分採用を禁止し当該ブロック全体を `tier_c_quarantine` 隔離（主解析除外）とする。
  - 1 台目正本で PTS 差分が公称間隔 `±1 ms` を逸脱する動画は自動除外し、再ラベリング誤差は秒基準 **`<= 0.034 s`（60fps CFR 基準 `±2` フレーム $= 2/60 \approx 0.0333\text{ s}$ を包含）** を実測担保する。
  - 開始 $t_0$ は「指と機体の間に明確な隙間が初確認されたフレーム」、終了 $t_1$ は「機体の一部が床面に最初に接触したフレーム（滑走・バウンド除外）」と一意定義し、投射高さは物理目印＋床面基準線により `1.50 m ± 0.02 m` に制御する。動画は `REQ-DAT-005` に従い 2 箇所複製＋ハッシュ照合を行う。
- **how_verify**: Test / Inspection: 1 台目動画メタデータ検査（背面 4K 60fps CFR・PTS `±1 ms` 以内）・照明/外光遮断フリッカー確認・AF/AWB/EIS OFF 記録・視覚クラップ開始/終了および 10〜15 投または 5〜10 分間隔のドリフト検証記録（`<= 16.7 ms` 判定および超過時の線形補正 `tier_b_silver`／隔離 `tier_c_quarantine` 記録）・再ラベリング誤差記録（$\le 0.034\text{ s}$）・2 台目欠損時の画角外ブロック隔離テスト・投射高さ記録で確認する。
- **updated_at**: `2026-12-31T13:10:00Z`

### REQ-EXP-006

- **ipa_area**: `migration`
- **why**: コアへ動画デコーダ・FFmpeg（LGPL/GPL）を持ち込まず、`mivio` の既存 2D 計測機能を疎結合活用しつつ 2 次 OLS 算出と自由度判定の正本を単一化するため。
- **what**: **外部計測ツール `mivio` との疎結合連携・Python 側 2 次 OLS 正本契約** を規定する。実機計測の標準外部ツールを **`mivio`**（同等の CFR/PTS 精度を満たす代替可）とし、ソース統合せずファイル取込のみで連携する。
  - **`mivio` サイドカー JSON `"1.1.0"` 契約と SAR／整数 PTS 正本**: (1) 滞空時間 11 列 TSV/CSV、および (2) サイドカー JSON（`schema_version == "1.1.0"`、固定キー非省略・明示 `null` 許容）を出力し、取込時に `schema_version` 不一致・必須キー欠損を Fail Fast 拒否する。必須フィールドは `schema_version`, `session_id` / `slate_alias`（NFC 正規化・前後空白除去・128 文字上限・C0/C1/Bidi/不可視文字拒否）, `video.{sha256, time_base_num, time_base_den, first_pts_ticks, sar_num, sar_den}`（`sar_num, sar_den` は正整数、`sar_status == "assumed_square"` 時は `1, 1`）, `source_table.{format, sha256}`, `cfr_valid`, `pts_anomaly_frames`, `scale_px_per_m`, `sar_status`（`"explicit"` / `"assumed_square"`）, `coordinate_space`（`sar_applied_to_raw_points: false`, `sar_applied_to_scale: true`, `pixel_center_half_integer: true`［boolean］）, 独立トップレベル `t0`（`t0.frame_idx`, `t0.pts_ticks`, `t0.pts_sec`）, および各点の整数 `frame_idx`・`pts_ticks`・生クリック座標 $(x_{\text{img}}, y_{\text{img}})$・$\theta_0$ 算出元データとする。時刻の一次正本は整数 `pts_ticks` と `video.{time_base_num, time_base_den, first_pts_ticks}`（正整数 `time_base_num > 0, time_base_den > 0`）とし、Python 側で厳密有理数（または同等の高精度演算）により `pts_sec = (pts_ticks - video.first_pts_ticks) * time_base_num / time_base_den` を算出する（サイドカー併記 `pts_sec` との不整合［許容誤差閾値は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲］は検知・隔離）。`coordinate_space.sar_applied_to_raw_points == false`・`sar_applied_to_scale == true` を起動時検証し、非正方画素（`SAR != 1:1`）時は Python 側で生クリック座標 $(x_{\text{img}}, y_{\text{img}})$ へ SAR 補正を適用してから `scale_px_per_m` でメートル換算する（`coordinate_space` 契約違反は Fail Fast 拒否）。
  - **Python 側 2 次 OLS（実整数 PTS 差分基準）**: 全サンプルで `isfinite(scale_px_per_m) && scale_px_per_m > 0`・`isfinite(PTS_sec)` かつ整数 `pts_ticks`（および算出 `PTS_sec`）の**狭義単調増加**（$\text{pts\_ticks}_{k+1} > \text{pts\_ticks}_k$）を必須検査したうえで、中点正規化時刻 $u = (t - t_{\text{mid}}) / (T/2)$（$t_{\text{mid}} = (t_{\min} + t_{\max})/2,\ T = t_{\max} - t_{\min} > 0,\ u \in [-1, 1]$）により水平・垂直 2 次 OLS を解き、離手評価点 $u_0 = (t_0 - t_{\text{mid}})/(T/2)$ における速度逆変換 $\hat{v}_x(t_0) = \frac{2}{T}(\hat{\beta}_{x,1} + 2\hat{\beta}_{x,2} u_0)$（$\hat{v}_z(t_0)$ も同様）・加速度逆変換 $\hat{a}_z = \frac{8}{T^2}\hat{\beta}_2,\ \text{SE}(\hat{a}_z) = \frac{8}{T^2}\text{SE}(\hat{\beta}_2)$（$\text{SE}(\hat{a}_z)$ 算出には $n \ge 4,\ \nu = n-3 \ge 1$ 必須）から $v_0, \gamma_0, \theta_0, \alpha_0 = \theta_0 - \gamma_0, h_0$・`fit_residual_px` を正本算出する。鉛直 2 次項は揚力作用中のため **自由フィット（$-g/2$ 固定禁止）＋鉛直加速度 $\hat{a}_z$ の物理的上下限（具体閾値は [handoff_experiment_protocol.md](./handoff_experiment_protocol.md) 第 1 節で事前登録凍結）による異常隔離** とする。
  - **フレーム数 $n$ の 4 区分判定（整数 `pts_ticks` 算出 `PTS_sec` 基準）**: `0 <= n <= 3`（検出なし `n == 0` を含む）は `ols_insufficient_frames` として隔離（`tier_c_quarantine`）、`4 <= n <= 6` は `ols_low_dof_warning` を付与して `tier_b_silver` 分類（`CAL-001`・主検定から除外、生ログ保持）、`7 <= n <= 13` かつ実時間幅 $\Delta t_{\text{ols}} \in [0.10 - 0.006,\ 0.20 + 0.012]\text{ s}$（`REQ-EXP-005` の PTS ジッタ `±1 ms/frame` × 区間数 6〜12 と整合；整数 PTS ティック／厳密有理数比較または FP64 丸め許容 $10^{-12}\text{ s}$［実時間ジッタ許容幅の緩和ではない］を適用し、60fps CFR 時 `frame_idx_max - frame_idx_min <= 12` を AND 補助条件とする；許容幅外は `ols_window_span_out_of_range` 隔離）を推奨・`CAL-001` 採用、`n >= 14` は離手フレーム `t0` 起点の整数 `t0.pts_ticks`（および `isfinite(PTS_t0_sec)`；`t0` が非有限または動画範囲外の場合は `tier_c_quarantine` 隔離）を検査のうえ、`pts_ticks < t0.pts_ticks` の離手前サンプルを除外して `0 <= (PTS_sec - PTS_t0_sec) <= 0.20 + 0.012 s`（同上の丸め安全比較）**かつ先頭最大 13 点（60fps CFR 時 `0 <= frame_idx - t0_idx <= 12`）** へ切り出し、切り出し後点数 `n_win` と切り出し後の同一許容幅 $\Delta t_{\text{ols}} \in [0.10 - 0.006,\ 0.20 + 0.012]\text{ s}$（許容幅外は `ols_window_span_out_of_range` 隔離）に対し `0 <= n_win <= 3` / `4..6` / `7..13` を再適用する（フレームレート異常は `REQ-EXP-005` の区間 PTS 差分 $1/60 \pm 0.001\text{ s}$ 検査で検知・隔離する）。
  - **`quality_tier` 3 層分離（`REQ-EXP-005` / `REQ-EXP-006` 共通）**: 全実機試行レコードへ決定論的に **`quality_tier ∈ {"tier_a_gold", "tier_b_silver", "tier_c_quarantine"}`** を自動付与し（評価優先順位は **`tier_c_quarantine` → `tier_b_silver` → `tier_a_gold`［最厳格優先 / worst-tier-wins］** に固定）、全 Tier を追記専用生ログへ欠番なく保持する。(a) **`tier_c_quarantine`（隔離・全解析除外、破損率・試行連番には保持）**: `cfr_valid == false`・PTS 非単調／`±1 ms` 逸脱・`t0` 非有限／動画範囲外・`ols_insufficient_frames`・`ols_window_span_out_of_range`・$\hat{a}_z$ レンジ逸脱・`schema_version`／必須フィールド／`coordinate_space` 不正・負の滞空時間・2 台目欠損／中間フレーム欠損かつ画角外着地ブロック・`imbalanced_block`・無効試行（`wall_ceiling_hit` / `bad_release` / `video_missing` / `damage_retired`）のいずれかに該当。(b) **`tier_b_silver`（副次感度解析・探索参考限定、`CAL-001`・境界 3-c 主検定から除外）**: `tier_c_quarantine` 非該当かつ、OLS 低自由度（`4 <= n_win <= 6`、`ols_low_dof_warning`）・`sar_status == "assumed_square"` 警告・画角外着地を補う 2 台目線形ドリフト補正適用区間（中間フレーム欠損なし）のいずれかに該当。(c) **`tier_a_gold`（主解析・`CAL-001`・境界 3-c 主検定採用）**: `tier_c_quarantine`・`tier_b_silver` のいずれにも非該当（1 台目 4K 60fps CFR 正常・2 台目同期正常または全投擲 1 台目画角内着地・`sar_status == "explicit"`・OLS 推奨窓 `7 <= n_win <= 13` かつ $\Delta t_{\text{ols}}$ 許容幅内・$\hat{a}_z$ 物理レンジ内・無効試行非該当）。
  - **境界 1 疎通条件**: 紙飛行機 0 投のまま「本番同色の白い A4 紙片＋本番録画設定（4K 60fps HEVC）＋実背景」の 1 クリップを `mivio` で処理した実出力サンプル（`schema_version == "1.1.0"`）でスキーマ疎通（非空・NaN/Inf なし・`video.sha256` / `source_table.sha256` 照合・検証用領域隔離）を通過する。
  - 取込時は必須欠損・形式不正・`schema_version` 不一致・`coordinate_space` 契約違反・`cfr_valid=false`・PTS 非単調・負の滞空時間・物理的に不可能な加速度異常を黙殺せずエラー記録・隔離する。
- **how_verify**: Test: 実録画 1 クリップ由来の `mivio` `"1.1.0"` 実出力取込成功（`pts_ticks` 厳密有理数算出・`coordinate_space` 検証・`sha256` 照合含む）、Python 2 次 OLS 単体テスト（$u \in [-1,1]$ 中点正規化・$\frac{8}{T^2}$ 逆変換・$n \ge 4$・ジッタ整合許容幅 $[0.10-0.006, 0.20+0.012]$ の整数 PTS／丸め安全境界検査［例: $t_0 = 120\text{ s}$］・`7 <= n <= 13` 許容幅外 `ols_window_span_out_of_range` 隔離・`+y_img = -Z_D` 写像・非正方 SAR 補正・`scale_px_per_m > 0`・`n >= 14` の窓＋60fps CFR 時 `0 <= frame_idx - t0_idx <= 12` 切り出し＆切り出し後 $\Delta t_{\text{ols}}$ 再適用・鉛直自由フィット）、`quality_tier` 3 層自動分類テスト（`tier_a_gold` / `tier_b_silver` / `tier_c_quarantine` 境界条件）、および異常注入テスト（欠損・不正形式/`schema_version` 不一致/`coordinate_space` 違反・VFR・PTS 非単調増加・負値・加速度異常）の 100% 隔離テストで確認する。
- **updated_at**: `2026-12-31T13:10:00Z`

### REQ-PRT-001

- **ipa_area**: `n/a`
- **why**: 探索機体と定番 6 機体を同一精度で製作し、プリンタ自動縮小や余白欠けによる寸法ズレを防ぐため。
- **what**: **A4 片面/両面 100% 実寸 PDF 印刷パック** として、周辺ツールはコアの凍結エクスポートから探索機体および定番 6 機体すべてについて片面・両面 A4 展開図（`100%` 原寸 PDF、一般的な A4 プリンタの `3–5 mm` 印刷不可余白復元用内側延長ガイド線、直交 2 軸の `100%` 校正スケールバー［基準長 `100.0 mm ± 0.5 mm` 実測検証ゲート］、表裏位置合わせマーカー、長辺/短辺とじ指定、`design_id` / `print_batch_id` / バージョン印字＋`specimen_id` 手書き記入欄）を同一パイプラインで出力できること（QR/バーコードは不要）。
- **how_verify**: Test / Inspection: 定番 6 機体およびサンプル探索機体の実印刷で直交 2 軸 `100.0 mm` スケールバー実測誤差 $\le 0.5\text{ mm}$ と全印字・記入欄の存在を確認する。
- **updated_at**: `2026-12-29T08:00:00Z`

### REQ-PRT-002

- **ipa_area**: `n/a`
- **why**: 折り手順の解釈違いを防ぎ、完成形状の幾何一致とトリム後ベースラインを定量検品できるようにするため。
- **what**: **一意手順書・検品寸法表・ブラウザ 3D ビューア拡張** として、印刷パックに一意なステップ折り手順書および折り上がり検品寸法表（翼幅・全長・上反角・トリム後初期後縁高さ差記録欄・0.01 g 実測質量記録欄）を必須同梱する。ブラウザ上で折り工程を再生できる 3D 折り手順アニメーションビューア（例：Three.js 等）は Stage 1 コア外の任意拡張（`could`）とする。
- **how_verify**: Inspection: 出力 PDF に手順書・検品寸法表の必須項目が含まれ、第三者または手折り検品で迷わず製作できることを確認する。
- **updated_at**: `2026-12-27T17:30:00Z`
