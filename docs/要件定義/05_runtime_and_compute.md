# 5. 動作環境・計算資源・クラウドバースト連携要件（`runtime_and_compute`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 用語・記号正本: [glossary.md](./glossary.md)

### REQ-ENV-001

- **ipa_area**: `environment`
- **why**: Windows / Linux の環境差や CUDA マイナーバージョン差による数値ズレ・開発品質劣化を防ぎ、Python＋C++20/CUDA 単一ソースを GPU 非搭載 CI でも安定検証するため。
- **what**: **ランタイム・OS・2 言語構成・静的解析ゲート** を規定する。
  - 構成は **Python `3.12.x` オーケストレーション ＋ C++20/CUDA 単一ソース計算コア**（`FP64` Gate A/A+ と `FP32` Gate B を同一ロジック・高精度/単精度切替およびステートレス乱数で実現；ライセンスおよび Eigen/CUDA 非同梱規約の単一正本は `REQ-SCP-007` を参照）とする。
  - ロックファイルで Python 依存を固定し、`tf32_enabled: false` 等の決定論フラグを明示制御する。暗黙の `fast-math`・FMA 縮約（ホスト側 `-ffp-contract=off`［MSVC は `/fp:strict`］、CUDA `-ftz=false -prec-div=true -prec-sqrt=true --fmad=false`）および浮動小数点 `atomicAdd` 等の非決定並列リダクションを禁止する。独自の `compile_commands.json` パーサ構築は不採用とし、ビルド定義ファイル（`CMakeLists.txt` 等）の必須フラグ検査テストおよび丸め差回帰テスト（同一環境での厳密一致とクロスプラットフォームでの `rtol`/`atol` 許容差を分離評価；許容差具体値は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲）で担保する。
  - CUDA 実行時環境は **`CUDA 12.4` 以上 `13.0` 未満（`12.x` 系）** を要求する（非同梱規約は `REQ-SCP-007` 参照）。
  - OS 非依存の適用範囲はコア物理・探索ソースおよび入出力データ仕様（UTF-8・LF・相対パス）とする。毎 PR の必須 CI は Linux（`ubuntu-latest`）CPU 互換ジョブで Phase 0〜基本 CI を完結可能とし（Windows 互換検証はローカル実機または手動トリガに分離して Actions 無料枠を保全）、CUDA 実行時の丸め差回帰テストおよび GPU 実行検証は GPU ランナー（境界 1 以降または別ジョブ）へ分離する。
  - 静的解析・フォーマット合格をマージ前必須ゲートとする。
- **how_verify**: Test: Windows / Linux クリーン環境でのロックファイル再現構築・ビルド定義必須フラグ検査を含む CPU 互換 CI 合格・GPU 環境での CUDA `12.4 <= version < 13.0`（`12.x` 系）＆`tf32_enabled: false`＆丸め差回帰テスト（同一環境厳密一致 vs クロスプラットフォーム `rtol`/`atol` 分離）・静的解析 100% 合格で確認する。
- **updated_at**: `2026-12-31T13:00:00Z`

### REQ-ENV-002

- **ipa_area**: `environment`
- **why**: v1 の多重バックエンド保守地獄を防ぎつつ、GPU 非搭載環境での単体・Gate A/A+ 検証を無理なく維持するため。
- **what**: **単一ソース CPU 互換境界** として、CPU 実行は C++20/CUDA 単一ソースの共通計算ロジックから透過的にビルド・動作し、物理式の重複実装を生まない範囲のみ許容する。CPU 専用の別物理実装は禁止する。
- **how_verify**: Inspection: コードベース監査で物理評価バックエンドが単一ソース 1 系統のみ、CPU 専用重複物理実装が 0 件であることを確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

### REQ-RES-001

- **ipa_area**: `availability`
- **why**: OS や特定端末に縛られず、日常作業併用と計算専用稼働を任意端末で安全に切り替えられるようにするため。
- **what**: **OS 非依存の汎用ロールプロファイル** として、特定 OS・端末への固定紐付けを廃止し、すべての端末で OS 非依存の共通インターフェース（実装例：`psutil`＋`pynvml`/`nvidia-smi` 等［informative］）により CPU/RAM/VRAM/SSD 監視および優先度制御を行い、2 プロファイルを任意選択できること。
  - **(1) `interactive`（日常作業併用・既定）**: OS 低優先度（Win: Below Normal / POSIX: `nice`）＋並列ワーカー上限＋自プロセス RAM/VRAM 最大確保量上限（`REQ-RES-002` の最小空き床 RAM `2 GB`・VRAM `0.5 GB` を常時割り込まない範囲で端末別に設定）＋空き SSD 警告 `max(30 GB, 総容量 5%)`。
  - **(2) `dedicated`（計算専用）**: 通常優先度＋熱試験確定のワーカー上限＋空き SSD 警告 `max(80 GB, 総容量 5%)`。
  - 稼働中切替は現在チャンク完了後のグレースフル適用とし、再起動・クラッシュ復帰時は端末固有設定の `boot_default_profile`（既定 `interactive`、ヘッドレス専用機のみ明示 opt-in で `dedicated`）へ復帰する。
- **how_verify**: Test: Windows / Linux 双方で両プロファイルの負荷試験（2 時間以上；異常終了 0 件・後半 1 時間の定常状態 RSS 増加 `<= 5%` かつ単調増加傾向なし `[仮定/要確認: OI-10]`・`REQ-RES-002` 安全床違反 0 件を合格条件とする）・稼働中切替・`boot_default_profile` 再起動復帰テストで確認する。
- **updated_at**: `2027-01-01T10:22:00Z`

### REQ-RES-002

- **ipa_area**: `availability`
- **why**: 計算専用モードであっても熱損傷・OOM・ディスク枯渇・電源抜去によるデータ破損を確実に防ぐため。
- **what**: **解除不可の絶対安全床** として、プロファイルにかかわらず以下 4 項目を常時維持する。
  - **(1) GPU 熱保護ヒステリシス**: `85°C` 以上または連続熱スロットリング検知で減速/休止、`75°C` 以下で復帰（センサ取得不可時はワーカー数半減＋警告へフェイルセーフ）。
  - **(2) OOM 回避最小空き床**: RAM `2 GB`・VRAM `0.5 GB`（いずれかを下回った場合は新規評価バッチの投入を即時停止し、進行中チャンクの縮小または緊急チェックポイント退避のうえ安全一時停止する）。
  - **(3) 空き SSD 強制停止床**: `interactive` は `max(20 GB, 3%)`、`dedicated` は `max(50 GB, 3%)`（いずれかを下回った場合は新規評価および診断エビデンス書込を即時停止し、最小限の停止メタデータのみ記録して非ゼロ終了コードで停止するとともに `REQ-OPS-005` 緊急通知を発報する。万一停止メタデータ書込時に `ENOSPC` が発生した場合は書込失敗を標準エラーへ出力のうえ既存データ破壊を防いで即時非ゼロ終了する）。
  - **(4) AC 電源抜去安全停止（簡易ポーリング）**: 専用の `PowerMonitor` 抽象および動的チャンクサイズ $B$ 自動調整は不採用とし、固定チャンク境界（1 チャンク目安 `<= 60 秒`、具体値は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲・[open_issues.md](./open_issues.md) `OI-05` 追跡）での簡易電源状態確認（実装例: `psutil.sensors_battery()` 等［informative］。取得不可／`None` 時は起動時に 1 回のみ警告ログを出力し以後は AC 前提で継続）によりバッテリー駆動遷移検知時に新規投入を停止し、現チャンク完了時にチェックポイントフラッシュして一時停止する（バッテリー遷移中に単一チャンクが上限目安の 2 倍を超過または応答停止した場合は強制打ち切りし、直前完了チェックポイントから再開可能な状態で安全停止する）。なお (1)〜(3) のセンサ監視は有界な定期周期で評価し、閾値超過検知から新規投入停止までの応答上限（目安 `<= 15 秒` `[仮定/要確認: OI-10]`、固定チャンク内完了時は次チャンク抑止）を満たすこと。
- **how_verify**: Test: 温度模擬注入（85°C/75°C・取得不可フェイルセーフ）・空き容量強制停止模擬（`ENOSPC` 発生時の即時非ゼロ終了含む）・簡易バッテリーポーリング（`None` 時起動 1 回警告含む）による固定チャンク境界安全停止テストで全 4 項目合格を確認する。
- **updated_at**: `2027-01-01T10:22:00Z`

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
  - **解禁条件（Unlock 4/4）**: 境界 3-a 完了（`calibrated` 確定）かつ ①Gate A/A+/B 合格、②境界 3-a MVP 確定＆`cal_set_hash` 凍結、③ローカル単機ベンチマークによる所要時間・費用見積もり完了（この時点で 1 か月目標から逆算した必要評価スループット下限・非動画データ［チェックポイント/カタログ/監査ログ］のディスク増加見込と `REQ-RES-002` 空き床の整合、ならびに `eval_cap_global` / `trajectory_cap_global` / `gpu_wall_hours_cap` / `eval_cap_cloud` / `usd_cap` / `timeout_minutes` の初期値を実測根拠付きで確定）、④ローカル dry-run でのチェックポイント引き継ぎ検証および最小単価・最短 TTL での自動 `destroy`・外部追記台帳加算の実動作スモークテスト合格をすべて満たした場合のみ解禁する。クラウド本番インスタンス作成・課金操作は人間専用（`max_instances = 1`、AI は構成・dry-run まで）とする。
  - **2 段コスト安全弁とソフト/ハード停止分離**: **プロバイダ側プリペイド残高／課金ハード上限およびプロバイダ側デッドマン TTL を必須の一次防波堤**、外部監視および API 経由の自動 `destroy` を二次安全弁とする。停止時は `stop` でなくストレージ課金が残らない `destroy` を実行し、**ソフト停止（有効な各上限に対応する `0 <= grace_* < cap` を起動時 `isfinite` Fail Fast 検証［非クラウド時はクラウド系 3 組 `eval_cap_cloud`/`usd_cap`/`timeout_minutes` および対応 `grace_*` を検証対象から除外］したうえで、ローカルは `eval_cap_global - grace_eval_global` / `trajectory_cap_global - grace_trajectory_global` / `gpu_wall_hours_cap - grace_gpu_wall_hours` 到達時、クラウドは加えて `eval_cap_cloud - grace_eval_cloud` / `usd_cap - grace_margin` / `timeout_minutes - grace_minutes` 到達時に新規投入を止め最大 `180 秒` ドレイン・チェックポイント退避；ローカル時の `destroy` は禁止）** と **ハード停止（下記統一停止式のいずれか到達で猶予なく即時停止、クラウド時は `eval_cap_cloud`・`usd_cap`・`timeout_minutes` を含む全上限到達で即時 `destroy` し課金停止を最優先）** を明確分離する。なおソフト停止判定時も、評価対象カウンタの非有限値・負値検知時は下記ハード停止と同じく即時フェイルセーフ停止を優先する。また `REQ-OPS-003` の異常親凍結後にアイドル／未解消 TTL（具体値は [open_issues.md](./open_issues.md) `OI-05` で境界 3-b 前確定）を超過した場合も自動 `destroy` トリガへ連動させる。クラウド制御・請求 API（`destroy` 含む）は有界タイムアウト（1 回 `<= 15 秒`）・HTTP 429 受信時の `Retry-After` 尊重・有界リトライ（最大 `3` 回、`[仮定/要確認: OI-10]`）・冪等性（既に破棄済みインスタンスへの再 `destroy` を正常完了扱い）を満たし、`destroy` がリトライ上限を超えて連続失敗した場合は即座に緊急通知（`REQ-OPS-005`）で人間手動介入へエスカレーションし、一次防波堤（プロバイダ側デッドマン TTL・プリペイド上限）で課金暴走を遮断する。スポット／オンデマンドホストの強制回収（preemption）または在庫枯渇時は、未同期分のみ RPO 範囲内で損失許容のうえ最終同期済みチェックポイントからローカル主系へ縮退継続（または別単一ノードへ再投入）する。クラウド利用開始前にプロバイダ利用規約および `destroy` 後のデータ残存・消去方針を確認し、機密情報・個人特定動画はクラウドへ投入しない（[open_issues.md](./open_issues.md) `OI-07`）。
  - **RPO と巻き戻り防止**: クラウド外部同期 RPO は上限 `30 分`・目標 `15 分` とし、強制 `destroy` 時の損失許容は未同期の探索チェックポイント・アーカイブ進捗に限定する。課金累計 `usd_spent`（および上限 `usd_cap` は USD 建て固定とし、請求 API が非 USD 通貨・単位不整合・必須課金フィールド欠損を返した場合は Fail-Closed で保守加算継続＋緊急通知を発報する）および通算資源カウンタ（`eval_total_global` / `eval_total_cloud` / `trajectory_equiv_count` / `gpu_wall_hours`）は外部追記専用台帳への単調永続化およびプロバイダ請求 API 突合により巻き戻りを禁止する（`usd_spent` は未同期分および請求 API の結果整合遅延分を GPU 本体＋アタッチ済みストレージ含む総時間単価×経過時間で保守加算し `max(usd_spent_prev, reconciled_total)` で単調非減少を維持、API 一時障害時も 0 扱いせず保守加算継続；各通算資源カウンタも強制 `destroy` 復旧時に台帳未反映分を保守上界加算して単調性を保証）。`usd_spent` は境界 3-b 全クラウドセッション通算累計とし物理改訂時もリセット不可とする。
  - **統一停止式**: ハード停止条件は `eval_total_global >= eval_cap_global or trajectory_equiv_count >= trajectory_cap_global or gpu_wall_hours >= gpu_wall_hours_cap or (is_cloud and (eval_total_cloud >= eval_cap_cloud or usd_spent >= usd_cap or elapsed_minutes >= timeout_minutes))` とする（各カウンタ定義は `REQ-SCP-005` / `CAL-002` と同一、`eval_total_cloud` は `eval_total_global` に包含、`elapsed_minutes` は各クラウドセッション起動からの単調クロック経過時間）。セッション種別（`local` / `cloud`）が未設定または未知値の場合は即フェイルセーフ停止とし、**評価対象となる各項のうち 1 項でも `!isfinite(x) || x < 0` または対応上限が `!isfinite(cap) || cap <= 0` の場合は即時フェイルセーフ停止** する（非クラウド時はクラウド系 3 項を評価・ガード検査の両方から除外する）。
- **how_verify**: Test / Inspection: Unlock 4/4 未達時の実行ブロックテスト（全 6 上限初期値の実測根拠確認含む）、クラウド投入前 dry-run 検証、一次防波堤（プリペイド/ハード上限/デッドマン TTL）＋二次安全弁（各 `grace_*` Fail Fast 検証・ソフトドレイン／ハード即時 `destroy`・異常親凍結 TTL 連動）設定記録、`!isfinite(x) || x < 0`・`!isfinite(cap) || cap <= 0` 1 項注入フェイルセーフ停止テスト（非クラウド時のクラウド系 3 項除外確認含む）、および `usd_spent`・全通算資源カウンタの未同期分保守加算・巻き戻り防止テストで確認する。
- **updated_at**: `2027-01-01T10:22:00Z`

### REQ-RES-005

- **ipa_area**: `performance`
- **why**: 1 台実行・別端末／クラウド引き継ぎの数値一致を、GPU 非決定論性や CRN・シード重複なしに正しく検証するため。
- **what**: **再現性 4 ルールと一致許容基準** として、(1) 単機再現保証、(2) 論理 ID シード決定論性＋シード空間（`seed_search` vs `seed_oos`）分離＋チャンク冪等性キー・3 点一致検証、(3) 欠損・二重カウント 0 件、(4) 環境メタデータ（OS・Python・CUDA・GPU・決定論フラグ・コミット SHA）全件記録を満たすこと。一致許容は 3 区分とする。
  - **(a) 同機種・同精度・同一シード**: 同一ビルド条件の単一ステップ／非カオス基準軌道回帰はビット完全一致（または `<= 4 ULP`；`ulp(m)` は対象精度の IEEE 754 ULP として $m = \max(|a|, |b|)$ で定義し、FP64 は `math.ulp(m)`、FP32 は binary32 の `ulp_f32(m)` を正本とする（有限非最大域 $m < \text{max\_float}$ で上位隣接間隔 `nextafter(m, +inf) - m`［$m = \pm 0.0$ は最小正非正規化数：FP32 $2^{-149}$・FP64 $2^{-1074}$］、最大有限値 $m = \text{max\_float}$ では下位隣接間隔 `m - nextafter(m, 0)`［`np.spacing(FLT_MAX)` / `np.spacing(DBL_MAX)` の `inf` 返却を回避］；$a, b$ 非有限時は即 FAIL））を基本とし、明示的なコンパイラ・アルゴリズム変更時のみ単一ステップ／非カオス基準軌道で FP32 相対誤差 $\le 10^{-4}$（FP64 $\le 10^{-6}$）かつ全軌道滞空時間の $\text{CVaR}_{10}$ 差 $\le \max(0.02\text{ s}, 0.01 \lvert\text{ref}\rvert)$ を許容する。
  - **(b) 異機種 GPU（例：ローカル vs クラウド）・同一乱数系列（CRN）**: 低・中・高滞空レジームおよび失速近傍エリート候補の 4 層を網羅する層別抽出（各層最小 $n_h \ge 16$・全体最小 $n \ge 64$ 設計）の機体設計を標本単位とし、各設計の許容幅 $\Delta_i = \max(0.05\text{ s}, 0.02 \lvert\text{ref}_i\rvert)$ で正規化した無次元差 $r_i = d_i / \Delta_i$ に対する同等性区間 $[-1, +1]$ の対応のある（paired）TOST（物理的同等性ゲート：各片側 $\alpha = 0.05$［90% 両側 CI］、$\sigma_r$ 検出力 80% 確認［実測検出力 `< 80%` の場合は合格判定を保留し事前規定の層別追加サンプルで再判定、追加後も未達なら同等性未実証として Fail-Closed 停止＋人間エスカレーション］；完全一致等で差分分散ゼロ時は $|\bar{r}| < 1$ で合格判定）に加え、数値一致監視（最大絶対差・レジーム別バイアス・順位相関 Spearman $\rho$ / Kendall $\tau$）を物理的同等性判定と分離して並列監視する。
  - **(c) 別シード独立比較**: $\text{CVaR}_{10}$ 許容差または対応なし TOST（両手法の適用選択条件、$\text{CVaR}_{10}$ 許容差の定義、ならびに対応なし TOST の同等性区間・有意水準 $\alpha$・最小標本数の具体値は未確定のため [handoff_basic_design.md](./handoff_basic_design.md) へ委譲；決定条件：基本設計時の異機種・別シード試行分布評価に基づき事前登録凍結、担当：物理検証・数値検証担当［Track P］、期限：境界 3-b 本探索開始前；[open_issues.md](./open_issues.md) `OI-05` 追跡）。Wasserstein 距離は物理単位の参考記録（非ゲート）として併記する。
- **how_verify**: Test: 基準軌道誤差テスト（同一ビルド bit-exact/`<= 4 ULP`［対象精度ごとの `ulp(max(|a|,|b|))`（FP64: `math.ulp`、FP32: binary32 `ulp_f32`）基準］・FP32/FP64）、シード空間分離テスト、$\text{CVaR}_{10}$ 許容差テスト、および paired TOST レポート（4 層層別抽出［各層 $n_h \ge 16$・全体 $n \ge 64$］・無次元差 $r_i = d_i / \Delta_i$ の同等性区間 $[-1, +1]$ 90% 両側 CI・差分分散ゼロ時 $|\bar{r}| < 1$ 合格判定・数値一致並列監視）および unpaired TOST レポートで確認する。
- **updated_at**: `2027-01-01T02:34:00Z`

### REQ-RES-006

- **ipa_area**: `availability`
- **why**: 障害復旧や別端末移行時の停止時間上限を明確にし、大容量動画コピーによる現実乖離を防ぐため。
- **what**: **障害復旧時間目標（RTO）** として、(1) 探索プロセスのクラッシュ・電源断からの自動再開は **`5 分` 以内**、(2) 動画実体を除いた **軽量コピー（想定総量 `<= 10 GB` `[仮定/要確認: OI-10]`）による別端末での探索再開は `30 分` 以内**（コピー完了後のマニフェスト検証・インデックス再構築・起動含む）とする。大容量動画を含むフルコピーの転送時間は容量比例とし、30 分 RTO の対象外とする。
- **how_verify**: Test: 強制終了からの再開時間計測（$\le 5\text{ 分}$）および別端末軽量コピー（想定総量 `<= 10 GB`）再開時間計測（$\le 30\text{ 分}$）で確認する。
- **updated_at**: `2027-01-01T10:22:00Z`
