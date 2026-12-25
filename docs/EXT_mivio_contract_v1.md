# EXT-mivio 契約・バージョン運用ガイド（Tier 4 Schema `v1.0`）

本書は、別リポジトリの Windows 動画計測アプリ `mivio`（Rust + egui + FFmpeg）が今後も継続アップデートされる前提で、`milcy_alg_v2` と疎結合・壊れない契約境界を維持するための実装チェックリストです。

## 1. バージョン分離の原則（アプリ版とスキーマ版の分離）

- **`milcy_alg_v2` は `mivio` のアプリバージョン（v1.2.11 / v1.3 / v2.0 等）に一切依存しない。**
- 両リポジトリの境界は **凍結された 2 ファイル契約（`schema_version: "1.0"`）** のみとする。
- `mivio` 側では、アプリ内部のプロジェクト状態や新機能用メタデータと、`milcy_alg_v2` 向けの **「Export Tier 4 (v1.0)」シリアライザ** を分離する。
- `mivio` の通常アップデート（UI 改善、再生エンジン、自動更新、新トラッキング手法など）では、`Export Tier 4 (v1.0)` の出力構造を変えない限り `milcy_alg_v2` 側の改修は不要。
- 将来フィールドを追加したくなった場合は、`"1.0"` に無断追加せず（`additionalProperties=False` で即 fail-closed 拒否される）、明示的に `"1.1"` / `"2.0"` として両リポジトリで合意・バージョンアップする。

## 2. `mivio` 側で実装する 2 ファイル出力（`schema_version: "1.0"`）

### 2.1 サイドカー JSON（UTF-8 BOM なし・LF・重複キーなし・有限数のみ・厳密 20 キー）

```json
{
  "schema_version": "1.0",
  "flight_trial_id": "0000000000000",
  "camera_id": "cam1",
  "dataset_tier": "smoke",
  "conditioning_24h": "omitted",
  "camera_mode": "1cam",
  "pixel_origin": "top_left_center_0.0",
  "avg_frame_rate_num": 60000,
  "avg_frame_rate_den": 1001,
  "shutter_speed_den": 500,
  "is_cfr": true,
  "pts_delta_jitter_ms": 0.12,
  "dropped_frames": 0,
  "led_sync_subframe": null,
  "led_sync_pts_ns": null,
  "pts_to_monotonic_anchor": {
    "pts_ns": 1000000000,
    "monotonic_ns": 5000000000,
    "captured_at_utc": "2026-12-25T12:00:00Z"
  },
  "t0_frame": 10,
  "t1_frame": 70,
  "flight_time_s": 1.001,
  "video_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
}
```

必須ルール（T-11 バリデータで fail-closed 強制）：
1. `flight_trial_id`：小文字 13 文字 Crockford Base32 Luhn mod 32（ラベル入力時はハイフン除去・大文字小文字正規化後に小文字 13 文字で保存）。
2. `camera_id`：`^[a-z0-9_]{1,8}$`（小文字英数字と `_`、1〜8 文字）。
3. 列挙・固定値：`dataset_tier ∈ {"production", "smoke"}`、`conditioning_24h ∈ {"verified", "omitted"}`、`camera_mode ∈ {"2cam_led_sync", "1cam"}`、`pixel_origin == "top_left_center_0.0"`（左上ピクセル中心原点、右 `+u`・下 `+v`）。
4. `avg_frame_rate_num / avg_frame_rate_den >= 59.0`（正の有理数 `i64`、NTSC `60000/1001` 許容）。`shutter_speed_den` は正整数（2-cam 本番は `>= 500` 推奨）。
5. `is_cfr`：$\Delta t_{\text{nom}} = 1000 \cdot \text{avg\_frame\_rate\_den} / \text{avg\_frame\_rate\_num}$ に対し、非欠損フレーム間の `max(|Δpts_ms - Δt_nom|) <= max(0.5 ms, 0.05 * Δt_nom)` なら `true`、超過時は `false`（自動 quarantine）。
6. `camera_mode == "2cam_led_sync"` のときは `led_sync_subframe`・`led_sync_pts_ns` ともに非 `null`、`"1cam"` のときは両方 `null`。
7. `pts_to_monotonic_anchor` の `pts_ns`・`monotonic_ns` は `i64` 整数厳密保持（`f64` 経由禁止）、`captured_at_utc` は RFC3339 UTC（`Z` 終端）。
8. `flight_time_s` は Single Source of Truth = `(pts_ns[t1] - pts_ns[t0]) * 1e-9`（誤差許容 `<= 1e-6 s`）。
9. `video_sha256`：小文字 64 桁 16 進数 `^[0-9a-f]{64}$`（プレフィックスなし）。
10. 補足：`a_x_mps2`（初期窓 $\Delta t_{\max} = 0.20\text{ s}$ の水平 2 次 OLS）は `milcy_alg_v2` 受入側で TSV から算出するため、凍結 20 キーの v1.0 サイドカー JSON には追加しない（`additionalProperties=False`）。

### 2.2 2D トラック TSV（UTF-8 BOM なし・LF・空行なし・厳密 7 列）

ヘッダ固定：
`frame_idx\tpts_ns\tlandmark_id\tu_px\tv_px\tconfidence\toccluded`

- `frame_idx` / `pts_ns`：各 `landmark_id` ごとに厳密単調増加の非負整数（同一 `frame_idx` の `pts_ns` は一致必須）。
- `landmark_id`：`"cg"` / `"nose"` / `"tail"` のみ（`[t0_frame, t1_frame]` 内に `"cg"` 必須）。
- `occluded == 1` のとき `u_px`・`v_px` は空文字 `""`、`occluded == 0` のときは有限浮動小数点。
- `confidence`：`[0.0, 1.0]`。`[t0_frame, t1_frame]` 内で `occluded == 0` かつ `confidence >= 0.5` の `"cg"` 点どうしの間隔（および `t0` / `t1` 端からの間隔）が `0.20 s` を超えると自動 quarantine になる。

## 3. 回帰防止テスト運用（`mivio` 更新時）

1. `mivio` リポジトリの `cargo test` に **Tier 4 v1.0 ゴールデン出力テスト**（20 キー完全一致・TSV 7 列・`1cam`/`2cam_led_sync` 排他）を 1 本組み込む。
2. `mivio` で新しいタグ版をビルドしたら、サンプル 1 本を出力して `milcy_alg_v2` 側で以下を 1 コマンド実行するだけで受入互換を確認できる：
   ```bash
   python3 scripts/ingest_mivio_clip.py \
     --data-root /tmp/milcy_smoke_check \
     --staging-root /path/to/mivio_export \
     --sidecar clip_sidecar.json \
     --tsv clip_track.tsv \
     --tier smoke \
     --verify
   ```
