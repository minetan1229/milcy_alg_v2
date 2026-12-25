# 基本設計 Phase 2：Phase 1A データ契約（ID・パス・manifest・隔離）（T-09）

* `document_version`: `1.0.0`
* `updated_at`: `2026-12-25T07:30:00Z`
* `status`: `approved_v1_0_0`
* `source_requirements`: `要件定義.md` v1.2.1（`frozen_v1_2_1`）
* `source_adrs`: `基本設計/ADR.md`（ADR-1, ADR-4, ADR-5）
* `target_reqs`: `REQ-DAT-001..005`（Phase 1A コア）, `CAL-002`（および関連する `REQ-SEC-001`・`REQ-EXP-006` データ境界）
* `out_of_scope`: Phase 1B（T-22b）の SQLite3 派生テーブル詳細設計・`VACUUM INTO` 同期・`zstd` 自動圧縮・自動ハッシュチェーン・`rclone cryptcheck` / 月次 `--verify-only` 自動復元訓練・`primary_epoch` 自動フェイルオーバー

## 1. 領域 3 分割・パス規約・`<= 120` 文字バジェット（`REQ-DAT-001`）

### 1.1 3 分割ディレクトリ境界と権限

| 領域 | 責務・格納物 | 配置・権限規約 | 禁止事項 |
| :--- | :--- | :--- | :--- |
| **`Git`（コード正本）** | ソースコード・設計書・テスト・CI・`traceability_dag.json`・`calibration_manifest.*.json` 参照 | UTF-8（BOM なし）・LF 統一（編集禁止 `AGENTS.md` 除く） | `.env`・秘密鍵・実測生データ・動画・`DATA_ROOT` 配下ファイルのコミット |
| **`DATA_ROOT`（可搬データ正本）** | 正本 JSONL セグメント・Parquet・`manifest_core.json`・`manifest_media.json`・原本動画・`smoke/` 隔離領域 | Compute PC ext4（ディレクトリ `0700`・通常ファイル `0600`・封印済みセグメント `0444`）。Main PC は `replica_readonly`（10–15 GB 枠、WSL2 native ext4） | 絶対パスの記録、資格情報・`.env`・Webhook URL の混入、symlink/hardlink |
| **`RUNTIME_ROOT`（端末固有実行・秘密領域）** | `.env`・Webhook URL・SSH 鍵・`boot_default_profile`・GPU `flock` ファイル・`state/seq_cursor.json`・一時作業領域・キャッシュ | 端末ローカル POSIX ext4（`0700`/`0600`、`DATA_ROOT` 外に完全分離） | `DATA_ROOT` との共有、バックアップ対象への無暗号混入、`/mnt/c` 上へのロック配置 |

### 1.2 `DATA_ROOT` 論理ツリーと 2 階層短縮 ID・`artifacts` 容量境界

すべての内部参照は `DATA_ROOT` 起点の POSIX 相対パス（`/` 区切り）で表現する。

```text
DATA_ROOT/
├── manifest_core.json                       # 必須コア層マニフェスト（原子置換）
├── manifest_media.json                      # 大容量メディア層マニフェスト（原子置換）
├── calibration/
│   ├── calibration_manifest.phase1a.json
│   └── calibration_manifest.phase1c.json
├── ledger/
│   ├── designs/seg_000001.jsonl             # 設計カタログ（封印時 0444）
│   ├── prints/seg_000001.jsonl              # 印刷バッチ（print_batch_id）
│   ├── specimens/seg_000001.jsonl           # 個体物性・検品（specimen_id）
│   ├── trials/seg_000001.jsonl              # 実機投射・mivio 抽出（flight_trial_id）
│   ├── evals/seg_000001.jsonl               # 評価会計・実行来歴（eval_eq）
│   └── audit/seg_000001.jsonl               # 危険操作・Sky King 開封監査（append-only）
├── media/
│   └── <tr2>/<flight_trial_id>/<cam_id>_<seq>.mp4  # 2階層短縮ID（例: 7k/7k3m9p2q4r5t6/c1_001.mp4）
├── artifacts/
│   └── <ds2>/<design_id>/print_a4.pdf       # 2階層短縮ID（軽量派生物のみ）
├── quarantine/
│   └── <ev2>/<event_id>/diag.json           # 異常機体エビデンス（500MB/200件・pending非削除）
└── smoke/                                   # 隔離領域（0444封印・tombstone・PC外退避・SFTP同期の対象外）
    ├── manifest_core.json
    ├── manifest_media.json                  # 動画ありスモーク時のみ生成（省略可）
    ├── ledger/...
    └── media/...
```

* **`artifacts/` の容量・種別ホワイトリスト（Main PC 10–15 GB レプリカ枠保護）**：`manifest_core.json` 対象となる `artifacts/` 配下へ格納できるのは軽量派生物（拡張子 `.pdf`, `.json`, `.svg`, `.csv`, `.png` で **単体 `<= 10 MB`**）に限定する。連番フレーム画像・中間動画・`10 MB` 超のバイナリダンプは `media/`（`manifest_media.json` 管轄・レプリカ未同期対象）へ自動振り分けする。

### 1.3 文字種・禁止名・リンク拒否・最悪ケース相対パス長証明（`<= 120` 文字）

* **許可文字種・構造禁止**：相対パス全要素は小文字 ASCII `[a-z0-9._/-]` のみ許可する。空文字・先頭 `/`・末尾 `/`・連続スラッシュ `//`・単独 `.` セグメント・`..` セグメント・スペース・非 ASCII・大文字・`\`・`:`・`*`・`?`・`"`・`<`・`>`・`|` は正規化前に fail-closed 拒否する。
* **大文字小文字衝突・Windows 予約語ステム禁止**：
  * 全コンポーネントを小文字正規化することで大文字小文字衝突を構造的に防止する。
  * **すべてのパスコンポーネント** に対し、最初の `.` より前のステム（例：`con.foo.bar` → `con`）が大文字小文字無視で `CON`, `PRN`, `AUX`, `NUL`, `COM1`..`COM9`, `LPT1`..`LPT9` に一致する名称、および各コンポーネントの **末尾ドット `.`・末尾空白** を全面禁止する。
* **TOCTOU・symlink・hardlink 拒否**：`LocalStore` は全中間ディレクトリを `openat(..., O_DIRECTORY | O_NOFOLLOW)` で辿り、対象通常ファイルは `O_NOFOLLOW` で開いたうえで `fstat(fd).st_nlink == 1` を検証し、シンボリックリンクおよびハードリンクを fail-closed 拒否する。
* **最悪ケース相対パス長バジェット（Phase 1B `.zst` 接尾辞余白・Windows `MAX_PATH` 考慮）**：
  * メディア最長候補：`smoke/media/<2>/<13>/<cam_id:4>_<seq:4>_<tag:16>.mp4.zst` ＝ `6+6+3+14+4+1+4+1+16+8 = 63` 文字。
  * セグメント圧縮＋原子的仮ファイル最長候補：`smoke/ledger/specimens/seg_000001.jsonl.zst.tmp.<13>` ＝ `6+7+10+16+4+5+13 = 61` 文字。
  * いずれも上限 **`120` 文字** に対して約 60 文字の余白を確保し、USB 側プレフィックス（例：`backups/<session_id:24>/` 等）を付与しても Windows `MAX_PATH`（`260` 文字）未満に収まる。T-11 バリデータは全書込前パスで `len(rel_path) <= 120` を強制する。

## 2. 不変 ID 階層と 12+1 Crockford Base32 Luhn mod 32 規約（`REQ-DAT-003`）

### 2.1 不変 4 階層 ID 鎖・`event_id`・物理製造条件バインド

すべての実機・解析データは以下の単方向不変リンクを保持し、親 ID の事後付け替えを禁止する。

`design_id`（不変 `split ∈ {"calibration", "held_out_readonly", "generated"}`） → `print_batch_id`（紙ロット・坪量・A4 印刷テンプレートハッシュ紐付） → `specimen_id`（個体実測質量 `0.01 g` 級・実測 CG・検品折り寸法紐付） → `flight_trial_id`（`mivio` Tier 4 ヘッダ埋込）

* **`design_id`（決定論的内容アドレス ID）**：
  * ハッシュ対象は **`ast_schema_version` を含む正規化済み幾何 AST パラメータオブジェクト**（SI 単位固定［`m`, `kg`, `rad`］、全浮動小数点値を固定精度 `1e-9` で round-half-even 量子化・`-0.0 -> 0.0` 正規化・`NaN`/`Inf` 拒否）を **RFC 8785（JCS）準拠の正規 JSON（UTF-8・キー昇順・余分な空白/末尾改行なし）** へ直列化したバイト列とする。
  * SHA-256 ダイジェストの **先頭 60 bit（big-endian MSB 先頭）** を 12 文字 Crockford Base32 へ符号化し、末尾 1 文字の Luhn mod 32 チェック文字を付与した `12+1 = 13` 文字とする。
  * **衝突・`split` 保護規約**：万一異なる AST 内容が同一 `design_id` を生成した場合は自動上書きせず **衝突エラーで即停止（fail-closed）** する。同一 AST が別 `split`（例：`generated` が既存の `calibration` または `held_out_readonly` と一致）で出現した場合は既存レコードの不変 `split` を優先保護し、`split` の書き換えや混入を禁止する。
* **`print_batch_id` / `specimen_id` / `flight_trial_id` / `event_id`（異常隔離用）**：
  * 時刻上位＋短ランダムでの同一ミリ秒衝突を防ぐため、すべて **CSPRNG 60 bit（`os.urandom` 由来）** へ一本化し、12 文字 Crockford Base32＋1 文字 Luhn mod 32 チェック文字の `13` 文字を生成する（誕生日衝突境界 $\approx 2^{30}$ 件・カタログ内一意制約必須）。
* **厳格バリデータ vs 寛容入力パーサの責務分離**：
  * **厳格バリデータ（JSONL・manifest・パス検証用）**：内部正準形式（**小文字 13 文字・ハイフン/空白/`O`/`I`/`L`/`U` 不可**）のみ受理する。
  * **寛容入力パーサ（CLI・手入力・印字ラベル読取用）**：前後空白・ハイフン `-` を除去し、大文字化したうえで `O -> 0`, `I -> 1`, `L -> 1` を正規化（`U` および不正文字は即拒否）、Luhn mod 32 検証後に内部正準の小文字 13 文字へ変換する。A4 印刷パック印字ラベルは 4-4-4-1 大文字（例：`7K3M-9P2Q-4R5T-6`）＋QR/バーコード併記とする。

### 2.2 Crockford Base32 アルファベットと Luhn mod 32 仕様

* **アルファベット（32 文字、値 `0..31`）**：`0123456789ABCDEFGHJKMNPQRSTVWXYZ`（`I`, `L`, `O`, `U` を除外）。
* **Luhn mod 32 チェック文字算出（12 文字データ部 `d_0 .. d_11` → 13 文字目 `d_12`）**：
  1. データ部右端 `d_11` から左へ走査し、係数 `factor` を `2, 1, 2, 1, ...` と交互に適用する（等価検証：13 文字全体の右端 `d_12` から `factor = 1, 2, 1, 2, ...` で走査し `sum % 32 == 0`）。
  2. 各桁の値 `v_i ∈ [0, 31]` に対し `addend = floor((v_i * factor) / 32) + ((v_i * factor) % 32)` を累積加算して `sum` を得る。
  3. `check_val = (32 - (sum % 32)) % 32` に対応する文字を `d_12` とする。
* **既知の隣接転置例外（`REQ-DAT-003` 明記必須）**：1 文字誤りは **100% 検知** する。隣接 2 文字転置は `|v_a - v_b| == 31` となる **`0Z` ↔ `Z0`** ペアのみ数学的にチェック文字が不変となるため、T-11 単体テストに明示境界として組み込み、手入力運用時は印字ラベル＋カタログ存在照合で補完する。

## 3. 正本 JSONL 共通エンベロープ・セグメント封印・削除ポリシー（`REQ-DAT-002`, `REQ-DAT-004`）

### 3.1 正本 JSONL フォーマットと厳格スキーマ規約

すべての正本 JSONL（`ledger/**/*.jsonl`）は **UTF-8（BOM なし）・LF 終端・1 行 1 完全 JSON オブジェクト** とし、**重複キー拒否・`additionalProperties: false`・Python `bool` の `int` 混入拒否・単一行最大サイズ `4 MB`** を強制する。

| フィールド | 型 | 規約・制約 |
| :--- | :--- | :--- |
| `schema_version` | `string` | `"1.0"` 固定（未知バージョンは fail-closed 拒否） |
| `primary_epoch` | `int` | `1` 始まり単調増加整数（通常 `1`、故障手動昇格時のみ `+1`） |
| `commit_seq` | `int` | `1` 始まり厳密単調増加整数（安全上限 `<= 2^53 - 1`）。**`production` 全 ledger 横断の単一シーケンス（欠番禁止 `curr == prev + 1`、`primary_epoch` 昇格時は復元最大値 `+1` から継続、全順序は `(primary_epoch, commit_seq)` 辞書順）**。**`smoke/` は独立シーケンス名前空間** とし `production` を消費しない。通常時は `RUNTIME_ROOT/state/seq_cursor.json` で O(1) 採番し、クラッシュ時のみ末尾セグメントから再構築する |
| `op` | `string` | `"upsert"` または `"tombstone"` のみ許可 |
| `tombstone` | `object \| null` | `op == "tombstone"` 時のみ必須オブジェクト（`target_id`, `target_record_sha256`, `reason_code`, `reason_text`, `evidence_ref`, `actor`, `tombstone_at_utc`, `superseded_by_id`）。`op == "upsert"` 時は必ず `null` |
| `recorded_at_utc` | `string` | ISO8601 UTC（`Z` 終端必須、`+00:00` や naive 時刻は拒否、過去改変禁止） |
| `dataset_tier` | `string` | `"production"` または `"smoke"`（二重隔離の必須メタデータ、ADR-4） |
| `record_type` | `string` | `"design" \| "print_batch" \| "specimen" \| "flight_trial" \| "eval" \| "audit"` |
| `payload` | `object \| null` | `op == "upsert"` 時は必須オブジェクト（`flight_trial` は `conditioning_24h`, `camera_mode` 等を必須格納）。`op == "tombstone"` 時は必ず `null` |

### 3.2 Tombstone 意味論と恣意的除外（P-hacking）防止

* **事前定義 `reason_code` 列挙型**：実機試行の事後チェリーピッキングを防ぐため、`reason_code` は物理・計測・システム異常の閉じた列挙型のみ許可する（`led_sync_drop`, `camera_occlusion`, `wall_collision`, `pre_launch_damage`, `bad_release_blind`, `duplicate_ingest`, `schema_retraction`）。
* **リプレイ整合制約（fail-closed）**：
  1. 一度 `tombstone` された ID に対する後続 `upsert`（復活）は禁止する（やり直しは新規 ID 発行＋`superseded_by_id` 参照）。
  2. 未存在 `target_id`・重複 `tombstone`・自己参照（`superseded_by_id == target_id`）・循環参照・クロスティア参照（`smoke` ↔ `production`）はすべて fail-closed 拒否する。
  3. 実験・評価レポートでは **デザイン/バッチ別の Tombstone 除外件数・除外率を全件開示** する。

### 3.3 セグメント単位 `0444` 封印・防御範囲・削除 2 区分（`REQ-DAT-004`）

* **無変化 ledger の封印抑制と `0444` 封印**：各 ledger 配下は `seg_000001.jsonl` 連番で管理する。実験回終了時・バックアップコマンド実行時・または `64 MB` / `50,000` 行到達時に、**当該セッションで 1 行以上追記があったオープンセグメントのみ** `fsync(file) -> chmod 0444 -> fsync(parent_dir)` で封印する（未変更 ledger の空封印・小ファイル乱立を防止）。
* **`0444` の役割と多層防御**：POSIX `0444` はローカル誤書込防止のガードであり、所有者による強制改変や親ディレクトリ経由の置換を単独で防ぐものではない。原本不変性の最終担保は「`chmod +w` 運用禁止」「SFTP 側 RO ユーザー分離」「二層マニフェスト SHA-256 照合」「PC 外 1 行アンカー」の多層で行う。
* **Phase 1A 読取と Phase 1B 移行トリガー**：Phase 1A は確定済み JSONL（`*.tmp.*` 除外）を `(primary_epoch, commit_seq)` 昇順に直接走査する。`ledger` 合計 `> 1 GB`、封印セグメント `> 200` ファイル、または主要集計・検証実行時間 `> 3–5 秒` を超えた時点で T-22b（SQLite3・`zstd`）へ移行する。
* **削除可否の 2 区分**：
  1. **永久追記専用（削除・上書き禁止）**：実機生ログ、無効試行レコード、要確認審査履歴、監査ログ、凍結チェックポイント、評価会計台帳（`eval_eq`）、原本動画ファイル。
  2. **安全削除・ローテーション許可（明示対象のみ）**：一時ファイル（`*.tmp.*`）、ドライラン出力、`DATA_ROOT/smoke/`、審査済み（`resolved`/`rejected`）診断エビデンス（`pending` 非削除）、非凍結/誤実行ブランチ（二重確認＋監査ログ付）、`status == "archived_external_verified"` 確認済みローカル大容量動画（削除後 `media_archive_stub` 化）。

## 4. 二層マニフェスト契約・RO SFTP 整合・`calibration_manifest` 凍結鎖（`REQ-DAT-001`, `CAL-002`）

### 4.1 二層マニフェスト構造と 5 状態（4 区分）モデル

すべての SHA-256 ハッシュ文字列は小文字 64 桁16進数 `^[0-9a-f]{64}$`（プレフィックスなし）で統一する。

| ファイル | 対象範囲 | 必須フィールド | 検証ルール |
| :--- | :--- | :--- | :--- |
| **`manifest_core.json`** | `ledger/**/*.jsonl`, `calibration/*.json`, `artifacts/**`（動画原本を除く必須コア） | `schema_version`, `primary_epoch`, `manifest_seq`, `generated_at_utc`, `media_manifest_sha256`, `genesis_ref`（Phase 1A は `null` 予約）, `entries[]`（`rel_path`, `uncompressed_sha256`, `uncompressed_size_bytes`, `compression: "none"`, `min_commit_seq`, `max_commit_seq`, `record_count`, `sealed: bool`） | 全エントリの存在・サイズ・`uncompressed_sha256` 一致を必須とする。1 件でも欠損・不一致なら即 **ERROR（fail-closed）** |
| **`manifest_media.json`** | `media/**`（大容量動画原本） | `schema_version`, `primary_epoch`, `manifest_seq`, `generated_at_utc`, `entries[]`（`rel_path`, `flight_trial_id`, `uncompressed_sha256`, `uncompressed_size_bytes`, `compression: "none"`, `status`, `external_archive_ref`） | 下表 5 状態（4 区分）を厳格に分離評価する |

**`manifest_media.json` の 5 状態（4 区分）**：
1. **正常（2 状態）**：`present_verified`（ローカル実体存在＋SHA-256 一致）または `archived_external_verified`（外部媒体へ退避＋キャッシュ回避 SHA-256 照合済み、ローカルは `media_archive_stub` 化済み）。
2. **意図的未同期（非 ERROR・1 状態）**：`excluded_by_replica_scope`（Main PC `replica_readonly` 10–15 GB 枠でのスコープ外動画）。
3. **欠損 ERROR（1 状態）**：`absent_unverified`（外部退避検証もレプリカ除外指定もないのにローカル実体欠落）。
4. **破損 ERROR（1 状態）**：`corrupt_hash_mismatch`（ローカル実体の SHA-256 不一致。復旧は外部退避原本からの再取得＋再照合のみ許可）。

### 4.2 厳格コミット順・中間クラッシュ復旧・RO SFTP 受信側コミット順

* **書込側コミット順**：(1) 新規/更新メディアの SHA-256 検証 → (2) `manifest_media.json` 原子置換（`tmp -> fsync(fd) -> close -> os.replace -> fsync(dir_fd)`）→ (3) `media_manifest_sha256` を埋め込んだ `manifest_core.json` 原子置換。
* **中間クラッシュ復旧規約**：手順 (2) と (3) の間でクラッシュした場合、`manifest_core.media_manifest_sha256` と実 `manifest_media.json` が不一致となる。読取系ツールはこれを fail-closed 停止し、復旧時は書込確定コマンドを再実行して全メディア検証の上で `manifest_core.json` を再確定する（改ざん扱いによる永久ロックアウトを防ぐ）。
* **RO SFTP 受信側コミット順（Main PC `replica_readonly`）**：Compute PC の SFTP ユーザーは chroot / forced-command で **完全読取専用** に固定し、`DATA_ROOT/smoke/` を除外する。Main PC の pull 処理は torn read を防ぐため、必ず **(1) 新規データ/対象ファイル取得 → (2) `manifest_media.json` 原子置換 → (3) `manifest_core.json` 原子置換** の逆依存順で適用する。

### 4.3 `calibration_manifest.phase1a.json` / `phase1c.json` 契約（`CAL-001..003`）

* **必須メタデータ**：`schema_version`, `phase` (`"phase1a" | "phase1c"`), `frozen_at_utc`, `code_commit_sha`, `env_lock_sha256`（OCI/依存固定ダイジェスト）, `cal_config_sha256`, `data_manifest_core_sha256`, **`tombstone_ledger_sha256`**（凍結時点の除外母集団を暗号学的に固定）, `parent_manifest_sha256`（`phase1a` は `null`、`phase1c` は凍結済み `phase1a` の正規 JSON SHA-256）。
* **セクション別 SHA-256**：`cal_001_input_noise`・`cal_002_search_target`・`cal_003_se_metrics` の各セクションを RFC 8785 正規 JSON バイト列から独立ハッシュ化し、Phase 1B 不変継承を機械検証する。
* **`CAL-002` スロット（`cal_002_search_target`）**：`REQ-SCP-005` 停止条件（`H_max = 48.0 rtx4060_eq_gpuh`, `N_max = min(100_000, N_budget)`, `N_stag_start = floor(0.25 * N_max)`）に加え、極値バイアスを避けるため **絶対滞空時間目標値 `target_flight_time_s`** と **推定量定義（例：Calibration-6 機体単位平均天井・中央値・分位点）、対象 `flight_trial_id` 一覧、有効試行数 $n$、ばらつき指標（SD / 95% CI）、初期ベースライン参照 ID** を併記・凍結する。

## 5. 二重隔離契約：Sky King（`held_out_readonly`）と `smoke/`（ADR-1, ADR-4）

### 5.1 Sky King（`held_out_readonly`）物理隔離・暗号学的結合・`peek = consume`

* **物理抜去＋暗号化保管を既定**：Sky King の実機生データ・動画・検品記録は **LUKS2 + ext4 で暗号化した専用外部メディア** へ格納し、`T-21a` 物理モデル・LOO 凍結完了まで **物理抜去（アンマウント・復号鍵分離）** を既定とする。
* **T-21b 開封ラッパーと暗号学的結合**：開封時は専用ラッパー＋二重確認（`REQ-OPS-002`）を必須とし、`ro,nodev,nosuid,noexec` でマウントする（終了時は `sync -> umount -> cryptsetup close` を強制）。データ公開前に `DATA_ROOT/ledger/audit/` へ以下を append-only 記録する：`timestamp_utc`, `actor`, `code_commit_sha`, **`t21a_frozen_manifest_sha256`**, **`sky_king_media_sha256`**, `open_count`, `reason`。
* **`peek = consume` 原則と Reopen 失効ロック**：例外中断やサマリ/件数参照を含む **あらゆる 1 回目のアクセス時点で消費扱い** とする。`T-21b` 後に Reopen Gate（`m = 6`）が発火した場合、`DATA_ROOT/ledger/audit/` および Sky King 側ロック記録へ `consumed_for_reopen: true` を追記封印し、以降は「独立な 1-shot 検証セット」として統計的主張・再利用できないようローダーで fail-closed 拒否する。

### 5.2 `DATA_ROOT/smoke/` 二重 fail-closed 隔離と本番校正ローダー強制

* **パス＋メタデータの二重一致強制**：パス判定はプレフィックス誤爆（`smoke_prod/` 等）を防ぐため先頭コンポーネント完全一致（`^smoke/`）とし、`^smoke/` 配下は `dataset_tier == "smoke"`、それ以外は `dataset_tier == "production"` の厳格一致を強制する。片方のみ一致する不整合は例外停止（fail-closed）とする。
* **本番 `CAL-001..003` ローダーの厳格フィルタ**：`CAL-001` 本番校正データの採用時は、`dataset_tier == "production"` に加え、`conditioning_24h == "verified"`（実測調湿時間・温湿度/気圧/無風ログ付）かつ `camera_mode == "2cam_led_sync"`（カメラ較正 SHA-256・再投影誤差上限・LED 同期ジッタ付）を必須とし、欠損/`null`/未知値は暗黙デフォルトを許さず即拒否する（`smoke/` の疎通試験にはこれらを強制しない）。
* **非拘束運用**：`DATA_ROOT/smoke/` 配下は `0444` 封印・tombstone・PC 外退避・RO SFTP 同期の対象外とし、いつでもクリーンリセット可能とする。

## 6. Phase 1A 増分 1 コマンド退避・手動アンカー・容量管理・故障復旧（`REQ-DAT-005`）

### 6.1 外部 USB ファイルシステム規格と増分 1 コマンド退避（$O(S^2)$ 動画重複禁止）

* **USB ファイルシステム**：退避先外部 USB は原則 **ext4（高機密・Sky King は LUKS2 + ext4）** に固定し、単一ファイル 4 GB 上限のある **FAT32 を明示禁止** する。Win11 直読のため例外的に exFAT / NTFS を用いる場合は、復元時に規定権限（`0700`/`0600`/`0444`）を自動再適用し、不変性は SHA-256 で担保する。
* **実験回ごとの増分 1 コマンド退避（`milcy backup-session`）**：60fps 動画のセッション毎重複コピー（$O(S^2)$ 容量爆発）を防ぐため、以下を原子的に実行する。
  1. **変更ありセグメントのみ封印＆二層マニフェスト確定**：当該セッションで追記があったオープンセグメントのみ `0444` 封印し、`media 検証 -> manifest_media.json -> manifest_core.json` を確定する。
  2. **増分コピー＆ステージング完了マーカー**：
     * 大容量動画は USB 側共通不変プール **`USB/media_pool/<tr2>/<flight_trial_id>/`** へ **未退避の新規ファイルのみ** コピーする（過去退避済み動画の再コピー・再ハッシュ禁止）。
     * 当該セッションの軽量ファイル（新規封印セグメント・最新 `manifest_core.json`・`manifest_media.json`・`calibration/`）は一時ディレクトリ **`USB/backups/<session_id>.partial/`** へコピーする。
  3. **キャッシュ回避 SHA-256 100% 照合＆原子確定**：今回新規コピーした全ファイルに対し `fsync` 後にページキャッシュを回避して実体再読込（`posix_fadvise(POSIX_FADV_DONTNEED)` 等）し、100% SHA-256 一致を確認してから `backups/<session_id>.partial/` を `backups/<session_id>/` へ原子リネームする（中断残骸の `.partial` は復元対象から除外）。
  4. **PC 外転記用 1 行アンカー出力＆手動 1 コピー**：標準出力および `backups/<session_id>/anchor.txt` へ以下を出力し、軽量マニフェスト（`manifest_core.json` / `manifest_media.json`）とともに PC・USB 外へ手動 1 コピー退避する。
     * 書式：`ANCHOR v1 | utc=<ISO8601Z> | epoch=<primary_epoch> | seq=<max_commit_seq> | core_sha256=<manifest_core_raw_sha256> | session=<session_id>`

### 6.2 段階的復元サンプリング・容量しきい値・故障時手動昇格と split-brain 防止

* **Phase 1A 必須復元サンプリング（3 回）**：(1) **初回退避直後**、(2) **Sky King 封印直後**、(3) **Phase 1A 終了時** に USB 退避から隔離一時ディレクトリへ展開し、`manifest_core.json` 検証＋`manifest_media.json` 照合＋サンプルレコード読出が通ることを記録する（既存プールのビットロット検査は月次スクラブで別実行）。
* **Compute PC 空き 20% 未満しきい値**：Compute PC（800 GB）空き容量が総容量の **20% 未満** に低下した時点で警告を発し、(a) 既に 1 コピー目照合済みの `media_pool` に加えて 2 本目の外部媒体へ差分追記＋ローカル動画の `media_archive_stub` 化（`archived_external_verified` 遷移）、または (b) T-22b（Phase 1B 暗号化クラウド退避・`zstd` 圧縮）の前倒し発動のいずれかを強制選択する。
* **Compute PC 故障時の手動昇格＆旧 Primary 自動降格（ADR-1）**：Compute PC 故障時も Main PC は自動昇格しない。復旧時は最新 USB 退避＋PC 外 1 行アンカーを照合して新 `primary` 端末へ復元し、二重確認付き危険操作コマンドで **`primary_epoch` を `+1` 昇格**（`commit_seq` は復元最大値 `+1` から継続、監査ログ記録）してから書込を再開する。万一、故障していた旧 Primary が後日復帰し自端末より大きい `primary_epoch` を検知した場合は、split-brain 防止のため **即座に read-only 停止（自動降格）** する。

## 7. Phase 1B（T-22b）拡張への非破壊互換予約（参考・実装対象外）

Phase 1A の正本データを無変換・再生成なしで Phase 1B へ引き継ぐため、以下の予約スロットのみ Phase 1A で固定し、実装自体は T-22b まで凍結する。

* **SQLite3 派生インデックス再構築キー**：全 JSONL レコードの `(primary_epoch, commit_seq)` 辞書順・一意制約により、T-22b で JSONL 正本から SQLite3 カタログおよび `VACUUM INTO` RO 同期をそのまま再構築可能とする。
* **`zstd` セグメント自動圧縮予約**：`manifest_core.json` は常に `uncompressed_sha256` と `compression: "none"` を保持し、Phase 1B 圧縮導入時は元エントリを変更せず `compressed_sha256` フィールド別追記＋相対パス長 120 文字以内（`.zst` 余白確保済み）で接続する。
* **自動ハッシュチェーン接続点**：Phase 1A 凍結時点の `manifest_core.json` 生バイト列 SHA-256 を、Phase 1B ハッシュチェーンの `genesis_ref` として接続する。

## 8. 要件トレーサビリティ対応表（T-09 対象全要件）

| 要件 ID | 本書対応章 | 主な検証ゲート（T-11 / T-13a / T-14 / T-19 / T-20b） |
| :--- | :--- | :--- |
| `REQ-DAT-001` | 1.1, 1.2, 1.3, 4.1, 4.2, 6.2 | 3 分割権限検査・`<= 120` 文字＆全セグメント Windows 予約語/`st_nlink==1` テスト・二層マニフェスト 5 状態（4 区分）・中間クラッシュ復旧・RO SFTP 受信順・`primary_epoch` 保護＆旧 Primary 自動降格 |
| `REQ-DAT-002` | 3.1, 3.3, 7 | Phase 1A 厳格エンベロープ（重複キー/bool 拒否・`production`/`smoke` シーケンス分離・O(1) カーソル）・Phase 1B 移行トリガー（SQLite `2 秒` SLA は T-22b） |
| `REQ-DAT-003` | 2.1, 2.2 | RFC 8785 `design_id`（`ast_schema_version` 含・衝突拒否）・CSPRNG 60 bit ID・厳格バリデータ vs 寛容パーサ・Luhn mod 32（`0Z`↔`Z0` 例外テスト）・4 階層 ID 逆引き整合 |
| `REQ-DAT-004` | 3.2, 3.3, 5.1, 5.2 | `0444` 変更ありセグメント封印・閉じた `reason_code` tombstone・2 区分削除・Sky King LUKS2/暗号学的結合/`peek=consume`・`^smoke/` 二重隔離テスト |
| `REQ-DAT-005` | 6.1, 6.2 | 増分 1 コマンド退避（`media_pool`＋`.partial` 原子確定）・キャッシュ回避 SHA-256 照合・1 行アンカー・3 回復元サンプリング・空き 20% 警告 |
| `CAL-002` | 4.3 | `calibration_manifest.phase1a.json` セクション別ハッシュ・`tombstone_ledger_sha256`・`cal_002_search_target`（推定量＋$n$＋ばらつき）凍結・`phase1c.json` `parent_manifest_sha256` 鎖検証 |
