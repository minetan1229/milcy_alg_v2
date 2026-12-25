#!/usr/bin/env python3
"""Fail-closed CLI for ingesting one mivio Tier 4 clip into DATA_ROOT (T-14).

Usage example (isolated smoke clip):
    python3 scripts/ingest_mivio_clip.py \
        --data-root /path/to/data_root \
        --staging-root /path/to/staging \
        --sidecar clip_sidecar.json \
        --tsv clip_track.tsv \
        --tier smoke \
        --verify
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_REPO_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_REPO_SRC) not in sys.path:
    sys.path.insert(0, str(_REPO_SRC))

from milcy.ingest import ingest_mivio_clip, verify_data_root  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Ingest one mivio Tier 4 clip into Phase 1A DATA_ROOT (fail-closed)."
        )
    )
    parser.add_argument(
        "--data-root", required=True, type=Path, help="Target DATA_ROOT"
    )
    parser.add_argument(
        "--staging-root",
        required=True,
        type=Path,
        help="Trusted staging root directory",
    )
    parser.add_argument(
        "--sidecar",
        required=True,
        help="Relative path to sidecar JSON under staging-root",
    )
    parser.add_argument(
        "--tsv", required=True, help="Relative path to 2D track TSV under staging-root"
    )
    parser.add_argument(
        "--video",
        default=None,
        help="Optional relative path to video under staging-root",
    )
    parser.add_argument(
        "--tier",
        required=True,
        choices=("smoke", "production"),
        help="Target dataset tier (must match sidecar dataset_tier)",
    )
    parser.add_argument(
        "--px-per-m",
        type=float,
        default=None,
        help="Optional scale (pixels per meter) for physical a_x_mps2 check",
    )
    parser.add_argument(
        "--require-cal001",
        action="store_true",
        help="Enforce strict CAL-001 production/24h/2cam_led_sync gate",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify manifest_core.json (+ manifest_media.json) after commit",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = ingest_mivio_clip(
            data_root=args.data_root,
            staging_root=args.staging_root,
            sidecar_rel_path=args.sidecar,
            tsv_rel_path=args.tsv,
            video_rel_path=args.video,
            target_tier=args.tier,
            px_per_m=args.px_per_m,
            require_cal001=args.require_cal001,
        )
        out: dict[str, object] = {"ingest": res.to_dict()}
        if args.verify and res.status == "ingested":
            out["verify"] = verify_data_root(
                args.data_root, smoke=(args.tier == "smoke")
            )
        print(json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(
            json.dumps(
                {"error": type(exc).__name__, "message": str(exc)},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
