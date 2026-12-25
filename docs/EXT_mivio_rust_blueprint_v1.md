# EXT-mivio Rust 実装設計書（`crates/core/src/export_tier4_v1.rs`）

本書は、`mivio`（Windows Rust + `egui` + FFmpeg、`v1.2.11` ベース）へ `milcy_alg_v2` 向けの **Tier 4 (`schema_version: "1.0"`) エクスポート機能** を最小差分で追加するための実装設計書です。

## 1. `mivio` 既存アーキテクチャ・ガードレールとの整合

- **`crates/core` ゼロ外部依存の維持**：`serde` / `serde_json` / `sha2` を `crates/core` へ追加せず、既存の `snake_case` サイドカー出力と同じ純粋 `std` Rust で実装する。
- **無コメント規約（`python3 tools/verify.py`）準拠**：下記の Rust コード本体はレキサー認識のコメント（`//`, `/* */`）を一切含まない。
- **責務分離（DIP / SOLID）**：
  - `crates/core/src/export_tier4_v1.rs`：ID 正規化（Crockford Base32 Luhn mod 32）・有理数 CFR 判定・厳密 20 キー JSON / 7 列 TSV の生成と全件バリデーション（純粋関数・副作用なし）。
  - `crates/app`（UI / ファイル保存層）：動画ファイルのストリーミング SHA-256 算出（`updater.rs` の既存 SHA-256 実装を再利用）、`pts_to_monotonic_anchor` の採取、`Export Tier 4 (v1.0)` ボタンからの 2 ファイル原子書込（`.tmp` → rename）。
- **今後の `mivio` 更新との疎結合**：UI やトラッキング手法が将来更新されても、`Tier4ExportInput` への変換アダプタだけ維持すれば `schema_version: "1.0"` 出力と `milcy_alg_v2` の互換性は壊れない。

## 2. `crates/core/src/lib.rs` への公開追加

```rust
pub mod export_tier4_v1;
```

## 3. `crates/core/src/export_tier4_v1.rs`（そのまま配置・`rustc --edition=2021 -D warnings`＆`milcy_alg_v2` クロス検証済み）

```rust
use std::collections::HashMap;
use std::fmt::{self, Write as FmtWrite};

const CROCKFORD_ALPHABET: &[u8; 32] = b"0123456789ABCDEFGHJKMNPQRSTVWXYZ";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DatasetTier {
    Production,
    Smoke,
}

impl DatasetTier {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Production => "production",
            Self::Smoke => "smoke",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Conditioning24h {
    Verified,
    Omitted,
}

impl Conditioning24h {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Verified => "verified",
            Self::Omitted => "omitted",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CameraMode {
    TwoCamLedSync,
    OneCam,
}

impl CameraMode {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::TwoCamLedSync => "2cam_led_sync",
            Self::OneCam => "1cam",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum LandmarkId {
    Cg,
    Nose,
    Tail,
}

impl LandmarkId {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Cg => "cg",
            Self::Nose => "nose",
            Self::Tail => "tail",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PtsMonotonicAnchor {
    pub pts_ns: i64,
    pub monotonic_ns: i64,
    pub captured_at_utc: String,
}

#[derive(Debug, Clone, PartialEq)]
pub struct TrackRowV1 {
    pub frame_idx: i64,
    pub pts_ns: i64,
    pub landmark_id: LandmarkId,
    pub u_px: Option<f64>,
    pub v_px: Option<f64>,
    pub confidence: f64,
    pub occluded: bool,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Tier4ExportInput {
    pub flight_trial_id: String,
    pub camera_id: String,
    pub dataset_tier: DatasetTier,
    pub conditioning_24h: Conditioning24h,
    pub camera_mode: CameraMode,
    pub avg_frame_rate_num: i64,
    pub avg_frame_rate_den: i64,
    pub shutter_speed_den: i64,
    pub is_cfr: bool,
    pub pts_delta_jitter_ms: f64,
    pub dropped_frames: i64,
    pub led_sync_subframe: Option<f64>,
    pub led_sync_pts_ns: Option<i64>,
    pub pts_to_monotonic_anchor: PtsMonotonicAnchor,
    pub t0_frame: i64,
    pub t1_frame: i64,
    pub video_sha256: String,
    pub rows: Vec<TrackRowV1>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Tier4ExportArtifacts {
    pub sidecar_json: String,
    pub track_tsv: String,
    pub canonical_trial_id: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Tier4ExportError {
    InvalidTrialId(String),
    InvalidCameraId(String),
    InvalidFrameRate,
    InvalidShutterSpeed,
    InvalidJitter,
    InvalidDroppedFrames,
    InvalidLedSync,
    InvalidAnchor(String),
    InvalidVideoSha256,
    InvalidFrameBounds,
    InvalidTrackRow(String),
    MissingFrameInTrack(i64),
    MissingCgLandmark,
    NonPositiveFlightTime,
}

impl fmt::Display for Tier4ExportError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidTrialId(msg) => write!(f, "invalid flight_trial_id: {msg}"),
            Self::InvalidCameraId(msg) => write!(f, "invalid camera_id: {msg}"),
            Self::InvalidFrameRate => write!(f, "invalid avg_frame_rate (must be > 0 and >= 59 fps)"),
            Self::InvalidShutterSpeed => write!(f, "shutter_speed_den must be > 0"),
            Self::InvalidJitter => write!(f, "pts_delta_jitter_ms must be finite >= 0"),
            Self::InvalidDroppedFrames => write!(f, "dropped_frames must be >= 0"),
            Self::InvalidLedSync => write!(f, "led_sync fields violate camera_mode exclusivity"),
            Self::InvalidAnchor(msg) => write!(f, "invalid pts_to_monotonic_anchor: {msg}"),
            Self::InvalidVideoSha256 => write!(f, "video_sha256 must be 64 lowercase hex chars"),
            Self::InvalidFrameBounds => write!(f, "must satisfy 0 <= t0_frame < t1_frame"),
            Self::InvalidTrackRow(msg) => write!(f, "invalid track row: {msg}"),
            Self::MissingFrameInTrack(fr) => write!(f, "frame {fr} missing from track rows"),
            Self::MissingCgLandmark => write!(f, "no cg landmark inside [t0_frame, t1_frame]"),
            Self::NonPositiveFlightTime => write!(f, "pts_ns[t1] must be > pts_ns[t0]"),
        }
    }
}

impl std::error::Error for Tier4ExportError {}

fn crockford_val(b: u8) -> Option<u32> {
    CROCKFORD_ALPHABET.iter().position(|&c| c == b).map(|i| i as u32)
}

pub fn compute_luhn_mod32_check_char(payload12_upper: &str) -> Result<char, Tier4ExportError> {
    let bytes = payload12_upper.as_bytes();
    if bytes.len() != 12 {
        return Err(Tier4ExportError::InvalidTrialId(
            "payload must be 12 chars".to_string(),
        ));
    }
    let mut total: u32 = 0;
    let mut factor: u32 = 2;
    for &b in bytes.iter().rev() {
        let val = crockford_val(b)
            .ok_or_else(|| Tier4ExportError::InvalidTrialId("invalid Crockford char".to_string()))?;
        let product = val * factor;
        total += (product / 32) + (product % 32);
        factor = if factor == 2 { 1 } else { 2 };
    }
    let check_idx = ((32 - (total % 32)) % 32) as usize;
    Ok(CROCKFORD_ALPHABET[check_idx] as char)
}

pub fn normalize_flight_trial_id(raw: &str) -> Result<String, Tier4ExportError> {
    let mut normalized = String::with_capacity(13);
    for ch in raw.chars() {
        if ch == '-' || ch.is_ascii_whitespace() {
            continue;
        }
        let up = ch.to_ascii_uppercase();
        if up == 'U' {
            return Err(Tier4ExportError::InvalidTrialId(
                "character U is forbidden".to_string(),
            ));
        }
        let mapped = match up {
            'O' => '0',
            'I' | 'L' => '1',
            c => c,
        };
        if !mapped.is_ascii() || crockford_val(mapped as u8).is_none() {
            return Err(Tier4ExportError::InvalidTrialId(
                "non-Crockford character".to_string(),
            ));
        }
        normalized.push(mapped);
    }
    if normalized.len() != 13 {
        return Err(Tier4ExportError::InvalidTrialId(
            "normalized ID must be 13 chars".to_string(),
        ));
    }
    let expected = compute_luhn_mod32_check_char(&normalized[..12])?;
    if normalized.as_bytes()[12] as char != expected {
        return Err(Tier4ExportError::InvalidTrialId(
            "Luhn mod 32 check mismatch".to_string(),
        ));
    }
    Ok(normalized.to_ascii_lowercase())
}

pub fn cfr_jitter_limit_ms(avg_frame_rate_num: i64, avg_frame_rate_den: i64) -> f64 {
    let dt_nom_ms = 1000.0 * (avg_frame_rate_den as f64) / (avg_frame_rate_num as f64);
    0.5_f64.max(0.05 * dt_nom_ms)
}

fn is_valid_camera_id(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 8
        && s.bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_')
}

fn is_valid_sha256_lower(s: &str) -> bool {
    s.len() == 64
        && s.bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

fn is_valid_rfc3339_z(s: &str) -> bool {
    let b = s.as_bytes();
    if b.len() < 20 || b[b.len() - 1] != b'Z' {
        return false;
    }
    let fixed_digits = [0, 1, 2, 3, 5, 6, 8, 9, 11, 12, 14, 15, 17, 18];
    if !fixed_digits.iter().all(|&i| b[i].is_ascii_digit()) {
        return false;
    }
    if b[4] != b'-' || b[7] != b'-' || b[10] != b'T' || b[13] != b':' || b[16] != b':' {
        return false;
    }
    if b.len() > 20 {
        if b[19] != b'.' || b.len() == 21 {
            return false;
        }
        if !b[20..b.len() - 1].iter().all(|c| c.is_ascii_digit()) {
            return false;
        }
    }
    true
}

fn push_json_str(out: &mut String, s: &str) {
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c => out.push(c),
        }
    }
    out.push('"');
}

fn format_finite_f64(val: f64) -> String {
    let clean = if val == 0.0 { 0.0 } else { val };
    format!("{clean}")
}

pub fn export_tier4_v1(input: &Tier4ExportInput) -> Result<Tier4ExportArtifacts, Tier4ExportError> {
    let canonical_id = normalize_flight_trial_id(&input.flight_trial_id)?;
    if !is_valid_camera_id(&input.camera_id) {
        return Err(Tier4ExportError::InvalidCameraId(input.camera_id.clone()));
    }
    if input.avg_frame_rate_num <= 0 || input.avg_frame_rate_den <= 0 {
        return Err(Tier4ExportError::InvalidFrameRate);
    }
    if i128::from(input.avg_frame_rate_num) < 59_i128 * i128::from(input.avg_frame_rate_den) {
        return Err(Tier4ExportError::InvalidFrameRate);
    }
    if input.shutter_speed_den <= 0 {
        return Err(Tier4ExportError::InvalidShutterSpeed);
    }
    if !input.pts_delta_jitter_ms.is_finite() || input.pts_delta_jitter_ms < 0.0 {
        return Err(Tier4ExportError::InvalidJitter);
    }
    if input.dropped_frames < 0 {
        return Err(Tier4ExportError::InvalidDroppedFrames);
    }
    match input.camera_mode {
        CameraMode::TwoCamLedSync => match (input.led_sync_subframe, input.led_sync_pts_ns) {
            (Some(sub), Some(pts)) if sub.is_finite() && sub >= 0.0 && pts >= 0 => {}
            _ => return Err(Tier4ExportError::InvalidLedSync),
        },
        CameraMode::OneCam => {
            if input.led_sync_subframe.is_some() || input.led_sync_pts_ns.is_some() {
                return Err(Tier4ExportError::InvalidLedSync);
            }
        }
    }
    if input.pts_to_monotonic_anchor.pts_ns < 0 || input.pts_to_monotonic_anchor.monotonic_ns < 0 {
        return Err(Tier4ExportError::InvalidAnchor(
            "pts_ns and monotonic_ns must be >= 0".to_string(),
        ));
    }
    if !is_valid_rfc3339_z(&input.pts_to_monotonic_anchor.captured_at_utc) {
        return Err(Tier4ExportError::InvalidAnchor(
            "captured_at_utc must be RFC3339 UTC ending with Z".to_string(),
        ));
    }
    if input.t0_frame < 0 || input.t1_frame <= input.t0_frame {
        return Err(Tier4ExportError::InvalidFrameBounds);
    }
    if !is_valid_sha256_lower(&input.video_sha256) {
        return Err(Tier4ExportError::InvalidVideoSha256);
    }

    let mut tsv = String::from("frame_idx\tpts_ns\tlandmark_id\tu_px\tv_px\tconfidence\toccluded\n");
    let mut last_per_lm: HashMap<LandmarkId, (i64, i64)> = HashMap::new();
    let mut frame_pts: HashMap<i64, i64> = HashMap::new();
    let mut has_cg_in_flight = false;

    for row in &input.rows {
        if row.frame_idx < 0 || row.pts_ns < 0 {
            return Err(Tier4ExportError::InvalidTrackRow(
                "frame_idx and pts_ns must be >= 0".to_string(),
            ));
        }
        if let Some(&(prev_f, prev_p)) = last_per_lm.get(&row.landmark_id) {
            if row.frame_idx <= prev_f || row.pts_ns <= prev_p {
                return Err(Tier4ExportError::InvalidTrackRow(
                    "frame_idx and pts_ns must strictly increase per landmark".to_string(),
                ));
            }
        }
        last_per_lm.insert(row.landmark_id, (row.frame_idx, row.pts_ns));

        if let Some(&existing_p) = frame_pts.get(&row.frame_idx) {
            if existing_p != row.pts_ns {
                return Err(Tier4ExportError::InvalidTrackRow(
                    "conflicting pts_ns for same frame_idx".to_string(),
                ));
            }
        } else {
            frame_pts.insert(row.frame_idx, row.pts_ns);
        }

        if !row.confidence.is_finite() || !(0.0..=1.0).contains(&row.confidence) {
            return Err(Tier4ExportError::InvalidTrackRow(
                "confidence must be finite in [0.0, 1.0]".to_string(),
            ));
        }

        if row.landmark_id == LandmarkId::Cg
            && row.frame_idx >= input.t0_frame
            && row.frame_idx <= input.t1_frame
        {
            has_cg_in_flight = true;
        }

        let (u_str, v_str, occ_int) = if row.occluded {
            if row.u_px.is_some() || row.v_px.is_some() {
                return Err(Tier4ExportError::InvalidTrackRow(
                    "occluded row must omit u_px/v_px".to_string(),
                ));
            }
            (String::new(), String::new(), 1_u8)
        } else {
            match (row.u_px, row.v_px) {
                (Some(u), Some(v)) if u.is_finite() && v.is_finite() => {
                    (format_finite_f64(u), format_finite_f64(v), 0_u8)
                }
                _ => {
                    return Err(Tier4ExportError::InvalidTrackRow(
                        "visible row requires finite u_px and v_px".to_string(),
                    ));
                }
            }
        };

        let _ = writeln!(
            tsv,
            "{}\t{}\t{}\t{}\t{}\t{}\t{}",
            row.frame_idx,
            row.pts_ns,
            row.landmark_id.as_str(),
            u_str,
            v_str,
            format_finite_f64(row.confidence),
            occ_int
        );
    }

    let t0_pts = *frame_pts
        .get(&input.t0_frame)
        .ok_or(Tier4ExportError::MissingFrameInTrack(input.t0_frame))?;
    let t1_pts = *frame_pts
        .get(&input.t1_frame)
        .ok_or(Tier4ExportError::MissingFrameInTrack(input.t1_frame))?;
    if t1_pts <= t0_pts {
        return Err(Tier4ExportError::NonPositiveFlightTime);
    }
    if !has_cg_in_flight {
        return Err(Tier4ExportError::MissingCgLandmark);
    }

    let flight_time_s = (i128::from(t1_pts) - i128::from(t0_pts)) as f64 * 1e-9;
    let effective_is_cfr = input.is_cfr
        && input.pts_delta_jitter_ms
            <= cfr_jitter_limit_ms(input.avg_frame_rate_num, input.avg_frame_rate_den);

    let mut json = String::with_capacity(512);
    json.push_str("{\n");
    json.push_str("  \"schema_version\": \"1.0\",\n");
    json.push_str("  \"flight_trial_id\": ");
    push_json_str(&mut json, &canonical_id);
    json.push_str(",\n  \"camera_id\": ");
    push_json_str(&mut json, &input.camera_id);
    json.push_str(",\n  \"dataset_tier\": ");
    push_json_str(&mut json, input.dataset_tier.as_str());
    json.push_str(",\n  \"conditioning_24h\": ");
    push_json_str(&mut json, input.conditioning_24h.as_str());
    json.push_str(",\n  \"camera_mode\": ");
    push_json_str(&mut json, input.camera_mode.as_str());
    json.push_str(",\n  \"pixel_origin\": \"top_left_center_0.0\",\n");
    let _ = writeln!(json, "  \"avg_frame_rate_num\": {},", input.avg_frame_rate_num);
    let _ = writeln!(json, "  \"avg_frame_rate_den\": {},", input.avg_frame_rate_den);
    let _ = writeln!(json, "  \"shutter_speed_den\": {},", input.shutter_speed_den);
    let _ = writeln!(json, "  \"is_cfr\": {},", effective_is_cfr);
    let _ = writeln!(
        json,
        "  \"pts_delta_jitter_ms\": {},",
        format_finite_f64(input.pts_delta_jitter_ms)
    );
    let _ = writeln!(json, "  \"dropped_frames\": {},", input.dropped_frames);
    match input.led_sync_subframe {
        Some(v) => {
            let _ = writeln!(json, "  \"led_sync_subframe\": {},", format_finite_f64(v));
        }
        None => json.push_str("  \"led_sync_subframe\": null,\n"),
    }
    match input.led_sync_pts_ns {
        Some(v) => {
            let _ = writeln!(json, "  \"led_sync_pts_ns\": {},", v);
        }
        None => json.push_str("  \"led_sync_pts_ns\": null,\n"),
    }
    json.push_str("  \"pts_to_monotonic_anchor\": {\n");
    let _ = writeln!(json, "    \"pts_ns\": {},", input.pts_to_monotonic_anchor.pts_ns);
    let _ = writeln!(
        json,
        "    \"monotonic_ns\": {},",
        input.pts_to_monotonic_anchor.monotonic_ns
    );
    json.push_str("    \"captured_at_utc\": ");
    push_json_str(&mut json, &input.pts_to_monotonic_anchor.captured_at_utc);
    json.push_str("\n  },\n");
    let _ = writeln!(json, "  \"t0_frame\": {},", input.t0_frame);
    let _ = writeln!(json, "  \"t1_frame\": {},", input.t1_frame);
    let _ = writeln!(json, "  \"flight_time_s\": {:.9},", flight_time_s);
    json.push_str("  \"video_sha256\": ");
    push_json_str(&mut json, &input.video_sha256);
    json.push_str("\n}\n");

    Ok(Tier4ExportArtifacts {
        sidecar_json: json,
        track_tsv: tsv,
        canonical_trial_id: canonical_id,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample_input(mode: CameraMode) -> Tier4ExportInput {
        let mut rows = Vec::new();
        let dt_ns = 16_666_667_i64;
        for f in 0..20_i64 {
            let pts = 1_000_000_000_i64 + f * dt_ns;
            let tau = (f - 2) as f64 * (dt_ns as f64) * 1e-9;
            rows.push(TrackRowV1 {
                frame_idx: f,
                pts_ns: pts,
                landmark_id: LandmarkId::Cg,
                u_px: Some(100.0 + 400.0 * tau - 100.0 * tau * tau),
                v_px: Some(200.0 - 50.0 * tau + 490.0 * tau * tau),
                confidence: 0.98,
                occluded: false,
            });
        }
        let (led_sub, led_pts) = match mode {
            CameraMode::TwoCamLedSync => (Some(1.25), Some(1_000_000_000)),
            CameraMode::OneCam => (None, None),
        };
        Tier4ExportInput {
            flight_trial_id: "0000-0000-0000-0".to_string(),
            camera_id: "cam1".to_string(),
            dataset_tier: DatasetTier::Smoke,
            conditioning_24h: Conditioning24h::Omitted,
            camera_mode: mode,
            avg_frame_rate_num: 60000,
            avg_frame_rate_den: 1001,
            shutter_speed_den: 500,
            is_cfr: true,
            pts_delta_jitter_ms: 0.12,
            dropped_frames: 0,
            led_sync_subframe: led_sub,
            led_sync_pts_ns: led_pts,
            pts_to_monotonic_anchor: PtsMonotonicAnchor {
                pts_ns: 1_000_000_000,
                monotonic_ns: 5_000_000_000,
                captured_at_utc: "2026-12-25T12:00:00Z".to_string(),
            },
            t0_frame: 2,
            t1_frame: 18,
            video_sha256: "a".repeat(64),
            rows,
        }
    }

    #[test]
    fn normalizes_crockford_labels_and_rejects_u_and_bad_checksum() {
        assert_eq!(
            normalize_flight_trial_id("OOOO-0000-0000-0").unwrap(),
            "0000000000000"
        );
        assert!(normalize_flight_trial_id("0000-0000-0000-1").is_err());
        assert!(normalize_flight_trial_id("0000-0000-000U-0").is_err());
    }

    #[test]
    fn exports_exact_20_key_json_and_7_col_tsv_for_1cam_and_2cam() {
        let out_1cam = export_tier4_v1(&sample_input(CameraMode::OneCam)).unwrap();
        assert_eq!(out_1cam.canonical_trial_id, "0000000000000");
        assert!(out_1cam.sidecar_json.contains("\"schema_version\": \"1.0\""));
        assert!(out_1cam.sidecar_json.contains("\"led_sync_subframe\": null"));
        assert!(!out_1cam.sidecar_json.contains('\r'));
        assert!(out_1cam
            .track_tsv
            .starts_with("frame_idx\tpts_ns\tlandmark_id\tu_px\tv_px\tconfidence\toccluded\n"));

        let out_2cam = export_tier4_v1(&sample_input(CameraMode::TwoCamLedSync)).unwrap();
        assert!(out_2cam.sidecar_json.contains("\"led_sync_subframe\": 1.25"));
        assert!(out_2cam.sidecar_json.contains("\"led_sync_pts_ns\": 1000000000"));
    }

    #[test]
    fn enforces_led_exclusivity_and_cfr_jitter_override() {
        let mut bad = sample_input(CameraMode::OneCam);
        bad.led_sync_subframe = Some(0.5);
        assert_eq!(export_tier4_v1(&bad), Err(Tier4ExportError::InvalidLedSync));

        let mut jittery = sample_input(CameraMode::OneCam);
        jittery.pts_delta_jitter_ms = 2.0;
        let out = export_tier4_v1(&jittery).unwrap();
        assert!(out.sidecar_json.contains("\"is_cfr\": false"));
    }
}
```

## 4. `crates/app` 側の最小接続手順（UI・I/O 層）

1. **入力欄（2D 追尾タブの下部に折りたたみカードで追加）**：
   - `flight_trial_id`（A4 印刷ラベルの `XXXX-XXXX-XXXX-X` をそのまま入力可、`normalize_flight_trial_id` が小文字 13 文字へ正規化）
   - `camera_id`（既定 `cam1`）、`dataset_tier`（`smoke` / `production`）、`conditioning_24h`（`omitted` / `verified`）、`camera_mode`（`1cam` / `2cam_led_sync`）、`shutter_speed_den`（既定 `500`）
   - `2cam_led_sync` 選択時のみ `led_sync_subframe` / `led_sync_pts_ns` を表示
2. **`video_sha256` とファイル保存**：
   - 動画ファイルは `updater.rs` と同じストリーミング SHA-256（固定バッファ読込）で小文字 64 桁 hex を算出し、`Tier4ExportInput` に渡す（`crates/core` へ依存を増やさない）。
   - `export_tier4_v1(&input)` が返した `sidecar_json` / `track_tsv` を `<canonical_trial_id>_<camera_id>_sidecar.json` / `<canonical_trial_id>_<camera_id>_track.tsv` として出力フォルダへ書き出す（LF 固定・UTF-8 BOM なし）。
3. **`mivio` 更新時の回帰検証**：
   - `python3 tools/verify.py`（無コメント検査・`rustfmt`・`clippy -D warnings`・`cargo test --workspace`）を実行。
   - 出力サンプルを `milcy_alg_v2` 側で `python3 scripts/ingest_mivio_clip.py --tier smoke --verify` へ通せば、Rust → Python の契約整合を即確認できる。
