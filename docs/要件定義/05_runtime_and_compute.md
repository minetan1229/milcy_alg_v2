# 5. 動作環境・計算資源・クラウドバースト連携要件（`runtime_and_compute`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 用語・記号正本: [glossary.md](./glossary.md)

## 5.1 ランタイム・OS・単一ソース構成（`REQ-ENV-001`〜`002`）

### REQ-ENV-001

- **ipa_area**: `environment`
- **why**: Windows / Linux の環境差や CUDA マイナーバージョン差による数値ズレ・開発品質劣化を防ぎ、Python＋C++20/CUDA 単一ソースを GPU 非搭載 CI でも安定検証するため。
- **what**: **ランタイム・OS・2 言語構成・静的解析ゲート** を規定する。
  - **2 言語単一ソース構成**: **Python `3.12.x` オーケストレーション ＋ C++20/CUDA 単一ソース計算コア**（`FP64` Gate A/A+ と `FP32` Gate B を同一ロジック・高精度/単精度切替およびステートレス乱数で実現；ライセンスおよび Eigen/CUDA 非同梱規約の単一正本は `REQ-SCP-007` を参照）とする。
  - **数値決定論・浮動小数点契約**: ロックファイルで Python 依存を固定し、`tf32_enabled: false` 等の決定論フラグを明示制御する。暗黙の `fast-math`・FMA 縮約・非正規化数フラッシュ（FTZ）を禁止し、IEEE 準拠の除算・平方根精度維持および浮動小数点 `atomicAdd` 等の非決定並列リダクション禁止を必須とする。独自 `compile_commands.json` パーサ構築は不採用とし、ビルド定義ファイルの必須フラグ検査テストおよび丸め差回帰テスト（同一環境での厳密一致とクロスプラットフォームでの `rtol`/`atol` 許容差を分離評価）で担保する（具体フラグ文字列・許容差は [handoff_basic_design.md](./handoff_basic_design.md) 第 3 節へ委譲）。
  - **CUDA 実行時バージョン**: **`CUDA 12.4` 以上 `13.0` 未満（`12.x` 系）** を要求する（非同梱規約は `REQ-SCP-007` 参照）。
  - **OS 非依存範囲と CI 実行分離**: OS 非依存の適用範囲はコア物理・探索ソースおよび入出力データ仕様（UTF-8・LF・相対パス）とする。毎 PR の必須 CI は Linux（`ubuntu-latest`）CPU 互換ジョブで Phase 0〜基本 CI を完結可能とし（Windows 互換検証はローカル実機または手動トリガへ分離）、CUDA 丸め差回帰テストおよび GPU 実行検証は GPU ランナー（境界 1 以降または別ジョブ）へ分離する。
  - **静的解析ゲート**: 静的解析・フォーマット合格をマージ前必須ゲートとする。
- **how_verify**: Test: Windows / Linux クリーン環境でのロックファイル再現構築・ビルド定義必須フラグ検査を含む CPU 互換 CI 合格・GPU 環境での CUDA `12.4 <= version < 13.0`（`12.x` 系）＆`tf32_enabled: false`＆丸め差回帰テスト（同一環境厳密一致 vs クロスプラットフォーム `rtol`/`atol` 分離）・静的解析 100% 合格で確認する。
- **updated_at**: `2026-12-31T16:30:00Z`

### REQ-ENV-002

- **ipa_area**: `environment`
- **why**: v1 の多重バックエンド保守地獄を防ぎつつ、GPU 非搭載環境での単体・Gate A/A+ 検証を無理なく維持するため。
- **what**: **単一ソース CPU 互換境界** として、CPU 実行は C++20/CUDA 単一ソースの共通計算ロジックから透過的にビルド・動作し、物理式の重複実装を生まない範囲のみ許容する。CPU 専用の別物理実装は禁止する。
- **how_verify**: Inspection: コードベース監査で物理評価バックエンドが単一ソース 1 系統のみ、CPU 専用重複物理実装が 0 件であることを確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

## 5.2 計算資源・安全床・クラウド連携・再現性・RTO（`REQ-RES-001`〜`006`）

### REQ-RES-001

- **ipa_area**: `availability`
- **why**: OS や特定端末に縛られず、日常作業併用と計算専用稼働を任意端末で安全に切り替えられるようにするため。
- **what**: **OS 非依存の汎用ロールプロファイル** として、特定 OS・端末への固定紐付けを行わず、すべての端末で OS 非依存の共通リソース監視抽象（具体ライブラリ選定は [handoff_basic_design.md](./handoff_basic_design.md) 第 2 節参照）により 2 プロファイルを任意選択できること。
  - **(1) `interactive`（日常作業併用・既定）**: OS 低優先度（Win: Below Normal / POSIX: `nice`）＋並列ワーカー上限＋自プロセス RAM/VRAM 最大確保量上限＋空き SSD 警告 `max(30 GB, 総容量 5%)`。
  - **(2) `dedicated`（計算専用）**: 通常優先度＋熱試験確定のワーカー上限＋空き SSD 警告 `max(80 GB, 総容量 5%)`。
  - **稼働中切替と再起動復帰**: 稼働中切替は現在チャンク完了後のグレースフル適用とし、再起動・クラッシュ復帰時は端末固有設定の `boot_default_profile`（既定 `interactive`、ヘッドレス専用機のみ明示 opt-in で `dedicated`）へ復帰する。
- **how_verify**: Test: Windows / Linux 双方で両プロファイルの負荷試験（2 時間以上）・稼働中切替・`boot_default_profile` 再起動復帰テストで確認する。
- **updated_at**: `2026-12-31T16:30:00Z`

### REQ-RES-002

- **ipa_area**: `availability`
- **why**: 計算専用モードであっても熱損傷・OOM・ディスク枯渇・電源抜去によるデータ破損を確実に防ぐため。
- **what**: **解除不可の絶対安全床** として、プロファイルにかかわらず以下 4 項目を常時維持する。
  - **(1) GPU 熱保護ヒステリシス**: `85°C` 以上または連続熱スロットリング検知で減速/休止、`75°C` 以下で復帰（センサ取得不可時はワーカー数半減＋警告へフェイルセーフ）。
  - **(2) OOM 回避最小空き床**: RAM `2 GB`・VRAM `0.5 GB`。
  - **(3) 空き SSD 強制停止床**: `interactive` は `max(20 GB, 3%)`、`dedicated` は `max(50 GB, 3%)`。
  - **(4) AC 電源抜去安全停止（簡易ポーリング）**: 専用の `PowerMonitor` 抽象および動的チャンクサイズ $B$ 自動調整は不採用とし、固定チャンク境界（1 チャンク目安 `<= 60 秒`、具体値・監視 API は [handoff_basic_design.md](./handoff_basic_design.md) 第 2 節へ委譲）での簡易バッテリー状態ポーリング（取得不可／`None` 時は起動時に 1 回のみ警告ログを出力し以後は AC 前提で継続）により、バッテリー駆動遷移検知時に新規投入を停止し、現チャンク完了時にチェックポイントフラッシュして一時停止する。
- **how_verify**: Test: 温度模擬注入（85°C/75°C・取得不可フェイルセーフ）・空き容量強制停止模擬・簡易バッテリーポーリング（`None` 時起動 1 回警告含む）による固定チャンク境界安全停止テストで全 4 項目合格を確認する。
- **updated_at**: `2026-12-31T16:30:00Z`

### REQ-RES-003

- **ipa_area**: `availability`
- **why**: 常時 2 台 LAN 同期の過剰複雑化を避け、サブ PC 1 台完結を主系としつつ任意単一ノードクラウドへの安全なチェックポイント引き継ぎを保証するため。
- **what**: **1 台完結・単一ライター・チェックポイント引き継ぎ契約層** として、システムはサブ PC 1 台単独で全機能完結することを必須とする（常時 2 台 LAN 並列は不採用）。境界 3-b の任意クラウドバーストへ備え、初期から以下 4 点を必須固定する。
  - **(1) 単一ライター原則**: 同一 `run_id` への同時書き込みを禁止し、チェックポイント受け渡しによる非同時引き継ぎのみとする。
  - **(2) 論理 ID シード決定論性**: ホスト・GPU・実行順に依存しない論理 ID シード（シード値記録必須）。
  - **(3) 追記専用チャンク形式**: `chunk_id` / `parent_run_id` / `schema_version` / `physics_version` / `cal_set_hash` / `phase_tag`（`provisional` / `smoke_checked` / `calibrated`） / `sha256` 冪等キーを必須付与する。
  - **(4) 3 点一致検証ゲート**: 再開時は起動前にローカル dry-run で **`schema_version`・`physics_version`・`cal_set_hash`** の 3 点一致を検証し、不一致時または `calibrated` 以外のクラウド投入は即時拒否する。
- **how_verify**: Test: 1 台単独通し実行、チェックポイント引き継ぎ再開テスト、および 3 点不一致／`provisional` 投入の即時拒否テストで確認する。
- **updated_at**: `2026-12-31T16:30:00Z`

### REQ-RES-004

- **ipa_area**: `availability`
- **why**: クラウド GPU バースト時の青天井課金・停止後ストレージ課金・未校正モデルでの浪費・強制 `destroy` 時の課金累計巻き戻りを構造的に防ぐため。
- **what**: **任意単一ノードクラウドバースト（例：Vast.ai RTX 4090）の条件付き Must Gate** を規定する。Stage 1 計算目標はウォールタイム `1 か月` とする。
  - **解禁条件（Unlock 4/4）と人間専用権限**: 境界 3-a 完了（`calibrated` 確定）かつ ① Gate A/A+/B 合格、② 境界 3-a MVP 確定＆`cal_set_hash` 凍結、③ ローカル単機ベンチマークによる所要時間・費用見積もり完了（`eval_cap_global` / `trajectory_cap_global` / `gpu_wall_hours_cap` / `eval_cap_cloud` / `usd_cap` / `timeout_minutes` の初期値を実測根拠付きで確定）、④ ローカル dry-run チェックポイント引き継ぎ検証および最小単価・最短 TTL での自動 `destroy`・外部追記台帳加算の実動作スモークテスト合格、の 4 条件すべてを満たした場合のみ解禁する。クラウド本番インスタンス作成・課金操作は人間専用（`max_instances = 1`、AI は構成・dry-run まで）とする。
  - **2 段コスト安全弁**: **プロバイダ側プリペイド残高／課金ハード上限およびデッドマン TTL を必須の一次防波堤**、外部監視および API 経由自動 `destroy` を二次安全弁とし、停止時は `stop` でなくストレージ課金が残らない `destroy` を実行する（ローカル時の `destroy` は禁止）。
  - **ソフト停止と `grace_*` 契約**: 有効な各上限の `0 <= grace_* < cap` を起動時 `isfinite` Fail Fast 検証（非クラウド時はクラウド系 3 組 `eval_cap_cloud` / `usd_cap` / `timeout_minutes` と対応 `grace_*` を検証除外）したうえで、ローカルは `eval_cap_global - grace_eval_global` / `trajectory_cap_global - grace_trajectory_global` / `gpu_wall_hours_cap - grace_gpu_wall_hours` 到達時、クラウドは加えて `eval_cap_cloud - grace_eval_cloud` / `usd_cap - grace_margin` / `timeout_minutes - grace_minutes` 到達時に新規投入を止め最大 `180 秒` ドレイン・チェックポイント退避する。
  - **ハード停止と異常親凍結連動**: 下記統一停止式のいずれか到達で猶予なく即時停止する（クラウド時は `eval_cap_cloud`・`usd_cap`・`timeout_minutes` を含む全上限到達で即時 `destroy` し課金停止最優先）。`REQ-OPS-003` の異常親凍結後にアイドル／未解消 TTL を超過した場合も自動 `destroy` へ連動させる。
  - **RPO と巻き戻り防止**: クラウド外部同期 RPO は上限 `30 分`・目標 `15 分` とし、強制 `destroy` 時の損失許容は未同期の探索チェックポイント・アーカイブ進捗に限定する。課金累計 `usd_spent`（境界 3-b 全クラウドセッション通算・物理改訂時もリセット不可）および全通算資源カウンタは外部追記専用台帳への単調永続化・プロバイダ請求 API 突合により巻き戻りを禁止する（`usd_spent` は GPU 本体＋アタッチ済みストレージ含む総時間単価×経過時間で未同期分を保守加算し `max(usd_spent_prev, reconciled_total)` を維持、API 一時障害時も 0 扱いせず保守加算継続；各通算資源カウンタも復旧時に未反映分を保守上界加算）。
  - **統一停止式とフェイルセーフ**: ハード停止条件は `eval_total_global >= eval_cap_global or trajectory_equiv_count >= trajectory_cap_global or gpu_wall_hours >= gpu_wall_hours_cap or (is_cloud and (eval_total_cloud >= eval_cap_cloud or usd_spent >= usd_cap or elapsed_minutes >= timeout_minutes))` とする（カウンタ定義は `REQ-SCP-005` / `CAL-002` 同一、`eval_total_cloud` は `eval_total_global` に包含、`elapsed_minutes` は各クラウドセッション起動からの単調クロック経過時間）。セッション種別（`local` / `cloud`）未設定・未知値または評価対象項のうち 1 項でも `!isfinite(x)` の場合は即時フェイルセーフ停止する（非クラウド時はクラウド系 3 項を評価・`isfinite()` 検査から除外）。
- **how_verify**: Test / Inspection: Unlock 4/4 未達時の実行ブロックテスト（全 6 上限初期値の実測根拠確認含む）、クラウド投入前 dry-run 検証、一次防波堤＋二次安全弁（`grace_*` Fail Fast 検証・ソフトドレイン／ハード即時 `destroy`・異常親凍結 TTL 連動）設定記録、`!isfinite(x)` 1 項注入フェイルセーフ停止テスト、および `usd_spent`・全通算資源カウンタの未同期分保守加算・巻き戻り防止テストで確認する。
- **updated_at**: `2026-12-31T16:30:00Z`

### REQ-RES-005

- **ipa_area**: `performance`
- **why**: 1 台実行・別端末／クラウド引き継ぎの数値一致を、GPU 非決定論性や CRN・シード重複なしに正しく検証するため。
- **what**: **再現性 4 ルールと一致許容基準** として、(1) 単機再現保証、(2) 論理 ID シード決定論性＋シード空間（`seed_search` vs `seed_oos`）分離＋チャンク冪等性キー・3 点一致検証、(3) 欠損・二重カウント 0 件、(4) 環境メタデータ（OS・Python・CUDA・GPU・決定論フラグ・コミット SHA）全件記録を満たすこと。一致許容は 3 区分とする。
  - **(a) 同機種・同精度・同一シード**: 同一ビルド条件の単一ステップ／非カオス基準軌道回帰はビット完全一致または **`<= 4 ULP`** とする。ULP 基準は対象精度の IEEE 754 ULP として $m = \max(|a|, |b|)$ で定義し（$m = \pm 0.0$ は最小正非正規化数：FP32 $2^{-149}$・FP64 $2^{-1074}$、有限非最大域 $m < \text{max\_float}$ は上位隣接間隔、最大有限値 $m = \text{max\_float}$ は下位隣接間隔、$a, b$ 非有限時は即 FAIL；算出実装詳細は [handoff_basic_design.md](./handoff_basic_design.md) 第 3 節へ委譲）、明示的なコンパイラ・アルゴリズム変更時のみ単一ステップ／非カオス基準軌道で FP32 相対誤差 $\le 10^{-4}$（FP64 $\le 10^{-6}$）かつ全軌道滞空時間の $\text{CVaR}_{10}$ 差 $\le \max(0.02\text{ s}, 0.01 \lvert\text{ref}\rvert)$ を許容する。
  - **(b) 異機種 GPU（例：ローカル vs クラウド）・同一乱数系列（CRN）**: 低・中・高滞空レジームおよび失速近傍エリート候補の 4 層層別抽出（各層最小 $n_h \ge 16$・全体最小 $n \ge 64$ 設計）を標本単位とし、許容幅 $\Delta_i = \max(0.05\text{ s}, 0.02 \lvert\text{ref}_i\rvert)$ で正規化した無次元差 $r_i = d_i / \Delta_i$ に対する同等性区間 $[-1, +1]$ の paired TOST（各片側 $\alpha = 0.05$［90% 両側 CI］、$\sigma_r$ 検出力 80% 確認；差分分散ゼロ時は $|\bar{r}| < 1$ で合格）に加え、数値一致監視（最大絶対差・レジーム別バイアス・Spearman $\rho$ / Kendall $\tau$）を並列監視する。
  - **(c) 別シード独立比較**: $\text{CVaR}_{10}$ 許容差または unpaired TOST とし、Wasserstein 距離は物理単位の参考記録（非ゲート）として併記する。
- **how_verify**: Test: 基準軌道誤差テスト（同一ビルド bit-exact/`<= 4 ULP`［対象精度 IEEE 754 ULP・最大有限値境界・非有限値即 FAIL 含む］・FP32/FP64）、シード空間分離テスト、$\text{CVaR}_{10}$ 許容差テスト、paired TOST レポート（4 層層別抽出・無次元差 $r_i$ 同等性区間 $[-1, +1]$・差分分散ゼロ時 $|\bar{r}| < 1$・数値一致並列監視）、および unpaired TOST レポートで確認する。
- **updated_at**: `2026-12-31T16:30:00Z`

### REQ-RES-006

- **ipa_area**: `availability`
- **why**: 障害復旧や別端末移行時の停止時間上限を明確にし、大容量動画コピーによる現実乖離を防ぐため。
- **what**: **障害復旧時間目標（RTO）** として、(1) 探索プロセスのクラッシュ・電源断からの自動再開は **`5 分` 以内**、(2) 動画実体を除いた **軽量コピーによる別端末での探索再開は `30 分` 以内**（コピー完了後のマニフェスト検証・インデックス再構築・起動含む）とする。大容量動画を含むフルコピーの転送時間は容量比例とし、30 分 RTO の対象外とする。
- **how_verify**: Test: 強制終了からの再開時間計測（$\le 5\text{ 分}$）および別端末軽量コピー再開時間計測（$\le 30\text{ 分}$）で確認する。
- **updated_at**: `2026-12-27T17:30:00Z`
