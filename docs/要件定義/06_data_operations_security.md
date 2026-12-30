# 6. データ統治・運用監視・セキュリティ・リポジトリ基盤要件（`data_operations_security`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 用語・記号正本: [glossary.md](./glossary.md)

### REQ-DAT-001

- **ipa_area**: `migration`
- **why**: 端末故障や移動時にフォルダコピーだけで別 OS・別端末へ引き継ぎ再開でき、`provisional` / `smoke_only` / `calibrated` データの混入や symlink/junction 経由のパス逸脱を防ぐため。
- **what**: **可搬データルート分離・データ隔離領域・二層マニフェスト・パス規約** を規定する。
  - 絶対パス保存を禁止し、可搬データルートと端末固有ランタイム設定（認証鍵・`.env`・プロファイル・ローカルキャッシュ）を厳密分離する。
  - 可搬データルート内は **`provisional` / `smoke_only` / `calibrated_fit` / `holdout_final`** の 4 領域へ分離し、境界 3 の校正・ホールドアウト評価が `provisional`・`smoke_only` を参照した場合は実行拒否する（`smoke_only` は 3-a 実験条件の参考閲覧のみ可）。
  - パス規約は小文字 ASCII（`REQ-DAT-003` の正準大文字 ID はパス生成時のみ小文字化）・OS 禁止文字排除・大文字小文字衝突禁止・UTF-8（BOM なし）・LF・**相対パス `120` UTF-16 コード単位以内かつ POSIX パス成分 `255` バイト以内**（ルート配置目安 `80` 文字以内）とする。
  - **全パス要素走査によるリンク拒否**: データルート自身を含む対象ファイルまでの全パス要素をリンク非追従検査（`lstat` / `O_NOFOLLOW` / `FILE_FLAG_OPEN_REPARSE_POINT` / `is_symlink()` / `is_junction()`；`realpath()` 単独による包含判定は不可）で走査し、すべての Name Surrogate リパースタグ（`tag & 0x20000000 != 0`）・クラウド同期ファイルタグ（`IO_REPARSE_TAG_CLOUD*`）・symlink・junction・`..` 成分・UNC パス・ADS をすべて拒否する（OneDrive 等のクラウド同期フォルダ配下は実行時 Fail-Closed 拒否とし、カーネルレベルの TOCTOU 原子性保証はスコープ外）。
  - 静止点コピー時のマニフェストは **(a) 必須コアファイル群（ハッシュ不一致/欠損＝エラー）** と **(b) 大容量メディア添付群（未同梱時は警告付きスキップで探索再開可）** に二層化する。
- **how_verify**: Test: 静止点軽量コピー→別 OS 再開テスト、4 領域混入拒否テスト、ルート内・ルート外双方の Name Surrogate / `IO_REPARSE_TAG_CLOUD*` / symlink / junction 全パス要素拒否テスト、および最悪ケース相対パス長（$\le 120$ UTF-16 コード単位・成分 $\le 255$ バイト）自動検査で確認する。
- **updated_at**: `2026-12-29T08:00:00Z`

### REQ-DAT-002

- **ipa_area**: `performance`
- **why**: 長期探索と実機テストで増大したデータの所在と状態を、オフライン環境でも即座に把握できるようにするため。
- **what**: **オフラインデータカタログ `2 秒` 照会 SLA** として、全設計・製作機体・チェックポイント・`run_id` ブランチ・実機ログ・動画参照・比較レポートをデータカタログで統合管理する。性能テスト想定上限（設計 `100,000` 件・実機試行 `5,000` 件［※DB 負荷試験用の想定天井であり実験ノルマではない］・チェックポイント `10,000` 件、ローカル SSD 環境）に対し、**ID 完全一致およびインデックス付き複合フィルタ（上位 100 件）** をオフラインで **`2 秒` 以内** に照会できること（初回コピー直後のインデックス再構築は別枠）。バックアップ済否は最終退避記録時点のスナップショット値として表示する。
- **how_verify**: Test: 想定上限ダミーデータ投入環境での ID 検索・複合フィルタ検索各 100 回の p95 レイテンシが `2.0 秒` 以内であることを確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

### REQ-DAT-003

- **ipa_area**: `migration`
- **why**: 実機 1 投射から元設計まで査読用に完全遡及でき、手書き `specimen_id` の単一文字誤記および隣接入替誤記・OS ファイル名衝突を防ぐため。
- **what**: **不変 ID 階層と OS 安全な 12+1 Crockford Base32＋Damm 準群（order 32）統一規約** を規定する。
  - ID 階層を **`design_id` → `print_batch_id` → `specimen_id` → `flight_trial_id`** で不変リンクし、カタログ内一意制約を必須とする。
  - 全 ID 体系は **OS 安全な 12+1 Crockford Base32**（`0-9A-HJKMNP-TV-Z` の 32 文字、`*~$=U` 全除外）＋ **Damm 準群チェック文字（order 32 の弱完全反対称準群）** 1 桁の計 13 文字完結に統一し、単一文字誤記 100% かつ隣接入替 100% の検知を数学的に保証する（使用する 32×32 準群表または $\mathbb{F}_{32}$ 原始多項式＋生成式は単一仕様定数として版数・ハッシュ固定し、実装詳細は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲）。
  - **手書き/入力正規化パイプライン（順序固定）**: (1) 前後・内部空白（半角/全角スペース・タブ・改行）除去 → (2) ASCII ホワイトリスト事前検査（非 ASCII・記号・`*~$=U`・ハイフン `-` を拒否） → (3) 大文字化 → (4) `O→0`, `I/L→1` 置換 → (5) 文字長検査（13 文字＝12+1 固定）および Crockford Base32 許可文字集合検査 → (6) Damm チェック検証 → (7) 正準大文字で保存（ファイルシステムパス生成時のみ `REQ-DAT-001` に従い小文字化）。
- **how_verify**: Test: 10 万件生成時の ID 衝突 0 件、準群演算表 $Q$ の公理検査（ラテン方陣性・$Q(x,x)=0$・全中間状態 $c \in \{0..31\}$ での弱完全反対称性 $\forall a \ne b: Q(Q(c,a),b) \ne Q(Q(c,b),a)$）・全 13 位置×31 置換 100% 検知・異なる隣接文字（$c_i \ne c_{i+1}$）全入替 100% 検知・ASCII ホワイトリスト事前検証・テーブル版数/ハッシュ固定確認、正規化パイプライン単体テスト、`*~$=U` 不在検査、および ID 階層逆引き整合テストで確認する。
- **updated_at**: `2026-12-29T14:00:00Z`

### REQ-DAT-004

- **ipa_area**: `migration`
- **why**: 査読証跡の改ざん・消失を完全に防ぎつつ、追記専用ポリシーとローカル SSD 容量管理の矛盾を解消するため。
- **what**: **追記専用永続化と安全削除・ローテーションの 2 区分ポリシー** として、記録はスキーマバージョン凍結・一時ファイル経由アトミック書込・圧縮保存とし、データ削除可否を 2 区分で明文化する。
  - **(1) 永久追記専用（削除・上書き禁止）**: 実機生ログ・無効試行・`(session_id, slate_alias) <-> specimen_id` 写像表（`REQ-EXP-004`）・審査履歴・監査ログ・凍結チェックポイント・評価台帳・`holdout_final` 既登録データ（追記のみ可）。
  - **(2) 安全削除・ローテーション許可（明示対象のみ）**: 一時ファイル・ドライラン出力・上限超過の非 `pending` 診断エビデンス（`REQ-OPS-003`）・非凍結/誤実行ブランチ（`REQ-OPS-002` 二重確認付）・**外部退避＋ハッシュ検証済みのローカル大容量動画**。
- **how_verify**: Test: 永久追記専用データへの上書き・削除拒否テスト、および外部退避ハッシュ確認済み動画のみの安全削除テストで確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

### REQ-DAT-005

- **ipa_area**: `availability`
- **why**: 端末故障・ディスク破損による全損と iPad 4K 撮影時のストレージ枯渇を防ぎつつ、個人運用で破綻しない現実的なバックアップ頻度を維持するため。
- **what**: **PC 外 2 世代バックアップ・iPad セッション退避・定期復元テスト** として、外部媒体またはクラウドへ最低 2 世代を保持し、RPO 3 階層（同一ストレージ `15 分`／クラウド外部同期上限 `30 分`・目標 `15 分`／ローカル全損日次退避 `24 時間`；正本: [glossary.md](./glossary.md)）を満たす。
  - iPad 第 10 世代の 4K 60fps HEVC 撮影（約 `400 MB/分` 想定、Stage 1 全体で数十〜百数十 GB 想定）に備え、撮影セッション間に iPad 空き容量確認と PC／外部媒体への退避を行う。
  - **(1) 実機生ログ・動画・審査結果・`slate_alias` 写像表**: 実験終了ごとに 2 箇所へ初回複製＋ハッシュ台帳照合を行う。
  - **(2) 探索チェックポイント・台帳**: 1 日 1 回差分退避（ローカル全損 RPO 24 時間）＋**週次ハッシュ照合**を行う。
  - **(3) 実データ復元テスト**: 月 1 回（および各境界完了時）実施する。
- **how_verify**: Test / Inspection: バックアップ 2 世代のハッシュ照合ログおよび月次復元テスト（別ディレクトリへの完全復元＋データ一致）記録で確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

### REQ-OPS-001

- **ipa_area**: `n/a`
- **why**: 長期探索の開始から結果確認・実機取込までを過剰な UI 保守コストなしに一貫操作し、自動化スクリプトが失敗種別を確実に判別できるようにするため。
- **what**: **ユーザー操作 9 種（CLI 最小実装）と終了コード 3 区分契約** を規定する。
  - CLI ベースで以下 9 操作を提供する：(1) 開始（事前ヘルスチェック＋状態タグ明示指定付）、(2) 一時停止/中断/再開、(3) ライブ進捗確認、(4) 単体再評価（別履歴保存）、(5) 要確認機体審査（承認/棄却/再評価/保留＋理由記録）、(6) A4 印刷パック出力、(7) `mivio` 実機ログ取込、(8) 比較・アブレーションレポート出力、(9) ドライラン（本番データ非汚染）。
  - CLI 終了コードは **`0`＝成功**、非ゼロを **(a) 設定/スキーマ Fail Fast、(b) システム/実行エラー、(c) ドメイン/物理棄却** の 3 区分へ明確分離する（具体番号割り当ては [handoff_basic_design.md](./handoff_basic_design.md) へ委譲）。
- **how_verify**: Test: ドライランおよび各操作コマンドの結合テスト 9/9 合格、ドライラン後の本番データ差分 0 件、および終了コード 3 区分テストで確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

### REQ-OPS-002

- **ipa_area**: `security`
- **why**: 実行中の設定破壊や危険操作の誤爆を防ぎ、すべての重要操作を後から監査追跡できるようにするため。
- **what**: **同時実行制御・危険操作ガード・監査ログ 6 項目** を規定する。探索実行中もライブ確認・印刷出力・実機ログ取込・要確認閲覧を可能とし、設定変更や物理モデル変更は停止中のみ許可する。排他制御および永続化は、同一ボリューム上ステージング経由のアトミックリネーム、OS ファイルロックまたは SQLite WAL（`synchronous=FULL`・`busy_timeout` 設定）、クラッシュ時孤児一時ファイルの GC／冪等キー照合、および実行時 `IO_REPARSE_TAG_CLOUD*` Fail-Closed 検査により破損を防ぐ。強制破棄・フリーズ解除・非凍結/誤実行ブランチ削除・ブランチ昇格・ロールプロファイル切替には二重確認（または明示フラグ）＋追記専用監査ログ記録を必須とする。監査ログ必須 6 項目は **`timestamp_utc`, `actor`, `action_type`, `target_id`, `reason_or_diff`, `result`** とし秘密マスクを適用する。`actor` は `human:<id>` / `agent:<model_or_session>` で人間と AI を識別し、危険操作 5 種は `agent:*` からの実行を CLI/ラッパ層で拒否する。
- **how_verify**: Test: 実行中の設定変更ブロックテスト、同一ボリューム原子リネーム・ロック/WAL・クラッシュ孤児 GC・`IO_REPARSE_TAG_CLOUD*` 拒否テスト、危険操作 5 種の確認ガードおよび `agent:*` 実行拒否テスト、ならびに監査ログ 6 項目（`actor` 識別含む）完全出力・秘密マスク確認テストで確認する。
- **updated_at**: `2026-12-29T14:10:00Z`

### REQ-OPS-003

- **ipa_area**: `operations`
- **why**: 物理バグや数値発散を突いたチート機体の混入を防ぎつつ、未審査エビデンスの誤消失・$\sigma = 0$ 境界での判定不能・診断データ肥大化を抑えるため。
- **what**: **異常機体 3 レーン隔離と審査フロー** として、評価済み機体を「正常」「自動棄却」「要確認」の 3 レーンで管理する。
  - **自動棄却**: NaN/Inf・`REQ-PHY-001` Gate B 違反・トポロジー/製作性上限違反・**ハード上限 $L/D > 25$**（付加質量・コリオリ項を除く準定常空力成分かつ最小対気速度/動圧ガード以上での軌道上瞬時最大 $L/D$；無条件自動棄却・親昇格不可）を原因コード付きで隔離する。
  - **要確認検知**: 非負の滞空時間評価値に対し、同一 `crn_epoch_id` の有界窓でウォームアップ `200` 正常評価（かつ $n \ge n_{\min}$）完了後、単一規則 **`value > max(robust_upper, 1.25 × 実機検証済み最高値)`**（`robust_upper` は同一 `crn_epoch_id` 窓のロバスト上限［例: `median + 3*MAD_scaled` またはトリム $\mu + 3\sigma$、$\sigma = 0$ 時は最小マージン $\epsilon$ を加算し微小浮動小数点ノイズ誤発火を防止］、全値 `isfinite()` 必須；通常評価窓内に非有限値が混入した場合は窓統計を続行せず即時 Fail-Fast 停止または隔離＋自動一時停止とする）で検知し、ローカル永続ログ・CLI へ即時記録・通知する（外部 Webhook 通知は `REQ-OPS-005` 任意連携）。実機検証済み記録が 0 件のときは `value > robust_upper` 単独で判定する（`MAD == 0` かつ $\sigma > 0$ のタイ集中時はトリム $\mu + 3\sigma$ へフォールバック）。**直近 200 評価窓の全要素が完全同一（$\sigma = 0$）かつ実機記録 0 件となった場合は定数出力退化バグ疑い（`degenerate_constant_output`）として自動一時停止** する（ウォームアップ未満または単発時は警告ログ記録＋Gate B・軽量サニティ適用）。
  - **診断エビデンスとバックプレッシャ**: 要確認検知時は診断エビデンス（エネルギー推移・最大迎角・揚抗比・折り図；**容量上限 `500 MB`・最新 `200` 件ローテーション**・機密マスク付）を出力する。ソフト閾値（具体値は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲）超過機または軽量自動サニティ（Gate B 健全性・最大迎角の物理レンジ内）不通過機は審査完了まで親候補からブロックする。審査待ち（`pending`）エビデンスはローテーション削除対象外とし、同一設計クラスタの重複を集約（dedup）したうえで `pending_count >= pending_max_count`（`pending_max_count = 100`）に達した場合はローカル実行では探索を一時停止する。クラウド実行時は一時スパイクでの誤破棄を防ぐため**まず異常親の昇格を凍結し、アイドル／未解消状態が事前定義 TTL を超過した場合のみ `REQ-RES-004` の自動 `destroy` へ連動** させる。
- **how_verify**: Test: 異常注入テスト（発散・通常評価窓内非有限値の Fail-Fast 停止／隔離＋自動一時停止・Gate B 違反・`L/D > 25` ハード自動棄却・`max(robust_upper, 1.25×実機最高値)`・`MAD == 0` フォールバック・直近 200 評価 $\sigma = 0$（`degenerate_constant_output`）自動一時停止・`pending_max_count = 100` ローカル停止＆クラウド異常親凍結→TTL 超過 `destroy`）で 3 レーン分類とエビデンス保護を確認する。
- **updated_at**: `2026-12-29T14:10:00Z`

### REQ-OPS-004

- **ipa_area**: `availability`
- **why**: 無人稼働中の電源断ロスを最小化しつつ、ドメイン上の正常棄却や窓未充填時の誤停止を防ぐため。
- **what**: **2 段階チェックポイント・エラー種別分離・2 段階全滅ガード** を規定する。
  - **RPO 3 階層準拠**: 同一ストレージ残存時のプロセス異常終了・OS 再起動に対する高速探索バッチの許容ロスト時間（RPO）は **`15 分` 以内**、クラウドバースト外部同期は上限 `30 分`・目標 `15 分`（強制 `destroy` 時未同期分のチェックポイント・アーカイブ進捗は損失許容；`REQ-RES-004`）、PC・ストレージ全損時は日次退避（`REQ-DAT-005`）により最大 `24 時間` とする。重い単体検証（CFD 等）はケース完了ごとにアトミック保存する。
  - **失敗カウンタ分離**: (a) システム/実行エラー（OOM・I/O 失敗・異常終了・タイムアウト）と (b) ドメイン/物理棄却（トポロジー破綻・寸法超過・NaN/Inf・`L/D > 25`）を分離する。システムエラーは自動リトライ・再開するが、連続 `5` 回失敗または直近 `20` 評価でエラー率 `> 20%` に達した場合は自動一時停止する。
  - **2 段階全滅ガード**: 初期集団収集フェーズ（最初の有効個体 1 件発見前）は **連続 `1,000` 評価または `10 分`**、定常探索フェーズは **連続 `100` 評価 100% 棄却**、または **非重複（タンブリング）200 評価窓**（各窓 `len(window) == 200`、未充填中は棄却率判定を抑止）でのドメイン棄却率 `> 0.95`（`>= 191/200`）の **連続 2 窓超過（計 400 評価；1 窓目は Warning 通知＋診断出力のみ）** で一時停止し、人間承認後の再開時に連続棄却カウンタおよびタンブリング窓状態 `(window_total, window_rejected, consecutive_bad_windows)` を `(0, 0, 0)` へ明示リセットする（チェックポイント復元時は保存値を保持する）。また **新規に `初期集団収集 → 定常探索` へ遷移した時点のみ**（チェックポイント復元時の再入場を除く）タンブリング窓状態と連続棄却カウンタを `(0, 0, 0)` へリセットし、遷移を引き起こした最初の有効個体を新規タンブリング窓の先頭 1 件目として格納する。
- **how_verify**: Test: 強制終了からの RPO 15 分以内復旧テスト、システムエラー注入停止テスト、およびドメイン棄却 2 段階全滅ガード（新規遷移時リセット・復元時非リセット・窓未充填時の非誤発火・非重複 2 連続窓 `191/200`（1 窓目 Warning→2 窓目停止）・人間承認後再開時の連続棄却カウンタ＋`(window_total, window_rejected, consecutive_bad_windows)=(0, 0, 0)` リセットおよびチェックポイント復元時保存値保持）テストで確認する。
- **updated_at**: `2026-12-29T14:10:00Z`

### REQ-OPS-005

- **ipa_area**: `security`
- **why**: 無人稼働の異常や日次進捗を離席中でも把握しつつ、Webhook 漏洩・レート制限・通知障害による計算停止を防ぐため。
- **what**: **外部 Webhook 通知と秘密情報保護** として、通知先 Webhook URL（例：Discord）は `.env`（Git 管理外・可搬データルート外）で管理し、構造化ロガーで機密フィールドを分離・自動マスクする。送信失敗時は非ブロッキングとし、最小送信間隔 `2 秒`・HTTP 429 `retry_after` 尊重を実装する。緊急即時通知は同一種別 `30 分` クールダウン（重要度上昇時は即時バイパス）とし、クラウドバースト（`REQ-RES-004`）解禁時は停止・異常親凍結・課金警告アラートを `conditional_must` とする。日次サマリは設定可能な UTC 時刻（既定 **`00:00 UTC`**）に累計機体評価数・最良 `cvar_10`・要確認件数・ロール状態・直近異常を送信する。
- **how_verify**: Test: Webhook 遮断時の非ブロッキング継続、429 模擬バックオフ、ログ/例外の秘密漏洩 0 件検査、およびクールダウン/日次書式テストで確認する。
- **updated_at**: `2026-12-29T14:10:00Z`

### REQ-SEC-001

- **ipa_area**: `security`
- **why**: 時系列破綻とクラウド転送時の資格情報漏洩・平文通信を防ぎつつ、オフライン環境での単独稼働を阻害しないため。
- **what**: **時刻統一・論理順序保証・暗号化転送・資格情報分離** を規定する。全タイムスタンプは ISO8601 (UTC) とし、イベント順序保証は **論理クロック（単調連番・`monotonic_ns`）を主** とする（常時 LAN 時刻同期は不要）。クラウドバースト（境界 3-b）のチェックポイント送受信・管理通信は平文を禁止し、暗号化通信（SSH 鍵認証 / TLS 等）を必須とする。秘密鍵・API キー・認証トークンは可搬データルート外（`.env` 等・Git 管理外）へ厳密分離する。
- **how_verify**: Test: 論理クロック単調性テスト、オフライン単独継続、平文通信禁止確認、および可搬データルート資格情報 0 件検査で確認する。
- **updated_at**: `2026-12-27T17:30:00Z`

### REQ-OPS-006

- **ipa_area**: `operations`
- **why**: 開発ドキュメント・Issue/PR テンプレート・`.gitignore`・AI エージェント規約の不整合による運用ミスを防ぐため。
- **what**: **リポジトリ運用基盤ドキュメント整備** として以下を整備・最新維持する（PR #1 スコープ外のため別 PR で実施）。
  - **(1) `README.md`**: 概要・Stage 1/2 構成・要件定義相対リンク・All Rights Reserved・コミット規約。
  - **(2) `CONTRIBUTING.md`**: アンカー不一致（`#primise`→`#premise`）修正・CRLF→LF 統一・コーディング規約。
  - **(3) `.gitignore`**: `.env`・仮想環境・キャッシュ・ビルド生成物・可搬データルート・大容量動画除外。
  - **(4) テンプレート群**: `.github/PULL_REQUEST_TEMPLATE.md`（Python 3.12＋C++20/CUDA・単一検証コマンド準拠）および `.github/ISSUE_TEMPLATE/*.md`。
  - **(5) `.agents/projects.md` 新設**: 実ブランチ `master`・単一検証コマンド・`git worktree`・`KNOWLEDGE.md` の位置づけ明記。現行 `AGENTS.md` の参照切れ・未記入プレースホルダの 1 回修復は [acceptance_checklist.md](./acceptance_checklist.md) の Phase 0 移行チェックリスト（人間承認）で処理する。
- **how_verify**: Inspection: 全対象ファイルの相対リンク切れ 0 件・LF 統一・不要テンプレート残骸 0 件・`.agents/projects.md` 存在確認で行う。
- **updated_at**: `2026-12-27T17:30:00Z`

### REQ-OPS-007

- **ipa_area**: `operations`
- **why**: AI が `AGENTS.md` や `.agents/` を読まない場合でも、秘密漏洩・改行/移植性破綻・物理基準値改ざん・テスト形骸化・はりぼて混入をマージ前に機械的に遮断するため。
- **what**: **Phase 0（境界 0）機械的ガードレール・GitHub Actions CI 自動ゲート** として、再現可能な **単一検証エントリポイント（`tools/` 配置）** と GitHub Actions CI の PR マージ前必須ゲートを構築し、鶏と卵の詰まりを防ぐため段階有効化（フェーズイン）する。
  - **(1) 基本品質・安全・横断文書ゲート（決定論的ハードゲート・純 Python 3.12 標準ライブラリ中心）**: `tools/verify.py` はシェル/`LC_ALL=C` 非依存でコスト昇順（fail-fast）実行とし、違反サンプル fixture に対する自己テストと Fail-on-Flake（同一 SHA で 1 回失敗＝即 FAIL、自動リトライ緑化禁止；CI は `fetch-depth: 0` 必須）を具備する。秘密情報スキャン、LF 改行＆大文字小文字衝突検査（PR #3 配置の `.gitattributes` によりリポジトリ全体を LF 統一・バイナリ拡張子明示）、全規範文書 ID 一意性・DAG 無循環・チェックリスト 100% 照合・相対リンク切れ・確定文書内プレースホルダ検出（TBD 免除は frontmatter 自己申告ではなく **リポジトリ相対の厳密パス許可リスト（`docs/要件定義/handoff_*.md`）** および `docs/要件定義/calibration_parameters.md` 内の登録済み Category B `CAL-*` 構造化フィールドのみ許可とし、リンク/LF/秘密は全ファイル必須、外部 URL は非ブロッキング）、静的解析/フォーマット（Python＋C++20/CUDA）、CPU 互換経路での自動テスト、Python＋C++20/CUDA 推移的依存 SPDX 検査。`docs` 高速モードは **`tools/`・`.github/`・統治ファイル（`AGENTS.md`, `.agents/**`, `pyproject.toml`）・ルート設定（`.gitattributes` 等）・ロック対象 `docs/` を含まない非ロック `docs/` のみ変更時**（rename 前後・削除パス含め判定し、diff 取得失敗時はフェイルクローズでフル CI 実行）に限定する。
  - **(2) 3 点ディレクトリ集中編集ロック・権限分離・`holdout_final` 情報遮断（段階有効化・対象 `master`）**: ①物理カーネル境界、②Gate A/A+/B 不変基準値（`physics_invariants.json`）・固定参照ポーラー・外部校正定数ファイル・CI 設定・統治ファイル（`AGENTS.md`, `.agents/**`, `tools/**`, `pyproject.toml`）・規範要件文書（`docs/要件定義/01_*.md`〜`06_*.md`）、③`holdout_final`（追記以外の改変/削除および Read アクセス監査・クエリ予算、`calibrated` 以外からの CLI Fail-Closed 拒否、境界 3-c 以降はリポジトリ外へ物理隔離）およびデータ隔離ルールの無承認変更を CI ブロックする。**AI と同一権限で付与可能な PR ラベル・本文・コミットメッセージのみによる承認を禁止** する。個人開発の 1 アカウント運用（GitHub 仕様上オーナー自身の自己承認不可）では、GitHub Pro Rulesets で `master` への direct/force push 禁止（`RS-1`）→ `verify.yml` 初回 green（`CI-1`）→ 必須ステータスチェック `verify-ci` 有効化（`RS-2`、`Required approvals = 0`・`Code Owners = OFF`）を段階適用する。正当な人間更新の承認証跡は、AI 用 fine-grained PAT の権限剥奪（`contents:write` + `pull_requests:write` のみ、`actions:write` / `workflows:write` / `administration:write` なし）に加え、ロック対象パス変更時に**人間専用 SSH 署名鍵（CI で `allowed_signers` 照合）または Public リポで利用可能な Environment `Required reviewers`（`Prevent self-review = OFF`）**の通過を必須とする二層ガードで担保する（なお 1 アカウント・`contents:write` 保持下では非ロック PR の AI 自己マージ防止はサーバ側単独では強制不能であり、完全分離は AI 用別アカウント移行時に実施；ローカル AI プロファイルおよび Windows GCM 分離手順の正本は `.agents/projects.md`）。段階有効化は Phase 0 で最小保護・空疎通確認、境界 1 出口で①②有効化、境界 3-a/3-c 出口で校正定数・③凍結有効化とする。CLI・印刷等の周辺ツールは軽量テストで回す。
  - **(3) テスト健全性・はりぼて・ネガティブ検証・AI リトライ上限**: 承認メタデータ（理由・期限・承認者）のない新規 `skip`/`xfail` 追加・CI `skipped` 件数増・収集テスト件数（`pytest --collect-only`）の無承認減少・既存テストの無承認削除を禁止する。物理カーネル純粋計算の単方向依存違反・本番コードはりぼて残存（`Protocol`/`@abstractmethod` 除外）を実コード発生時に段階有効化し、故意に壊した物理入力・係数（負質量・単位 1000 倍違い・`deg ↔ rad`・動圧係数 `0.5` 欠落・$c \leftrightarrow b$ 入替・`°C ↔ K` ズレ・モーメント符号反転・Munk 項二重計上・保存則破り）で期待エラー終了する軽量ネガティブテストを毎 PR 実行する（C++20/CUDA フルミューテーションは不採用）。開発 AI の自動修正ループにはサーキットブレーカー（総修正試行は最大 3 試行［2 リトライ］までとし、同一エラーシグネチャ 2 連続またはテスト弱体化兆候で即停止→人間エスカレーション）を設ける。
- **how_verify**: Test: 単一検証コマンドおよび CI 全ジョブ合格（登録済み Category B `CAL-*` 構造化フィールド以外の TBD 検出・LF 統一確認含む）、ならびに故意違反ブランチ（ロック対象無承認変更・依存違反・はりぼて・壊れた物理入力・無承認 `skip` 追加）での確実な FAIL 検知で確認する。
- **updated_at**: `2026-12-29T14:10:00Z`

### REQ-OPS-008

- **ipa_area**: `operations`
- **why**: 任意の AI モデル・サブエージェント・人間・自動スクリプト・暴走する探索/計算プロセスのいずれかが規約（`AGENTS.md` 等）を無視・バイパスまたは誤操作しても、初期段階から構築した多層ハーネスで機械的に受け止めて被害を封じ込め、本流実装コードや物理基準値・検証データの汚染を防ぐため。
- **what**: **Phase 0 多層封じ込めハーネス（Containment Harness）・Trusted Base 自己改ざん耐性・故障注入自己検証・本流着手前ゲート** を規定する。個別検証ロジックや実行時閾値は既存要件（`REQ-OPS-007` 等）を単一正本（DRY）とし、本要件は「1 層が迂回されても後段層が機械的に受け止める」横断封じ込め契約と自己検証ゲートを定義する（想定脅威は人間誤操作・任意 AI/スクリプトの暴走・契約逸脱とし、リポジトリ管理者アカウント自体の乗っ取りや物理ホスト侵害は Non-Goal とする）。
  - **(1) 実行主体非依存原則と単方向依存境界**: 主防御は操作内容・対象パス・状態遷移・物理/予算閾値に基づく**実行主体非依存（プロンプト・規約遵守非依存）の機械的遮断**とし、`REQ-OPS-002` の `agent:*` 拒否は監査識別および追加防御と位置づける。モノリポ単方向分離（`REQ-SCP-004`）に従い、ハーネスはプロダクションコードの公開契約（CLI/API/スキーマ）のみを参照し、プロダクションコードからハーネスへの逆依存を禁止する（境界 1 以降の本流コード PR で `ast`/include 静的検査を自動実行）。
  - **(2) Layer 1（ローカル即時遮断＝非権威・早期フィードバック層）**: `tools/verify.py`・最小 git hooks（`core.hooksPath` 経由の単一コマンド導入；拡張子なし POSIX `sh` ラッパーで `WindowsApps` スタブを回避して Python 3.12 を解決し未検出時は非ゼロ fail-closed、`.gitattributes` で `eol=lf`・`+x` 固定）・安全な Git/PR 操作契約（`master` 直コミット・force push・破壊的リセット抑止；特定 CLI ファイル名は非固定）・`git worktree` 分離（作業ツリー分離のみであり認証隔離は提供しない）・`blast_radius` 変更範囲制御（Trusted Base 側単一設定ファイルの `snake_case` キーを正本とし、欠損キー・未知キー・`0` 未満・型不一致は非ゼロ fail-closed；自動生成物・lockfile・削除のみ・純粋文書移行は検証条件付き例外とするが**保護対象パスおよびテストファイルの削除は例外から明示除外**）を配置する。Layer 1 は `--no-verify` 等で迂回可能なためセキュリティ境界とみなさず、差分対象中心の高速実行に留め超過検証は Layer 2 へ委譲し機械可読ステータスで明示区別する。AI 実行環境から人間用認証情報（GCM キャッシュ・人間専用 SSH 秘密鍵・特権トークン）を遮断することを本要件の規範とし、具体的なローカル分離手順は `.agents/projects.md` を参照先とする（Public リポジトリ上の同ファイルへ実ユーザー名・秘密パス・トークンメタデータを記載しない）。
  - **(3) Layer 2（サーバ/CI 強制遮断＝権威的最終防波堤・Trusted Base 自己改ざん耐性）**: `REQ-OPS-007` (1)(2) の `RS-1`/`CI-1`/`RS-2`・Secret Scanning/Push Protection・3 点ロック・AI 用 PAT 権限剥奪（`workflows:write = None`）を強制点とし、ワークフローは `permissions: contents: read` 固定・`pull_request` ジョブへのクラウド変更 Secret 投入禁止・`pull_request_target` での PR コード実行禁止を遵守する。**Trusted Base 実行**として、`verify-ci` を **Trusted Check ステップ**（PR コードを一切 import/実行せず、`git archive` 等で隔離抽出した実行時点最新 `origin/master` 側のハーネス・保護パス一覧・`allowed_signers`・`blast_radius` 設定を `python3 -I` で起動し、`git -c core.quotepath=false diff --raw -z --no-renames <merge_base>..<pr_head_sha>` の NUL 区切り・モード付き出力［`120000` symlink・`160000` submodule・未知モード・大小文字正規化衝突は fail-closed で非 `docs` 扱い］で改ざん検知・署名照合を実施）と **Untrusted Test ステップ**（PR テスト実行）へ物理分離し、後者が前者の判定を改変できない構造とする。正当な更新承認の正本は `REQ-OPS-007` (2) とし、SSH 署名照合は `pull_request.head.sha` コミット（または Tag Ruleset 保護下かつ対象 SHA が `pull_request.head.sha` と完全一致し再 push で失効する承認署名タグ）に対して `ssh-keygen -Y verify` / `git verify-commit` で実施する。1 アカウント運用の制約として owner アカウントを Ruleset Bypass list に常設せず（緊急時のみ一時追加→即時解除）、PR ラベル・本文による高速モード分岐を禁止し、Public リポジトリでの Push Ruleset 不可および `contents:write` PAT による非ロック PR 自己マージ・`Prevent self-reviews = OFF` の残余リスクを前提として、完全分離は AI 用別アカウント/GitHub App 移行時に実施する。
  - **(4) Layer 3（実行時・物理・研究・予算封じ込め契約の段階接続）**: 既存要件（`REQ-OPS-002`・`REQ-OPS-003`・`REQ-OPS-004`・`REQ-RES-002`・`REQ-RES-004`［プロバイダ側上限/TTL を一次防御、CI/スクリプト `destroy` を二次防御］・`REQ-DAT-001/004`・`REQ-PHY-001`・`REQ-RES-005`・`REQ-SCP-004`）をハーネスの実行時封じ込め層として接続し、暗黙のクリップやフォールバック（fail-open）を禁止する。Phase 0 時点では純 Python 3.12 標準ライブラリで完結する最小実行時契約（独自 DSL 禁止・浅い必須キー/型/列挙値/範囲検査；終了コード・`data_zone` プリフライト・実行マニフェスト枠 `cal_set_hash`/`git_sha`/`rng_seed`・上限超過時 fail-closed）とスタブ検証までを必須とし、実物理カーネル（保存則・FP32/FP64 パリティ・物理感度）・C++20/CUDA・実クラウド結合は境界 1〜3 へ段階有効化する。`REQ-OPS-007` (3) の AI 修正試行上限（最大 3 試行）は同要件を正本とし、セキュリティ境界ではなく AI オーケストレーション側の非権威ガード（同一エラー指紋連続失敗基準で人間の通常作業を巻き込まない）と位置づける。
  - **(5) Layer 4（故障注入・赤チーム自己検証と実行ティア分離）**: 一時ディレクトリでの完全隔離（`GIT_CONFIG_NOSYSTEM=1`・`HOME` 隔離・`LC_ALL=C`・`TZ=UTC`・コミット日時固定・Windows read-only 解除ハンドラ適用）・作業ツリー/実 `master`/実資格情報への副作用禁止・外部通信/GPU 非依存の決定的合成 fixture（疑似秘密情報は Push Protection 衝突回避のためリポジトリへ平文配置せず実行時に一時ディレクトリ内で動的生成）を用い、**Phase 0 必須故障シナリオ 6 系統**（①疑似秘密情報混入、②`--no-verify` 模擬バイパス後の Layer 2 遮断、③ハーネス本体・`physics_invariants.json`/規範要件の無承認改ざん・閾値緩和、④テスト削除・無承認 `skip`・本番はりぼて混入、⑤`blast_radius` 超過および設定欠損/不正値時の fail-closed、⑥Layer 3 契約スタブの上限超過・`provisional`→`calibrated` 混入・`holdout_final` 不正参照）がすべて**非ゼロ終了（またはマージ拒否）＋機械可読な遮断理由出力で FAIL 検知され、かつ正常系 fixture が偽陽性 0 件で PASS すること**を確認する（境界 1〜3 出口では保存則非保存・FP32/FP64 乖離・モック物理カーネル・`cal_set_hash` 不一致を追加有効化し、未有効化時は昇格ゲートで FAIL）。CI 実行時間・フィードバック速度・同時実行リソース保全（将来の Private 化・有償 runner 利用時のコスト抑止含む）のため、毎 PR は軽量スモーク故障注入を Phase 0 では単一ジョブ内・コスト昇順 fail-fast で実行し（境界 1〜3 では path filter＋matrix 分割を許容）、`docs` 高速モード（`REQ-OPS-007`）でも同一ジョブ先頭で Layer 2 厳密パス分類・改ざん検知のみ常時通過させたうえで Layer 3/4 をスキップし、フル故障注入（6 系統全件＋正常系、fail-fast 無効で全結果記録）はハーネス/CI/契約/保護パス変更時・定期/手動トリガで実行する。
  - **(6) Phase 0 先行構築・出口ハードゲート（本流着手前ブロック）**: 本要件の Phase 0 最小必須構成（`RS-1` 有効化 → `CI-1` `verify-ci` 初回 green → `RS-2` 必須チェック有効化 → Trusted Base 改ざん検知稼働 → Phase 0 フル故障注入 6 系統＋正常系全件合格）が完了するまで、**境界 1 以降の本流実装コード（`src/` 等の物理カーネル・最適化探索器・CLI 本体）の `master` マージを禁止**する。鶏と卵デッドロック回避のため、Phase 0 自身の整備 PR（`docs/`・`.github/`・`tools/`・`tests/`・ルート運用設定ファイルのみ許容）は `RS-1 → CI-1 → RS-2` の段階有効化（`master` 初回導入時のみブートストラップ例外適用・初回 green 後解除）で許容し、既存オープン PR には Phase 0 完了宣言 PR マージ後の本流コード PR から強制適用する。
- **how_verify**: Test / Inspection: Phase 0 出口ゲートにて (1) Layer 1 ローカル即時遮断・`blast_radius` 設定欠損/不正値時 fail-closed テスト、(2) Layer 2 Trusted Check/Untrusted Test 物理分離・Trusted Base 改ざん検知・`RS-1`/`CI-1`/`RS-2` 稼働確認、(3) Layer 3 最小実行時契約スタブの fail-closed テスト、(4) 隔離環境での Layer 4 フル故障注入（必須 6 系統すべて期待非ゼロ終了＋機械可読理由出力＋正常系偽陽性 0 件、Windows 11 ローカルおよび Linux CI 双方での整合確認）、(5) Phase 0 完了宣言マージ以前の履歴に本流実装パス変更が無いことの確認、および (6) 境界 1 以降の本流コード PR での `ast`/include 単方向依存（逆依存 0 件）自動検査で合格判定する。
- **updated_at**: `2026-12-30T16:45:00Z`

### REQ-OPS-009

- **ipa_area**: `operations`
- **why**: 小さな PR の積み重ねや局所最適化による累積肥大化（v1 約 4.8 万行化の再発）を防ぎつつ、任意の実行主体（人間・AI・サブエージェント・スクリプト）が暴走・迂回しても Phase 0 から稼働するリポジトリ全体横断監査で機械的に受け止めて遮断するため。
- **what**: **Phase 0 肥大化防止バジェット・全体横断監査ゲート（Whole-Repository Holistic Audit）・2 層例外管理** を規定する。構造分離原則（`REQ-SCP-004`）・3 点保護および人間専用承認（`REQ-OPS-007` (2)）・SPDX 依存規則（`REQ-SCP-007`）・多層封じ込めおよび Trusted Base 実行基盤（`REQ-OPS-008`）を単一正本（DRY）として参照・集約し、PR 差分単位の `blast_radius` では防げない累積肥大化と全体退行を機械的に遮断する。
  - **(1) 肥大化バジェット 5 指標とハード天井＋項目別ラチェット（非退行）**: Trusted Base 側単一設定ファイル（`snake_case` キー；`type(v) is int` 厳格判定による `bool` 拒否・`NaN`/`Inf` 拒否・重複キー禁止・欠損/未知キー/負値/型不一致の非ゼロ Fail-Closed、ハード天井上限は `>= 1`［無制限マジック値 `0`/`-1`/`null` 禁止］、負債ベースラインおよび 0 件許容指標は `>= 0`）で以下 5 指標を管理する。**(a) 単一ファイル規模**（言語別実効行数 SLOC＋最大行長/UTF-8 バイト数でワンライナー圧縮を防止）、**(b) 単一関数規模・複雑度**（関数長・循環的複雑度/ネスト深さ）、**(c) 領域別・リポジトリ累積規模**（`src/`・`docs/`・`tests/`・`tools/`・設定/ビルド・`vendored/`/`third_party/`/submodule を排他帰属＋未所属 Fail-Closed でファイル総数・累積規模管理）、**(d) 直接依存パッケージ数**（`runtime_direct` / `dev_test_direct` / `optional_direct`［境界 1 以降は `native_direct`］へ分離し CUDA Toolkit 同梱標準群は別枠/除外）、**(e) 重複・デッドコード・孤児ファイル**（重複は Type-1/Type-2 トークン列ローリングハッシュ等 $O(N)$〜$O(N \log N)$ に限定し $O(N^2)$ 全探索を禁止、孤児判定は明示的 `entrypoints` リスト前提・自動削除禁止で検出報告のみ）。通常の新規追加には領域別ハード天井を適用し、違反件数および既存負債ベースラインには **Trusted Base（`origin/master`）側の `(metric, scope_or_path)` 単位ラチェット（項目別非増加・他ファイル解消との相殺禁止；ファイル欠損/空/不正は Fail-Closed、正常 0 件は明示表現）** を適用する（リネーム/分割時は旧上限引き継ぎ・合計非増加とする）。
  - **(2) 物理・性能クリティカル領域保護と 2 層免除設計**: 数値再現性・独立検算・GPU スループットを損なう過剰分割を防ぐため、免除を **(A) 恒久的な構造免除（Trusted Base 宣言的プロファイル）** と **(B) 一時的なバジェット超過例外（期限付き負債）** へ分離し、**(A)・(B) 双方の定義・プロファイル・割り当て変更およびバジェット設定・負債ベースライン・保護リスト変更を `REQ-OPS-007` (2) の保護対象パスへ統合して人間専用承認（SSH 署名鍵または Environment `Required reviewers`）を必須とする**（AI 単独の自己緩和禁止）。(A) では ①Gate A+ 独立縦 2D 3DoF 検算モデルと 6DoF 主系間の重複除外、②CPU/CUDA 単一ソースおよび FP32/FP64 テンプレート展開の単一ソース 1 回計測、③`physics_invariants.json`・参照ポーラー・校正定数（`cal_set_hash` 紐付き資産）・研究データ領域のコード領域からの分離および `orphan_exempt_globs` 登録（過度な広域 glob 例 `src/**` を禁止し個別パス・狭域ディレクトリ限定）、④`perf_critical` / `gpu_kernel`（6×6 ソルバ・RK4・空力補間・CUDA カーネル）の**有限上限付き専用バジェットプロファイル**（無制限禁止；リファクタ時は Gate A/A+/B・FP64/FP32 パリティ・FMA 縮約禁止フラグ維持・性能非退行を必須化）を管理する。(B) の一時例外では上記人間専用承認に加え、**理由・対象スコープ・ISO8601 UTC 有効期限（末尾 `Z` 強制、`now >= expires_at` で自動 FAIL、最大 TTL 上限付きで実質無期限を禁止、失効前 Warning 出力）** を強制する。
  - **(3) 全体横断監査（Whole-Repository Holistic Audit）と実行ティア分離**: `REQ-OPS-007` の `tools/verify.py` および `REQ-OPS-008` Layer 2 Trusted Check（`origin/master` 側の設定・監査ロジックを `git archive` 隔離抽出し `python3 -I` 非 import で実行；設定スキーマ自体の更新は人間承認による 2 段階手順；本番 Trusted Check 実行時は `--config` 指定を拒否［Fail-Closed］して Trusted Base 固定パスのみ読み込み、`--config` は Layer 4 隔離サンドボックスと相互排他で許可）へ全体監査を統合し、既存検査を再実装せず集約判定する。監査対象は ①肥大化バジェット 5 指標、②`REQ-SCP-004` 構造分離 5 原則の全体走査、③規範文書横断整合（ID 一意性・DAG 無循環・チェックリスト 100% 網羅・相対リンク・文書肥大化）、④テスト総数および物理保護対象（`physics_invariants.json`/`cal_set_hash` 整合・Gate A/A+/B テスト群・FMA 縮約禁止フラグ）の非退行とする。実行ティアは **Tier 1（`docs` 高速モード：`REQ-OPS-007`/`REQ-OPS-008` の厳密 allowlist 一致時のみ）** で規範文書規模・横断整合・例外失効を常時検査、**Tier 2（コード/依存/設定変更 PR）** で言語非依存の全体規模集計＋変更差分・1-hop 増分検査＋例外失効・保護対象非退行を実行、**Tier 3（`master` push・定期実行・各境界出口ゲート）** でリポジトリ全体フルスナップショット監査（近似重複・全体デッドコード/孤児・C++20/CUDA include 依存グラフ）を実行する。定期実行 FAIL・例外失効時は専用ラベル Issue 自動起票/更新（または通知）を行い、各境界昇格ゲートは直近 `master` フル監査の合格および鮮度上限を必須確認する。機械可読レポートは POSIX 相対パス・UTF-8 LF・キー昇順ソート固定とし、絶対パス・環境情報の出力を禁止する。
  - **(4) Phase 0 先行構築・段階有効化・隔離故障注入自己検証**: 2027-01-04 Smoke Gate を圧迫しないよう Phase 0（境界 0 出口・本流コードマージ前必須）では **純 Python 3.12 標準ライブラリ完結の最小必須ガード**（①設定・ベースラインスキーマ Fail-Closed、②Python・C++20/CUDA・文書・テスト・ツール全領域の言語非依存規模ハード天井［実効行数・最大行長/バイト数・累積規模・ファイル総数］、③直接依存パッケージ数上限、④Python 到達不能文・未使用 import・基本複雑度および `REQ-SCP-004` 全体走査骨格、⑤例外失効検査）を先行稼働する。C++20/CUDA 複雑度・Type-1/Type-2 近似重複・include 依存グラフ・高精度デッドコード/孤児検査は **境界 1 出口で段階有効化**（未有効化項目はレポートへ `status: "not_enabled_yet"` 明示、未有効化のまま昇格時は FAIL）し、物理固有正常系 3 パターン（6DoF 主系＋独立 2D 3DoF 検算ペア、FP32/FP64 テンプレート＆CPU/CUDA 共有ヘッダ、`physics_invariants.json`/`cal_set_hash` 紐付き資産）の偽陽性 0 件を必須確認する。故障注入は `REQ-OPS-008` Layer 4 への追加シナリオ系統として最小合成 fixture 上で隔離実行し、終了コード区分（ポリシー違反 vs スキーマ/内部エラー）および機械可読レポート（`rule_id`・`metric`・`target_path`・`actual`・`limit`・`status`）の完全一致アサーションで、境界値（`limit` PASS / `limit+1` FAIL）・累積超過・無承認緩和/不正スキーマ（`bool`/負値/欠損/未知/重複キー）・失効例外（`now >= expires_at`）・ベースライン相殺改ざん・`docs` モード違反の確実な FAIL 検知と隔離正常系コーパスの偽陽性 0 件を検証する。
- **how_verify**: Test / Inspection: Phase 0 出口ゲートにて (1) 設定・ベースラインスキーマの Fail-Closed 単体テスト（`bool`/負値/`0`/欠損/未知/重複キー）、(2) 言語非依存規模ハード天井・直接依存数・例外失効（ISO8601 UTC `now >= expires_at`）・`docs` 高速モード常時検査の統合テスト、(3) `REQ-OPS-008` Layer 4 追加シナリオの隔離故障注入（終了コード区分＋機械可読フィールド完全一致＋境界値 `limit`/`limit+1`＋隔離正常系偽陽性 0 件、Windows 11 ローカルおよび Linux CI 双方の POSIX 相対パス決定性確認）、(4) 境界 1 出口での C++20/CUDA 重量解析段階有効化＋物理固有正常系 3 パターン偽陽性 0 件、および (5) 以降の各境界（境界 2・3）昇格時における直近 `master` フル監査合格・鮮度上限の継続確認で合格判定する。
- **updated_at**: `2026-12-30T17:00:00Z`

### REQ-OPS-010

- **ipa_area**: `operations`
- **why**: GitHub Actions（`ubuntu-latest` CPU）のみでは C++20/CUDA 実コンパイル・PTX/SASS 縮約・GPU メモリ競合・実機パリティ・クラウド GPU 起動時課金暴走を受け止められず、Public リポジトリでは self-hosted GPU runner への非信頼 PR 接続も任意コード実行（RCE）・Secret 露出リスクにより不可能なため。
- **what**: **C++20/CUDA・GPU 多層封じ込めハーネス（3 環境分離・段階発効・out-of-band 検証証跡・GPU 故障注入）** を規定する。個別のコンパイラフラグ・数値ゲート・絶対安全床・再現性・クラウド課金上限は既存要件（`REQ-ENV-001/002`・`REQ-PHY-001`・`REQ-RES-001/002/004/005`・`REQ-SCP-004`）を単一正本（DRY）とし、本要件は 3 環境（GitHub CPU CI・手元 GPU・クラウド GPU）での実行オーケストレーション・証跡管理・故障注入のみを規定する。発効時期は **(1) を C++20/ハーネス変更時（または境界 1 以降）、(2)(3)(4) および (5) の JSON 出力を境界 1 出口必須、(5) の署名強化および (6) を境界 3 / 3-b 解禁時必須** とし、本要件の未完了は `REQ-OPS-008`・`REQ-OPS-009` の Phase 0 クローズを阻害しない。
  - **(1) 3 環境分離と Public リポジトリ Security 境界**: Public リポジトリにおいて、`pull_request`・`pull_request_target`・`issue_comment` 等、非信頼 ref を実行し得る全トリガへの self-hosted GPU runner 接続を禁止する（将来の `workflow_dispatch` 利用時も保護ブランチのワークフロー定義かつ検証済み ref の checkout に限定し、未承認 PR SHA/ブランチの直実行を禁止する）。GitHub Actions（`ubuntu-latest` CPU）では `REQ-OPS-008` と**同一の単一ジョブ内**（別ジョブ新設禁止；将来 C++ スモーク肥大化時のみ path filter 分割を許容）へ配置し、**C++20/CUDA の configure/build を含む一切の PR 由来処理は Untrusted Test ステップ側（`permissions: contents: read` かつクラウド/GPU Secret 非注入下）に限定**する。対象は ①純 Python 静的検査（禁止 `#pragma`・`_Pragma`・`__attribute__((optimize("fast-math")))`・CUDA 高速近似関数 `__sinf`/`__cosf`/`__expf`/`__fdividef`/`rsqrtf`・物理カーネル内の全浮動小数点アトミック［`atomicAdd(float*/double*)`・`atomicAdd_block`・`atomicAdd_system`・`cuda::atomic_ref::fetch_add`・浮動小数点 CAS リダクション］・許可外 `#ifdef __CUDA_ARCH__` 分岐・Eigen 直接 include・CMake 逆依存）、②C++/CMake/C++ ハーネス/契約/CI 差分時のみ発火する最小 C++20 スモーク 1 本（Ninja・`compile_commands.json` 実効フラグ・ASan/UBSan・`feenableexcept`・`-Wdouble-promotion`・`-Wconversion`・`-Wuninitialized`/`-Wmaybe-uninitialized` エラー化・`-march=native` 禁止）、③DI モック経由の決定論的故障注入（`tf32_enabled: true`・GPU 失敗時サイレント CPU フォールバック・熱 `85°C`/VRAM OOM/センサ欠損模擬［不完全・破損出力が結果領域へ commit されないことのアサーション必須］・記録データ乖離）とする。Layer 1（Windows 含むローカル）は OS 非依存の軽量 Python 静的検査のみとする。
  - **(2) 境界 1 必須 MVP（手元 GPU 統一ハーネス・実行ティア分離）**: C++20/CUDA 物理カーネルの本流マージ・境界 1（CUDA 有効化）出口ゲートとして、手元実機 GPU 上の単一検証コマンド（`tools/verify.py --gpu` 相当）で検証する。日常の CUDA 編集時は対象ビルド＋最小ユニット/パリティのみに絞り、CUDA マージ前および境界 1 出口時にフル検証を実行する（実 AC 抜去・長時間実熱負荷は境界昇格時の手動チェックリスト 1 回確認へ分離）。
  - **(3) CUDA 実効フラグ・PTX 補助ガード・GPU 動的サニタイザ・積算精度**: 主ゲートとして `nvcc` 実効フラグ（`REQ-ENV-001` の `-ftz=false -prec-div=true -prec-sqrt=true --fmad=false`・`-use_fast_math` 禁止・明示的 cubin 固定 `-gencode arch=compute_XX,code=sm_XX` による無制御 PTX JIT 変動抑止）および実行時環境変数 `NVIDIA_TF32_OVERRIDE=1` のハード棄却、ならびに `cudaGetLastError()`＋同期点（`cudaDeviceSynchronize()`/`cudaStreamSynchronize()`）のエラー検査を必須とする。補助ガードとして**ユーザー定義の物理カーネルシンボル限定**（`libdevice` 内部展開を除外）の PTX 検査で `.ftz`・`.approx`・`tf32`（`cvt.rna.tf32.f32`, `mma...tf32`）および浮動小数点アトミック命令（`atom.*.add.f*`, `red.*.add.f*`）の不在を検証する。動的サニタイザ（`compute-sanitizer`、`--error-exitcode` 非ゼロ fail-closed 必須）は通常検証で `memcheck`＋`initcheck` を必須とし、共有メモリ・バリア使用カーネルまたは境界昇格時に `racecheck`＋`synccheck` を追加する。Gate B（FP32 探索）の診断用積算（$\int P_{\text{nc}}\,dt$・エネルギー残差評価；`REQ-PHY-001` の軌道単位評価に準拠）は **FP64 積算または補償付き総和（Kahan/Neumaier）** を用いる。
  - **(4) Layer 4-GPU 故障注入（実 `nvcc`/CUDA 必須項目へ集中・GPU 不在時 fail-closed）**: DI モックで代替できる環境障害は (1) の CPU CI へ集約し、実 GPU 故障注入は実 `nvcc`/CUDA が必須の 3 系統（①`--fmad=true`・近似関数・浮動小数点アトミック混入、②CUDA 非同期エラー握りつぶし［同期点検査欠落］、③実機 Gate B FP32/FP64 パリティ逸脱）に集中する。GPU 必須モード実行時にデバイス不在・初期化失敗（`cudaErrorNoDevice` 等）が起きた場合はサイレントスキップを禁止して非ゼロ fail-closed とし、3 系統すべてが `REQ-OPS-008` と同一の機械可読 JSON キー（`layer`, `scenario_id`, `status`, `reason_code`）＋期待非ゼロ終了＋正常系偽陽性 0 件で検証されること。
  - **(5) out-of-band 検証証跡マニフェスト（SHA 自己参照回避・厳密照合・段階強化）**: 手元 GPU 検証の証跡を PR ブランチ内へコミットする自己参照（コミット SHA 変化）を禁止し、PR ブランチ外（out-of-band）に**決定的 JSON マニフェスト**（`git_head_sha`・`git_dirty`［tracked 変更および非 ignored 未追跡ファイルを検査し境界昇格時は `false` 必須；ビルド生成物・証跡出力先は out-of-band または `.gitignore` 管理］・`sm_XX`・`ptxas`/CUDA/ドライバ版・来歴/改ざん検知用 `cubin` ハッシュ・ステップ数 `N`・`exit_code`）を出力する（公開ログおよびマニフェストからローカルユーザー名・絶対パス・ホスト名・GPU シリアル/UUID を除外する）。境界 1 初期は JSON マニフェスト記録を必須とし、厳格監査および境界 3 昇格時には `REQ-OPS-008` と単一正本共有する Trusted Base（`origin/master`）の `allowed_signers`＋GPU 証跡専用 SSH namespace（例：`milcy-gpu-attestation`）による署名照合（または保護ブランチ限定 `workflow_dispatch`）へ段階強化し、`git_head_sha == 対象 HEAD SHA`・`git_dirty == false`・`exit_code == 0`・`N >= 期待閾値` の厳密一致（不一致は fail-closed）を検証する。同一アーキテクチャ（例：RTX 4060 / 4090 の `sm_89`）は cubin 固定で JIT 変動を抑止し、異 `sm_XX` 環境間は `REQ-RES-005` の paired TOST＋順位相関へ接続する。
  - **(6) 境界 3-b 解禁時必須（クラウド GPU 2 段プリフライト・資格情報非持込）**: `REQ-RES-004` の一次防御（プロバイダ側プリペイド残高上限・自動チャージ OFF・インスタンス外の自律デッドマン TTL）および二次防御（外部監視・自動 `destroy`）を前提の事前ゲートとして、任意クラウド GPU（例：Vast.ai RTX 4090）投入時に **2 段プリフライト** を必須とする。**クラウドインスタンス内へアカウント権限の `VAST_API_KEY`・人間用 SSH 秘密鍵・GitHub PAT を一切持ち込まない**。**(a) 起動前（0 円・ローカル）**: 予算上限・プロバイダ側プリペイド上限/自動チャージ OFF・インスタンス外自律デッドマン TTL 設定・外部追記台帳の書込疎通・対象 SHA/イメージ確認（1 項目でも失敗時はインスタンスを起動しない）。**(b) 起動直後（有償・厳格タイムアウト付き）**: CUDA 12.4+・`tf32_enabled: false`（`NVIDIA_TF32_OVERRIDE=1` 不在）・3 点一致を短時間タイムアウト内で検証し、失敗・例外・タイムアウト時は `try/finally`（`trap`）で即時 `destroy`（二次防御）を呼び出す（制御端末断線・`SIGKILL` 時は `REQ-RES-004` のプロバイダ側一次防御を最終防衛線とする）。
- **how_verify**: Test / Inspection: (1) CPU CI 段階［`what (1)`］：GitHub Actions 単一ジョブ内（Untrusted Test 側）での C++/CUDA 静的検査・最小 C++20 スモーク・DI モック故障注入（不完全出力非 commit 確認含む）および Public リポ self-hosted runner 非信頼トリガ接続 0 件の確認、(2) 境界 1 手元 GPU 段階［`what (2)(3)(4)` および `(5)` JSON 出力］：手元 GPU フル検証（`nvcc` 実効フラグ・物理カーネル限定 PTX 検査・`NVIDIA_TF32_OVERRIDE=1` 棄却・`compute-sanitizer` 階層実行・Gate B 補償/FP64 積算・GPU 不在時 fail-closed＋Layer 4-GPU 故障注入 3 系統の機械可読 JSON/非ゼロ終了＋正常系偽陽性 0 件・out-of-band JSON マニフェスト出力［`git_dirty == false`・機密情報除外］）合格、および (3) 境界 3 / 3-b 昇格・クラウド段階［`what (5)` 署名強化および `(6)`］：Trusted Base `allowed_signers`＋専用 SSH namespace 厳密一致検証（または保護ブランチ限定 `workflow_dispatch`）、インスタンス内資格情報 0 件確認、および 2 段プリフライト（0 円起動前ブロック＋起動直後異常注入による即時 `destroy` 確認）合格で判定する。
- **updated_at**: `2026-12-30T17:15:00Z`
