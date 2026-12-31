# 5. 動作環境・計算資源・クラウドバースト連携要件（`runtime_and_compute`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 用語・記号正本: [glossary.md](./glossary.md)

### REQ-ENV-001

- **ipa_area**: `environment`
- **why**: Windows / Linux の環境差や CUDA マイナーバージョン差による数値ズレ・開発品質劣化を防ぎ、Python＋C++20/CUDA 単一ソースを GPU 非搭載 CI でも安定検証するため。
- **what**: **ランタイム・OS・2 言語構成・静的解析ゲート** を規定する。
  - 構成は **Python `3.12.x` オーケストレーション ＋ C++20/CUDA 単一ソース計算コア**（`FP64` Gate A/A+ と `FP32` Gate B を同一ロジック・高精度/単精度切替およびステートレス乱数で実現、**Eigen 直接依存禁止**）とする。
  - ロックファイルで Python 依存を固定し、`tf32_enabled: false` 等の決定論フラグを明示制御する。暗黙の `fast-math` および FMA 縮約を禁止し、ビルド設定ファイルの文字列検索ではなく **`compile_commands.json` または詳細ビルドログから実効コンパイラフラグ（`-Xcompiler` 経由のホスト側 `-ffp-contract=off`［MSVC は `/fp:strict`］および CUDA `-ftz=false -prec-div=true -prec-sqrt=true --fmad=false`、浮動小数点 `atomicAdd` 等の非決定並列リダクション禁止を含み、SPDX 依存台帳または `.d` depfile / `/showIncludes` ヘッダ走査で推移的依存に Eigen を含む場合のみ `-DEIGEN_MPL2_ONLY` を必須とする）** を自動検証するアサーションと丸め差回帰テストで担保する。
  - CUDA ランタイムおよび `nvidia-*-cu12` は `REQ-SCP-007` に従い配布物へ非同梱とし、実行時環境に **`CUDA 12.4` 以上 `13.0` 未満（`12.x` 系）** を要求する。
  - OS 非依存の適用範囲はコア物理・探索ソースおよび入出力データ仕様（UTF-8・LF・相対パス）とする。毎 PR の必須 CI は Linux（`ubuntu-latest`）CPU 互換ジョブで Phase 0〜基本 CI（ホスト C++ ビルド設定アサーション＋CUDA ビルド定義の静的アサーション含む）を完結可能とし（Windows 互換検証はローカル実機または手動トリガに分離して Actions 無料枠を保全）、CUDA 実行時の丸め差回帰テストおよび GPU 実行検証は GPU ランナー（境界 1 以降または別ジョブ）へ分離する。
  - 静的解析・フォーマット合格をマージ前必須ゲートとする。
- **how_verify**: Test: Windows / Linux クリーン環境でのロックファイル再現構築・CPU 互換 CI（`compile_commands.json`/詳細ログからの実効フラグ検証含む）合格・GPU 環境での CUDA `12.4 <= version < 13.0`（`12.x` 系）＆`tf32_enabled: false`＆丸め差回帰テスト・静的解析 100% 合格で確認する。
- **updated_at**: `2026-12-31T04:05:00Z`

### REQ-ENV-002

- **ipa_area**: `environment`
- **why**: v1 の多重バックエンド保守地獄を防ぎつつ、GPU 非搭載環境での単体・Gate A/A+ 検証を無理なく維持するため。
- **what**: **単一ソース CPU 互換境界** として、CPU 実行は C++20/CUDA 単一ソースの共通計算ロジックから透過的にビルド・動作し、物理式の重複実装を生まない範囲のみ許容する。CPU 専用の別物理実装は禁止する。
- **how_verify**: Inspection: コードベース監査で物理評価バックエンドが単一ソース 1 系統のみ、CPU 専用重複物理実装が 0 件であることを確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

### REQ-RES-001

- **ipa_area**: `availability`
- **why**: OS や特定端末に縛られず、日常作業併用と計算専用稼働を任意端末で安全に切り替えられるようにするため。
- **what**: **OS 非依存の汎用ロールプロファイル** として、特定 OS・端末への固定紐付けを廃止し、すべての端末で共通コード（`psutil`＋`pynvml`/`nvidia-smi` 抽象）により 2 プロファイルを任意選択できること。
  - **(1) `interactive`（日常作業併用・既定）**: OS 低優先度（Win: Below Normal / POSIX: `nice`）＋並列ワーカー上限＋自プロセス RAM/VRAM 最大確保量上限＋空き SSD 警告 `max(30 GB, 総容量 5%)`。
  - **(2) `dedicated`（計算専用）**: 通常優先度＋熱試験確定のワーカー上限＋空き SSD 警告 `max(80 GB, 総容量 5%)`。
  - 稼働中切替は現在チャンク完了後のグレースフル適用とし、再起動・クラッシュ復帰時は端末固有設定の `boot_default_profile`（既定 `interactive`、ヘッドレス専用機のみ明示 opt-in で `dedicated`）へ復帰する。
- **how_verify**: Test: Windows / Linux 双方で両プロファイルの負荷試験（2 時間以上）・稼働中切替・`boot_default_profile` 再起動復帰テストで確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

### REQ-RES-002

- **ipa_area**: `availability`
- **why**: 計算専用モードであっても熱損傷・OOM・ディスク枯渇・電源抜去によるデータ破損を確実に防ぐため。
- **what**: **解除不可の絶対安全床** として、プロファイルにかかわらず以下 4 項目を常時維持する。
  - **(1) GPU 熱保護ヒステリシス**: `85°C` 以上または連続熱スロットリング検知で減速/休止、`75°C` 以下で復帰（センサ取得不可時はワーカー数半減＋警告へフェイルセーフ）。熱休止中はウォッチドッグへ `thermal_paused` ハートビートを送信してハング誤検知を防ぎつつ連続休止時間に有界上限を設ける（クラウド実行時は熱休止中も `timeout_minutes`・`usd_spent`・`gpu_wall_hours` に計上し、休止上限超過時はローカル一時停止またはクラウド自動 `destroy`［`REQ-RES-004` 連動］へ遷移する）。
  - **(2) OOM 回避最小空き床**: RAM `2 GB`・VRAM `0.5 GB`。
  - **(3) 空き SSD 強制停止床**: `interactive` は `max(20 GB, 3%)`、`dedicated` は `max(50 GB, 3%)`。`ENOSPC` または強制停止床近接時は、`pending` 診断エビデンスおよび動画書き込みを最優先で停止して最小メタデータチェックポイントのフラッシュ領域を確保する（クラウド実行時は `REQ-RES-004` の自動 `destroy` へ連動）。
  - **(4) AC 電源抜去安全停止**: `PowerMonitor` 抽象＋端末設定 `power_source_policy ∈ {assume_ac, unknown_warn, ignore}` を持ち、バッテリー駆動遷移検知から `30 秒` 以内に新規投入停止＋高速探索はウォームアップ実測から `T_target <= 10 秒` となる動的チャンクサイズ $B$（固定値禁止、AC 30 秒停止に対し 20 秒以上の余裕確保）境界でチェックポイントフラッシュして一時停止する。
- **how_verify**: Test: 温度模擬注入（85°C/75°C・取得不可フェイルセーフ・`thermal_paused` ハートビート・熱休止上限超過時のローカル停止／クラウド `destroy`）・空き容量強制停止模擬（`ENOSPC`/停止床近接時の診断/動画優先停止＋最小チェックポイント退避含む）・動的チャンク $B$（`<= 10 秒`）＆AC 抜去 30 秒以内停止テストで全 4 項目合格を確認する。
- **updated_at**: `2026-12-31T12:55:00Z`

### REQ-RES-003

- **ipa_area**: `availability`
- **why**: 常時 2 台 LAN 同期の過剰複雑化を廃止し、サブ PC 1 台完結を主系としつつ任意単一ノードクラウドへの安全なチェックポイント引き継ぎを保証するため。
- **what**: **1 台完結・単一ライター・チェックポイント引き継ぎ契約層** として、システムはサブ PC 1 台単独で全機能完結することを必須とする（常時 2 台 LAN 並列は不採用）。境界 3-b の任意クラウドバーストへ備え、初期から以下 4 点を必須固定する。
  - **(1) 単一ライター原則**: 同一 `run_id` への同時書き込みを禁止し、チェックポイント受け渡しによる非同時引き継ぎのみとする。
  - **(2) 論理 ID シード決定論性**: ホスト・GPU・実行順に依存しない論理 ID シード（シード値記録必須）。
  - **(3) 追記専用チャンク形式**: `chunk_id` / `parent_run_id` / `schema_version` / `physics_version` / `cal_set_hash` / `phase_tag`（`provisional` / `smoke_checked` / `calibrated`） / `sha256` 冪等キーを必須付与する。
  - **(4) 3 点一致検証ゲート**: 再開時は起動前にローカル dry-run で **`schema_version`・`physics_version`・`cal_set_hash`** の 3 点一致を検証し、不一致時または `calibrated` 以外のクラウド投入は即時拒否する。
- **how_verify**: Test: 1 台単独通し実行、チェックポイント引き継ぎ再開テスト、および 3 点不一致／`provisional` 投入の即時拒否テストで確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

### REQ-RES-004

- **ipa_area**: `availability`
- **why**: クラウド GPU バースト時の青天井課金・停止後ストレージ課金・未校正モデルでの浪費・強制 `destroy` 時の課金累計巻き戻りを構造的に防ぐため。
- **what**: **任意単一ノードクラウドバースト（例：Vast.ai RTX 4090）の条件付き Must Gate** を規定する。Stage 1 計算目標はウォールタイム `1 か月` とする。
  - **解禁条件（Unlock 4/4）**: 境界 3-a 完了（`calibrated` 確定）かつ ①Gate A/A+/B 合格、②境界 3-a MVP 確定＆`cal_set_hash` 凍結、③ローカル単機ベンチマークによる所要時間・費用見積もり完了（この時点で `eval_cap_global` / `trajectory_cap_global` / `gpu_wall_hours_cap` / `eval_cap_cloud` / `usd_cap` / `timeout_minutes` の初期値を実測根拠付きで確定）、④ローカル dry-run でのチェックポイント引き継ぎ検証および最小単価・最短 TTL での自動 `destroy`・外部追記台帳加算の実動作スモークテスト合格（最短 TTL スモークは `timeout_minutes > ceil(T_min / 60)` を満たすか明示的なスモーク専用プロファイル例外を使用）をすべて満たした場合のみ解禁する。クラウド本番インスタンス作成・課金操作は人間専用（`max_instances = 1`、AI は構成・dry-run まで）とする。
  - **3 層コスト／障害防御とソフト/ハード停止分離**:
    - **第 1 層（インフラ一次防波堤・必須）**: **プロバイダ側プリペイド残高／課金ハード上限** に加え、健全進捗時のみ延長する **短期スライディングリース** と延長不可の **絶対ハードデッドマン TTL** を分離設定する（`abs_deadman_ttl_minutes >= timeout_minutes + ceil(T_min / 60) + destroy_margin_minutes`、`destroy_margin_minutes >= 5`、$T_{\min} = T_{\text{drain}}(180\text{ s}) + T_{\text{flush}}(\ge 30\text{ s})$）。
    - **第 2 層（外部監視・API 自動 `destroy`・ソフト／ハード停止分離）**: 停止時は `stop` でなくストレージ課金が残らない `destroy` を実行する（ローカル時の `destroy` は禁止）。実行モードは判別共用体スキーマ `execution_mode ∈ {"local", "cloud"}` で厳格検証し（`local` 時はクラウド系 3 組 `eval_cap_cloud`/`usd_cap`/`timeout_minutes` および対応 `grace_*` を検証対象から除外）、起動時 `isfinite` Fail Fast 検証として、`grace_minutes >= T_min / 60`（`< timeout_minutes`）、`grace_gpu_wall_hours >= T_min / 3600`（`< gpu_wall_hours_cap`）、`isfinite(hourly_rate_total) && hourly_rate_total > 0` かつ `grace_usd >= hourly_rate_total * (T_min / 3600)`（`< usd_cap`）、整数件数 `grace_eval_global` / `grace_eval_cloud` / `grace_trajectory_global >= 1`（`< cap`）を必須とする。**ソフト停止**は全指標で **`>=`**（`x >= cap - grace_*`）判定とし、ローカルは `eval_cap_global - grace_eval_global` / `trajectory_cap_global - grace_trajectory_global` / `gpu_wall_hours_cap - grace_gpu_wall_hours` 到達時、クラウドは加えて `eval_cap_cloud - grace_eval_cloud` / `usd_cap - grace_usd` / `timeout_minutes - grace_minutes` 到達時に新規投入を止め最大 `180 秒`（$T_{\text{drain}}$）ドレイン＋有界タイムアウト $T_{\text{flush}}$ でチェックポイント退避を行う。**ハード停止**は下記統一停止式のいずれか到達で猶予なく即時停止し、クラウド時は `eval_cap_cloud`・`usd_cap`・`timeout_minutes` を含む全上限到達で即時 `destroy` し課金停止を最優先する。
    - **全一時停止／異常停止経路のクラウド自動 `destroy` TTL 統一連動**: `REQ-OPS-003`（`pending` 異常親凍結・`degenerate_constant_output`・評価窓内非有限値混入）、`REQ-OPS-004`（システムエラー一時停止・2 段階全滅ガード一時停止）、`REQ-RES-002`（熱休止上限超過・SSD 停止床到達）、および本要件第 3 層の **外部同期バックプレッシャ一時停止** の **全一時停止／停止経路** を共通パラメータ `cloud_pause_destroy_ttl_minutes >= 0`（`0` は即時 `destroy`、ハード停止または絶対デッドマン TTL との最速成立優先；`degenerate_constant_output` は `REQ-OPS-003` 規定に従いフォールバック継続禁止・最小診断 PUT 完了次第即時 `destroy`［待機上限は `min(T_flush または専用短 TTL, cloud_pause_destroy_ttl_minutes)`］）へ連動させる。停止時のチェックポイントフラッシュは有界タイムアウト $T_{\text{flush}}$ のベストエフォートとし、I/O・SSD 障害が `destroy` 実行をデッドロックさせない構造とする。
  - **第 3 層（外部追記台帳・冪等再開・RPO と巻き戻り防止）**: 動的チャンク単位（`<= 10 秒`）の **ローカル永続化** と、外部オブジェクトストレージへの **PUT ＋原子的台帳マニフェスト更新（`sha256` 冪等キー付与）** を分離し、外部同期周期は Young/Daly 近似 $I_{\text{ckpt}}^* \approx \sqrt{2CL}$（$C$: 外部同期所要時間、$L$: 想定障害間隔；目安 `5〜10 分`、RPO 上限 `RPO_cap_minutes = 30`［`[min]`］・目標 `15 分` 以内）とする。未同期経過時間が `min(RPO_cap_minutes, grace_minutes)` を超過したか外部同期が連続失敗した場合はバックプレッシャとして新規評価投入を一時停止する（クラウド実行時は上記 `cloud_pause_destroy_ttl_minutes` へ連動）。強制 `destroy` 時の損失許容は未同期の探索チェックポイント・アーカイブ進捗に限定し、課金累計 `usd_spent` および通算資源カウンタ（`eval_total_global` / `eval_total_cloud` / `trajectory_equiv_count` / `gpu_wall_hours`）は外部追記専用台帳への単調永続化およびプロバイダ請求 API 突合により巻き戻りを禁止する（`usd_spent` は未同期分を GPU 本体＋アタッチ済みストレージ含む総時間単価×経過時間で保守加算し `max(usd_spent_prev, reconciled_total)` で単調非減少を維持、API 一時障害時も 0 扱いせず保守加算継続；各通算資源カウンタも強制 `destroy` 復旧時に単調クロックリセット耐性［起動時刻・台帳最終同期時刻の壁時計差分との保守上限］を備えた `unsynced_elapsed * observed_upper_rate` または未同期バッチ上限の保守上界加算式で単調性を保証）。`usd_spent` は境界 3-b 全クラウドセッション通算累計とし物理改訂時もリセット不可とする。
  - **統一停止式と再開プリフライト**: ハード停止条件は `eval_total_global >= eval_cap_global or trajectory_equiv_count >= trajectory_cap_global or gpu_wall_hours >= gpu_wall_hours_cap or (is_cloud and (eval_total_cloud >= eval_cap_cloud or usd_spent >= usd_cap or elapsed_minutes >= timeout_minutes))` とする（各カウンタ定義は `REQ-SCP-005` / `CAL-002` と同一、`eval_total_cloud` は `eval_total_global` に包含、`elapsed_minutes` は各クラウドセッション起動からの単調クロック経過時間）。セッション種別（`execution_mode ∈ {"local", "cloud"}`）が未設定または未知値の場合は即フェイルセーフ停止とし、**評価対象となる各項のうち 1 項でも `!isfinite(x)` の場合は即時フェイルセーフ停止** する（非クラウド時はクラウド系 3 項を評価・`isfinite()` 検査の両方から除外する）。さらに **再開ループの冒頭（GPU・クラウドインスタンス確保前）に再開プリフライト検査** を必須実行し、(i) 上記 6 ハード停止条件がいずれも未達、(ii) `REQ-RES-003` の 3 点一致検証通過かつ `phase_tag == "calibrated"`、(iii) クラウド実行時は残余予算が `usd_cap - usd_spent > max(min_session_startup_cost, grace_usd)` を厳密に満たすことを検証し、不適合時はインスタンス起動前に非ゼロ終了する。
- **how_verify**: Test / Inspection: Unlock 4/4 未達時の実行ブロックテスト（全 6 上限初期値の実測根拠・最短 TTL スモーク条件確認含む）、クラウド投入前 dry-run・再開プリフライト検査（予算枯渇／3 点不一致時のインスタンス起動前拒否）、第 1 層（プリペイド/ハード上限/スライディングリース＆絶対デッドマン TTL）・第 2 層（`execution_mode` 判別共用体・`grace_usd` 等 $T_{\min}$ 下限 Fail Fast・`>=` ソフトドレイン／ハード即時 `destroy`・全一時停止経路の `cloud_pause_destroy_ttl_minutes` 連動・有界 $T_{\text{flush}}$ デッドロック回避）・第 3 層（Young/Daly 外部同期＋バックプレッシャ・`!isfinite(x)` 1 項注入フェイルセーフ停止・`usd_spent` および全通算資源カウンタの保守上界加算・巻き戻り防止）テストで確認する。
- **updated_at**: `2026-12-31T12:55:00Z`

### REQ-RES-005

- **ipa_area**: `performance`
- **why**: 1 台実行・別端末／クラウド引き継ぎの数値一致を、GPU 非決定論性や CRN・シード重複なしに正しく検証するため。
- **what**: **再現性 4 ルールと一致許容基準** として、(1) 単機再現保証、(2) 論理 ID シード決定論性＋シード空間（`seed_search` vs `seed_oos`）分離＋チャンク冪等性キー・3 点一致検証、(3) 欠損・二重カウント 0 件、(4) 環境メタデータ（OS・Python・CUDA・GPU・決定論フラグ・コミット SHA）全件記録を満たすこと。一致許容は 3 区分とする。
  - **(a) 同機種・同精度・同一シード**: 同一ビルド条件の単一ステップ／非カオス基準軌道回帰はビット完全一致（または `<= 4 ULP`；`ulp(m)` は対象精度の IEEE 754 ULP として $m = \max(|a|, |b|)$ で定義し、FP64 は `math.ulp(m)`、FP32 は binary32 の `ulp_f32(m)` を正本とする（有限非最大域 $m < \text{max\_float}$ で上位隣接間隔 `nextafter(m, +inf) - m`［$m = \pm 0.0$ は最小正非正規化数：FP32 $2^{-149}$・FP64 $2^{-1074}$］、最大有限値 $m = \text{max\_float}$ では下位隣接間隔 `m - nextafter(m, 0)`［`np.spacing(FLT_MAX)` / `np.spacing(DBL_MAX)` の `inf` 返却を回避］；$a, b$ 非有限時は即 FAIL））を基本とし、明示的なコンパイラ・アルゴリズム変更時のみ単一ステップ／非カオス基準軌道で FP32 相対誤差 $\le 10^{-4}$（FP64 $\le 10^{-6}$）かつ全軌道滞空時間の $\text{CVaR}_{10}$ 差 $\le \max(0.02\text{ s}, 0.01 \lvert\text{ref}\rvert)$ を許容する。
  - **(b) 異機種 GPU（例：ローカル vs クラウド）・同一乱数系列（CRN）**: 機体設計を標本単位とする対応のある（paired）TOST（$\Delta = \max(0.05\text{ s}, 0.02 \lvert\text{ref}\rvert)$, $\alpha = 0.05$, 最小 $n \ge 64$ 設計＋$\sigma_{\text{diff}}$ 検出力 80% 確認）に加え、最大絶対差・レジーム別バイアス・順位相関（Spearman $\rho$ / Kendall $\tau$）を並列監視する。
  - **(c) 別シード独立比較**: $\text{CVaR}_{10}$ 許容差または対応なし TOST。Wasserstein 距離は物理単位の参考記録（非ゲート）として併記する。
- **how_verify**: Test: 基準軌道誤差テスト（同一ビルド bit-exact/`<= 4 ULP`［対象精度ごとの `ulp(max(|a|,|b|))`（FP64: `math.ulp`、FP32: binary32 `ulp_f32`）基準］・FP32/FP64）、シード空間分離テスト、$\text{CVaR}_{10}$ 許容差テスト、および paired/unpaired TOST レポートで確認する。
- **updated_at**: `2026-12-31T02:10:00Z`

### REQ-RES-006

- **ipa_area**: `availability`
- **why**: 障害復旧や別端末移行時の停止時間上限を明確にし、大容量動画コピーによる現実乖離を防ぐため。
- **what**: **障害復旧時間目標（RTO）** として、(1) 探索プロセスのクラッシュ・電源断からの自動再開は **`5 分` 以内**、(2) 動画実体を除いた **軽量コピーによる別端末での探索再開は `30 分` 以内**（コピー完了後のマニフェスト検証・インデックス再構築・起動含む）とする。大容量動画を含むフルコピーの転送時間は容量比例とし、30 分 RTO の対象外とする。
- **how_verify**: Test: 強制終了からの再開時間計測（$\le 5\text{ 分}$）および別端末軽量コピー再開時間計測（$\le 30\text{ 分}$）で確認する。
- **updated_at**: `2026-12-27T17:30:00Z`
