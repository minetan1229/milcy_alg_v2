# 2 PC 運用・RO SFTP 転送・PC 外バックアップ最小手順（T-13a）

本書は `基本設計/01_システム境界_2PCトポロジ_ビルド安全ガード.md`（§2.1, §2.2, §3.1）および `基本設計/02_Phase1Aデータ契約.md` に基づく、Main PC（Win11 + WSL2）と Compute PC（Debian 12）間の最小運用ランブックです。

**スコープ外（非対象）**: 月次リストア自動化（cron/スケジューラ復元訓練）およびクラウド同期の本格運用は本タスク（T-13a）の対象外（Phase 1B `T-22b` 以降）です。

## 要件トレーサビリティ対応

| 要件 ID | 検証対象 | 対応ファイル / 節 |
| :--- | :--- | :--- |
| `REQ-ENV-001` | Compute PC pinned OCI・clean temp dir・GPU `flock` | `docker/compute_sm89.Dockerfile`, `docker/oci_pin.json`, `scripts/run_gate_b_oci.sh`（§1） |
| `REQ-OPS-006/007` | Gate A/B CI・リポジトリ衛生・2PC RO SFTP・Main PC 10–15 GB 枠 | `.github/workflows/gate_a.yml`, `scripts/check_gate_a.py`, 本書 §2・§3 |
| `REQ-DAT-005`（最小） | M3 本番動画の PC 外 1 次退避＆SHA-256 リードバック照合 | `scripts/backup_verify_local.py`, 本書 §4 |

## 1. Compute PC pinned OCI 構築＆ダイジェスト固定（`REQ-ENV-001`）

```bash
docker build -f docker/compute_sm89.Dockerfile -t milcy-compute-sm89:phase1a .
# ローカルビルド時は .Id（sha256:<64hex>）を取得し docker/oci_pin.json の image_digest へ記録
docker image inspect --format='{{.Id}}' milcy-compute-sm89:phase1a
```

`docker/oci_pin.json`（既定 `pin_mode: "local_image_id"`）の `image_digest` が `^sha256:[0-9a-f]{64}$` に一致しない限り、`scripts/run_gate_b_oci.sh` は Fail-Closed（終了コード 2）で起動を拒否します。

## 2. 2 PC 間 RO SFTP / SSH Ed25519 転送疎通（`REQ-SEC-001`）

- 通信経路は Tailscale / WireGuard 経由の SSH Ed25519 鍵認証のみ使用します（平文・パスワード認証禁止）。
- Main PC（WSL2）は `networkingMode=mirrored` または WSL2 内独立 VPN の **いずれか単一方式** に固定します。
- 秘密鍵・`known_hosts`・`.env` は `RUNTIME_ROOT`（`DATA_ROOT` 外・`chmod 0700`/`0600`）に隔離します。
- **ホスト鍵ピン留め必須**: `StrictHostKeyChecking=yes` と `UserKnownHostsFile="${RUNTIME_ROOT}/known_hosts"` を固定し、`accept-new` / `no` を禁止します。ホスト鍵不一致時は即中断します。
- **RO 権限＆ステージング切替**: Compute PC 側は Read-Only アカウント（書込・削除不可）とし、動画原本は同期しません（`excluded_by_replica_scope`）。必ず **ステージング領域へ pull → SHA-256 検証 → アトミック切替** の順で更新し、SHA-256 不一致時は切替せずステージング残骸を破棄します。

```bash
# Main PC (WSL2) -> Compute PC RO SFTP 疎通確認（ステージング取得）
STAGE_DIR="$(mktemp -d "${HOME}/milcy_replica/.stage.XXXXXX")"
sftp -i "${RUNTIME_ROOT}/id_ed25519_milcy_ro" \
  -o BatchMode=yes \
  -o IdentitiesOnly=yes \
  -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile="${RUNTIME_ROOT}/known_hosts" \
  <RO_USER>@<COMPUTE_VPN_IP>:exports/latest_manifest.json "${STAGE_DIR}/latest_manifest.json"
```

## 3. Main PC 10–15 GB レプリカ枠＆空き容量確認（`REQ-RES-002`）

Main PC の空き容量は `min(WSL2 ext4 空き, Windows NTFS 空き)` で評価します（警告 `max(30 GB, 5%)`・強制停止床 `max(20 GB, 3%)`）。レプリカ使用量が 15 GB を超える場合または空き容量床を下回る場合は同期を即中断します。

```bash
df -h "$HOME" /mnt/c
du -sh "${MILCY_REPLICA_ROOT:-$HOME/milcy_replica}"
```

## 4. M3 本番動画の PC 外 1 次退避手順（`REQ-DAT-005`）

Compute PC の `DATA_ROOT` から外付け SSD / USB へ増分コピーし、`fsync`＋ベストエフォート `POSIX_FADV_DONTNEED` 後の SHA-256 リードバック照合と `backup_manifest.json` 出力を 1 コマンドで実行します。

```bash
python3 scripts/backup_verify_local.py "${DATA_ROOT}" "/mnt/usb_backup/milcy_backup"
```

- 既存ファイルが SHA-256・サイズ一致の場合は再コピーをスキップします（増分退避）。
- `dst_root` が `src_root` と同一/包含関係にある場合、symlink/hardlink（`st_nlink != 1`）や `<= 120` 文字・Windows 予約語違反パスが含まれる場合は Fail-Closed で即停止します。
