#!/usr/bin/env bash
# Compute PC Gate B launcher with pinned OCI digest, clean temp dir, and ext4 GPU flock.
# Implements REQ-ENV-001, REQ-PHY-001 & T-08 section 3.1 / 6.1.
# Usage: bash scripts/run_gate_b_oci.sh [--gate-a | --t12 | --t18 | --all]
set -euo pipefail
umask 077

TARGET_MODE="gate-a"
if [[ $# -gt 1 ]]; then
  echo "[GATE-B FAIL] Too many arguments. Usage: $0 [--gate-a | --t12 | --t18 | --all]" >&2
  exit 2
elif [[ $# -eq 1 ]]; then
  case "$1" in
    --gate-a) TARGET_MODE="gate-a" ;;
    --t12) TARGET_MODE="t12" ;;
    --t18) TARGET_MODE="t18" ;;
    --all) TARGET_MODE="all" ;;
    *)
      echo "[GATE-B FAIL] Unknown target '$1'. Allowed: --gate-a, --t12, --t18, --all" >&2
      exit 2
      ;;
  esac
fi

export NVIDIA_TF32_OVERRIDE="${NVIDIA_TF32_OVERRIDE-0}"
if [[ "${NVIDIA_TF32_OVERRIDE}" != "0" ]]; then
  echo "[GATE-B FAIL] NVIDIA_TF32_OVERRIDE must be 0 (got '${NVIDIA_TF32_OVERRIDE}')" >&2
  exit 2
fi

GATE_A_CMD="python3 scripts/check_traceability_dag.py && python3 scripts/check_gate_a.py && ruff check --cache-dir /build/.ruff_cache src tests scripts && pytest -v -o cache_dir=/build/.pytest_cache"
case "${TARGET_MODE}" in
  gate-a)
    CONTAINER_CMD="mkdir -p /build/tmp /build/home && cd /workspace && ${GATE_A_CMD}"
    ;;
  t12)
    CONTAINER_CMD="mkdir -p /build/tmp /build/home && cd /workspace && bash scripts/run_t12_smoke_oci.sh"
    ;;
  t18)
    CONTAINER_CMD="mkdir -p /build/tmp /build/home && cd /workspace && bash scripts/run_t18_gate_b_oci.sh"
    ;;
  all)
    CONTAINER_CMD="mkdir -p /build/tmp /build/home && cd /workspace && ${GATE_A_CMD} && bash scripts/run_t12_smoke_oci.sh && bash scripts/run_t18_gate_b_oci.sh"
    ;;
esac

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PIN_FILE="${MILCY_OCI_PIN_FILE:-${REPO_ROOT}/docker/oci_pin.json}"
LOCK_DIR="${MILCY_GPU_LOCK_DIR:-${HOME}/.cache/milcy}"
LOCK_FILE="${MILCY_GPU_LOCK_FILE:-${LOCK_DIR}/gpu_sm89.lock}"
OCI_RUNTIME="${MILCY_OCI_RUNTIME:-docker}"

if [[ ! -f "${PIN_FILE}" ]]; then
  echo "[GATE-B FAIL] Missing ${PIN_FILE}" >&2
  exit 1
fi

PIN_OUT="$(python3 - "${PIN_FILE}" <<'PY'
import json, re, sys
with open(sys.argv[1], encoding="utf-8") as f:
    data = json.load(f)
if not isinstance(data, dict):
    sys.stderr.write("[GATE-B FAIL] oci_pin.json must be a JSON object\n")
    sys.exit(2)
pin_mode = data.get("pin_mode", "local_image_id")
ref = data.get("image_ref", "")
digest = data.get("image_digest", "")
if pin_mode not in {"local_image_id", "repo_digest"}:
    sys.stderr.write(f"[GATE-B FAIL] Unsupported pin_mode: {pin_mode!r}\n")
    sys.exit(2)
if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
    sys.stderr.write(
        f"[GATE-B FAIL] OCI digest is not pinned (got {digest!r}). "
        "Build docker/compute_sm89.Dockerfile on Compute PC and pin sha256 in docker/oci_pin.json.\n"
    )
    sys.exit(2)
if pin_mode == "repo_digest":
    if not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:@-]*", ref):
        sys.stderr.write(f"[GATE-B FAIL] Invalid image_ref for repo_digest: {ref!r}\n")
        sys.exit(2)
    target = f"{ref}@{digest}"
else:
    target = digest
print(pin_mode, target)
PY
)"
read -r PIN_MODE IMAGE_TARGET <<< "${PIN_OUT}"

# Clean temporary build directory (never reuse stale build trees)
BUILD_TMP="$(mktemp -d "${TMPDIR:-/tmp}/milcy_gate_b.XXXXXX")"
cleanup() {
  if [[ -n "${BUILD_TMP:-}" && -d "${BUILD_TMP}" ]]; then
    rm -rf -- "${BUILD_TMP}" || echo "[GATE-B WARN] Could not remove ${BUILD_TMP}" >&2
  fi
}
trap cleanup EXIT INT TERM

# Immutable host ext4 lockfile (never rm/rename the lockfile; reject symlinks)
mkdir -p -m 0700 "$(dirname "${LOCK_FILE}")"
if [[ -L "${LOCK_FILE}" ]]; then
  echo "[GATE-B FAIL] Refusing symlink lockfile: ${LOCK_FILE}" >&2
  exit 4
fi
touch "${LOCK_FILE}"
chmod 0600 "${LOCK_FILE}"

exec 9<>"${LOCK_FILE}"
if ! flock -n 9; then
  echo "[GATE-B FAIL] GPU lock busy: ${LOCK_FILE}" >&2
  exit 75
fi

COMMIT_SHA="$(git -C "${REPO_ROOT}" rev-parse HEAD 2>/dev/null || echo 'UNCOMMITTED')"
echo "[GATE-B] target_mode=${TARGET_MODE} commit=${COMMIT_SHA} mode=${PIN_MODE} target=${IMAGE_TARGET} tmp=${BUILD_TMP}"

# Run as host UID:GID so /build artifacts remain removable; close FD 9 (O_CLOEXEC)
"${OCI_RUNTIME}" run --rm --gpus all \
  --user "$(id -u):$(id -g)" \
  --read-only \
  --tmpfs /tmp:rw,noexec,nosuid \
  -v "${REPO_ROOT}:/workspace:ro" \
  -v "${BUILD_TMP}:/build:rw" \
  -e NVIDIA_TF32_OVERRIDE=0 \
  -e TMPDIR=/build/tmp \
  -e HOME=/build/home \
  -e PYTHONDONTWRITEBYTECODE=1 \
  "${IMAGE_TARGET}" \
  bash -lc "${CONTAINER_CMD}" \
  9>&-
