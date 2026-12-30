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
  - 境界 3-a / 3-c の本計測は 1 設計あたり独立して折った **`8〜10 機 × 3〜4 有効投射`**（最低完了基準 `8 機 × 有効 3 投＝24 投`、目標 30 投前後/設計）とする。
  - 境界 2（Smoke Gate）は **定番 4 機 × 各 1〜2 機 × 有効 3 投＝計 `12〜24` 投**（大差ペア［高抗力コントロール機 vs 広翼グライダー／スカイキング（Sky King）］の代表値序列逆転なし・全入力 `isfinite()` かつ $T_{\text{floor}} = 0.05\text{ s} > 0$ 前提の相対誤差 $\frac{\lvert\hat{T}-T_{\text{obs}}\rvert}{\max(\lvert T_{\text{obs}}\rvert, T_{\text{floor}})} \le 0.50$・初速レンジ確認）とする。
  - **本計測前トリム投射（最大 `3` 投）は本計測 8 投上限と別枠**（1 機体の最大総投射数 11 投）とし、トリム完了直後にフラットな基準定盤・無荷重・規定位置で計測した値を初期ベースラインとする（初期検品合格上限：後縁高さ差 $\le 3.0\text{ mm}$；3 投終了時点で姿勢未収束の機体は本計測へ進まず引退）。
  - 本計測は 1 機体につき無効試行込み最大 **`8` 投射** を疲労上限とし、それ以前でも (1) 機首潰れ $> 2.0\text{ mm}$、(2) 後縁高さ差がトリム後初期ベースラインから両側ドリフト $\Delta = \lvert h_{\text{cur}} - h_{\text{base}}\rvert > 2.0\text{ mm}$（$\Delta \le 2.0\text{ mm}$ は継続、全値 `isfinite()` 必須・符号付き $\Delta_{\text{signed}} = h_{\text{cur}} - h_{\text{base}}$ も併記）または絶対値 $> 5.0\text{ mm}$（あるいは上反角左右差 $> 5^\circ$）、(3) 折り目開き・剥離 $> 5.0\text{ mm}$ で即引退させる。
  - 早期引退時は **引退前データを保持し破損率へ計上したうえで新造予備機（同一ロット・ランダム化折り順・同一 24h 調湿済みの新 `specimen_id`）で不足有効投射数を補填** する。生ログに `throw_order_on_specimen` を必須記録する。
- **how_verify**: Inspection: 実機生ログ監査で全 `specimen_id` のトリム後初期検品値・$\Delta_{\text{signed}}$・`throw_order_on_specimen`・引退理由・予備機同条件・早期引退データ保持（削除 0 件）を確認する。
- **updated_at**: `2026-12-29T08:00:00Z`

### REQ-EXP-003

- **ipa_area**: `operations`
- **why**: 含水率・繊維方向・気流・投射者疲労・過度なトリム・壁接触多発・複数日ブロック間の環境ドリフトによる実験バイアスを排除しつつ、個人運用で実現可能な環境統制とするため。
- **what**: **用紙静置調湿・環境統制・複数日ブロック管理・ランダム化投射・トリム制限** を規定する。
  - 用紙は同一銘柄・同一ロット・`80 g/m²`・繊維方向統一とする。境界 3-a / 3-c の本計測では **計測を実施する同じ室内空間に用紙（折り済み未投射機体を含む）を `24 時間` 平置き静置** し（急激な空調変化を回避）、境界 2（Smoke Gate）は 24h 静置を免除してデータを `smoke_only` 隔離する。
  - 複数日にまたがるセッション運用時は、各セッションで空調・換気扇停止後 **`10 分` 静置** および **開始・終了時の温度（℃）および相対湿度（%RH）記録** を必須とし、比較ペアは同一ブロック内へ割り付ける。
  - 同一セッション内で予備の新造機（新 `specimen_id`）に差し替えて比較ペアの投射数を完了できる単機早期引退は `imbalanced_block` 非該当とし、セッション中断等で比較ペア完了前に打ち切ったブロックのみを `imbalanced_block` 隔離対象とする。途中中断ブロックの既投射データは追記専用生ログおよび破損率・試行連番へ欠番なく保持しつつ主比較解析から除外し、必要機体数は別 `session_id` の新規ブロックで補填する（異セッション間の暗黙つぎはぎ再開は禁止）。
  - 屋内会場は想定初速と滑空比から逆算した最小クリアランスを確保し、設計間の投射順は `specimen_id` 単位またはラウンドロビン（ブロック化＋休憩間隔）でランダム化する。
  - 本計測前トリムは最大 `3` 回の試験投射まで・直線折り範囲での検品寸法表への歪み復元のみ（設計改変・後縁曲面カール禁止；スカイキング（Sky King）の直線折りエレボンも固定 `design_id` の折り図角からの改変・新規追加を禁止）、本計測中の再調整は禁止（全件記録）とする。
- **how_verify**: Inspection: 実験ログ監査で 24h 室内静置（境界 3）・会場実測寸法・セッション単位 10 分静置・開始/終了温湿度（℃・%RH）・同一ブロック割付・`imbalanced_block` 隔離記録・ランダム化投射順・トリム 3 回以内記録の全件充足を確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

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
  - **(2) 2 台目（条件付き Must／補助・正面/俯瞰）**: 背面カメラを用い、**視覚 LED フラッシュまたは画面内視覚クラップ同期**（音速遅延を避けるため音響同期禁止；ブロック開始・終了時および 10〜15 投ごとに実施しドリフト検証）により横ズレ・着地時刻 $t_1$ を確認する。2 台目の VFR 落ち・同期失敗が発生したブロックについて、全投擲が 1 台目画角内に着地している場合のみ 1 台目正本単独で採用し、**画角外着地が 1 件でも含まれるブロックは生存バイアス（MNAR）防止のため部分採用を禁止し、当該ブロック全体を主解析から除外（または縮退データとして隔離）** する。
  - 1 台目正本で PTS 差分が公称間隔 `±1 ms` を逸脱する動画は自動除外し、再ラベリング誤差は秒基準 **`<= 0.034 s`（60fps CFR 基準 `±2` フレーム $= 2/60 \approx 0.0333\text{ s}$ を包含）** を実測担保する。
  - 開始 $t_0$ は「指と機体の間に明確な隙間が初確認されたフレーム」、終了 $t_1$ は「機体の一部が床面に最初に接触したフレーム（滑走・バウンド除外）」と一意定義し、投射高さは物理目印＋床面基準線により `1.50 m ± 0.02 m` に制御する。動画は `REQ-DAT-005` に従い 2 箇所複製＋ハッシュ照合を行う。
- **how_verify**: Test / Inspection: 1 台目動画メタデータ検査（背面 4K 60fps CFR・PTS `±1 ms` 以内）・照明/外光遮断フリッカー確認・AF/AWB/EIS OFF 記録・視覚クラップ開始/終了ドリフト記録・再ラベリング誤差記録（$\le 0.034\text{ s}$）・2 台目欠損時の画角外ブロック隔離テスト・投射高さ記録で確認する。
- **updated_at**: `2026-12-29T14:10:00Z`

### REQ-EXP-006

- **ipa_area**: `migration`
- **why**: コアへ動画デコーダ・FFmpeg（LGPL/GPL）を持ち込まず、`mivio` の既存 2D 計測機能を疎結合活用しつつ 2 次 OLS 算出と自由度判定の正本を単一化するため。
- **what**: **外部計測ツール `mivio` との疎結合連携・Python 側 2 次 OLS 正本契約** を規定する。実機計測の標準外部ツールを **`mivio`**（同等の CFR/PTS 精度を満たす代替可）とし、ソース統合せずファイル取込のみで連携する。
  - **`mivio` 必須フィールド契約（Sidecar JSON `"1.1.0"`）**: (1) 滞空時間 11 列 TSV/CSV、および (2) サイドカー JSON（トップレベル `dict`、`schema_version == "1.1.0"` 厳密文字列固定、全必須キー省略禁止［欠損は明示的 `null`］）を出力し、取込時に `schema_version` 不一致・重複 JSON キー・`coordinate_space` 契約違反（`dict` 型・7 キー完全一致・`bool`/`int` 厳密型区別）を Fail Fast 拒否する。必須キーは以下とする：
    - **非 `null` 必須**: `schema_version`, `video.{rotation_deg, time_base_num, time_base_den, first_pts_ticks, sha256}`（`sha256` は 64 桁小文字 hex、`rotation_deg` は `rem_euclid(360)` 済整数）, `sar_num`, `sar_den`, `sar_status`（閉じた enum `"explicit" | "assumed_square"`）, `coordinate_space`（`origin: "top_left"`, `y_axis: "down"`, `sar_applied_to_raw_points: false`, `sar_applied_to_scale: true`, `sar_normalization: "scale_x_by_sar"`, `rotation_applied_to_points: true`, `pixel_center_convention: "pixel_center_half_integer"`）, `cfr_valid`（`bool`）, `pts_anomaly_frames`（配列）, `t0` オブジェクトおよび `t0.source`（閉じた enum `"detected" | "manual" | "unset"`）, `tracking_points[]`（各要素の `frame_index`, `pts_ticks`, `pts_sec`, `center_px` は非 `null` 必須）。
    - **キー必須・条件付き／任意 `null` 許容**: `t0.{frame_index, pts_ticks, pts_sec}`（`t0.source == "unset"` 時はすべて `null`、`"detected" | "manual"` 時はすべて非 `null`）, `scale_px_per_m`（OLS 実行時は非 `null` かつ `float64` 変換後も有限 `> 0` 必須）, `calibration_points_px`, `floor_line_px`, `tracking_points[].{nose_px, tail_px}`, `kinematics`（非 `null` 時は `t0_frame_index`, `t0_pts_sec` 等を含む）, `source_table`（非 `null` 時は `{format, sha256}` を含み、正本優先順位は `tracking_points[]` を 2 次 OLS 正本・11 列 TSV/CSV を滞空時間正本とする）。
  - **座標・SAR 責任境界**: `mivio` は回転適用済み・SAR 未補正・画像左上原点・Y 下向き正（`y_axis: "down"`）・`pixel_center_half_integer` 規約の生ピクセル座標（`center_px`, `nose_px`, `tail_px`, `calibration_points_px`, `floor_line_px` を含む全 `*_px` 座標）を出力し、`scale_px_per_m` には `mivio` 側で `scale_x_by_sar` 適用済みの等方ピクセル空間ユークリッド距離スケール（`sar_applied_to_scale: true`）を格納する。`milcy_alg_v2` 取込層は、(1) 全 `*_px` 座標の X 座標のみに `sar_num / sar_den`（正整数、`rotation_deg ∈ {0, 180}` 時の表示座標系横/縦比；`sar_num != sar_den` かつ `rotation_deg ∈ {90, 270}` 等の軸入替ケースは未検証歪み防止のため Fail Fast 隔離）を **1 回だけ** 乗算して等方化し（`scale_px_per_m` の二重 SAR 補正および再回転は禁止）、(2) 飛行方向符号 $s \in \{+1\text{（左→右）}, -1\text{（右→左）}\}$ と床面基準 `floor_line_px`（水平床面時は $h_k = (y_{\text{floor,raw}} - y_{k,\text{raw}}) / \text{scale\_px\_per\_m}$、2 点傾斜床面時は SAR 補正後座標で画像上側法線（$n_{y,\text{up}} > 0$）を正とした床面直線からの符号付き法線距離；床面未設定時は絶対高度 $h_0$ を `null` とし速度/加速度フィットのみ相対変位 $-y_{k,\text{raw}} / \text{scale\_px\_per\_m}$ で行う）により物理座標 $(X_N, h) = (X_N, -Z_D)$ `[m]` へ写像する。ピッチ角は SAR・Y 反転を同一適用し最小コード長ガード（$\|\mathbf{p}_{\text{nose}} - \mathbf{p}_{\text{tail}}\| \ge \epsilon_{\text{chord,px}} > 0$、設計パラメータで確保）のもと $\theta_0 = \operatorname{atan2}(y_{\text{tail,raw}} - y_{\text{nose,raw}},\ s \cdot (x_{\text{nose,raw}} - x_{\text{tail,raw}}) \cdot \text{sar\_num}/\text{sar\_den})$ とする。`sar_status == "assumed_square"` は警告フラグを下流ログ・レポートへ引き継ぎ、本番 `CAL-001` では `explicit` を推奨する。
  - **PTS 検算式・整数有理数正本時刻**: JSON パース時は重複キー（`object_pairs_hook`）および非標準定数（`NaN`/`±Infinity`、`parse_constant`）を Fail Fast 拒否し、`Fraction` 変換前に生数値トークンの桁数・指数上限（例：仮数/整数桁数および指数絶対値の上限、`pts_ticks`/`time_base` の `int64` 範囲、`tracking_points` 件数上限）を検査して DoS を防止する。全数値フィールドで `bool` 除外（`pts_sec` 等の整数表記 `0` は `int` として受理）および有限性検査を行い、`video.time_base_num > 0`・`video.time_base_den > 0`（正整数）、`video.first_pts_ticks`・`pts_ticks`（整数）、`frame_index`（非負整数）を必須検査する。Python 側の正本時刻は整数 `pts_ticks` から厳密有理数（`fractions.Fraction` または等価な整数演算）で $t_k = (\text{pts\_ticks}_k - \text{video.first\_pts\_ticks}) \cdot \text{video.time\_base\_num} / \text{video.time\_base\_den}$ として算出し、JSON 記載の `pts_sec`（`mivio` の `i128` 有理数演算・小数 9 桁 half-away-from-zero 丸め）に対し厳密有理数（または等価な整数クロス乗算）で $|\text{pts\_sec}_{\text{json}} - t_k| \le \frac{1}{2\times 10^9}\text{ s}$（$0.5\text{ ns}$）を全 `tracking_points` で検算する（不一致は Fail Fast 隔離）。全サンプルで `pts_ticks[k] >= video.first_pts_ticks`（`mivio` の `first_pts_ticks` は PTS 昇順先頭＝最小 PTS）・狭義単調増加（`pts_ticks[k+1] > pts_ticks[k]` かつ `frame_index[k+1] > frame_index[k]`）を必須検査する。トップレベル `t0.{frame_index, pts_ticks, pts_sec, source}` は 4 項目整合（`source == "unset"` は 3 値すべて `null`、`"detected" | "manual"` は 3 値すべて非 `null`・`frame_index >= 0`・`pts_ticks >= video.first_pts_ticks`・同一検算式通過、`tracking_points` に同一 `frame_index` が存在すれば `pts_ticks` 完全一致、不在時は存在する直前/直後サンプルと狭義単調整合 `prev.pts_ticks < t0.pts_ticks < next.pts_ticks`）を必須とし、`kinematics != null` 時は `t0.source != "unset"`・`kinematics.t0_frame_index == t0.frame_index`・`kinematics.t0_pts_sec` の同一検算式一致を必須とする。
  - **Python 側 2 次 OLS（実 PTS 差分基準・鉛直上向き正 $h = -Z_D$）**: `isfinite(scale_px_per_m) && scale_px_per_m > 0` および上記 PTS 検算を通過した窓内サンプル列（添字 $k = 0, \dots, n-1$、先頭 $t_{\text{start}} = t_0$・末尾 $t_{\text{end}} = t_{n-1}$、$t_{\text{mid}} = (t_{\text{start}} + t_{\text{end}})/2,\ T = t_{\text{end}} - t_{\text{start}} > 0$）に対し、同一クリップ内の共通 `time_base` を約分した整数差分先行（$d_k = \text{pts\_ticks}_k - \text{pts\_ticks}_0,\ D = \text{pts\_ticks}_{n-1} - \text{pts\_ticks}_0 > 0$ より $u_k = (2 d_k - D)/D \in [-1, 1]$、離手時刻 $t_{\text{launch}}$ の評価点 $u_{\text{launch}} = (2(\text{t0.pts\_ticks} - \text{pts\_ticks}_0) - D)/D$）または厳密有理数上で $u_k, u_{\text{launch}}$ まで算出してから `float64` 変換する（大オフセット桁落ち防止；正規化は $n \ge 2$、2 次 OLS は $n \ge 3$、標準誤差算出は $n \ge 4$ 必須で `0 <= n <= 3` は下流 4 区分判定で隔離）。水平 $X_N(u)$・鉛直上向き高度 $h(u) = -Z_D(u)$ の 2 次 OLS を解き、離手評価点 $u_{\text{launch}}$（原則 $[-1, 1]$ 内、窓外外挿は禁止）における速度逆変換 $\hat{v}_{X_N}(t_{\text{launch}}) = \frac{2}{T}(\hat{\beta}_{x,1} + 2\hat{\beta}_{x,2} u_{\text{launch}})$・鉛直上向き速度 $\hat{v}_h(t_{\text{launch}}) = \frac{2}{T}(\hat{\beta}_{h,1} + 2\hat{\beta}_{h,2} u_{\text{launch}})$・鉛直上向き加速度 $\hat{a}_h = \frac{8}{T^2}\hat{\beta}_{h,2},\ \text{SE}(\hat{a}_h) = \frac{8}{T^2}\text{SE}(\hat{\beta}_{h,2})$（NED 変換時は $v_{Z_D} = -\hat{v}_h,\ a_{Z_D} = -\hat{a}_h$；$\text{SE}(\hat{a}_h)$ 算出には $n \ge 4,\ \nu = n-3 \ge 1$ 必須）から $v_0, \gamma_0 = \operatorname{atan2}(\hat{v}_h, \hat{v}_{X_N}), \theta_0, \alpha_0 = \theta_0 - \gamma_0$（無風前提）, $h_0$・`fit_residual_px` を正本算出する。鉛直 2 次項は揚力作用中のため **自由フィット（$-g/2$ 固定禁止）＋鉛直上向き加速度 $\hat{a}_h$ の物理的上下限（具体閾値は [handoff_experiment_protocol.md](./handoff_experiment_protocol.md) 第 1 節で事前登録凍結）による異常隔離** とする。
  - **フレーム数 $n$ の 4 区分判定（厳密有理数正本 $t_k$ 基準）**: 時間窓閾値比較は厳密有理数閉区間（`[47/500, 53/250] s` $= [0.10 - 0.006,\ 0.20 + 0.012]\text{ s}$、`REQ-EXP-005` の PTS ジッタ `±1 ms/frame` × 区間数 6〜12 と整合）で行う。`0 <= n <= 3`（検出なし `n == 0` を含む）は `ols_insufficient_frames` として隔離、`4 <= n <= 6` は `ols_low_dof_warning` を付与して `CAL-001` から除外（生ログは保持）、`7 <= n <= 13` かつ実時間幅 $\Delta t_{\text{ols}} = t_{\text{end}} - t_{\text{start}} \in [47/500,\ 53/250]\text{ s}$（60fps CFR 時 `frame_idx_max - frame_idx_min <= 12` を AND 補助条件とし、許容幅外は `ols_window_span_out_of_range` 隔離）を推奨・`CAL-001` 採用、`n >= 14` は離手フレーム `t0`（`t0.source != "unset"`・非 `null` 必須、`unset` は隔離）起点の $0 \le t_k - t_{\text{launch}} \le 53/250\text{ s}$ **かつ先頭最大 13 点（`0 <= frame_idx - t0_idx <= 12`）** へ切り出し（許容幅外は `ols_window_span_out_of_range` 隔離）、切り出し後点数 `n_win` と同一許容幅 $\Delta t_{\text{ols}} \in [47/500,\ 53/250]\text{ s}$ に対し `0 <= n_win <= 3` / `4..6` / `7..13` を再適用する（フレームレート異常は `REQ-EXP-005` の区間 PTS 差分 $1/60 \pm 0.001\text{ s}$ 検査で検知・隔離する）。
  - **境界 1 疎通条件**: 紙飛行機 0 投のまま「本番同色の白い A4 紙片＋本番録画設定（4K 60fps HEVC）＋実背景」の 1 クリップを `mivio` で処理した実出力サンプルでスキーマ `"1.1.0"` 疎通（非空・NaN/Inf なし・PTS 検算通過・検証用領域隔離）を通過する。
  - 取込時は必須欠損・形式不正・重複キー・`schema_version` / `coordinate_space` 不一致・`cfr_valid=false`・PTS 検算不一致・`pts_ticks < video.first_pts_ticks`・`pts_ticks`/`frame_index` 非単調・`t0`/`kinematics` 不整合・非正方 SAR の 90°/270° 回転・負の滞空時間・物理的に不可能な加速度異常を黙殺せずエラー記録・隔離する。
- **how_verify**: Test: 実録画 1 クリップ由来の `mivio` `"1.1.0"` 実出力取込成功、Python 2 次 OLS・PTS 検算単体テスト（厳密有理数 $t_k$ 算出・$|\text{pts\_sec}_{\text{json}} - t_k| \le 0.5\text{ ns}$ 境界［中間丸め・`pts_sec: 0` 整数表記・`pts_ticks == first_pts_ticks`・負の `first_pts_ticks`・大オフセット整数差分正規化］・$u \in [-1,1]$ 中点正規化・$\frac{8}{T^2}$ 逆変換・$n \ge 4$・厳密有理数閉区間 $[47/500, 53/250]\text{ s}$・全 `*_px` 1 回 SAR 補正＋Y 反転と左右飛行方向符号 $s$・`scale_px_per_m` 非二重補正・`scale_px_per_m > 0`・`n >= 14` の窓＋`0 <= frame_idx - t0_idx <= 12` 切り出し＆切り出し後 $\Delta t_{\text{ols}}$ 再適用・鉛直自由フィット）、および異常注入テスト（欠損・重複キー・`bool`/非整数/巨大指数/非有限・`schema_version`/`coordinate_space` 不一致・VFR・`pts_sec` 改竄 `> 0.5 ns`・`pts_ticks < first_pts_ticks`・`pts_ticks`/`frame_index` 非単調・`t0`/`kinematics` 不整合［`t0_frame_index` 不一致含む］・`n >= 14` かつ `t0` 未設定・非正方 SAR の 90°/270° 回転・負の滞空時間・加速度異常）の 100% 隔離テストで確認する。
- **updated_at**: `2026-12-30T16:30:00Z`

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
