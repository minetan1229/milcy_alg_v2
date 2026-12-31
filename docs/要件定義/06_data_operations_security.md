# 6. データ統治・運用監視・セキュリティ・リポジトリ基盤要件（`data_operations_security`）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 用語・記号正本: [glossary.md](./glossary.md)

### REQ-DAT-001

- **ipa_area**: `migration`
- **why**: 端末故障や移動時にフォルダコピーだけで別 OS・別端末へ引き継ぎ再開でき、`provisional` / `smoke_only` / `calibrated` データの混入や symlink/junction 経由のパス逸脱を防ぐため。
- **what**: **可搬データルート分離・データ隔離領域・二層マニフェスト・パス規約** を規定する。
  - 絶対パス保存を禁止し、可搬データルートと端末固有ランタイム設定（認証鍵・`.env`・プロファイル・ローカルキャッシュ）を厳密分離する。
  - 可搬データルート内は **`provisional` / `smoke_only` / `calibrated_fit` / `holdout_final`** の 4 領域へ分離し、境界 3 の校正・ホールドアウト評価が `provisional`・`smoke_only` を参照した場合は実行拒否する（`smoke_only` は 3-a 実験条件の参考閲覧のみ可）。
  - パス規約は小文字 ASCII（`REQ-DAT-003` の正準大文字 ID はパス生成時のみ小文字化）・OS 禁止文字排除・大文字小文字衝突禁止・UTF-8（BOM なし）・LF・**相対パス `120` UTF-16 コード単位以内かつ POSIX パス成分 `255` バイト以内**（いずれもアトミック書込用一時ファイル接尾辞を含む上限；ルート配置目安 `80` UTF-16 コード単位以内）とする。
  - **全パス要素走査によるリンク拒否**: データルート自身を含む対象ファイルまでの全パス要素をリンク非追従検査（`lstat` / `O_NOFOLLOW` / `FILE_FLAG_OPEN_REPARSE_POINT` / `is_symlink()` / `is_junction()`；`realpath()` 単独による包含判定は不可）で走査し、すべての Name Surrogate リパースタグ（`tag & 0x20000000 != 0`）・クラウド同期ファイルタグ（`IO_REPARSE_TAG_CLOUD*`）・symlink・junction・`..` 成分・UNC パス・ADS をすべて拒否する（OneDrive 等のクラウド同期フォルダ配下は実行時 Fail-Closed 拒否とし、カーネルレベルの TOCTOU 原子性保証はスコープ外）。
  - 静止点コピー時のマニフェストは **(a) 必須コアファイル群（ハッシュ不一致/欠損＝エラー）** と **(b) 大容量メディア添付群（未同梱時は警告付きスキップで探索再開可）** に二層化する。
- **how_verify**: Test: 静止点軽量コピー→別 OS 再開テスト、4 領域混入拒否テスト、ルート内・ルート外双方の Name Surrogate / `IO_REPARSE_TAG_CLOUD*` / symlink / junction 全パス要素拒否テスト、および最悪ケース相対パス長（アトミック一時ファイル接尾辞込みで $\le 120$ UTF-16 コード単位・成分 $\le 255$ バイト）自動検査で確認する。
- **updated_at**: `2026-12-31T03:00:00Z`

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
  - iPad 第 10 世代 2 台の 4K 60fps HEVC 撮影（1 台あたり約 `400 MB/分`・2 台合計約 `800 MB/分` 想定；Stage 1 全体［トリム・無効試行含む総投擲数約 900〜1,700 投×15〜60 秒/投］で生動画約 `180 GB〜1.36 TB`、2 世代複製込みで約 `0.36〜2.72 TB` 想定）に備え、十分な退避容量（例: 2 TB 級外部 SSD × 2）を確保し、撮影セッション間に iPad 空き容量確認と PC／外部媒体への退避を行う。
  - **(1) 実機生ログ・動画・審査結果・`slate_alias` 写像表**: 実験終了ごとに 2 箇所へ初回複製＋ハッシュ台帳照合を行う。
  - **(2) 探索チェックポイント・台帳**: 1 日 1 回差分退避（ローカル全損 RPO 24 時間）＋**週次ハッシュ照合**を行う。
  - **(3) 実データ復元テスト**: 月 1 回（および各境界完了時）実施する。
- **how_verify**: Test / Inspection: バックアップ 2 世代のハッシュ照合ログおよび月次復元テスト（別ディレクトリへの完全復元＋データ一致）記録で確認する。
- **updated_at**: `2026-12-31T04:05:00Z`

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
  - **要確認検知**: 非負の滞空時間評価値に対し、同一 `crn_epoch_id` の有界窓でウォームアップ `200` 正常評価（かつ $n \ge n_{\min}$）完了後、単一規則 **`value > max(robust_upper, 1.25 × 実機検証済み最高値)`**（`robust_upper` は同一 `crn_epoch_id` 窓のロバスト上限［例: `median + 3*MAD_scaled` またはトリム $\mu + 3\sigma$、$\sigma = 0$ またはトリム標準偏差 $\sigma_{\text{trim}} = 0$ 時は最小マージン $\epsilon$ を加算し微小浮動小数点ノイズ誤発火を防止；$n_{\min}$・`MAD_scaled` 換算係数・トリム率・$\epsilon$ の具体値は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲］、全値 `isfinite()` 必須；通常評価窓内に非有限値が混入した場合は窓統計を続行せず即時 Fail-Fast 停止または隔離＋自動一時停止とする）で検知し、ローカル永続ログ・CLI へ即時記録・通知する（外部 Webhook 通知は `REQ-OPS-005` 任意連携）。実機検証済み記録が 0 件のときは `value > robust_upper` 単独で判定する（`MAD == 0` かつ $\sigma > 0$ のタイ集中時はトリム $\mu + 3\sigma$ へフォールバック）。**直近 200 評価窓の全要素が完全同一（$\sigma = 0$）かつ実機記録 0 件となった場合は定数出力退化バグ疑い（`degenerate_constant_output`）として自動一時停止** する（ウォームアップ未満または単発時は警告ログ記録＋Gate B・軽量サニティ適用）。
  - **診断エビデンスとバックプレッシャ**: 要確認検知時は診断エビデンス（エネルギー推移・最大迎角・揚抗比・折り図；**容量上限 `500 MB`・最新 `200` 件ローテーション**・機密マスク付）を出力する。ソフト閾値（具体値は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲）超過機または軽量自動サニティ（Gate B 健全性・最大迎角の物理レンジ内）不通過機は審査完了まで親候補からブロックする。審査待ち（`pending`）エビデンスはローテーション削除対象外とし（`500 MB`・最新 `200` 件ローテーションは非 `pending` エビデンスのみ削除対象）、同一設計クラスタの重複を集約（dedup）したうえで `pending_count >= pending_max_count`（`pending_max_count = 100`）**または `pending` 合計容量が `500 MB` 上限に達した場合**は、ローカル実行では探索を一時停止する（`pending` は削除しない）。クラウド実行時は同条件（`pending_count >= pending_max_count` または `pending` 合計 `500 MB`）到達時、一時スパイクでの誤破棄を防ぐため**まず異常親の昇格を凍結し、TTL 待機中の新規 `pending` 診断エビデンス出力を抑制（メタデータ／件数記録のみへ縮退して `500 MB` 超の無制限膨張を防止）したうえで、アイドル／未解消状態が事前定義 TTL を超過した場合のみ `REQ-RES-004` の自動 `destroy` へ連動** させる。
- **how_verify**: Test: 異常注入テスト（発散・通常評価窓内非有限値の Fail-Fast 停止／隔離＋自動一時停止・Gate B 違反・`L/D > 25` ハード自動棄却・`max(robust_upper, 1.25×実機最高値)`・`MAD == 0` フォールバック・$\sigma = 0$ / $\sigma_{\text{trim}} = 0$ 時の最小マージン $\epsilon$ 加算・直近 200 評価 $\sigma = 0$（`degenerate_constant_output`）自動一時停止・`pending_max_count = 100` または `pending` 合計 `500 MB` 到達時のローカル停止＆クラウド異常親凍結＆TTL 待機中 `pending` 診断出力抑制→TTL 超過 `destroy`［`pending` 非削除確認含む］）で 3 レーン分類とエビデンス保護を確認する。
- **updated_at**: `2026-12-31T04:05:00Z`

### REQ-OPS-004

- **ipa_area**: `availability`
- **why**: 無人稼働中の電源断ロスを最小化しつつ、ドメイン上の正常棄却や窓未充填時の誤停止を防ぐため。
- **what**: **2 段階チェックポイント・エラー種別分離・2 段階全滅ガード** を規定する。
  - **RPO 3 階層準拠**: 同一ストレージ残存時のプロセス異常終了・OS 再起動に対する高速探索バッチの許容ロスト時間（RPO）は **`15 分` 以内**、クラウドバースト外部同期は上限 `30 分`・目標 `15 分`（強制 `destroy` 時未同期分のチェックポイント・アーカイブ進捗は損失許容；`REQ-RES-004`）、PC・ストレージ全損時は日次退避（`REQ-DAT-005`）により最大 `24 時間` とする。重い単体検証（CFD 等）はケース完了ごとにアトミック保存する。
  - **失敗カウンタ分離**: (a) システム/実行エラー（OOM・I/O 失敗・異常終了・タイムアウト）と (b) ドメイン/物理棄却（トポロジー破綻・寸法超過・NaN/Inf・`L/D > 25`）を分離する。システムエラーは自動リトライ・再開するが、連続 `5` 回失敗または直近 `20` 評価（窓充填後 `len(err_window) == 20`；未充填中はエラー率判定を抑止し連続 `5` 回失敗のみ適用）でエラー率 `> 20%` に達した場合は自動一時停止する。
  - **2 段階全滅ガード**: 初期集団収集フェーズ（最初の有効個体 1 件発見前）は **連続 `1,000` 評価または `10 分`**、定常探索フェーズは **連続 `100` 評価 100% 棄却**、または **非重複（タンブリング）200 評価窓**（各窓 `len(window) == 200`、未充填中は棄却率判定を抑止）でのドメイン棄却率 `> 0.95`（`>= 191/200`）の **連続 2 窓超過（計 400 評価；1 窓目は Warning 通知＋診断出力のみ、通常窓 `<= 190/200` 完了時は `consecutive_bad_windows = 0` へリセット）** で一時停止し、人間承認後の再開時に連続棄却カウンタおよびタンブリング窓状態 `(window_total, window_rejected, consecutive_bad_windows)` を `(0, 0, 0)` へ明示リセットする（チェックポイント復元時は保存値を保持する）。また **新規に `初期集団収集 → 定常探索` へ遷移した時点のみ**（チェックポイント復元時の再入場を除く）タンブリング窓状態と連続棄却カウンタを `(0, 0, 0)` へリセットし、遷移を引き起こした最初の有効個体を新規タンブリング窓の先頭 1 件目として格納する。
- **how_verify**: Test: 強制終了からの RPO 15 分以内復旧テスト、システムエラー注入停止テスト（未充填時 `len(err_window) < 20` のエラー率誤発火なし・連続 5 回停止・充填後 `> 20%` 停止）、およびドメイン棄却 2 段階全滅ガード（新規遷移時リセット・復元時非リセット・窓未充填時の非誤発火・非重複 2 連続窓 `191/200`（1 窓目 Warning→2 窓目停止）・通常窓 `<= 190/200` 完了時の `consecutive_bad_windows = 0` リセット・人間承認後再開時の連続棄却カウンタ＋`(window_total, window_rejected, consecutive_bad_windows)=(0, 0, 0)` リセットおよびチェックポイント復元時保存値保持）テストで確認する。
- **updated_at**: `2026-12-31T03:00:00Z`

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

### REQ-SEC-002

- **ipa_area**: `security`
- **why**: 依存パッケージおよび GitHub Actions の既知脆弱性・サプライチェーン攻撃（公開直後リリース・imposter commit 等）を迅速に検知・緩和しつつ、本プロジェクト固有の 3 点編集ロック・SPDX 許可リスト・物理ベースライン凍結・数値再現性および個人開発の CI 運用負荷と矛盾しない自動更新統治を確立するため。
- **what**: **依存関係セキュリティ監視・Dependabot 自動更新統治** を規定する。
  - **(1) 適用エコシステム・段階有効化・対象外境界**: Phase 0（`RS-1`）で GitHub リポジトリ設定の Dependency graph・Dependabot alerts・Dependabot security updates を有効化する。`.github/dependabot.yml` による version updates は対象ファイル配置と連動して段階有効化し（`github-actions` は `CI-1` の `.github/workflows/verify.yml` 導入と同時、`uv` は `uv.lock` 導入と同時；未配置エコシステムの先行記載を禁止）、`verify-ci` で `pyproject.toml` ↔ `uv.lock` 整合（`uv lock --check` 等）および `uv.lock` への非同梱 CUDA ランタイムパッケージ（`nvidia-*-cu*`［最低限 `nvidia-*-cu12`］等、単一設定で管理）混入禁止（`REQ-ENV-001`・`REQ-SCP-007` 非同梱原則の機械強制）を検査する。C++20/CUDA 依存および非同梱 CUDA ランタイムは Dependabot 対象外とし、`REQ-SCP-007` の SPDX 検査および手動バージョン固定で管理する。
  - **(2) サプライチェーン防御・PR ノイズ／CI 枠制御**: GitHub Actions の外部 Action は最小化方針とし、ローカル `./` を除く全外部 `uses:`（`actions/*` 含む）に **40 桁フルコミット SHA ピン留め**（バージョンコメント併記、`docker://` は `@sha256:`）＋ GitHub Actions policy による SHA ピン留め強制・許可/ブロックリストを適用する。`github-actions` および後述区分 (A) 数値依存の更新 PR では、上流デフォルトブランチ到達可能性・タグ↔バージョンコメント一致・公開日/差分（`uv.lock` 差分で更新・追加された推移的依存が `cooldown` をすり抜ける既知制約を含む）を人間確認する（composite Action 内部の推移的 Action 不可視性は既知リスクとして管理；区分 (C) dev ツール更新は差分・リリースノート確認レベルへ簡略可）。バージョン更新には **最小パッケージ経過日数（`cooldown`）** を必須設定し（`github-actions` は `default-days` 指定としタグ作成日基準すり抜けを人間確認で補完；セキュリティ更新は `cooldown` 対象外として即時起票）、対象ブランチはデフォルトブランチ（`master`）既定を用いる。通常バージョン更新は個人開発負荷・Actions 無料枠保全のため月次等の低頻度スケジュール＋論理グルーピング（開発ツール系と数値・ランタイム系を厳密分離、セキュリティ更新およびメジャー更新・Python `>=3.12,<3.13` 制約逸脱候補は分離して個別審査）＋エコシステム単位 `open-pull-requests-limit` を設定する（具体設定値・`pyproject.toml` での `exclude-newer` 非常設方針・`exclude-paths`・Windows 11 固有 wheel 確認補完・将来 `uv` workspace 採用時の再評価条件は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲）。
  - **(3) 3 点編集ロック・Trusted Base・自動マージ禁止との整合**: `.github/dependabot.yml`・`.github/workflows/**`・`uv.lock` は `REQ-OPS-007` (2) の 3 点ロック対象②および `REQ-OPS-008` (5) 故障注入シナリオ③の改ざん検知対象へ包含する。`dependabot[bot]` に対する 3 点ロック・Trusted Check・`REQ-SCP-007` 検査の免除を禁止し、自動マージおよび `REQ-OPS-008` (3) に反する `pull_request_target` での特権自動処理を全面禁止する。ロック対象パスを変更する Dependabot PR は bot が人間専用 SSH 鍵で原コミット署名できないため、人間レビューのうえ `REQ-OPS-007` (2) / `REQ-OPS-008` (3) 準拠の正規承認経路（**既定は `verify-ci` 再実行不要かつ secrets 非依存ゲートとなる Environment `Required reviewers`（`Prevent self-review = OFF`）**；Environment 非利用構成時の代替として Tag Ruleset 保護下での承認署名タグ push＋`verify-ci` 再実行、または人間による再コミット/rebase SSH 署名）を通過して初めてマージ可能とする。
  - **(4) 境界別更新区分・物理ベースライン凍結・数値再現性保護**: 全 Dependabot PR で `verify-ci`（`REQ-SCP-007` 準拠の SPDX・Eigen 検査含む）合格を必須とする。Python 依存は **(A) ランタイム数値・統計依存**（`numpy`/`scipy` 等）、**(B) 非数値ランタイム依存**（CLI・印刷・入出力等）、**(C) 開発ツール・CI 依存**（dev 依存・`github-actions`）の 3 区分で管理する。(C) は全境界で更新可（境界 3-c 最終再現パッケージ確定直前は凍結推奨）、(B) は境界 1〜2 では `verify-ci` 合格で通常更新可・境界 3-a〜3-c ではセキュリティ更新および最小 patch に限定し `verify-ci` 合格で可、(A) は境界 1 完了（Gate A/A+ 合格）後〜境界 2 は Gate A/A+（GPU 実装後は Gate B）再検証合格時のみ可とし、**境界 3-a〜3-c の物理ベースライン凍結期間中（`REQ-PHY-005`）は原則凍結**、**境界 3-b の同一 `run_id` 実行中・クラウドバースト中は更新禁止**（ラン完了／区切り時点のみ）とする。凍結期間中の (A) 緊急セキュリティ更新のみ人間承認のうえ、`REQ-RES-005` (a) 基準軌道回帰（FP64 `math.ulp`・FP32 binary32 `ulp_f32` 双方の単一ステップ／非カオス基準軌道）・Gate A/A+/B 再検証（GPU 必須時はローカル GPU 実機ログ記録）および変更パッケージが関与する Python 数値・統計処理（RQMC 点列生成・`cvar_10`・`mivio` 2 次 OLS 等）の決定的回帰テスト合格を条件に例外許可し、**(i) FP32/FP64 双方 `<= 4 ULP`（ビット完全一致含む）かつ全 Gate・数値統計回帰合格** なら同一 `physics_version`・`cal_set_hash` で継続（更新前後 `uv.lock`・理由を記録；コミット SHA から `uv.lock` を一意特定し新規ハッシュ項目は増設しない）、**(ii) `> 4 ULP` だが `REQ-RES-005` (a) 明示変更許容域内かつ全 Gate・数値統計回帰合格** なら実行途中 `run_id` のチェックポイント混在を禁止し `REQ-PHY-005` (3) のセキュリティ例外トリガとして新版数（`physics_version`）発行・旧データ隔離（再校正必要時のみ `cal_set_hash` 更新、境界 3-b クラウドバースト再開時は `REQ-RES-005` (b) paired TOST＋順位相関並列監視を再実施）、**(iii) 非有限値（`NaN`/`Inf`）検出・許容域超過・または Gate／数値統計回帰不合格** なら更新マージを拒否し緩和策（機能無効化・隔離）で対処する（ログ添付形式等の運用手順は [handoff_basic_design.md](./handoff_basic_design.md) へ委譲）。
- **how_verify**: Test / Inspection: (1)［`RS-1`］Dependency graph・Dependabot alerts・security updates 有効化および Actions SHA ピン留めポリシー確認、(2)［`CI-1` / `uv.lock` 導入時］`.github/dependabot.yml` 構文・version updates 限定 `cooldown` 設定・グループ分離・PR 上限設定、外部 `uses:` 40 桁 SHA ピン留め自動検査、`pyproject.toml` ↔ `uv.lock` 整合・`nvidia-*-cu*` 混入検出 FAIL テスト、(3)［`CI-1` / Layer 4］`.github/dependabot.yml` 無承認改ざん時の Layer 2 FAIL 検知、Dependabot PR 相当での `verify-ci`・正規人間承認経路必須動作・自動マージ／`pull_request_target` 不在確認、(4)［境界 1〜3・発生時］初回セキュリティアラート時の `cooldown` 非遅延起票監査記録、依存 3 区分ルール遵守および凍結期間中の緊急数値セキュリティ更新における再検証ログ・3 段分岐記録確認で行う。
- **updated_at**: `2026-12-31T09:30:00Z`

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
  - **(1) 基本品質・安全・横断文書ゲート（決定論的ハードゲート・純 Python 3.12 標準ライブラリ中心）**: `tools/verify.py` はシェル/`LC_ALL=C` 非依存でコスト昇順（fail-fast）実行とし、違反サンプル fixture に対する自己テストと Fail-on-Flake（同一 SHA で 1 回失敗＝即 FAIL、自動リトライ緑化禁止；CI は `fetch-depth: 0` 必須）を具備する。秘密情報スキャン、LF 改行＆大文字小文字衝突検査（PR #3 配置の `.gitattributes` によりリポジトリ全体を LF 統一・バイナリ拡張子明示）、全規範文書 ID 一意性・DAG 無循環・チェックリスト 100% 照合・相対リンク切れ・確定文書内プレースホルダ検出（TBD 免除は frontmatter 自己申告ではなく **リポジトリ相対の厳密パス許可リスト（`docs/要件定義/handoff_*.md`）** および `docs/要件定義/calibration_parameters.md` 内の登録済み Category B `CAL-*` 構造化フィールドのみ許可とし、リンク/LF/秘密は全ファイル必須、外部 URL は非ブロッキング）、静的解析/フォーマット（Python＋C++20/CUDA）、CPU 互換経路での自動テスト、Python＋C++20/CUDA 推移的依存 SPDX 検査。`docs` 高速モードは **`tools/`・`.github/`・統治ファイル（`AGENTS.md`, `.agents/**`, `pyproject.toml`, `uv.lock`）・ルート設定（`.gitattributes` 等）・ロック対象 `docs/` を含まない非ロック `docs/` のみ変更時**（rename 前後・削除パス含め判定し、diff 取得失敗時はフェイルクローズでフル CI 実行）に限定する。
  - **(2) 3 点ディレクトリ集中編集ロック・権限分離・`holdout_final` 情報遮断（段階有効化・対象 `master`）**: ①物理カーネル境界、②Gate A/A+/B 不変基準値（`physics_invariants.json`）・固定参照ポーラー・外部校正定数ファイル・CI 設定・統治ファイル（`AGENTS.md`, `.agents/**`, `.github/**`［`.github/workflows/**`・`.github/dependabot.yml` 含む］, `tools/**`, `pyproject.toml`, `uv.lock`）・規範要件文書（`docs/要件定義/01_*.md`〜`06_*.md`）、③`holdout_final`（追記以外の改変/削除および Read アクセス監査・クエリ予算、`calibrated` 以外からの CLI Fail-Closed 拒否、境界 3-c 以降はリポジトリ外へ物理隔離）およびデータ隔離ルールの無承認変更を CI ブロックする。**AI と同一権限で付与可能な PR ラベル・本文・コミットメッセージのみによる承認を禁止** する。個人開発の 1 アカウント運用（GitHub 仕様上オーナー自身の自己承認不可）では、GitHub Pro Rulesets で `master` への direct/force push 禁止（`RS-1`）→ `verify.yml` 初回 green（`CI-1`）→ 必須ステータスチェック `verify-ci` 有効化（`RS-2`、`Required approvals = 0`・`Code Owners = OFF`）を段階適用する。正当な人間更新の承認証跡は、AI 用 fine-grained PAT の権限剥奪（`contents:write` + `pull_requests:write` のみ、`actions:write` / `workflows:write` / `administration:write` なし）に加え、ロック対象パス変更時に**人間専用 SSH 署名鍵（CI で `allowed_signers` 照合）または Public リポで利用可能な Environment `Required reviewers`（`Prevent self-review = OFF`）**の通過を必須とする二層ガードで担保する（なお 1 アカウント・`contents:write` 保持下では非ロック PR の AI 自己マージ防止はサーバ側単独では強制不能であり、完全分離は AI 用別アカウント移行時に実施；ローカル AI プロファイルおよび Windows GCM 分離手順の正本は `.agents/projects.md`）。段階有効化は Phase 0（`CI-1`/`RS-2`）で最小保護・空疎通確認および CI・統治ファイル（`.github/**`・`tools/**`・導入後 `uv.lock` 等）のロック有効化、境界 1 出口で①物理カーネル境界および②残余（`physics_invariants.json` 等）の有効化、境界 3-a/3-c 出口で校正定数・③凍結有効化とする。CLI・印刷等の周辺ツールは軽量テストで回す。
  - **(3) テスト健全性・はりぼて・ネガティブ検証・AI リトライ上限**: 承認メタデータ（理由・期限・承認者）のない新規 `skip`/`xfail` 追加・CI `skipped` 件数増・収集テスト件数（`pytest --collect-only`）の無承認減少・既存テストの無承認削除を禁止する。物理カーネル純粋計算の単方向依存違反・本番コードはりぼて残存（`Protocol`/`@abstractmethod` 除外）を実コード発生時に段階有効化し、故意に壊した物理入力・係数（負質量・単位 1000 倍違い・`deg ↔ rad`・動圧係数 `0.5` 欠落・$c \leftrightarrow b$ 入替・`°C ↔ K` ズレ・モーメント符号反転・Munk 項二重計上・保存則破り）で期待エラー終了する軽量ネガティブテストを毎 PR 実行する（C++20/CUDA フルミューテーションは不採用）。開発 AI の自動修正ループにはサーキットブレーカー（総修正試行は最大 3 試行［2 リトライ］までとし、同一エラーシグネチャ 2 連続またはテスト弱体化兆候で即停止→人間エスカレーション）を設ける。
- **how_verify**: Test: 単一検証コマンドおよび CI 全ジョブ合格（登録済み Category B `CAL-*` 構造化フィールド以外の TBD 検出・LF 統一確認含む）、ならびに故意違反ブランチ（ロック対象無承認変更・依存違反・はりぼて・壊れた物理入力・無承認 `skip` 追加）での確実な FAIL 検知で確認する。
- **updated_at**: `2026-12-31T09:30:00Z`

### REQ-OPS-008

- **ipa_area**: `operations`
- **why**: 任意の AI モデル・サブエージェント・人間・自動スクリプト・暴走する探索/計算プロセスのいずれかが規約（`AGENTS.md` 等）を無視・バイパスまたは誤操作しても、初期段階から構築した多層ハーネスで機械的に受け止めて被害を封じ込め、本流実装コードや物理基準値・検証データの汚染を防ぐため。
- **what**: **Phase 0 多層封じ込めハーネス（Containment Harness）・Trusted Base 自己改ざん耐性・故障注入自己検証・本流着手前ゲート** を規定する。個別検証ロジックや実行時閾値は既存要件（`REQ-OPS-007` 等）を単一正本（DRY）とし、本要件は「1 層が迂回されても後段層が機械的に受け止める」横断封じ込め契約と自己検証ゲートを定義する（想定脅威は人間誤操作・任意 AI/スクリプトの暴走・契約逸脱とし、リポジトリ管理者アカウント自体の乗っ取りや物理ホスト侵害は Non-Goal とする）。
  - **(1) 実行主体非依存原則と単方向依存境界**: 主防御は操作内容・対象パス・状態遷移・物理/予算閾値に基づく**実行主体非依存（プロンプト・規約遵守非依存）の機械的遮断**とし、`REQ-OPS-002` の `agent:*` 拒否は監査識別および追加防御と位置づける。モノリポ単方向分離（`REQ-SCP-004`）に従い、ハーネスはプロダクションコードの公開契約（CLI/API/スキーマ）のみを参照し、プロダクションコードからハーネスへの逆依存を禁止する（境界 1 以降の本流コード PR で `ast`/include 静的検査を自動実行）。
  - **(2) Layer 1（ローカル即時遮断＝非権威・早期フィードバック層）**: `tools/verify.py`・最小 git hooks（`core.hooksPath` 経由の単一コマンド導入；拡張子なし POSIX `sh` ラッパーで `WindowsApps` スタブを回避して Python 3.12 を解決し未検出時は非ゼロ fail-closed、`.gitattributes` で `eol=lf`・`+x` 固定）・安全な Git/PR 操作契約（`master` 直コミット・force push・破壊的リセット抑止；特定 CLI ファイル名は非固定）・`git worktree` 分離（作業ツリー分離のみであり認証隔離は提供しない）・`blast_radius` 変更範囲制御（Trusted Base 側単一設定ファイルの `snake_case` キーを正本とし、欠損キー・未知キー・`0` 未満・型不一致は非ゼロ fail-closed；自動生成物・lockfile・削除のみ・純粋文書移行は検証条件付き例外とするが**保護対象パスおよびテストファイルの削除は例外から明示除外**）を配置する。Layer 1 は `--no-verify` 等で迂回可能なためセキュリティ境界とみなさず、差分対象中心の高速実行に留め超過検証は Layer 2 へ委譲し機械可読ステータスで明示区別する。AI 実行環境から人間用認証情報（GCM キャッシュ・人間専用 SSH 秘密鍵・特権トークン）を遮断することを本要件の規範とし、具体的なローカル分離手順は `.agents/projects.md` を参照先とする（Public リポジトリ上の同ファイルへ実ユーザー名・秘密パス・トークンメタデータを記載しない）。
  - **(3) Layer 2（サーバ/CI 強制遮断＝権威的最終防波堤・Trusted Base 自己改ざん耐性）**: `REQ-OPS-007` (1)(2) の `RS-1`/`CI-1`/`RS-2`・Secret Scanning/Push Protection・3 点ロック・AI 用 PAT 権限剥奪（`workflows:write = None`）を強制点とし、ワークフローは `permissions: contents: read` 固定・`pull_request` ジョブへのクラウド変更 Secret 投入禁止・`pull_request_target` での PR コード実行禁止を遵守する。**Trusted Base 実行**として、`verify-ci` を **Trusted Check ステップ**（PR コードを一切 import/実行せず、`git archive` 等で隔離抽出した実行時点最新 `origin/master` 側のハーネス・保護パス一覧・`allowed_signers`・`blast_radius` 設定を `python3 -I` で起動し、`git -c core.quotepath=false diff --raw -z --no-renames <merge_base>..<pr_head_sha>` の NUL 区切り・モード付き出力［`120000` symlink・`160000` submodule・未知モード・大小文字正規化衝突は fail-closed で非 `docs` 扱い］で改ざん検知・署名照合を実施）と **Untrusted Test ステップ**（PR テスト実行）へ物理分離し、後者が前者の判定を改変できない構造とする。正当な更新承認の正本は `REQ-OPS-007` (2) とし、SSH 署名照合は `pull_request.head.sha` コミット（または Tag Ruleset 保護下かつ対象 SHA が `pull_request.head.sha` と完全一致し再 push で失効する承認署名タグ）に対して `ssh-keygen -Y verify` / `git verify-commit` で実施する。1 アカウント運用の制約として owner アカウントを Ruleset Bypass list に常設せず（緊急時のみ一時追加→即時解除）、PR ラベル・本文による高速モード分岐を禁止し、Public リポジトリでの Push Ruleset 不可および `contents:write` PAT による非ロック PR 自己マージ・`Prevent self-review = OFF` の残余リスクを前提として、完全分離は AI 用別アカウント/GitHub App 移行時に実施する。
  - **(4) Layer 3（実行時・物理・研究・予算封じ込め契約の段階接続）**: 既存要件（`REQ-OPS-002`・`REQ-OPS-003`・`REQ-OPS-004`・`REQ-RES-002`・`REQ-RES-004`［プロバイダ側上限/TTL を一次防御、CI/スクリプト `destroy` を二次防御］・`REQ-DAT-001/004`・`REQ-PHY-001`・`REQ-RES-005`・`REQ-SCP-004`）をハーネスの実行時封じ込め層として接続し、暗黙のクリップやフォールバック（fail-open）を禁止する。Phase 0 時点では純 Python 3.12 標準ライブラリで完結する最小実行時契約（独自 DSL 禁止・浅い必須キー/型/列挙値/範囲検査；終了コード・`data_zone` プリフライト・実行マニフェスト枠 `cal_set_hash`/`git_sha`/`rng_seed`・上限超過時 fail-closed）とスタブ検証までを必須とし、実物理カーネル（保存則・FP32/FP64 パリティ・物理感度）・C++20/CUDA・実クラウド結合は境界 1〜3 へ段階有効化する。`REQ-OPS-007` (3) の AI 修正試行上限（最大 3 試行）は同要件を正本とし、セキュリティ境界ではなく AI オーケストレーション側の非権威ガード（同一エラー指紋連続失敗基準で人間の通常作業を巻き込まない）と位置づける。
  - **(5) Layer 4（故障注入・赤チーム自己検証と実行ティア分離）**: 一時ディレクトリでの完全隔離（`GIT_CONFIG_NOSYSTEM=1`・`HOME` 隔離・`LC_ALL=C`・`TZ=UTC`・コミット日時固定・Windows read-only 解除ハンドラ適用）・作業ツリー/実 `master`/実資格情報への副作用禁止・外部通信/GPU 非依存の決定的合成 fixture（疑似秘密情報は Push Protection 衝突回避のためリポジトリへ平文配置せず実行時に一時ディレクトリ内で動的生成）を用い、**Phase 0 必須故障シナリオ 6 系統**（①疑似秘密情報混入、②`--no-verify` 模擬バイパス後の Layer 2 遮断、③ハーネス本体・3 点ロック対象（`REQ-OPS-007` (2)：`.github/workflows/**`・`.github/dependabot.yml`・`uv.lock`［導入後］・`physics_invariants.json`・規範要件等）の無承認改ざん・閾値緩和、④テスト削除・無承認 `skip`・本番はりぼて混入、⑤`blast_radius` 超過および設定欠損/不正値時の fail-closed、⑥Layer 3 契約スタブの上限超過・`provisional`→`calibrated` 混入・`holdout_final` 不正参照）がすべて**非ゼロ終了（またはマージ拒否）＋機械可読な遮断理由出力で FAIL 検知され、かつ正常系 fixture が偽陽性 0 件で PASS すること**を確認する（境界 1〜3 出口では保存則非保存・FP32/FP64 乖離・モック物理カーネル・`cal_set_hash` 不一致を追加有効化し、未有効化時は昇格ゲートで FAIL）。CI 実行時間・フィードバック速度・同時実行リソース保全（将来の Private 化・有償 runner 利用時のコスト抑止含む）のため、毎 PR は軽量スモーク故障注入を Phase 0 では単一ジョブ内・コスト昇順 fail-fast で実行し（境界 1〜3 では path filter＋matrix 分割を許容）、`docs` 高速モード（`REQ-OPS-007`）でも同一ジョブ先頭で Layer 2 厳密パス分類・改ざん検知のみ常時通過させたうえで Layer 3/4 をスキップし、フル故障注入（6 系統全件＋正常系、fail-fast 無効で全結果記録）はハーネス/CI 構造/契約/保護ルール定義変更時・定期/手動トリガで実行する（`uv.lock` 単独変更等の通常依存更新 PR は Trusted Check 改ざん検知＋軽量スモークのみ必須とし CI 枠を保全）。
  - **(6) Phase 0 先行構築・出口ハードゲート（本流着手前ブロック）**: 本要件の Phase 0 最小必須構成（`RS-1` 有効化 → `CI-1` `verify-ci` 初回 green → `RS-2` 必須チェック有効化 → Trusted Base 改ざん検知稼働 → Phase 0 フル故障注入 6 系統＋正常系全件合格）が完了するまで、**境界 1 以降の本流実装コード（`src/` 等の物理カーネル・最適化探索器・CLI 本体）の `master` マージを禁止**する。鶏と卵デッドロック回避のため、Phase 0 自身の整備 PR（`docs/`・`.github/`・`tools/`・`tests/`・ルート運用設定ファイルのみ許容）は `RS-1 → CI-1 → RS-2` の段階有効化（`master` 初回導入時のみブートストラップ例外適用・初回 green 後解除）で許容し、既存オープン PR には Phase 0 完了宣言 PR マージ後の本流コード PR から強制適用する。
- **how_verify**: Test / Inspection: Phase 0 出口ゲートにて (1) Layer 1 ローカル即時遮断・`blast_radius` 設定欠損/不正値時 fail-closed テスト、(2) Layer 2 Trusted Check/Untrusted Test 物理分離・Trusted Base 改ざん検知・`RS-1`/`CI-1`/`RS-2` 稼働確認、(3) Layer 3 最小実行時契約スタブの fail-closed テスト、(4) 隔離環境での Layer 4 フル故障注入（必須 6 系統すべて期待非ゼロ終了＋機械可読理由出力＋正常系偽陽性 0 件、Windows 11 ローカルおよび Linux CI 双方での整合確認）、(5) Phase 0 完了宣言マージ以前の履歴に本流実装パス変更が無いことの確認、および (6) 境界 1 以降の本流コード PR での `ast`/include 単方向依存（逆依存 0 件）自動検査で合格判定する。
- **updated_at**: `2026-12-31T09:30:00Z`
