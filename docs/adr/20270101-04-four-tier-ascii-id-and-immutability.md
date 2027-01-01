# ADR-20270101-04: 4 階層小文字 ASCII ID・盲検性・不変永続化契約

- `adr_id`: `20270101-04`
- `created_at`: `2027-01-01T09:30:00Z`
- `status`: `accepted`
- `binding_role`: `adr`
- `supersedes`: `none`
- `source_requirements`: `REQ-DAT-003, REQ-DAT-004, REQ-EXP-004`

## 1. 背景・課題（Why）

- 実機 1 投射から元設計・印刷バッチ・個体まで査読用に完全遡及でき、Windows NTFS の大小文字衝突と実機計測時の盲検性破綻（機体名からのバイアス）を防ぐ不変 ID 体系が必要である（[REQ-DAT-003](../要件定義/06_data_operations_security.md#req-dat-003), [REQ-EXP-004](../要件定義/04_experiment_and_print.md#req-exp-004)）。
- 一方で、Crockford Base32・Damm 準群チェックディジット・7 段正規化・`slate_alias` 二重管理は個人研究の計測規模に対して過剰複雑であり、変換バグと保守負荷の原因となる。

## 2. 決定内容（What）

- **4 階層小文字固定 ASCII ID への統一**: `design_id` → `print_batch_id` → `specimen_id` → `flight_trial_id`（`t`=トリム、`m`=本計測）の 4 階層を小文字固定 ASCII 正規表現（正確な正規表現正本は [REQ-DAT-003](../要件定義/06_data_operations_security.md#req-dat-003) 参照）で不変リンクする。
- **盲検性・NTFS 衝突・多層防御**:
  - 盲検性維持のため、ID 文字列に設計名・略称（`skyking` 等）を含めることを禁止し、`specimen_id` を直接スレート提示する（[REQ-EXP-004](../要件定義/04_experiment_and_print.md#req-exp-004)）。
  - アプリ層の末尾改行拒否検証（`re.fullmatch` / `\Z`）に加え、SQLite 層で小文字 ASCII `CHECK`・`UNIQUE`・外部キー制約を必須とする（制約式の正本は [REQ-DAT-003](../要件定義/06_data_operations_security.md#req-dat-003) 参照）。
- **不変永続化と 2 区分削除ポリシー**:
  - 不変新規ファイルは一時ファイル経由の非上書き排他作成（`os.link` または `O_CREAT | O_EXCL`）を必須とし、`os.replace` は可変キャッシュおよび最新チェックポイントポインタのみに限定する。
  - 実機生ログ・無効試行・審査履歴・監査ログ・凍結チェックポイント・評価台帳・`holdout_final` 既登録データは永久追記専用とし、安全削除は一時ファイル・非 `pending` 診断エビデンス・外部退避ハッシュ検証済みローカル動画等の明示対象のみ許可する（[REQ-DAT-004](../要件定義/06_data_operations_security.md#req-dat-004)）。
- **不採用とした代替案**:
  - **Crockford Base32・Damm 準群・7 段正規化・`slate_alias` 二重管理**: 過剰仕様であり運用ミス・二重管理リスクが利得を上回るため廃止。
  - **UUIDv4 単独 ID**: スレート視認・手入力・階層逆引きの可読性が低く、実機計測時の転記ミスを増やすため不採用。

## 3. 影響範囲と検証基準（How Verify）

- **影響範囲**: `src/` の ID バリデータ・カタログ DB スキーマ・永続化ストレージ層、印刷パック/スレート生成、および [docs/基本設計/main.md](../基本設計/main.md) のデータモデル。
- **検証手段**: 4 階層正規表現バリデーション（末尾改行 `\n`・大文字・非 ASCII・設計略称混入拒否）、SQLite `CHECK`/`UNIQUE`/FK 制約テスト、不変新規ファイルの排他作成（`os.link`/`O_EXCL`）および永久追記専用データへの上書き・削除拒否テストで確認する。
- **再検討トリガー**: Stage 2 以降で複数研究機関の分散採番や別 ID 階層が必要になった場合のみ新 ADR を起票する。
