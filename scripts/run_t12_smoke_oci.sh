#!/usr/bin/env bash
# Compute PC Gate B Stage N0 (T-12) single-command CUDA smoke & SASS verification.
# Intended to be executed inside the pinned OCI container via scripts/run_gate_b_oci.sh.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_DIR="$(mktemp -d "${TMPDIR:-/tmp}/milcy_t12_build.XXXXXX")"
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
printf '#!/usr/bin/env sh\nexit 0\n' > "${EXEC_PROBE}"
chmod +x "${EXEC_PROBE}"
if ! "${EXEC_PROBE}" >/dev/null 2>&1; then
  echo "ERROR: Build directory ${BUILD_DIR} is not executable (TMPDIR may be noexec). Run via scripts/run_gate_b_oci.sh --t12 or set TMPDIR to an executable path." >&2
  exit 1
fi
rm -f "${EXEC_PROBE}"

echo "[T-12] Toolchain versions:"
cmake --version | head -n 1
nvcc --version | tail -n 1

echo "[T-12] Configuring native/ with MILCY_ENABLE_CUDA=ON in ${BUILD_DIR}"
cmake -S "${REPO_ROOT}/native" -B "${BUILD_DIR}" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DMILCY_ENABLE_CUDA=ON \
  -DMILCY_BUILD_PYTHON=ON \
  -DMILCY_BUILD_TESTS=ON \
  -DMILCY_BUILD_SASS_NEG_TESTS=ON \
  -DMILCY_REQUIRE_EIGEN=ON

cmake --build "${BUILD_DIR}" --parallel "${JOBS}"
ctest --test-dir "${BUILD_DIR}" --output-on-failure

CUDA_SO="${BUILD_DIR}/libmilcy_cuda_smoke.so"
PY_EXT="$(find "${BUILD_DIR}" -maxdepth 1 -name '_milcy_native*.so' -print -quit)"
if [[ -z "${PY_EXT}" ]]; then
  echo "ERROR: Missing compiled _milcy_native*.so" >&2
  exit 1
fi

echo "[T-12] Checking 0-implicit-FP64 SASS on positive float32 kernel (sm_89)"
python3 "${REPO_ROOT}/scripts/check_sass_fp64.py" \
  --binary "${CUDA_SO}" \
  --arch sm_89 \
  --symbol-regex "milcy_smoke_probe_f32_kernel"

echo "[T-12] Running 3-pattern SASS negative tests (must detect FP64 SASS)"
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

echo "[T-12] Checking readelf/nm dynamic cudart & clean RPATH/RUNPATH"
python3 "${REPO_ROOT}/scripts/check_native_artifacts.py" \
  --so "${CUDA_SO}" \
  --require-cudart
python3 "${REPO_ROOT}/scripts/check_native_artifacts.py" \
  --so "${PY_EXT}"

echo "[T-12] Running Python -> nanobind -> SM89 SoA boundary smoke (n=0,1,33,4096,4097)"
PYTHONPATH="${BUILD_DIR}:${REPO_ROOT}/src" python3 - << 'PY'
import sys
import numpy as np
import _milcy_native as native

def require(cond: bool, msg: str) -> None:
    if not cond:
        print(f"ERROR: {msg}", file=sys.stderr)
        raise SystemExit(1)

info = native.build_info()
print("build_info:", info)
require(info.get("cuda_enabled") is True, f"cuda_enabled must be True: {info}")
require(info.get("tf32_override_off") is True, f"tf32_override_off must be True: {info}")
require(info.get("eigen_mpl2_only") is True, f"eigen_mpl2_only must be True: {info}")
require(info.get("host_tonearest") is True, f"host_tonearest must be True: {info}")

for batch in (0, 1, 33, 4096, 4097):
    x64 = np.linspace(-2.0, 2.0, batch, dtype=np.float64)
    x32 = np.ascontiguousarray(x64.astype(np.float32))
    out_cpu64 = native.smoke_probe_cpu_f64(x64, 1.25, -0.5)
    out_gpu32, meta = native.smoke_probe_cuda_f32(x32, 1.25, -0.5)
    require(out_gpu32.shape == (batch,) and out_gpu32.dtype == np.float32, "shape/dtype mismatch")
    require(
        meta.get("device_major") == 8 and meta.get("device_minor") == 9,
        f"Expected SM89 (8.9), got {meta.get('device_major')}.{meta.get('device_minor')}",
    )
    if batch > 0:
        max_err = float(np.max(np.abs(out_cpu64 - out_gpu32.astype(np.float64))))
        print(
            f"batch={batch} sm={meta['device_major']}.{meta['device_minor']} "
            f"wall_ms={meta['total_wall_ms']:.3f} max_err={max_err:.3e}"
        )
        require(max_err < 1e-5, f"GPU/CPU mismatch: {max_err}")

# NaN propagation check
nan_in = np.array([np.nan, 0.0], dtype=np.float32)
nan_out, _ = native.smoke_probe_cuda_f32(nan_in, 1.0, 0.0)
require(bool(np.isnan(nan_out[0]) and np.isfinite(nan_out[1])), "NaN propagation failed")

# Strict noconvert rejects wrong dtype & non-contiguous arrays
try:
    native.smoke_probe_cuda_f32(np.zeros(4, dtype=np.float64), 1.0, 0.0)
    require(False, "expected TypeError for float64 passed to float32 API")
except TypeError:
    pass

try:
    non_contig = np.arange(8, dtype=np.float32)[::2]
    native.smoke_probe_cuda_f32(non_contig, 1.0, 0.0)
    require(False, "expected TypeError for non-contiguous array")
except TypeError:
    pass

print("[T-12 PASS] All Compute PC CUDA SM89 boundary smoke checks succeeded.")
PY
