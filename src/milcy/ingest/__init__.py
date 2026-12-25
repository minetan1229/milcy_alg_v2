"""mivio Tier 4 clip ingestion, 2D/3D OLS kinematics, and Phase 1A ledger."""

from __future__ import annotations

from milcy.ingest.kinematics_2d import (
    DEFAULT_MAX_ACCEL_X_MPS2,
    DEFAULT_MIN_CONFIDENCE,
    DEFAULT_MIN_RCOND,
    DEFAULT_WINDOW_S,
    Kinematics2DResult,
    compute_2d_initial_kinematics,
)
from milcy.ingest.ledger_store import (
    LedgerCorruptionError,
    ManifestVerificationError,
    Phase1ALedgerStore,
    verify_data_root,
)
from milcy.ingest.mivio_ingest import (
    DuplicateTrialError,
    IngestResult,
    VideoHashMismatchError,
    ingest_mivio_clip,
)
from milcy.ingest.stereo_3d import (
    DEFAULT_G_MPS2,
    DEFAULT_MAX_BAR_SCALE_ERR_REL,
    DEFAULT_MAX_REPROJ_RMS_PX,
    DEFAULT_MAX_SYNC_RESIDUAL_MS,
    DEFAULT_MIN_RAY_ANGLE_DEG,
    CalibrationBarResult,
    CameraCalibration,
    Kinematics3DResult,
    Stereo3DValidationError,
    TriangulatedPoint,
    reconstruct_3d_initial_kinematics,
    triangulate_point_dlt,
    verify_calibration_bar,
)

__all__ = [
    "DEFAULT_G_MPS2",
    "DEFAULT_MAX_ACCEL_X_MPS2",
    "DEFAULT_MAX_BAR_SCALE_ERR_REL",
    "DEFAULT_MAX_REPROJ_RMS_PX",
    "DEFAULT_MAX_SYNC_RESIDUAL_MS",
    "DEFAULT_MIN_CONFIDENCE",
    "DEFAULT_MIN_RAY_ANGLE_DEG",
    "DEFAULT_MIN_RCOND",
    "DEFAULT_WINDOW_S",
    "CalibrationBarResult",
    "CameraCalibration",
    "DuplicateTrialError",
    "IngestResult",
    "Kinematics2DResult",
    "Kinematics3DResult",
    "LedgerCorruptionError",
    "ManifestVerificationError",
    "Phase1ALedgerStore",
    "Stereo3DValidationError",
    "TriangulatedPoint",
    "VideoHashMismatchError",
    "compute_2d_initial_kinematics",
    "ingest_mivio_clip",
    "reconstruct_3d_initial_kinematics",
    "triangulate_point_dlt",
    "verify_calibration_bar",
    "verify_data_root",
]
