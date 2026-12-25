#!/usr/bin/env bash
# Compute PC Gate B Stage P0 (T-18, REQ-PHY-001 / REQ-PHY-002) single-command CUDA SM89 6DOF+VLM build,
# 0-implicit-FP64 SASS gate, artifact check, and L1-L4 parity verification.
# Intended to be executed inside the pinned OCI container via scripts/run_gate_b_oci.sh.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_DIR="$(mktemp -d "${TMPDIR:-/tmp}/milcy_t18_build.XXXXXX")"
trap 'rm -rf -- "${BUILD_DIR}"' EXIT

export NVIDIA_TF32_OVERRIDE="${NVIDIA_TF32_OVERRIDE-0}"
if [[ "${NVIDIA_TF32_OVERRIDE}" != "0" ]]; then
  echo "ERROR: NVIDIA_TF32_OVERRIDE must be 0 (got '${NVIDIA_TF32_OVERRIDE}')" >&2
  exit 1
fi

JOBS="${MILCY_BUILD_JOBS-$(nproc)}"
if [[ ! "${JOBS}" =~ ^[1-9][0-9]*$ ]]; then
  echo "ERROR: MILCY_BUILD_JOBS must be a positive integer (got '${JOBS}')" >&2
  exit 1
fi

EXEC_PROBE="${BUILD_DIR}/.exec_probe.sh"
printf '#!/bin/sh\nexit 0\n' > "${EXEC_PROBE}"
chmod +x "${EXEC_PROBE}"
if ! "${EXEC_PROBE}" >/dev/null 2>&1; then
  echo "ERROR: Build directory ${BUILD_DIR} is not executable (TMPDIR may be noexec). Run via scripts/run_gate_b_oci.sh --t18 or set TMPDIR to an executable path." >&2
  exit 1
fi
rm -f -- "${EXEC_PROBE}"

echo "[T-18] Toolchain versions:"
cmake --version | head -n 1
nvcc --version | tail -n 1

echo "[T-18] Configuring native/ with MILCY_ENABLE_CUDA=ON in ${BUILD_DIR}"
cmake -S "${REPO_ROOT}/native" -B "${BUILD_DIR}" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DMILCY_ENABLE_CUDA=ON \
  -DMILCY_BUILD_PYTHON=OFF \
  -DMILCY_BUILD_TESTS=ON \
  -DMILCY_BUILD_SASS_NEG_TESTS=ON \
  -DMILCY_REQUIRE_EIGEN=ON

cmake --build "${BUILD_DIR}" --parallel "${JOBS}"
ctest --test-dir "${BUILD_DIR}" --output-on-failure

CUDA_PHYS_SO="${BUILD_DIR}/libmilcy_cuda_physics.so"
PARITY_BIN="${BUILD_DIR}/milcy_test_physics_gate_b_parity"
if [[ ! -f "${CUDA_PHYS_SO}" ]]; then
  echo "ERROR: Missing compiled libmilcy_cuda_physics.so" >&2
  exit 1
fi
if [[ ! -x "${PARITY_BIN}" ]]; then
  echo "ERROR: Missing compiled milcy_test_physics_gate_b_parity" >&2
  exit 1
fi

echo "[T-18] Checking 0-implicit-FP64 SASS on CUDA 6DOF+VLM kernels (sm_89)"
python3 "${REPO_ROOT}/scripts/check_sass_fp64.py" \
  --binary "${CUDA_PHYS_SO}" \
  --arch sm_89 \
  --symbol-regex "milcy_batch_6dof"

echo "[T-18] Running 3-pattern SASS negative tests (must detect FP64 SASS)"
for neg in unsuffixed_literal double_transcendental inline_double_tmp; do
  OBJ="$(find "${BUILD_DIR}" -name "neg_${neg}.cu.o" -print -quit)"
  if [[ -z "${OBJ}" ]]; then
    echo "ERROR: Missing negative test object for ${neg}" >&2
    exit 1
  fi
  python3 "${REPO_ROOT}/scripts/check_sass_fp64.py" \
    --binary "${OBJ}" \
    --arch sm_89 \
    --expect-fail
done

echo "[T-18] Checking readelf/nm dynamic cudart & clean RPATH/RUNPATH"
python3 "${REPO_ROOT}/scripts/check_native_artifacts.py" \
  --so "${CUDA_PHYS_SO}" \
  --require-cudart

echo "[T-18] Running Gate A (CPU FP64) vs Gate B (CUDA SM89 FP32) L1-L4 parity"
PYTHONPATH="${REPO_ROOT}/src" python3 - "${PARITY_BIN}" << 'PY'
import json
import sys
from pathlib import Path
from milcy.physics.gate_b_parity import run_native_gate_b_parity

exe = Path(sys.argv[1])
report = run_native_gate_b_parity(exe, use_cuda=True)
print(json.dumps({
    "all_passed": report.all_passed,
    "backend": report.backend,
    "device": f"sm_{report.device_major}{report.device_minor}",
    "tf32_override_off": report.tf32_override_off,
    "l1": report.l1_single_rhs,
    "l2": report.l2_rk4_step,
    "l3": report.l3_multistep_glide,
    "l4": report.l4_energy_and_compaction,
}, indent=2))
if not (
    report.all_passed is True
    and report.backend == "cuda_sm89_fp32"
    and report.tf32_override_off is True
    and report.device_major == 8
    and report.device_minor == 9
):
    print(
        f"ERROR: Gate B CUDA SM89 verification failed "
        f"(all_passed={report.all_passed}, backend={report.backend}, "
        f"sm={report.device_major}.{report.device_minor}, "
        f"tf32_off={report.tf32_override_off})",
        file=sys.stderr,
    )
    raise SystemExit(1)
print("[T-18 PASS] Compute PC CUDA SM89 6DOF+VLM SASS + L1-L4 parity succeeded.")
PY
