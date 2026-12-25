# milcy_alg_v2 Architecture Decision Records（ADR）

本書は `基本設計/TODO.md` の M0（T-01〜T-05）で合意・6/6 独立監査を通過した設計方針の正本記録です。

## ADR-1（T-01）：データ基盤の Phase 1A 最小コア vs Phase 1B 拡張の境界
- **ステータス**：確定（2026-12-25 / 6/6 独立監査 PASS・ユーザー合意済み）
- **対象要件**：`REQ-DAT-001..005`

### 決定（Phase 1A 必須コア — 最初から妥協なし）
1. **3 分割＋パス制約（`REQ-DAT-001`）**：`Git` / `DATA_ROOT` / `RUNTIME_ROOT`（ext4 `0700`/`0600`）、2 階層 short-ID（Phase 1B `.zst` 等接尾辞余白を含め `<=120` 文字）、Windows 予約語禁止・symlink 禁止。
2. **不変 ID 鎖・セグメント封印・隔離（`REQ-DAT-003/004` コア）**：
   - `design_id`（不変 `split: calibration|held_out_readonly|generated`）→ `print_batch_id` → `specimen_id` → `flight_trial_id`（12+1 Crockford Base32 Luhn mod 32、A4 印刷パック・検査シートで印字済みラベル自動出力を前提とし現場手書き転記を最小化）。
   - `0444` 封印はクローズ済みセグメントファイル単位、`tombstone` は新規セグメント追記のみ（封印済みファイルの `chmod +w` 禁止、原本動画への `ffmpeg` 上書き禁止）。
   - **Sky King（`held_out_readonly`）**：専用メディアへの物理オフライン格納（通常アンマウント）を基本とし、オンライン配置時も開封ラッパー経由で自動 append-only 監査ログ（日時・実行者・コード SHA・使用回数）を記録。
   - **`smoke/` 隔離領域**：本番領域と完全分離し、`0444` 封印・tombstone・PC 外退避の対象外（上書き・削除自由）。
3. **正本 JSONL 共通エンベロープ＋2 層 manifest（`REQ-DAT-001/002` コア）**：
   - UTF-8（BOM なし）・LF 終端・1 行 1 完全 JSON。初回レコードから `schema_version` (`"1.0"`)・`primary_epoch` (`1` 固定)・`commit_seq`（1 始まり厳密単調増加 64-bit 整数、1B SQLite 再構築キー `UNIQUE(primary_epoch, commit_seq)`）・`op` (`"upsert"|"tombstone"`)・`tombstone`・`recorded_at_utc` を必須出力。
   - `manifest_core.json` / `manifest_media.json` に `uncompressed_sha256`・`uncompressed_size_bytes`・`compression: "none"`・`min_commit_seq` / `max_commit_seq` / `record_count` を記録。コミット順は **media 検証 → `manifest_media` 確定 → `manifest_core` 確定**（原子的置換 `tmp -> fsync -> (0444) -> rename -> dir fsync`）。
   - `manifest_media.json` は `archived_external_verified` / `excluded_by_replica_scope`（Main PC 10–15 GB 枠での意図的未同期＝非 ERROR） / `absent_unverified`（ERROR） / `corrupt_hash_mismatch`（ERROR）を分離。
4. **ローカル 1 コマンド退避・手動アンカー・容量しきい値（`REQ-DAT-005` 1A 床）**：
   - Compute PC（800GB）正本＋**実験回ごとのローカル 1 コマンド**で「封印→USB 回 ID 別追記専用コピー＆SHA-256 照合→PC 外転記用 1 行（`manifest_core.json` 生バイト列 SHA-256＋UTC＋`commit_seq`）出力」を実行。
   - 軽量な `manifest_core.json` / `manifest_media.json` は 1 行アンカーと一緒に PC・USB 外へ手動 1 コピー退避。
   - リストア検証は **初回退避直後＋Sky King 封印直後＋Phase 1A 終了時** にサンプリング実施。Compute PC 空き **20% 未満** で手動 2 コピー目＋`media_archive_stub` 化、または T-22b 前倒しを強制発動。
5. **単一 `primary` 固定＋故障時手動昇格（`REQ-DAT-001`）**：
   - Compute PC＝`primary`、Main PC＝`replica_readonly`（RO SFTP pull・10–15 GB 枠）。Compute PC 故障時は USB 最新退避から復元＋`primary_epoch +1` で手動昇格。

### Phase 1B へ先送り（T-22b で解放）
- SQLite3 派生インデックス＆`VACUUM INTO` RO 同期（1A は JSONL 直接走査）
- 自動ハッシュチェーン＋自動 off-PC ルートアンカー＋`zstd` セグメント自動圧縮（元 manifest 不変＋`compressed_sha256` 別追記＋1A 凍結 manifest を `genesis_ref` 接続）
- 3-2-1 クラウド暗号化自動化（`rclone cryptcheck` / `systemd` タイマー / 月次 `--verify-only` 訓練）
- `primary_epoch` 自動フェイルオーバー制御

## ADR-2（T-02）：物理モデルの段階投入とアブレーション順
- **ステータス**：確定（2026-12-25 / 6/6 独立監査 PASS・ユーザー合意済み）
- **対象要件**：`REQ-PHY-001..005`, `REQ-DOM-001..007`, `CAL-001..003`

### 決定
1. **Stage P0（初回縦串ベースライン — M3 T-17/18/20b）**：
   - 6DOF 剛体運動方程式（クォータニオン毎ステップ正規化、右手法 `+x/+y/+z`、単一 `<typename Real>`、RK4 固定刻み、全定数 `Real(...)` 規約で `0-implicit-FP64 SASS` 維持）。
   - 質量・慣性：AST パネル質量分布から慣性テンソル（`I_xx, I_yy, I_zz, I_xz`）を算出＋実測質量・実測 CG で校正。
   - 空力ベースライン：対称・剛体パネル VLM（ゼロ厚み AST・Biot-Savart 正則化コア半径 `epsilon`）＋各パネル制御点の局所速度 `V + omega x r_i` 評価（動安定減衰）＋高迎角失速ブレンド＆剥離抗力フロア（`~ sin^2(alpha)`、必要に応じ Polhamus 渦揚力項）＋基本摩擦抗力 `C_D0`。
   - アーキテクチャ契約：6DOF 積分器との境界を `AeroModel(State6DOF, GeometrySpec, EnvParams) -> (Force, Moment, Diagnostics)`（C++20 Concept / Strategy）とし、P0〜P3 の切替はコンパイル時ポリシー（`SymmetryPolicy`, `GroundPolicy`, `BucklingPolicy`）＋`if constexpr`＋カーネル外側ディスパッチでゼロコスト消去。
2. **Stage P0.5〜P4（M4 T-21a：固定 Phase 1A Calibration-6 LOO 分割上で順次アブレーション）**：
   - **P0.5**：Morris（`r=20`）早期 1 次スクリーニングで非支配パラメータを早期固定（後続 Sobol 次元 `k -> k'` 圧縮）。
   - **P1**：Plan B-3 構造座屈（`gamma=0.85` 再検証）。RK4 サブステップ内チャタリング防止のためステップ単位ラッチまたは平滑遷移とし、連続空力モデルと分離して独立検証可能にする。
   - **P2**：`sigma_asym` 左右非対称性・ミラー VLM 拡張（半翼 `N x N` -> 左右フル `2N x 2N`）。
   - **P3**：地面効果。まず解析的近似（`h/b <= 1.0` ゲート＋最小高度クランプ `h_eff = max(h, h_min)`）で LOO 寄与を判定し、有意時のみ鏡像法（`2N x 2N` 行列のまま Biot-Savart 核内へ鏡像渦を畳み込む）へ昇格。
   - **P4**：採択済み構成に対して drop-one 再確認（主要ペア交互作用確認含む）を実施後モデル構造を凍結し、縮小 `k'` で Sobol（`N=512..2048`）を実施・ハッシュ凍結（-> T-21b の 1-shot Sky King 判定）。
   - ※ `CVaR_10` 評価用の確率摂動・RQMC はモデル凍結後の M5 探索フェーズ（`T-22a`）に属する。
3. **各段（P1〜P3）の採否ゲート（Occam ＆ 過学習防止）**：
   - 採用条件：固定 Calibration-6 LOO 上で (1) 平均誤差が事前定義の最小改善幅 `Delta` 以上改善、かつ (2) 最悪 fold の退行が許容上限以内。
   - 不採用時：改善なし／悪化なら即座に不採用（ポリシー無効へロールバック）とし、次段は直前の採択済みベースラインに対して評価。

## ADR-3（T-03）：`native/` 境界スモークと RK4 本体の切り分け
- **ステータス**：確定（2026-12-25 / 6/6 独立監査 PASS・ユーザー合意済み）
- **対象要件**：`REQ-PHY-002`, `REQ-ENV-001`, `REQ-SCP-004/006/007`

### 決定
1. **Stage N0：最小 `native/` CUDA 境界スモーク（M2 `T-12` — 前提：`T-03, T-13a` のみ、`T-10` 待ちなし）**：
   - **実行・開発境界**：CUDA ビルド・実行（`T-17` の `nvcc build-only` 含む）はすべて Compute PC（Debian 12・RTX 4060 SM89）の pinned OCI コンテナ専用。Main PC（Win11/WSL2）は `MILCY_ENABLE_CUDA=OFF` または Python スタブで型チェック・lint・CPU テストを完結させ、Compute PC への同期→OCI 実行は単一コマンド化する。
   - **ビルド配管・ABI 固定**：`scikit-build-core` (Apache-2.0) + `nanobind` (BSD-3-Clause) + CMake/Ninja。`project(... LANGUAGES CXX)` かつ `MILCY_ENABLE_CUDA=ON` 時のみ `enable_language(CUDA)` とし、コア（`EIGEN_MPL2_ONLY`：N0 はヘッダ解決 1 行のみ、`MPL-2.0` 手動例外台帳登録）・CUDA カーネル・`nanobind` バインディングの 3 層へ分離。`CMAKE_CUDA_RUNTIME_LIBRARY Shared`、`CMAKE_CUDA_ARCHITECTURES 89-real`、OCI 上の `STABLE_ABI` 採否・`CMAKE_CUDA_HOST_COMPILER`・`_GLIBCXX_USE_CXX11_ABI` を固定。
   - **スモーク内容**：物理ロジックなしの最小 `float32` カーネル（線形変換＋除算/`sqrt`/`sin`/`cos` プローブ）を `B=1` と `B=4096` の連続 SoA バッチで Python → `nanobind` → SM89 往復し、ゼロコピーと H2D+kernel+D2H 下限壁時計時間を記録。
   - **合格条件（自動ゲート）**：
     - 数値・ビルド：`--use_fast_math` 禁止、`--ftz=false --prec-div=true --prec-sqrt=true`、`--fmad` 方針固定、`float`/`double` 両 TU で `-Wdouble-promotion` 相当を含む警告ゼロビルド。
     - SASS 0-implicit-FP64：`float` カーネル TU に対しシンボル単位で `D*` / `F2F.*F64` / `DMNMX` 0 件＋ネガティブテスト（意図的 `double` 定数混入で必ず FAIL）通過。
     - `TF32=off` 契約：cuBLAS/Tensor Core 経路の初期化契約を固定（実計算検証は Tensor Core 使用時／N1 に割当）。
     - `nanobind` 境界：`device` / `c_contig` / `dtype` の厳格制約、不正 `dtype`・非連続配列の拒否、CUDA エラーの Python 例外変換を通過。
     - ライセンス・非同梱：`readelf -d`（`DT_NEEDED`/`RUNPATH`）＋`nm`（`libcudart_static` 非混入）＋`.whl` アーカイブ内容検査（`libcudart*.so` 非同梱、`auditwheel` 自動バンドル不使用）を通過。
2. **Stage N1：6DOF＋VLM RK4 本体統合（M3 `T-17` → `T-18`）**：
   - **着手ゲート**：`T-12` PASS＋`T-17`（CPU FP64 Gate A 物理 5 検証＋Compute PC OCI での `nvcc build-only` 警告ゼロ）PASS＋`T-13b`（GPU ロック・温度/AC ガード）稼働。
   - **Gate B 数値整合（`T-18`）**：ADR-2 Stage P0 の `AeroModel` Strategy＋`if constexpr` を CUDA `Real=float` で実体化し、N0 同一の SASS 0-implicit-FP64 自動ゲート通過後、単発 RHS / 1 ステップ RK4 の局所誤差と多ステップ累積誤差を分離して Gate A vs Gate B の `atol/rtol` 整合を確認する。

## ADR-4（T-04）：隔離 `n=3` スモーク実験と 1-cam / 2-cam 適用範囲
- **ステータス**：確定（2026-12-25 / 6/6 独立監査 PASS・ユーザー合意済み）
- **対象要件**：`REQ-EXP-001..006`, `CAL-001..003`, `REQ-OPS-002/003`

### 決定
1. **`mivio` ↔ `milcy_alg_v2` 責務境界とスキーマ強制**：
   - `mivio`（Windows Rust+egui+FFmpeg）は単眼 60fps 2D 座標 `(u, v)`・`frame_idx`・`camera_id`・`is_cfr` / `pts_delta_jitter_ms` / `dropped_frames`・LED 同期イベント（`led_sync_frame`）の出力に限定。
   - `milcy_alg_v2`（Python）側が 2 カメラ間の LED サブフレーム同期・空間較正・3D 三角測量・集計を担当。`is_cfr == false` または計測区間内欠損 `Δt > 0.20 s` は自動 `quarantine`。
   - 二重 fail-closed 隔離：ID 本体は ADR-1 の正規 `12+1` を維持し、全データに `dataset_tier: "smoke" | "production"`・`conditioning_24h: "omitted" | "verified"`・`camera_mode: "1cam" | "2cam_led_sync"` を必須付与。本番集計・`CAL-001`・CI はパス・メタデータのいずれか 1 つでも不整合なら即非ゼロ停止。
2. **隔離 `n=3` スモーク試験（M3 `T-19`）**：
   - 代表 1 機体×`n=3` で「A4 印刷→製作→実測質量/CG→2-cam LED 同期撮影→`mivio` 抽出→3D 再構成（T-15 基準クリア）→異常値/欠損検出→Compute PC `DATA_ROOT/smoke/` 保存＋`0444` 封印/退避 dry-run」を完走させる。
   - 24 時間調湿は省略可（`conditioning_24h: "omitted"` 刻印、本番較正流用禁止、温湿度ログのスキーマ疎通必須）。
3. **1-cam vs 2-cam の適用境界**：
   - 1-cam 許容：(a) `T-14` の 2D 縦方向 `a_x_mps2`（`Δt_max=0.20 s`）・CFR 疎通確認（奥行きパース誤差のため定量空力比較への流用禁止）、(b) Phase 1C 実機対決の滞空時間デュエル限定（`t_min_rel=0.25 s`）。`CAL-001` / 3D 同定ローダーは `1cam` を fail-closed 拒否。
   - 2-cam LED 同期必須：本番 Calibration-6（`T-20a`, `CAL-001`）および全 3D 試験。T-15 で 3D スケール復元誤差・再投影誤差 RMS・LED サブフレーム同期残差（`|Δt_sync| <= 1–2 ms` 目安）・シャッター速度（`1/500s` 以下目安）・ローリングシャッター配置拘束を確定・ロック。
4. **本番 Calibration-6 死守ラインと 1 人運用プロトコル（`T-20a`）**：
   - 各機体 `n_specimen >= 8`（＋同時調湿の予備個体 `n_spare`）× `k_valid = 4` 有効投射。24 時間調湿（許容時間窓は T-19 完了時にロック、無風確認、温湿度/気圧ログ）＋個体ごとの実測質量（0.01 g 級）・実測 CG。
   - 1 セッション＝全 6 機体×1〜2 個体の乱塊法（RCBD・ランダム投擲順）＋ローリング調湿。連続録画＋LED イベント区切りを許容し、セッション前後に静的マーカーで較正健常性を確認。セッション直後に軽量自動 QC（フレーム欠落・LED 同期・3D 再構成率・`k_valid=4` 到達）を回し、NG 時は当日中に再投射。
   - 撮影/同期ミスと投擲由来の `bad_release`（事後匿名 0.2 s クリップ判定または 2-cam 初期運動学しきい値）を別コード管理。破損個体の早期引退基準とデータ保持/差し替えルール（生存バイアス防止）を固定し、Sky King（`held_out_readonly`）は `T-21a` 凍結まで未開封・未参照を厳守。

## ADR-5（T-05）：Vast.ai / マルチノード先送り境界と最小契約
- **ステータス**：確定（2026-12-25 / 6/6 独立監査 PASS・ユーザー合意済み）
- **対象要件**：`REQ-RES-002..005`, `REQ-SCP-005`, `REQ-SEC-001`, `REQ-DOM-006`

### 決定
1. **初期設計（Phase 1A / 基本設計 Phase 1〜3）で固定する最小契約（5 点）**：
   - **CRN 対応 Stateless RNG 契約**：評価摂動用 `crn_key = (run_seed, phase, tier, split, replicate_idx, substream_id)`（`design_id` 非依存・乱数消費順序の分岐非依存）と、設計固有乱数用 `design_key = (run_seed, phase, design_content_hash, ...)` を分離（導出手順バージョン固定）。`design_id` は正規化パラメータ由来の内容アドレス ID とし、冪等重複排除キーを `(run_seed, phase, tier, split, design_content_hash, replicate_idx)` に固定。
   - **純粋 Worker I/O 境界と安全シリアライズ**：ワーカーは `EvalTask`（論理参照のみ・絶対パス不可）→ `EvalResult`（`task_id`・`input_spec_hash`・`artifact_sha256`・メトリクス・`eval_eq`・実行来歴）を返すステートレス評価ユニットとし、`DATA_ROOT` 保存は呼び出し側（`LocalStore` アダプタ）に限定。境界シリアライズは JSON / Parquet / `.npz(allow_pickle=False)` 等の安全形式のみとし、`pickle`・秘匿情報・`mivio` 個人データ・Sky King データの混入を初期から禁止（Zone A＝Tailscale/WG/SSH Ed25519・WSL2 `127.0.0.1`/VPN IP 限定、Zone B＝完全隔離）。
   - **評価会計・実行来歴・停止条件の分離**：1 次停止条件は機種非依存の `eval_eq`（`N_max = min(100_000, N_budget)`・`N_stag_start = floor(0.25 * N_max)`）とし、`raw_gpu_hours` / `USD_cap` / `wall_clock_cap` と分離。帳簿レコードに `sm_arch`・`eval_tier`・換算係数バージョン・数値環境ダイジェスト（OCI/CUDA/FP 設定）を Phase 1A から必須記録し、リトライ/中断時の計上ルールを固定。
   - **Tier 3 SM89 再評価原則**：M1〜M3 のローカル検証では「実行アーキテクチャ記録＋比較時警告」に留める。M5 探索で異種 GPU を併用する場合、Tier 1–2 は昇格マージン付きで異種許容し、Tier 3（最終候補・比較仲裁）は必ず SM89（Compute PC RTX 4060 または Vast.ai RTX 4090 SM89）で再評価する。
   - **軽量単機パリティ検証（M2〜M3 の最小テスト）**：ネットワーク分散 CI の代わりに、単機で (1) 空ディレクトリでの `DATA_ROOT` 非参照動作、(2) 同一 `crn_key` の異設計間一致、(3) 単一実行 vs 2 チャンク分割実行の結果・`eval_eq` 合算一致、の最小テストを回す。
2. **条件発動まで完全凍結・先送り（T-22b で解放）**：
   - **発動条件（`REQ-RES-004` Conditional Must）**：Phase 1B キャンペーン累計（基準ベンチマーク換算実績または計画事前見積もり）が `> 168 rtx4060_eq_gpuh` に達したとき（80% 到達で準備アラート）、または明示的バースト要求時のみ解放（「単一クラウドノード借用」→「マルチノード分散」の 2 段階解放可）。それまでは Compute PC 単独で完結。
   - **凍結対象**：Vast.ai RTX 4090 実行スクリプト、Zone B 短 TTL Pre-signed URL（`0600` `tmpfs`/stdin・ログマスク）、2 層デッドマンスイッチ、複数ノードスケジューラ、`primary_epoch` 自動フェイルオーバー、ネットワーク分散 CI。
   - **解放時必須ゲート（Unlock Checklist — 初回クラウド起動前に全通過必須）**：(1) 2 層デッドマンスイッチ実働テスト通過、(2) `USD_cap` / プリペイド上限・通知確認、(3) Zone B Pre-signed URL 最小権限/TTL ＆ Zone A 秘匿情報非持込確認、(4) 中断チェックポイント復旧確認。

