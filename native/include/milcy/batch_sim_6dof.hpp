#pragma once

// Stage P0 design_major SoA 6DOF+VLM batch simulator with 2-pass dt/2
// stream-compacted anomaly re-evaluation (T-18, REQ-PHY-001 / REQ-PHY-002, T-10 sec 2.1-2.2).
//
// ABI & CUDA Contract:
// - Single <typename Real> source (CPU FP64 Gate A & CUDA FP32 Gate B).
// - Zero bare floating-point literals; zero implicit FP64 promotion.
// - uint8_t bitmasks/flags across host/device/Python ABI (no bool in structs).

#include <cstddef>
#include <cstdint>

#include "milcy/kirchhoff_6dof.hpp"
#include "milcy/math_ops.hpp"
#include "milcy/vlm_aero.hpp"

#if !defined(__CUDA_ARCH__)
#include <limits>
#include <stdexcept>
#include <vector>
#endif

namespace milcy {

// Anomaly bitmask values (uint8_t ABI).
constexpr uint8_t kAnomalyNone = 0x00U;
constexpr uint8_t kAnomalyNonFinite = 0x01U;
constexpr uint8_t kAnomalyRigidBodyInvalid = 0x02U;
constexpr uint8_t kAnomalyEnergyExcess = 0x04U;
constexpr uint8_t kAnomalyQuatDrift = 0x08U;
constexpr uint8_t kAnomalyPass2Diverged = 0x10U;

template <typename Real>
MILCY_HD inline constexpr Real default_l4_energy_tol() noexcept {
    if constexpr (sizeof(Real) <= 4) {
        return Real(1e-3);
    } else {
        return Real(1e-4);
    }
}

template <typename Real>
struct BatchSimConfig {
    Real dt_s{Real(0.005)};
    int32_t max_steps{1000};
    Real ground_z_m{Real(0)};
    Real l4_energy_tol{default_l4_energy_tol<Real>()};
    Real quat_norm_tol{Real(1e-6)};
    Real min_e0_j{Real(1e-6)};
};

template <typename Real>
struct TrajectoryResult {
    State6DOF<Real> final_state{};
    Real flight_time_s{Real(0)};
    Real max_delta_e_pos{Real(0)};
    Real max_quat_norm_err{Real(0)};
    Real q_max_pa{Real(0)};
    Real min_stall_margin_deg{Real(90)};
    uint32_t steps_taken{0};
    uint8_t grounded{0};
    uint8_t anomaly_flags{kAnomalyNone};
};

// Non-owning design_major SoA view: flat index = design_idx * trajs_per_design + traj_idx.
template <typename Real>
struct DesignMajorBatchSoAView {
    uint32_t n_designs{0};
    uint32_t trajs_per_design{0};

    // Input initial states (read-only)
    const Real* in_p_x{nullptr};
    const Real* in_p_y{nullptr};
    const Real* in_p_z{nullptr};
    const Real* in_v_x{nullptr};
    const Real* in_v_y{nullptr};
    const Real* in_v_z{nullptr};
    const Real* in_q_w{nullptr};
    const Real* in_q_x{nullptr};
    const Real* in_q_y{nullptr};
    const Real* in_q_z{nullptr};
    const Real* in_w_x{nullptr};
    const Real* in_w_y{nullptr};
    const Real* in_w_z{nullptr};

    // Output final states & telemetry
    Real* out_p_x{nullptr};
    Real* out_p_y{nullptr};
    Real* out_p_z{nullptr};
    Real* out_v_x{nullptr};
    Real* out_v_y{nullptr};
    Real* out_v_z{nullptr};
    Real* out_q_w{nullptr};
    Real* out_q_x{nullptr};
    Real* out_q_y{nullptr};
    Real* out_q_z{nullptr};
    Real* out_w_x{nullptr};
    Real* out_w_y{nullptr};
    Real* out_w_z{nullptr};

    Real* out_flight_time_s{nullptr};
    Real* out_max_delta_e_pos{nullptr};
    Real* out_max_quat_norm_err{nullptr};
    Real* out_q_max_pa{nullptr};
    Real* out_min_stall_margin_deg{nullptr};
    uint32_t* out_steps_taken{nullptr};
    uint8_t* out_grounded{nullptr};
    uint8_t* out_anomaly_flags{nullptr};
    uint8_t* out_pass2_rerun{nullptr};

    MILCY_HD inline std::size_t total_trajectories() const noexcept {
        return static_cast<std::size_t>(n_designs) *
               static_cast<std::size_t>(trajs_per_design);
    }

    MILCY_HD inline State6DOF<Real> load_initial(std::size_t idx) const noexcept {
        State6DOF<Real> s{};
        s.p_I = {in_p_x[idx], in_p_y[idx], in_p_z[idx]};
        s.v_b = {in_v_x[idx], in_v_y[idx], in_v_z[idx]};
        s.q_bi = {in_q_w[idx], in_q_x[idx], in_q_y[idx], in_q_z[idx]};
        s.omega_b = {in_w_x[idx], in_w_y[idx], in_w_z[idx]};
        return s;
    }

    MILCY_HD inline void store_result(std::size_t idx,
                                      const TrajectoryResult<Real>& r,
                                      uint8_t pass2_rerun_flag) const noexcept {
        out_p_x[idx] = r.final_state.p_I.x;
        out_p_y[idx] = r.final_state.p_I.y;
        out_p_z[idx] = r.final_state.p_I.z;
        out_v_x[idx] = r.final_state.v_b.x;
        out_v_y[idx] = r.final_state.v_b.y;
        out_v_z[idx] = r.final_state.v_b.z;
        out_q_w[idx] = r.final_state.q_bi.w;
        out_q_x[idx] = r.final_state.q_bi.x;
        out_q_y[idx] = r.final_state.q_bi.y;
        out_q_z[idx] = r.final_state.q_bi.z;
        out_w_x[idx] = r.final_state.omega_b.x;
        out_w_y[idx] = r.final_state.omega_b.y;
        out_w_z[idx] = r.final_state.omega_b.z;

        out_flight_time_s[idx] = r.flight_time_s;
        out_max_delta_e_pos[idx] = r.max_delta_e_pos;
        out_max_quat_norm_err[idx] = r.max_quat_norm_err;
        out_q_max_pa[idx] = r.q_max_pa;
        out_min_stall_margin_deg[idx] = r.min_stall_margin_deg;
        out_steps_taken[idx] = r.steps_taken;
        out_grounded[idx] = r.grounded;
        out_anomaly_flags[idx] = r.anomaly_flags;
        out_pass2_rerun[idx] = pass2_rerun_flag;
    }
};

// Simulates one fixed-step RK4 6DOF+VLM trajectory until ground crossing
// (p_I.z >= ground_z_m in NED) or max_steps, monitoring L4 energy excess
// and pre-renormalization quaternion drift.
template <typename Real>
MILCY_HD inline TrajectoryResult<Real> simulate_single_trajectory_6dof(
    const State6DOF<Real>& s0,
    const KirchhoffModel<Real>& km,
    const VLMDesignCache<Real>& vlm,
    Real dt_step,
    int32_t max_steps,
    Real ground_z_m,
    Real l4_energy_tol,
    Real quat_norm_tol,
    Real min_e0_j) noexcept {
    TrajectoryResult<Real> res{};
    res.final_state = s0;

    if (km.valid == 0 || vlm.valid == 0) {
        res.anomaly_flags |= kAnomalyRigidBodyInvalid;
        return res;
    }
    if (!m_isfinite(dt_step) || dt_step <= Real(0) || max_steps <= 0 ||
        !m_isfinite(ground_z_m) || !m_isfinite(l4_energy_tol) ||
        l4_energy_tol < Real(0) || !m_isfinite(quat_norm_tol) ||
        quat_norm_tol < Real(0) || !m_isfinite(min_e0_j) ||
        min_e0_j <= Real(0)) {
        res.anomaly_flags |= kAnomalyNonFinite;
        return res;
    }
    if (!is_finite_vec(s0.p_I) || !is_finite_vec(s0.v_b) ||
        !is_finite_vec(s0.omega_b) || !s0.q_bi.is_finite()) {
        res.anomaly_flags |= kAnomalyNonFinite;
        return res;
    }

    State6DOF<Real> s = s0;
    Real init_q_err = Real(0);
    if (!normalize_quat_checked(s.q_bi, init_q_err)) {
        res.anomaly_flags |= kAnomalyRigidBodyInvalid;
        return res;
    }

    const Real e0 = km.total_energy(s);
    if (!m_isfinite(e0)) {
        res.anomaly_flags |= kAnomalyNonFinite;
        return res;
    }
    const Real e0_scale = m_max(m_abs(e0), min_e0_j);

    // Already at or below ground at t = 0
    if (s.p_I.z >= ground_z_m) {
        res.final_state = s;
        res.flight_time_s = Real(0);
        res.grounded = 1;
        return res;
    }

    auto aero = [&vlm](const State6DOF<Real>& st) noexcept -> Wrench6<Real> {
        return eval_vlm_aero(st, vlm);
    };

    StepDiagnostics<Real> diag{};
    Real max_delta_e_pos = Real(0);
    uint32_t steps = 0;

    for (int32_t step = 0; step < max_steps; ++step) {
        const State6DOF<Real> s_prev = s;
        const State6DOF<Real> s_next = rk4_step_6dof(s_prev, dt_step, km, aero, diag);
        ++steps;

        if (diag.rigid_body_valid == 0) {
            res.anomaly_flags |= kAnomalyRigidBodyInvalid;
            s = s_prev;
            break;
        }
        if (!is_finite_vec(s_next.p_I) || !is_finite_vec(s_next.v_b) ||
            !is_finite_vec(s_next.omega_b) || !s_next.q_bi.is_finite()) {
            res.anomaly_flags |= kAnomalyNonFinite;
            s = s_prev;
            break;
        }

        const Real e_now = km.total_energy(s_next);
        if (!m_isfinite(e_now)) {
            res.anomaly_flags |= kAnomalyNonFinite;
            s = s_prev;
            break;
        }
        const Real delta_e_pos = (e_now - e0) / e0_scale;
        if (delta_e_pos > max_delta_e_pos) {
            max_delta_e_pos = delta_e_pos;
        }

        if (s_next.p_I.z >= ground_z_m) {
            const Real dz = s_next.p_I.z - s_prev.p_I.z;
            Real frac = Real(1);
            if (m_abs(dz) > Real(1e-12)) {
                frac = m_clamp((ground_z_m - s_prev.p_I.z) / dz, Real(0), Real(1));
            }
            // Full state interpolation at touchdown (linear p/v/omega + shortest-arc nlerp q)
            s.p_I = s_prev.p_I + (s_next.p_I - s_prev.p_I) * frac;
            s.v_b = s_prev.v_b + (s_next.v_b - s_prev.v_b) * frac;
            s.omega_b = s_prev.omega_b + (s_next.omega_b - s_prev.omega_b) * frac;
            const Real q_dot = s_prev.q_bi.w * s_next.q_bi.w +
                               s_prev.q_bi.x * s_next.q_bi.x +
                               s_prev.q_bi.y * s_next.q_bi.y +
                               s_prev.q_bi.z * s_next.q_bi.z;
            const Real q_sign = (q_dot < Real(0)) ? Real(-1) : Real(1);
            const Quat<Real> q_tgt{
                q_sign * s_next.q_bi.w,
                q_sign * s_next.q_bi.x,
                q_sign * s_next.q_bi.y,
                q_sign * s_next.q_bi.z,
            };
            s.q_bi = {
                s_prev.q_bi.w + (q_tgt.w - s_prev.q_bi.w) * frac,
                s_prev.q_bi.x + (q_tgt.x - s_prev.q_bi.x) * frac,
                s_prev.q_bi.y + (q_tgt.y - s_prev.q_bi.y) * frac,
                s_prev.q_bi.z + (q_tgt.z - s_prev.q_bi.z) * frac,
            };
            Real q_interp_err = Real(0);
            if (!normalize_quat_checked(s.q_bi, q_interp_err)) {
                res.anomaly_flags |= kAnomalyRigidBodyInvalid;
            }
            res.flight_time_s = (Real(step) + frac) * dt_step;
            res.grounded = 1;
            break;
        }

        s = s_next;
        res.flight_time_s = Real(steps) * dt_step;
    }

    if (max_delta_e_pos > l4_energy_tol) {
        res.anomaly_flags |= kAnomalyEnergyExcess;
    }
    if (diag.max_quat_norm_err > quat_norm_tol) {
        res.anomaly_flags |= kAnomalyQuatDrift;
    }

    res.final_state = s;
    res.max_delta_e_pos = max_delta_e_pos;
    res.max_quat_norm_err = diag.max_quat_norm_err;
    res.q_max_pa = diag.q_max_pa;
    res.min_stall_margin_deg = diag.min_stall_margin_deg;
    res.steps_taken = steps;
    return res;
}

#if !defined(__CUDA_ARCH__)

// Owning host-side design_major SoA container for CPU and CUDA marshaling.
template <typename Real>
struct DesignMajorBatchSoA {
    uint32_t n_designs{0};
    uint32_t trajs_per_design{0};

    std::vector<Real> in_p_x, in_p_y, in_p_z;
    std::vector<Real> in_v_x, in_v_y, in_v_z;
    std::vector<Real> in_q_w, in_q_x, in_q_y, in_q_z;
    std::vector<Real> in_w_x, in_w_y, in_w_z;

    std::vector<Real> out_p_x, out_p_y, out_p_z;
    std::vector<Real> out_v_x, out_v_y, out_v_z;
    std::vector<Real> out_q_w, out_q_x, out_q_y, out_q_z;
    std::vector<Real> out_w_x, out_w_y, out_w_z;

    std::vector<Real> out_flight_time_s;
    std::vector<Real> out_max_delta_e_pos;
    std::vector<Real> out_max_quat_norm_err;
    std::vector<Real> out_q_max_pa;
    std::vector<Real> out_min_stall_margin_deg;
    std::vector<uint32_t> out_steps_taken;
    std::vector<uint8_t> out_grounded;
    std::vector<uint8_t> out_anomaly_flags;
    std::vector<uint8_t> out_pass2_rerun;

    void resize(uint32_t designs, uint32_t per_design) {
        if (designs != 0U &&
            static_cast<std::size_t>(per_design) >
                std::numeric_limits<uint32_t>::max() /
                    static_cast<std::size_t>(designs)) {
            throw std::overflow_error(
                "DesignMajorBatchSoA::resize: n_designs * trajs_per_design exceeds uint32_t"
            );
        }
        n_designs = designs;
        trajs_per_design = per_design;
        const std::size_t n =
            static_cast<std::size_t>(designs) * static_cast<std::size_t>(per_design);

        in_p_x.assign(n, Real(0));
        in_p_y.assign(n, Real(0));
        in_p_z.assign(n, Real(0));
        in_v_x.assign(n, Real(0));
        in_v_y.assign(n, Real(0));
        in_v_z.assign(n, Real(0));
        in_q_w.assign(n, Real(1));
        in_q_x.assign(n, Real(0));
        in_q_y.assign(n, Real(0));
        in_q_z.assign(n, Real(0));
        in_w_x.assign(n, Real(0));
        in_w_y.assign(n, Real(0));
        in_w_z.assign(n, Real(0));

        out_p_x.assign(n, Real(0));
        out_p_y.assign(n, Real(0));
        out_p_z.assign(n, Real(0));
        out_v_x.assign(n, Real(0));
        out_v_y.assign(n, Real(0));
        out_v_z.assign(n, Real(0));
        out_q_w.assign(n, Real(1));
        out_q_x.assign(n, Real(0));
        out_q_y.assign(n, Real(0));
        out_q_z.assign(n, Real(0));
        out_w_x.assign(n, Real(0));
        out_w_y.assign(n, Real(0));
        out_w_z.assign(n, Real(0));

        out_flight_time_s.assign(n, Real(0));
        out_max_delta_e_pos.assign(n, Real(0));
        out_max_quat_norm_err.assign(n, Real(0));
        out_q_max_pa.assign(n, Real(0));
        out_min_stall_margin_deg.assign(n, Real(90));
        out_steps_taken.assign(n, 0U);
        out_grounded.assign(n, 0U);
        out_anomaly_flags.assign(n, kAnomalyNone);
        out_pass2_rerun.assign(n, 0U);
    }

    std::size_t total_trajectories() const noexcept {
        return static_cast<std::size_t>(n_designs) *
               static_cast<std::size_t>(trajs_per_design);
    }

    void set_initial(uint32_t design_idx,
                     uint32_t traj_idx,
                     const State6DOF<Real>& s) {
        if (design_idx >= n_designs || traj_idx >= trajs_per_design) {
            throw std::out_of_range("DesignMajorBatchSoA::set_initial out of range");
        }
        const std::size_t idx =
            static_cast<std::size_t>(design_idx) *
                static_cast<std::size_t>(trajs_per_design) +
            static_cast<std::size_t>(traj_idx);
        in_p_x[idx] = s.p_I.x;
        in_p_y[idx] = s.p_I.y;
        in_p_z[idx] = s.p_I.z;
        in_v_x[idx] = s.v_b.x;
        in_v_y[idx] = s.v_b.y;
        in_v_z[idx] = s.v_b.z;
        in_q_w[idx] = s.q_bi.w;
        in_q_x[idx] = s.q_bi.x;
        in_q_y[idx] = s.q_bi.y;
        in_q_z[idx] = s.q_bi.z;
        in_w_x[idx] = s.omega_b.x;
        in_w_y[idx] = s.omega_b.y;
        in_w_z[idx] = s.omega_b.z;
    }

    DesignMajorBatchSoAView<Real> view() noexcept {
        DesignMajorBatchSoAView<Real> v{};
        v.n_designs = n_designs;
        v.trajs_per_design = trajs_per_design;
        v.in_p_x = in_p_x.data();
        v.in_p_y = in_p_y.data();
        v.in_p_z = in_p_z.data();
        v.in_v_x = in_v_x.data();
        v.in_v_y = in_v_y.data();
        v.in_v_z = in_v_z.data();
        v.in_q_w = in_q_w.data();
        v.in_q_x = in_q_x.data();
        v.in_q_y = in_q_y.data();
        v.in_q_z = in_q_z.data();
        v.in_w_x = in_w_x.data();
        v.in_w_y = in_w_y.data();
        v.in_w_z = in_w_z.data();

        v.out_p_x = out_p_x.data();
        v.out_p_y = out_p_y.data();
        v.out_p_z = out_p_z.data();
        v.out_v_x = out_v_x.data();
        v.out_v_y = out_v_y.data();
        v.out_v_z = out_v_z.data();
        v.out_q_w = out_q_w.data();
        v.out_q_x = out_q_x.data();
        v.out_q_y = out_q_y.data();
        v.out_q_z = out_q_z.data();
        v.out_w_x = out_w_x.data();
        v.out_w_y = out_w_y.data();
        v.out_w_z = out_w_z.data();

        v.out_flight_time_s = out_flight_time_s.data();
        v.out_max_delta_e_pos = out_max_delta_e_pos.data();
        v.out_max_quat_norm_err = out_max_quat_norm_err.data();
        v.out_q_max_pa = out_q_max_pa.data();
        v.out_min_stall_margin_deg = out_min_stall_margin_deg.data();
        v.out_steps_taken = out_steps_taken.data();
        v.out_grounded = out_grounded.data();
        v.out_anomaly_flags = out_anomaly_flags.data();
        v.out_pass2_rerun = out_pass2_rerun.data();
        return v;
    }
};

struct BatchRunSummary {
    uint32_t total_trajectories{0};
    uint32_t pass1_flagged{0};
    uint32_t pass2_rerun{0};
    uint32_t pass2_recovered{0};
    uint32_t final_anomalous{0};
};

// CPU 2-pass batch executor (Pass 1 at dt_s, stream-compacted Pass 2 at dt_s/2).
template <typename Real>
inline BatchRunSummary run_batch_cpu(
    const KirchhoffModel<Real>* models,
    const VLMDesignCache<Real>* caches,
    DesignMajorBatchSoA<Real>& batch,
    const BatchSimConfig<Real>& cfg) {
    BatchRunSummary summary{};
    const std::size_t total = batch.total_trajectories();
    if (total > static_cast<std::size_t>(std::numeric_limits<uint32_t>::max())) {
        throw std::overflow_error("run_batch_cpu: total_trajectories exceeds uint32_t");
    }
    if (cfg.max_steps > std::numeric_limits<int32_t>::max() / 2) {
        throw std::invalid_argument("run_batch_cpu: max_steps exceeds int32_t/2 for Pass-2 dt/2");
    }
    summary.total_trajectories = static_cast<uint32_t>(total);
    if (total == 0) {
        return summary;
    }
    if (models == nullptr || caches == nullptr) {
        throw std::invalid_argument("run_batch_cpu: null models or caches");
    }

    DesignMajorBatchSoAView<Real> v = batch.view();
    std::vector<uint32_t> flagged_indices;
    flagged_indices.reserve(64U);

    // Pass 1: design_major order, zero inline retries
    for (uint32_t d = 0; d < batch.n_designs; ++d) {
        const KirchhoffModel<Real>& km = models[d];
        const VLMDesignCache<Real>& vlm = caches[d];
        const std::size_t base =
            static_cast<std::size_t>(d) *
            static_cast<std::size_t>(batch.trajs_per_design);
        for (uint32_t t = 0; t < batch.trajs_per_design; ++t) {
            const std::size_t idx = base + static_cast<std::size_t>(t);
            const State6DOF<Real> s0 = v.load_initial(idx);
            const TrajectoryResult<Real> r1 = simulate_single_trajectory_6dof(
                s0, km, vlm, cfg.dt_s, cfg.max_steps, cfg.ground_z_m,
                cfg.l4_energy_tol, cfg.quat_norm_tol, cfg.min_e0_j);
            v.store_result(idx, r1, 0U);
            if (r1.anomaly_flags != kAnomalyNone) {
                ++summary.pass1_flagged;
                flagged_indices.push_back(static_cast<uint32_t>(idx));
            }
        }
    }

    // Pass 2: stream-compacted dt/2 re-evaluation of flagged trajectories only
    const Real dt_half = cfg.dt_s * Real(0.5);
    const int32_t max_steps_2 = cfg.max_steps * 2;

    for (uint32_t idx_u32 : flagged_indices) {
        const std::size_t idx = static_cast<std::size_t>(idx_u32);
        const uint32_t d = idx_u32 / batch.trajs_per_design;
        const State6DOF<Real> s0 = v.load_initial(idx);
        TrajectoryResult<Real> r2 = simulate_single_trajectory_6dof(
            s0, models[d], caches[d], dt_half, max_steps_2, cfg.ground_z_m,
            cfg.l4_energy_tol, cfg.quat_norm_tol, cfg.min_e0_j);
        ++summary.pass2_rerun;
        if (r2.anomaly_flags != kAnomalyNone) {
            r2.anomaly_flags |= kAnomalyPass2Diverged;
            ++summary.final_anomalous;
        } else {
            ++summary.pass2_recovered;
        }
        v.store_result(idx, r2, 1U);
    }

    return summary;
}

#endif  // !defined(__CUDA_ARCH__)

}  // namespace milcy
