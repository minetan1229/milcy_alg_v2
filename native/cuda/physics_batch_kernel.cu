// CUDA SM89 Stage P0 6DOF+VLM FP32 batch kernel implementation (T-18).
// Compiled with: -cudart=shared, sm_89-real, --ftz=false --prec-div=true
// --prec-sqrt=true --fmad=false, -DEIGEN_MPL2_ONLY, -Wdouble-promotion.

#include "physics_batch_kernel.cuh"

#include <cuda_runtime.h>

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace milcy::cuda {

namespace {

void check_cuda(cudaError_t err, const char* what) {
    if (err != cudaSuccess) {
        throw std::runtime_error(
            std::string("CUDA error in ") + what + ": " + cudaGetErrorString(err)
        );
    }
}

template <typename T>
struct DeviceBuffer {
    T* ptr = nullptr;
    std::size_t count = 0;

    explicit DeviceBuffer(std::size_t n) : count(n) {
        if (n > 0) {
            if (n > std::numeric_limits<std::size_t>::max() / sizeof(T)) {
                throw std::overflow_error("DeviceBuffer: allocation size overflow");
            }
            check_cuda(
                cudaMalloc(reinterpret_cast<void**>(&ptr), n * sizeof(T)),
                "cudaMalloc"
            );
        }
    }

    ~DeviceBuffer() {
        if (ptr != nullptr) {
            cudaFree(ptr);
        }
    }

    DeviceBuffer(const DeviceBuffer&) = delete;
    DeviceBuffer& operator=(const DeviceBuffer&) = delete;

    void copy_from_host(const T* src, const char* label) {
        if (count > 0) {
            check_cuda(
                cudaMemcpy(ptr, src, count * sizeof(T), cudaMemcpyHostToDevice),
                label
            );
        }
    }

    void copy_to_host(T* dst, const char* label) const {
        if (count > 0) {
            check_cuda(
                cudaMemcpy(dst, ptr, count * sizeof(T), cudaMemcpyDeviceToHost),
                label
            );
        }
    }
};

// Single-thread SM89 FP32 L1/L2 probe kernel (zero implicit FP64).
__global__ void milcy_batch_6dof_l1_l2_probe_f32_kernel(
    const milcy::KirchhoffModel<float>* __restrict__ model,
    const milcy::VLMDesignCache<float>* __restrict__ cache,
    const milcy::State6DOF<float>* __restrict__ s0,
    float dt_s,
    milcy::Wrench6<float>* __restrict__ out_l1,
    milcy::State6DOF<float>* __restrict__ out_l2_state,
    milcy::StepDiagnostics<float>* __restrict__ out_l2_diag
) {
    if (blockIdx.x != 0 || threadIdx.x != 0) {
        return;
    }
    const milcy::VLMDesignCache<float>& vlm = *cache;
    const milcy::KirchhoffModel<float>& km = *model;
    const milcy::State6DOF<float> st0 = *s0;

    *out_l1 = milcy::eval_vlm_aero<float>(st0, vlm);

    milcy::StepDiagnostics<float> diag{};
    auto aero = [&vlm](const milcy::State6DOF<float>& st) noexcept {
        return milcy::eval_vlm_aero<float>(st, vlm);
    };
    *out_l2_state = milcy::rk4_step_6dof<float>(st0, dt_s, km, aero, diag);
    *out_l2_diag = diag;
}

// Pass 1: design_major SoA rollout with grid-stride over designs (supports n_designs > 65535).
// Shared memory caches KirchhoffModel<float> + VLMDesignCache<float> once per design tile.
__global__ void milcy_batch_6dof_pass1_f32_kernel(
    const milcy::KirchhoffModel<float>* __restrict__ models,
    const milcy::VLMDesignCache<float>* __restrict__ caches,
    milcy::DesignMajorBatchSoAView<float> view,
    milcy::BatchSimConfig<float> cfg
) {
    __shared__ milcy::KirchhoffModel<float> s_km;
    __shared__ milcy::VLMDesignCache<float> s_vlm;

    const uint32_t start_t =
        static_cast<uint32_t>(blockIdx.x) * static_cast<uint32_t>(blockDim.x) +
        static_cast<uint32_t>(threadIdx.x);
    const uint32_t stride_t =
        static_cast<uint32_t>(gridDim.x) * static_cast<uint32_t>(blockDim.x);

    for (uint32_t d = static_cast<uint32_t>(blockIdx.y); d < view.n_designs;
         d += static_cast<uint32_t>(gridDim.y)) {
        // Cooperative block-stride load of per-design model & VLM cache into shared memory
        if (threadIdx.x == 0U) {
            s_km = models[d];
            s_vlm.n_panels = caches[d].n_panels;
            s_vlm.cond_sym = caches[d].cond_sym;
            s_vlm.cond_anti = caches[d].cond_anti;
            s_vlm.env = caches[d].env;
            s_vlm.valid = caches[d].valid;
        }
        for (unsigned int p_u = threadIdx.x;
             p_u < static_cast<unsigned int>(milcy::kMaxHalfPanels);
             p_u += blockDim.x) {
            const int p_idx = static_cast<int>(p_u);
            s_vlm.panels[p_idx] = caches[d].panels[p_idx];
            for (int c = 0; c < 6; ++c) {
                s_vlm.K_gamma[p_idx][c] = caches[d].K_gamma[p_idx][c];
            }
        }
        __syncthreads();

        const std::size_t base =
            static_cast<std::size_t>(d) *
            static_cast<std::size_t>(view.trajs_per_design);

        for (uint32_t t = start_t; t < view.trajs_per_design; t += stride_t) {
            const std::size_t idx = base + static_cast<std::size_t>(t);
            const milcy::State6DOF<float> s0 = view.load_initial(idx);
            const milcy::TrajectoryResult<float> r1 =
                milcy::simulate_single_trajectory_6dof<float>(
                    s0, s_km, s_vlm, cfg.dt_s, cfg.max_steps, cfg.ground_z_m,
                    cfg.l4_energy_tol, cfg.quat_norm_tol, cfg.min_e0_j
                );
            view.store_result(idx, r1, 0U);
        }
        // Barrier required before next design iteration overwrites s_km / s_vlm
        __syncthreads();
    }
}

// Pass 2: stream-compacted dt/2 re-evaluation over flagged trajectory indices only.
__global__ void milcy_batch_6dof_pass2_dt2_f32_kernel(
    const milcy::KirchhoffModel<float>* __restrict__ models,
    const milcy::VLMDesignCache<float>* __restrict__ caches,
    const uint32_t* __restrict__ flagged_indices,
    uint32_t n_flagged,
    milcy::DesignMajorBatchSoAView<float> view,
    milcy::BatchSimConfig<float> cfg,
    float dt_half,
    int32_t max_steps_2
) {
    if (view.trajs_per_design == 0U) {
        return;
    }
    const std::size_t total = view.total_trajectories();
    const uint32_t start =
        static_cast<uint32_t>(blockIdx.x) * static_cast<uint32_t>(blockDim.x) +
        static_cast<uint32_t>(threadIdx.x);
    const uint32_t stride =
        static_cast<uint32_t>(gridDim.x) * static_cast<uint32_t>(blockDim.x);

    for (uint32_t k = start; k < n_flagged; k += stride) {
        const uint32_t idx_u32 = flagged_indices[k];
        const std::size_t idx = static_cast<std::size_t>(idx_u32);
        if (idx >= total) {
            continue;
        }
        const uint32_t d = idx_u32 / view.trajs_per_design;
        if (d >= view.n_designs) {
            continue;
        }
        const milcy::State6DOF<float> s0 = view.load_initial(idx);
        milcy::TrajectoryResult<float> r2 =
            milcy::simulate_single_trajectory_6dof<float>(
                s0, models[d], caches[d], dt_half, max_steps_2, cfg.ground_z_m,
                cfg.l4_energy_tol, cfg.quat_norm_tol, cfg.min_e0_j
            );
        if (r2.anomaly_flags != milcy::kAnomalyNone) {
            r2.anomaly_flags |= milcy::kAnomalyPass2Diverged;
        }
        view.store_result(idx, r2, 1U);
    }
}

}  // namespace

bool is_physics_tf32_override_disabled() noexcept {
    const char* val = std::getenv("NVIDIA_TF32_OVERRIDE");
    return val != nullptr && std::strcmp(val, "0") == 0;
}

CudaL1L2ProbeResult eval_l1_l2_cuda_f32(
    const milcy::KirchhoffModel<float>& model,
    const milcy::VLMDesignCache<float>& cache,
    const milcy::State6DOF<float>& s0,
    float dt_s
) {
    if (!is_physics_tf32_override_disabled()) {
        throw std::runtime_error(
            "TF32=off contract violated: set NVIDIA_TF32_OVERRIDE=0"
        );
    }

    int dev = 0;
    check_cuda(cudaGetDevice(&dev), "cudaGetDevice");
    cudaDeviceProp prop{};
    check_cuda(cudaGetDeviceProperties(&prop, dev), "cudaGetDeviceProperties");
    check_cuda(cudaGetLastError(), "pre-launch sticky CUDA error");

    DeviceBuffer<milcy::KirchhoffModel<float>> d_model(1U);
    DeviceBuffer<milcy::VLMDesignCache<float>> d_cache(1U);
    DeviceBuffer<milcy::State6DOF<float>> d_s0(1U);
    DeviceBuffer<milcy::Wrench6<float>> d_l1(1U);
    DeviceBuffer<milcy::State6DOF<float>> d_l2_state(1U);
    DeviceBuffer<milcy::StepDiagnostics<float>> d_l2_diag(1U);

    d_model.copy_from_host(&model, "H2D model");
    d_cache.copy_from_host(&cache, "H2D cache");
    d_s0.copy_from_host(&s0, "H2D s0");

    milcy_batch_6dof_l1_l2_probe_f32_kernel<<<1U, 1U>>>(
        d_model.ptr, d_cache.ptr, d_s0.ptr, dt_s,
        d_l1.ptr, d_l2_state.ptr, d_l2_diag.ptr
    );
    check_cuda(cudaGetLastError(), "milcy_batch_6dof_l1_l2_probe_f32_kernel launch");
    check_cuda(cudaDeviceSynchronize(), "cudaDeviceSynchronize L1/L2");

    CudaL1L2ProbeResult res{};
    res.device_major = prop.major;
    res.device_minor = prop.minor;
    res.tf32_override_off = 1U;
    d_l1.copy_to_host(&res.l1_wrench, "D2H l1");
    d_l2_state.copy_to_host(&res.l2_next_state, "D2H l2_state");
    d_l2_diag.copy_to_host(&res.l2_diag, "D2H l2_diag");
    return res;
}

CudaBatchTiming run_batch_cuda_f32(
    const milcy::KirchhoffModel<float>* h_models,
    const milcy::VLMDesignCache<float>* h_caches,
    milcy::DesignMajorBatchSoA<float>& batch,
    const milcy::BatchSimConfig<float>& cfg
) {
    if (!is_physics_tf32_override_disabled()) {
        throw std::runtime_error(
            "TF32=off contract violated: set NVIDIA_TF32_OVERRIDE=0"
        );
    }
    const std::size_t total = batch.total_trajectories();
    if (total > static_cast<std::size_t>(std::numeric_limits<uint32_t>::max())) {
        throw std::overflow_error(
            "run_batch_cuda_f32: total_trajectories exceeds uint32_t"
        );
    }
    if (cfg.max_steps > std::numeric_limits<int32_t>::max() / 2) {
        throw std::invalid_argument(
            "run_batch_cuda_f32: max_steps exceeds int32_t/2 for Pass-2 dt/2"
        );
    }
    if (total > 0 && (h_models == nullptr || h_caches == nullptr)) {
        throw std::invalid_argument("run_batch_cuda_f32: null models or caches");
    }

    int dev = 0;
    check_cuda(cudaGetDevice(&dev), "cudaGetDevice");
    cudaDeviceProp prop{};
    check_cuda(cudaGetDeviceProperties(&prop, dev), "cudaGetDeviceProperties");

    CudaBatchTiming timing{};
    timing.device_major = prop.major;
    timing.device_minor = prop.minor;
    timing.tf32_override_off = 1U;
    timing.summary.total_trajectories = static_cast<uint32_t>(total);

    if (total == 0) {
        return timing;
    }

    check_cuda(cudaGetLastError(), "pre-launch sticky CUDA error");
    const auto t_start = std::chrono::steady_clock::now();

    DeviceBuffer<milcy::KirchhoffModel<float>> d_models(batch.n_designs);
    DeviceBuffer<milcy::VLMDesignCache<float>> d_caches(batch.n_designs);
    d_models.copy_from_host(h_models, "H2D models");
    d_caches.copy_from_host(h_caches, "H2D caches");

    // Input SoA device buffers
    DeviceBuffer<float> d_in_px(total), d_in_py(total), d_in_pz(total);
    DeviceBuffer<float> d_in_vx(total), d_in_vy(total), d_in_vz(total);
    DeviceBuffer<float> d_in_qw(total), d_in_qx(total), d_in_qy(total), d_in_qz(total);
    DeviceBuffer<float> d_in_wx(total), d_in_wy(total), d_in_wz(total);

    d_in_px.copy_from_host(batch.in_p_x.data(), "H2D in_p_x");
    d_in_py.copy_from_host(batch.in_p_y.data(), "H2D in_p_y");
    d_in_pz.copy_from_host(batch.in_p_z.data(), "H2D in_p_z");
    d_in_vx.copy_from_host(batch.in_v_x.data(), "H2D in_v_x");
    d_in_vy.copy_from_host(batch.in_v_y.data(), "H2D in_v_y");
    d_in_vz.copy_from_host(batch.in_v_z.data(), "H2D in_v_z");
    d_in_qw.copy_from_host(batch.in_q_w.data(), "H2D in_q_w");
    d_in_qx.copy_from_host(batch.in_q_x.data(), "H2D in_q_x");
    d_in_qy.copy_from_host(batch.in_q_y.data(), "H2D in_q_y");
    d_in_qz.copy_from_host(batch.in_q_z.data(), "H2D in_q_z");
    d_in_wx.copy_from_host(batch.in_w_x.data(), "H2D in_w_x");
    d_in_wy.copy_from_host(batch.in_w_y.data(), "H2D in_w_y");
    d_in_wz.copy_from_host(batch.in_w_z.data(), "H2D in_w_z");

    // Output SoA device buffers
    DeviceBuffer<float> d_out_px(total), d_out_py(total), d_out_pz(total);
    DeviceBuffer<float> d_out_vx(total), d_out_vy(total), d_out_vz(total);
    DeviceBuffer<float> d_out_qw(total), d_out_qx(total), d_out_qy(total), d_out_qz(total);
    DeviceBuffer<float> d_out_wx(total), d_out_wy(total), d_out_wz(total);
    DeviceBuffer<float> d_out_t(total), d_out_de(total), d_out_qerr(total);
    DeviceBuffer<float> d_out_qmax(total), d_out_stall(total);
    DeviceBuffer<uint32_t> d_out_steps(total);
    DeviceBuffer<uint8_t> d_out_grounded(total), d_out_flags(total), d_out_pass2(total);

    milcy::DesignMajorBatchSoAView<float> d_view{};
    d_view.n_designs = batch.n_designs;
    d_view.trajs_per_design = batch.trajs_per_design;
    d_view.in_p_x = d_in_px.ptr;
    d_view.in_p_y = d_in_py.ptr;
    d_view.in_p_z = d_in_pz.ptr;
    d_view.in_v_x = d_in_vx.ptr;
    d_view.in_v_y = d_in_vy.ptr;
    d_view.in_v_z = d_in_vz.ptr;
    d_view.in_q_w = d_in_qw.ptr;
    d_view.in_q_x = d_in_qx.ptr;
    d_view.in_q_y = d_in_qy.ptr;
    d_view.in_q_z = d_in_qz.ptr;
    d_view.in_w_x = d_in_wx.ptr;
    d_view.in_w_y = d_in_wy.ptr;
    d_view.in_w_z = d_in_wz.ptr;

    d_view.out_p_x = d_out_px.ptr;
    d_view.out_p_y = d_out_py.ptr;
    d_view.out_p_z = d_out_pz.ptr;
    d_view.out_v_x = d_out_vx.ptr;
    d_view.out_v_y = d_out_vy.ptr;
    d_view.out_v_z = d_out_vz.ptr;
    d_view.out_q_w = d_out_qw.ptr;
    d_view.out_q_x = d_out_qx.ptr;
    d_view.out_q_y = d_out_qy.ptr;
    d_view.out_q_z = d_out_qz.ptr;
    d_view.out_w_x = d_out_wx.ptr;
    d_view.out_w_y = d_out_wy.ptr;
    d_view.out_w_z = d_out_wz.ptr;
    d_view.out_flight_time_s = d_out_t.ptr;
    d_view.out_max_delta_e_pos = d_out_de.ptr;
    d_view.out_max_quat_norm_err = d_out_qerr.ptr;
    d_view.out_q_max_pa = d_out_qmax.ptr;
    d_view.out_min_stall_margin_deg = d_out_stall.ptr;
    d_view.out_steps_taken = d_out_steps.ptr;
    d_view.out_grounded = d_out_grounded.ptr;
    d_view.out_anomaly_flags = d_out_flags.ptr;
    d_view.out_pass2_rerun = d_out_pass2.ptr;

    // Pass 1 launch: overflow-safe grid dimensions clamped to device limits
    constexpr std::size_t kThreads = 128U;
    const std::size_t needed_x =
        1U + (static_cast<std::size_t>(batch.trajs_per_design) - 1U) / kThreads;
    const unsigned int blocks_x = static_cast<unsigned int>(
        std::min<std::size_t>(needed_x, static_cast<std::size_t>(prop.maxGridSize[0]))
    );
    const unsigned int blocks_y = static_cast<unsigned int>(std::min<std::size_t>(
        static_cast<std::size_t>(batch.n_designs),
        static_cast<std::size_t>(prop.maxGridSize[1])
    ));
    const dim3 grid_p1(blocks_x, blocks_y, 1U);

    const auto t_p1_0 = std::chrono::steady_clock::now();
    milcy_batch_6dof_pass1_f32_kernel<<<grid_p1, static_cast<unsigned int>(kThreads)>>>(
        d_models.ptr, d_caches.ptr, d_view, cfg
    );
    check_cuda(cudaGetLastError(), "milcy_batch_6dof_pass1_f32_kernel launch");
    check_cuda(cudaDeviceSynchronize(), "cudaDeviceSynchronize Pass 1");
    const auto t_p1_1 = std::chrono::steady_clock::now();
    timing.pass1_wall_ms =
        std::chrono::duration<double, std::milli>(t_p1_1 - t_p1_0).count();

    // Compact Pass-1 flagged indices on host
    d_out_flags.copy_to_host(batch.out_anomaly_flags.data(), "D2H pass1 flags");
    std::vector<uint32_t> flagged;
    for (std::size_t i = 0; i < total; ++i) {
        if (batch.out_anomaly_flags[i] != milcy::kAnomalyNone) {
            flagged.push_back(static_cast<uint32_t>(i));
        }
    }
    timing.summary.pass1_flagged = static_cast<uint32_t>(flagged.size());

    // Pass 2 launch: only if flagged is non-empty
    if (!flagged.empty()) {
        DeviceBuffer<uint32_t> d_flagged(flagged.size());
        d_flagged.copy_from_host(flagged.data(), "H2D flagged");
        const float dt_half = cfg.dt_s * 0.5f;
        const int32_t max_steps_2 = cfg.max_steps * 2;
        const std::size_t needed_p2 = 1U + (flagged.size() - 1U) / kThreads;
        const unsigned int blocks_p2 = static_cast<unsigned int>(std::min<std::size_t>(
            needed_p2, static_cast<std::size_t>(prop.maxGridSize[0])
        ));
        const auto t_p2_0 = std::chrono::steady_clock::now();
        milcy_batch_6dof_pass2_dt2_f32_kernel<<<blocks_p2, static_cast<unsigned int>(kThreads)>>>(
            d_models.ptr, d_caches.ptr, d_flagged.ptr,
            static_cast<uint32_t>(flagged.size()), d_view, cfg, dt_half, max_steps_2
        );
        check_cuda(cudaGetLastError(), "milcy_batch_6dof_pass2_dt2_f32_kernel launch");
        check_cuda(cudaDeviceSynchronize(), "cudaDeviceSynchronize Pass 2");
        const auto t_p2_1 = std::chrono::steady_clock::now();
        timing.pass2_wall_ms =
            std::chrono::duration<double, std::milli>(t_p2_1 - t_p2_0).count();
    }

    // D2H all outputs
    d_out_px.copy_to_host(batch.out_p_x.data(), "D2H out_p_x");
    d_out_py.copy_to_host(batch.out_p_y.data(), "D2H out_p_y");
    d_out_pz.copy_to_host(batch.out_p_z.data(), "D2H out_p_z");
    d_out_vx.copy_to_host(batch.out_v_x.data(), "D2H out_v_x");
    d_out_vy.copy_to_host(batch.out_v_y.data(), "D2H out_v_y");
    d_out_vz.copy_to_host(batch.out_v_z.data(), "D2H out_v_z");
    d_out_qw.copy_to_host(batch.out_q_w.data(), "D2H out_q_w");
    d_out_qx.copy_to_host(batch.out_q_x.data(), "D2H out_q_x");
    d_out_qy.copy_to_host(batch.out_q_y.data(), "D2H out_q_y");
    d_out_qz.copy_to_host(batch.out_q_z.data(), "D2H out_q_z");
    d_out_wx.copy_to_host(batch.out_w_x.data(), "D2H out_w_x");
    d_out_wy.copy_to_host(batch.out_w_y.data(), "D2H out_w_y");
    d_out_wz.copy_to_host(batch.out_w_z.data(), "D2H out_w_z");
    d_out_t.copy_to_host(batch.out_flight_time_s.data(), "D2H out_flight_time_s");
    d_out_de.copy_to_host(batch.out_max_delta_e_pos.data(), "D2H out_max_delta_e_pos");
    d_out_qerr.copy_to_host(batch.out_max_quat_norm_err.data(), "D2H out_max_quat_norm_err");
    d_out_qmax.copy_to_host(batch.out_q_max_pa.data(), "D2H out_q_max_pa");
    d_out_stall.copy_to_host(batch.out_min_stall_margin_deg.data(), "D2H out_min_stall_margin_deg");
    d_out_steps.copy_to_host(batch.out_steps_taken.data(), "D2H out_steps_taken");
    d_out_grounded.copy_to_host(batch.out_grounded.data(), "D2H out_grounded");
    d_out_flags.copy_to_host(batch.out_anomaly_flags.data(), "D2H out_anomaly_flags");
    d_out_pass2.copy_to_host(batch.out_pass2_rerun.data(), "D2H out_pass2_rerun");

    for (std::size_t i = 0; i < total; ++i) {
        if (batch.out_pass2_rerun[i] != 0U) {
            ++timing.summary.pass2_rerun;
            if (batch.out_anomaly_flags[i] == milcy::kAnomalyNone) {
                ++timing.summary.pass2_recovered;
            }
        }
        if (batch.out_anomaly_flags[i] != milcy::kAnomalyNone) {
            ++timing.summary.final_anomalous;
        }
    }

    const auto t_end = std::chrono::steady_clock::now();
    timing.total_wall_ms =
        std::chrono::duration<double, std::milli>(t_end - t_start).count();
    return timing;
}

}  // namespace milcy::cuda
