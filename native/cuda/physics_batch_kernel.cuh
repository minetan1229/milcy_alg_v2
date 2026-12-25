// CUDA SM89 Stage P0 6DOF+VLM FP32 batch kernel interface (T-18, REQ-PHY-002).
//
// Precision & TF32=off Contract:
// - Real = float strictly in device code (0-implicit-FP64 SASS verified by
//   scripts/check_sass_fp64.py on sm_89).
// - NVIDIA_TF32_OVERRIDE=0 is enforced at runtime before any GPU launch.
// - Pass 1 runs design_major with per-CTA __shared__ VLMDesignCache<float> and
//   records uint8_t anomaly flags without warp-divergent retries.
// - Pass 2 stream-compacts flagged indices and re-runs only those trajectories
//   at dt/2 in a separate kernel.

#pragma once

#include <cstdint>

#include "milcy/batch_sim_6dof.hpp"

namespace milcy::cuda {

struct CudaBatchTiming {
    double pass1_wall_ms = 0.0;
    double pass2_wall_ms = 0.0;
    double total_wall_ms = 0.0;
    int device_major = 0;
    int device_minor = 0;
    uint8_t tf32_override_off = 0;
    milcy::BatchRunSummary summary{};
};

struct CudaL1L2ProbeResult {
    milcy::Wrench6<float> l1_wrench{};
    milcy::State6DOF<float> l2_next_state{};
    milcy::StepDiagnostics<float> l2_diag{};
    int device_major = 0;
    int device_minor = 0;
    uint8_t tf32_override_off = 0;
};

// Returns true iff NVIDIA_TF32_OVERRIDE is explicitly set to "0".
bool is_physics_tf32_override_disabled() noexcept;

// Executes L1 single-RHS VLM evaluation and L2 1-step RK4 on SM89 GPU (FP32).
CudaL1L2ProbeResult eval_l1_l2_cuda_f32(
    const milcy::KirchhoffModel<float>& model,
    const milcy::VLMDesignCache<float>& cache,
    const milcy::State6DOF<float>& s0,
    float dt_s
);

// Executes 2-pass design_major SoA 6DOF+VLM batch rollout on SM89 GPU (FP32).
// Throws std::runtime_error / std::invalid_argument on contract or CUDA error.
CudaBatchTiming run_batch_cuda_f32(
    const milcy::KirchhoffModel<float>* h_models,
    const milcy::VLMDesignCache<float>* h_caches,
    milcy::DesignMajorBatchSoA<float>& batch,
    const milcy::BatchSimConfig<float>& cfg
);

}  // namespace milcy::cuda
