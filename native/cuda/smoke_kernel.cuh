// CUDA SM89 Stage N0 smoke kernel interface (ADR-3 / T-12).
//
// TF32=off Contract:
// - NVIDIA_TF32_OVERRIDE=0 is enforced at runtime as an environment guard.
// - Stage N0 uses scalar FP32 kernels (no Tensor Cores). Any future cuBLAS/cuDNN
//   integration (Stage N1+) MUST additionally enforce:
//     * cublasSetMathMode(handle, CUBLAS_PEDANTIC_MATH)
//     * computeType = CUBLAS_COMPUTE_32F_PEDANTIC (or CUBLAS_COMPUTE_64F)

#pragma once

#include <cstddef>

namespace milcy::cuda {

struct CudaSmokeTiming {
    double total_wall_ms = 0.0;
    int device_major = 0;
    int device_minor = 0;
    bool tf32_override_off = false;
};

// Returns true iff NVIDIA_TF32_OVERRIDE is explicitly set to "0".
bool is_tf32_override_disabled() noexcept;

// Executes physics-free float32 SoA probe on GPU (H2D + kernel + D2H).
// Throws std::runtime_error on any CUDA API failure or TF32 contract violation.
CudaSmokeTiming smoke_probe_cuda_f32(
    const float* h_x,
    float* h_out,
    std::size_t n,
    float a,
    float b
);

}  // namespace milcy::cuda
