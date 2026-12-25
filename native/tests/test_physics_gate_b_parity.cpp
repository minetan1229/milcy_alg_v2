// Gate A (CPU FP64) vs Gate B (FP32 / CUDA SM89 FP32) L1-L4 parity &
// 2-pass dt/2 stream-compacted anomaly test executable (T-18, REQ-PHY-001 / REQ-PHY-002).

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

#include "milcy/batch_sim_6dof.hpp"
#include "milcy/kirchhoff_6dof.hpp"
#include "milcy/math_ops.hpp"
#include "milcy/vlm_aero.hpp"

#if defined(MILCY_CUDA_ENABLED)
#include "physics_batch_kernel.cuh"
#endif

using namespace milcy;

namespace {

template <typename Real>
int build_reference_half_wing(HalfWingPanel<Real>* out_panels,
                              int n_chord,
                              int n_span,
                              Real b_half_m,
                              Real c_root_m,
                              Real c_tip_m,
                              Real x_le_root_m,
                              Real x_le_tip_m,
                              Real dihedral_deg) noexcept {
    const Real dih_rad = dihedral_deg * m_pi<Real>() / Real(180);
    const Real cd = m_cos(dih_rad);
    const Real sd = m_sin(dih_rad);
    const Vec3<Real> n_hat{Real(0), -sd, -cd};

    int idx = 0;
    for (int js = 0; js < n_span; ++js) {
        const Real eta0 = Real(js) / Real(n_span);
        const Real eta1 = Real(js + 1) / Real(n_span);
        const Real eta_m = Real(0.5) * (eta0 + eta1);

        const Real y0 = eta0 * b_half_m * cd;
        const Real y1 = eta1 * b_half_m * cd;
        const Real z0 = -eta0 * b_half_m * sd;
        const Real z1 = -eta1 * b_half_m * sd;

        const Real x_le0 = x_le_root_m + eta0 * (x_le_tip_m - x_le_root_m);
        const Real x_le1 = x_le_root_m + eta1 * (x_le_tip_m - x_le_root_m);
        const Real c0 = c_root_m + eta0 * (c_tip_m - c_root_m);
        const Real c1 = c_root_m + eta1 * (c_tip_m - c_root_m);
        const Real c_m = c_root_m + eta_m * (c_tip_m - c_root_m);
        const Real x_le_m = x_le_root_m + eta_m * (x_le_tip_m - x_le_root_m);

        for (int ic = 0; ic < n_chord; ++ic) {
            const Real xi_b = (Real(ic) + Real(0.25)) / Real(n_chord);
            const Real xi_c = (Real(ic) + Real(0.75)) / Real(n_chord);

            HalfWingPanel<Real> p{};
            p.a = {x_le0 - xi_b * c0, y0, z0};
            p.b = {x_le1 - xi_b * c1, y1, z1};
            p.cp = {
                x_le_m - xi_c * c_m,
                Real(0.5) * (y0 + y1),
                Real(0.5) * (z0 + z1),
            };
            p.n = n_hat;
            p.chord_m = c_m / Real(n_chord);
            p.area_m2 = (b_half_m / Real(n_span)) * p.chord_m;
            out_panels[idx++] = p;
        }
    }
    return idx;
}

template <typename Real>
bool build_glider_variant(int variant,
                          KirchhoffModel<Real>& km,
                          VLMDesignCache<Real>& vlm) noexcept {
    RigidBodyParams<Real> rb{};
    rb.mass_kg = (variant == 0) ? Real(4.9896e-3) : Real(5.2500e-3);
    rb.I_xx = (variant == 0) ? Real(1.10e-5) : Real(1.25e-5);
    rb.I_yy = (variant == 0) ? Real(2.60e-5) : Real(2.80e-5);
    rb.I_zz = (variant == 0) ? Real(3.40e-5) : Real(3.65e-5);
    rb.I_xz = Real(1.20e-6);
    rb.g_mps2 = Real(9.80665);
    rb.M_added.set_zero();
    rb.M_added.m[0][0] = Real(2.0e-5);
    rb.M_added.m[1][1] = Real(8.0e-5);
    rb.M_added.m[2][2] = Real(2.5e-4);
    rb.M_added.m[3][3] = Real(2.0e-7);
    rb.M_added.m[4][4] = Real(3.0e-7);
    rb.M_added.m[5][5] = Real(1.0e-7);
    if (!km.init(rb)) {
        return false;
    }

    HalfWingPanel<Real> panels[kMaxHalfPanels]{};
    const Real b_half = (variant == 0) ? Real(0.085) : Real(0.092);
    const Real dih_deg = (variant == 0) ? Real(8.0) : Real(11.0);
    const int n = build_reference_half_wing<Real>(
        panels, 2, 8, b_half, Real(0.140), Real(0.070), Real(0.025),
        Real(-0.015), dih_deg);

    AeroEnvParams<Real> env{};
    env.rho_kgm3 = Real(1.225);
    env.nu_m2ps = Real(1.5e-5);
    env.core_eps_m = Real(2.0e-3);
    env.s_ref_m2 = b_half * Real(0.105) * Real(2.0);
    env.c_ref_m = Real(0.108);
    env.b_ref_m = b_half * Real(2.0);
    env.cd0_base = Real(0.018);
    env.cd_sep_max = Real(1.15);
    env.stall_start_deg = Real(16.0);
    env.stall_end_deg = Real(28.0);
    env.cm0_trim = (variant == 0) ? Real(0.022) : Real(0.026);
    return vlm.build(n, panels, env);
}

// Compute max |A * K_gamma - B| residual across all 6 DOF basis columns.
template <typename Real>
double compute_aic_residual(const VLMDesignCache<Real>& vlm) noexcept {
    const int n = vlm.n_panels;
    double max_res = 0.0;
    for (int i = 0; i < n; ++i) {
        const Vec3<Real>& x = vlm.panels[i].cp;
        const Vec3<Real>& ni = vlm.panels[i].n;
        double lhs[6]{0.0, 0.0, 0.0, 0.0, 0.0, 0.0};
        for (int j = 0; j < n; ++j) {
            const Vec3<Real> vr = horseshoe_induced_vel(
                x, vlm.panels[j].a, vlm.panels[j].b, vlm.env.core_eps_m);
            const Vec3<Real> a_l = mirror_y(vlm.panels[j].b);
            const Vec3<Real> b_l = mirror_y(vlm.panels[j].a);
            const Vec3<Real> vl =
                horseshoe_induced_vel(x, a_l, b_l, vlm.env.core_eps_m);
            const double a_sym = static_cast<double>(dot(vr + vl, ni));
            const double a_anti = static_cast<double>(dot(vr - vl, ni));
            lhs[0] += a_sym * static_cast<double>(vlm.K_gamma[j][0]);
            lhs[1] += a_anti * static_cast<double>(vlm.K_gamma[j][1]);
            lhs[2] += a_sym * static_cast<double>(vlm.K_gamma[j][2]);
            lhs[3] += a_anti * static_cast<double>(vlm.K_gamma[j][3]);
            lhs[4] += a_sym * static_cast<double>(vlm.K_gamma[j][4]);
            lhs[5] += a_anti * static_cast<double>(vlm.K_gamma[j][5]);
        }
        const Vec3<Real>& r = vlm.panels[i].cp;
        const double rhs[6]{
            static_cast<double>(ni.x),
            static_cast<double>(ni.y),
            static_cast<double>(ni.z),
            static_cast<double>(dot(cross(Vec3<Real>{Real(1), Real(0), Real(0)}, r), ni)),
            static_cast<double>(dot(cross(Vec3<Real>{Real(0), Real(1), Real(0)}, r), ni)),
            static_cast<double>(dot(cross(Vec3<Real>{Real(0), Real(0), Real(1)}, r), ni)),
        };
        for (int c = 0; c < 6; ++c) {
            const double err = std::fabs(lhs[c] - rhs[c]);
            if (err > max_res) {
                max_res = err;
            }
        }
    }
    return max_res;
}

bool within_tol(double a, double b, double rtol, double atol, double& norm_ratio_out) {
    const double diff = std::fabs(a - b);
    const double bound = atol + rtol * std::fmax(std::fabs(a), std::fabs(b));
    norm_ratio_out = (bound > 0.0) ? (diff / bound) : (diff > 0.0 ? 1e30 : 0.0);
    return diff <= bound;
}

struct ParityReport {
    std::string backend{"cpu_fp32"};
    int device_major{0};
    int device_minor{0};
    bool tf32_override_off{true};

    // L1
    bool l1_passed{false};
    double l1_aic_res_fp64{0.0};
    double l1_aic_res_fp32{0.0};
    double l1_max_bound_ratio{0.0};

    // L2
    bool l2_passed{false};
    double l2_max_bound_ratio{0.0};
    double l2_fp32_quat_norm_err{0.0};

    // L3
    bool l3_passed{false};
    uint32_t l3_n_trajectories{0};
    double l3_min_flight_time_s{0.0};
    double l3_max_flight_time_s{0.0};
    double l3_max_time_bound_ratio{0.0};
    double l3_max_pos_abs_err_m{0.0};
    double l3_max_quat_norm_err{0.0};

    // L4
    bool l4_passed{false};
    double l4_fp64_max_delta_e_pos{0.0};
    double l4_fp32_max_delta_e_pos{0.0};
    uint32_t l4_compaction_flagged{0};
    uint32_t l4_compaction_rerun{0};
    uint32_t l4_compaction_recovered{0};
    uint32_t l4_compaction_final_anomalous{0};

    bool all_passed() const noexcept {
        return l1_passed && l2_passed && l3_passed && l4_passed;
    }
};

ParityReport run_parity_suite(bool use_cuda) {
    ParityReport rep{};

    KirchhoffModel<double> km_d[2]{};
    VLMDesignCache<double> vlm_d[2]{};
    KirchhoffModel<float> km_f[2]{};
    VLMDesignCache<float> vlm_f[2]{};
    for (int d = 0; d < 2; ++d) {
        if (!build_glider_variant<double>(d, km_d[d], vlm_d[d]) ||
            !build_glider_variant<float>(d, km_f[d], vlm_f[d])) {
            throw std::runtime_error("Failed to build reference glider models");
        }
    }

    // -----------------------------------------------------------------------
    // L1 + L2: Single RHS + AIC residual (both variants) + 1-step RK4 (dt=0.005s)
    // -----------------------------------------------------------------------
    rep.l1_aic_res_fp64 =
        std::fmax(compute_aic_residual<double>(vlm_d[0]),
                  compute_aic_residual<double>(vlm_d[1]));
    rep.l1_aic_res_fp32 =
        std::fmax(compute_aic_residual<float>(vlm_f[0]),
                  compute_aic_residual<float>(vlm_f[1]));

    State6DOF<double> s0_d{};
    s0_d.p_I = {0.0, 0.0, -3.0};
    s0_d.v_b = {4.8, 0.15, 0.42};
    s0_d.q_bi = Quat<double>::from_euler_zyx(0.06, -0.05, 0.03);
    s0_d.omega_b = {0.25, -0.18, 0.12};

    State6DOF<float> s0_f{};
    s0_f.p_I = {0.0f, 0.0f, -3.0f};
    s0_f.v_b = {4.8f, 0.15f, 0.42f};
    s0_f.q_bi = Quat<float>::from_euler_zyx(0.06f, -0.05f, 0.03f);
    s0_f.omega_b = {0.25f, -0.18f, 0.12f};

    const Wrench6<double> w_l1_d = eval_vlm_aero(s0_d, vlm_d[0]);
    StepDiagnostics<double> diag_l2_d{};
    const State6DOF<double> s1_d = rk4_step_6dof(
        s0_d, 0.005, km_d[0],
        [&](const State6DOF<double>& s) { return eval_vlm_aero(s, vlm_d[0]); },
        diag_l2_d);

    Wrench6<float> w_l1_f{};
    State6DOF<float> s1_f{};
    StepDiagnostics<float> diag_l2_f{};

    if (use_cuda) {
#if defined(MILCY_CUDA_ENABLED)
        rep.backend = "cuda_sm89_fp32";
        const milcy::cuda::CudaL1L2ProbeResult probe =
            milcy::cuda::eval_l1_l2_cuda_f32(km_f[0], vlm_f[0], s0_f, 0.005f);
        w_l1_f = probe.l1_wrench;
        s1_f = probe.l2_next_state;
        diag_l2_f = probe.l2_diag;
        rep.device_major = probe.device_major;
        rep.device_minor = probe.device_minor;
        rep.tf32_override_off = (probe.tf32_override_off != 0U);
#else
        throw std::runtime_error("Binary built without MILCY_CUDA_ENABLED");
#endif
    } else {
        w_l1_f = eval_vlm_aero(s0_f, vlm_f[0]);
        s1_f = rk4_step_6dof(
            s0_f, 0.005f, km_f[0],
            [&](const State6DOF<float>& s) { return eval_vlm_aero(s, vlm_f[0]); },
            diag_l2_f);
    }

    // L1 tolerance check: rtol <= 1e-4, atol <= 1e-6
    constexpr double kL1Rtol = 1e-4;
    constexpr double kL1Atol = 1e-6;
    bool l1_ok = (rep.l1_aic_res_fp64 <= 1e-12) && (rep.l1_aic_res_fp32 <= 1e-5);
    auto check_l1 = [&](double a, double b) {
        double ratio = 0.0;
        if (!within_tol(a, b, kL1Rtol, kL1Atol, ratio)) {
            l1_ok = false;
        }
        if (ratio > rep.l1_max_bound_ratio) {
            rep.l1_max_bound_ratio = ratio;
        }
    };
    check_l1(w_l1_d.force_b.x, static_cast<double>(w_l1_f.force_b.x));
    check_l1(w_l1_d.force_b.y, static_cast<double>(w_l1_f.force_b.y));
    check_l1(w_l1_d.force_b.z, static_cast<double>(w_l1_f.force_b.z));
    check_l1(w_l1_d.moment_b.x, static_cast<double>(w_l1_f.moment_b.x));
    check_l1(w_l1_d.moment_b.y, static_cast<double>(w_l1_f.moment_b.y));
    check_l1(w_l1_d.moment_b.z, static_cast<double>(w_l1_f.moment_b.z));
    check_l1(w_l1_d.q_dyn_pa, static_cast<double>(w_l1_f.q_dyn_pa));
    check_l1(w_l1_d.stall_margin_deg, static_cast<double>(w_l1_f.stall_margin_deg));
    // Dimensionless aero coefficients (body-normal CN, drag CD, pitch Cm)
    const double q_s_d = w_l1_d.q_dyn_pa * vlm_d[0].env.s_ref_m2;
    const double q_s_f = static_cast<double>(w_l1_f.q_dyn_pa) *
                         static_cast<double>(vlm_f[0].env.s_ref_m2);
    check_l1(-w_l1_d.force_b.z / q_s_d, -static_cast<double>(w_l1_f.force_b.z) / q_s_f);
    check_l1(norm(w_l1_d.drag_b) / q_s_d,
             static_cast<double>(norm(w_l1_f.drag_b)) / q_s_f);
    check_l1(w_l1_d.moment_b.y / (q_s_d * vlm_d[0].env.c_ref_m),
             static_cast<double>(w_l1_f.moment_b.y) /
                 (q_s_f * static_cast<double>(vlm_f[0].env.c_ref_m)));
    rep.l1_passed = l1_ok;

    // L2 tolerance check: rtol <= 1e-4, atol <= 1e-6, |‖q‖ - 1| <= 1e-6
    constexpr double kL2Rtol = 1e-4;
    constexpr double kL2Atol = 1e-6;
    bool l2_ok = (diag_l2_d.rigid_body_valid == 1U) &&
                 (diag_l2_f.rigid_body_valid == 1U) &&
                 (diag_l2_d.max_quat_norm_err <= 1e-6);
    auto check_l2 = [&](double a, double b) {
        double ratio = 0.0;
        if (!within_tol(a, b, kL2Rtol, kL2Atol, ratio)) {
            l2_ok = false;
        }
        if (ratio > rep.l2_max_bound_ratio) {
            rep.l2_max_bound_ratio = ratio;
        }
    };
    check_l2(s1_d.p_I.x, static_cast<double>(s1_f.p_I.x));
    check_l2(s1_d.p_I.y, static_cast<double>(s1_f.p_I.y));
    check_l2(s1_d.p_I.z, static_cast<double>(s1_f.p_I.z));
    check_l2(s1_d.v_b.x, static_cast<double>(s1_f.v_b.x));
    check_l2(s1_d.v_b.y, static_cast<double>(s1_f.v_b.y));
    check_l2(s1_d.v_b.z, static_cast<double>(s1_f.v_b.z));
    check_l2(s1_d.omega_b.x, static_cast<double>(s1_f.omega_b.x));
    check_l2(s1_d.omega_b.y, static_cast<double>(s1_f.omega_b.y));
    check_l2(s1_d.omega_b.z, static_cast<double>(s1_f.omega_b.z));
    // Canonicalize quaternion double-cover (q == -q) before component comparison
    const double q_dot_l2 = s1_d.q_bi.w * static_cast<double>(s1_f.q_bi.w) +
                            s1_d.q_bi.x * static_cast<double>(s1_f.q_bi.x) +
                            s1_d.q_bi.y * static_cast<double>(s1_f.q_bi.y) +
                            s1_d.q_bi.z * static_cast<double>(s1_f.q_bi.z);
    const double q_sign_l2 = (q_dot_l2 < 0.0) ? -1.0 : 1.0;
    check_l2(s1_d.q_bi.w, q_sign_l2 * static_cast<double>(s1_f.q_bi.w));
    check_l2(s1_d.q_bi.x, q_sign_l2 * static_cast<double>(s1_f.q_bi.x));
    check_l2(s1_d.q_bi.y, q_sign_l2 * static_cast<double>(s1_f.q_bi.y));
    check_l2(s1_d.q_bi.z, q_sign_l2 * static_cast<double>(s1_f.q_bi.z));
    rep.l2_fp32_quat_norm_err = static_cast<double>(diag_l2_f.max_quat_norm_err);
    if (rep.l2_fp32_quat_norm_err > 1e-6) {
        l2_ok = false;
    }
    rep.l2_passed = l2_ok;

    // -----------------------------------------------------------------------
    // L3: Multi-step glide batch (T = 2..5 s, dt = 0.005 s, design_major SoA)
    // -----------------------------------------------------------------------
    constexpr uint32_t kDesigns = 2U;
    constexpr uint32_t kTrajsPerDesign = 16U;
    DesignMajorBatchSoA<double> batch_d{};
    DesignMajorBatchSoA<float> batch_f{};
    batch_d.resize(kDesigns, kTrajsPerDesign);
    batch_f.resize(kDesigns, kTrajsPerDesign);

    for (uint32_t d = 0; d < kDesigns; ++d) {
        for (uint32_t t = 0; t < kTrajsPerDesign; ++t) {
            const double frac = static_cast<double>(t) / static_cast<double>(kTrajsPerDesign - 1U);
            const double h_m = 2.6 + 1.0 * frac;
            const double speed = 4.2 + 0.8 * ((t % 4U) / 3.0);
            const double pitch_deg = -4.0 + 6.0 * (((t / 4U) % 4U) / 3.0);
            const double roll_deg = -3.0 + 6.0 * (static_cast<double>(t % 3U) / 2.0);
            const double alpha_deg = 4.5 + 1.5 * static_cast<double>(t % 2U);

            const double alpha_rad = alpha_deg * m_pi<double>() / 180.0;
            const double pitch_rad = pitch_deg * m_pi<double>() / 180.0;
            const double roll_rad = roll_deg * m_pi<double>() / 180.0;

            State6DOF<double> sd{};
            sd.p_I = {0.0, 0.0, -h_m};
            sd.v_b = {speed * m_cos(alpha_rad), 0.04 * (static_cast<double>(t % 3U) - 1.0),
                      speed * m_sin(alpha_rad)};
            sd.q_bi = Quat<double>::from_euler_zyx(roll_rad, pitch_rad, 0.0);
            sd.omega_b = {0.0, 0.0, 0.0};
            batch_d.set_initial(d, t, sd);

            State6DOF<float> sf{};
            sf.p_I = {static_cast<float>(sd.p_I.x), static_cast<float>(sd.p_I.y),
                      static_cast<float>(sd.p_I.z)};
            sf.v_b = {static_cast<float>(sd.v_b.x), static_cast<float>(sd.v_b.y),
                      static_cast<float>(sd.v_b.z)};
            sf.q_bi = {static_cast<float>(sd.q_bi.w), static_cast<float>(sd.q_bi.x),
                       static_cast<float>(sd.q_bi.y), static_cast<float>(sd.q_bi.z)};
            sf.omega_b = {0.0f, 0.0f, 0.0f};
            batch_f.set_initial(d, t, sf);
        }
    }

    BatchSimConfig<double> cfg_d{};
    cfg_d.dt_s = 0.005;
    cfg_d.max_steps = 1000;  // 5.0 s max
    cfg_d.ground_z_m = 0.0;
    cfg_d.l4_energy_tol = 1e-4;
    cfg_d.quat_norm_tol = 1e-6;

    BatchSimConfig<float> cfg_f{};
    cfg_f.dt_s = 0.005f;
    cfg_f.max_steps = 1000;  // 5.0 s max
    cfg_f.ground_z_m = 0.0f;
    cfg_f.l4_energy_tol = 1e-3f;
    cfg_f.quat_norm_tol = 1e-6f;

    const BatchRunSummary sum_d = run_batch_cpu<double>(km_d, vlm_d, batch_d, cfg_d);
    BatchRunSummary sum_f{};
    if (use_cuda) {
#if defined(MILCY_CUDA_ENABLED)
        const milcy::cuda::CudaBatchTiming timing =
            milcy::cuda::run_batch_cuda_f32(km_f, vlm_f, batch_f, cfg_f);
        sum_f = timing.summary;
#else
        throw std::runtime_error("Binary built without MILCY_CUDA_ENABLED");
#endif
    } else {
        sum_f = run_batch_cpu<float>(km_f, vlm_f, batch_f, cfg_f);
    }

    const std::size_t total = batch_d.total_trajectories();
    rep.l3_n_trajectories = static_cast<uint32_t>(total);
    rep.l3_min_flight_time_s = 1e30;
    rep.l3_max_flight_time_s = 0.0;

    bool l3_ok = (sum_d.final_anomalous == 0U) && (sum_f.final_anomalous == 0U);
    constexpr double kL3TimeRtol = 5e-3;
    constexpr double kL3TimeAtol = 0.01;
    constexpr double kL3PosAtol = 0.05;

    for (std::size_t i = 0; i < total; ++i) {
        const double td = batch_d.out_flight_time_s[i];
        const double tf = static_cast<double>(batch_f.out_flight_time_s[i]);
        if (td < rep.l3_min_flight_time_s) {
            rep.l3_min_flight_time_s = td;
        }
        if (td > rep.l3_max_flight_time_s) {
            rep.l3_max_flight_time_s = td;
        }

        double t_ratio = 0.0;
        if (!within_tol(td, tf, kL3TimeRtol, kL3TimeAtol, t_ratio)) {
            l3_ok = false;
        }
        if (t_ratio > rep.l3_max_time_bound_ratio) {
            rep.l3_max_time_bound_ratio = t_ratio;
        }

        const double ex = std::fabs(batch_d.out_p_x[i] - static_cast<double>(batch_f.out_p_x[i]));
        const double ey = std::fabs(batch_d.out_p_y[i] - static_cast<double>(batch_f.out_p_y[i]));
        const double ez = std::fabs(batch_d.out_p_z[i] - static_cast<double>(batch_f.out_p_z[i]));
        const double max_p = std::fmax(ex, std::fmax(ey, ez));
        if (max_p > rep.l3_max_pos_abs_err_m) {
            rep.l3_max_pos_abs_err_m = max_p;
        }
        if (max_p > kL3PosAtol) {
            l3_ok = false;
        }

        const double qerr = static_cast<double>(batch_f.out_max_quat_norm_err[i]);
        if (qerr > rep.l3_max_quat_norm_err) {
            rep.l3_max_quat_norm_err = qerr;
        }
        if (qerr > 1e-6) {
            l3_ok = false;
        }

        if (batch_d.out_max_delta_e_pos[i] > rep.l4_fp64_max_delta_e_pos) {
            rep.l4_fp64_max_delta_e_pos = batch_d.out_max_delta_e_pos[i];
        }
        const double de_f = static_cast<double>(batch_f.out_max_delta_e_pos[i]);
        if (de_f > rep.l4_fp32_max_delta_e_pos) {
            rep.l4_fp32_max_delta_e_pos = de_f;
        }
    }
    // Verify full T = 2..5 s glide horizon in C++ as well as Python
    if (rep.l3_min_flight_time_s < 2.0 || rep.l3_max_flight_time_s > 5.0) {
        l3_ok = false;
    }
    rep.l3_passed = l3_ok;

    // -----------------------------------------------------------------------
    // L4: Runtime energy monitor, 2-pass dt/2 stream compaction & fail-closed
    // -----------------------------------------------------------------------
    DesignMajorBatchSoA<float> anom_batch{};
    anom_batch.resize(1U, 4U);

    // Traj 0 & 2: nominal calm glides (must NOT trigger Pass 2)
    State6DOF<float> s_calm{};
    s_calm.p_I = {0.0f, 0.0f, -2.5f};
    s_calm.v_b = {4.5f, 0.0f, 0.35f};
    s_calm.q_bi = {1.0f, 0.0f, 0.0f, 0.0f};
    s_calm.omega_b = {0.0f, 0.0f, 0.0f};
    anom_batch.set_initial(0U, 0U, s_calm);
    anom_batch.set_initial(0U, 2U, s_calm);

    // Traj 1: NaN initial velocity (must fail Pass 1 and remain rejected in Pass 2)
    State6DOF<float> s_nan = s_calm;
    s_nan.v_b.x = std::numeric_limits<float>::quiet_NaN();
    anom_batch.set_initial(0U, 1U, s_nan);

    // Traj 3: fast initial spin with coarse Pass-1 dt=0.02 s so Pass 1 trips
    // quaternion drift > 1e-6 and Pass 2 at dt/2=0.01 s recovers cleanly.
    State6DOF<float> s_spin = s_calm;
    s_spin.omega_b = {11.0f, 6.0f, 5.0f};
    anom_batch.set_initial(0U, 3U, s_spin);

    BatchSimConfig<float> anom_cfg{};
    anom_cfg.dt_s = 0.02f;
    anom_cfg.max_steps = 40;
    anom_cfg.ground_z_m = 0.0f;
    anom_cfg.l4_energy_tol = 1e-3f;
    anom_cfg.quat_norm_tol = 1e-6f;

    // Verify Pass-1 provenance on Traj 3 directly (must trip kAnomalyQuatDrift)
    const TrajectoryResult<float> traj3_p1_probe =
        simulate_single_trajectory_6dof<float>(
            s_spin, km_f[0], vlm_f[0], anom_cfg.dt_s, anom_cfg.max_steps,
            anom_cfg.ground_z_m, anom_cfg.l4_energy_tol, anom_cfg.quat_norm_tol,
            anom_cfg.min_e0_j);
    const bool traj3_p1_provenance_ok =
        (traj3_p1_probe.anomaly_flags & kAnomalyQuatDrift) != 0U;

    BatchRunSummary anom_sum{};
    if (use_cuda) {
#if defined(MILCY_CUDA_ENABLED)
        anom_sum = milcy::cuda::run_batch_cuda_f32(&km_f[0], &vlm_f[0], anom_batch, anom_cfg).summary;
#else
        throw std::runtime_error("Binary built without MILCY_CUDA_ENABLED");
#endif
    } else {
        anom_sum = run_batch_cpu<float>(&km_f[0], &vlm_f[0], anom_batch, anom_cfg);
    }

    // Explicit L4 kAnomalyEnergyExcess trigger check (using vacuum tumbling at
    // coarse dt where RK4 numerical energy drift exceeds tight l4_energy_tol)
    bool l4_energy_trigger_ok = false;
    {
        KirchhoffModel<float> km_e{};
        RigidBodyParams<float> rb_e = km_f[0].params;
        rb_e.M_added.set_zero();
        VLMDesignCache<float> vlm_e = vlm_f[0];
        vlm_e.env.rho_kgm3 = 0.0f;  // Zero-air conservative case
        if (km_e.init(rb_e)) {
            State6DOF<float> s_e{};
            s_e.p_I = {0.0f, 0.0f, -5.0f};
            s_e.v_b = {3.0f, 0.5f, -0.5f};
            s_e.q_bi = Quat<float>::from_euler_zyx(0.2f, -0.1f, 0.3f);
            s_e.omega_b = {45.0f, -35.0f, 25.0f};
            const TrajectoryResult<float> r_e =
                simulate_single_trajectory_6dof<float>(
                    s_e, km_e, vlm_e, 0.08f, 6, 0.0f, 0.0f, 1.0f, 1e-6f);
            l4_energy_trigger_ok =
                ((r_e.anomaly_flags & kAnomalyEnergyExcess) != 0U) &&
                (r_e.max_delta_e_pos > 0.0f);
        }
    }

    // Fail-closed checks: invalid model/cache, empty batch, and null pointers
    bool l4_fail_closed_ok = true;
    {
        KirchhoffModel<float> km_invalid{};
        VLMDesignCache<float> vlm_invalid{};
        DesignMajorBatchSoA<float> inv_batch{};
        inv_batch.resize(1U, 1U);
        inv_batch.set_initial(0U, 0U, s_calm);
        const BatchRunSummary inv_sum =
            run_batch_cpu<float>(&km_invalid, &vlm_invalid, inv_batch, anom_cfg);
        if (inv_sum.final_anomalous != 1U ||
            (inv_batch.out_anomaly_flags[0] & kAnomalyRigidBodyInvalid) == 0U ||
            (inv_batch.out_anomaly_flags[0] & kAnomalyPass2Diverged) == 0U) {
            l4_fail_closed_ok = false;
        }

        // Empty batch (n_designs = 0 and trajs_per_design = 0)
        DesignMajorBatchSoA<float> empty_batch{};
        empty_batch.resize(0U, 4U);
        const BatchRunSummary empty_sum =
            run_batch_cpu<float>(nullptr, nullptr, empty_batch, anom_cfg);
        if (empty_sum.total_trajectories != 0U || empty_sum.pass1_flagged != 0U ||
            empty_sum.final_anomalous != 0U) {
            l4_fail_closed_ok = false;
        }

        // Null models/caches on non-empty batch must throw std::invalid_argument
        bool threw_null = false;
        try {
            (void)run_batch_cpu<float>(nullptr, &vlm_f[0], inv_batch, anom_cfg);
        } catch (const std::invalid_argument&) {
            threw_null = true;
        }
        if (!threw_null) {
            l4_fail_closed_ok = false;
        }
    }

    rep.l4_compaction_flagged = anom_sum.pass1_flagged;
    rep.l4_compaction_rerun = anom_sum.pass2_rerun;
    rep.l4_compaction_recovered = anom_sum.pass2_recovered;
    rep.l4_compaction_final_anomalous = anom_sum.final_anomalous;

    const bool l4_nominal_ok =
        (rep.l4_fp64_max_delta_e_pos <= 1e-4) && (rep.l4_fp32_max_delta_e_pos <= 1e-3);
    const bool traj3_state_finite =
        std::isfinite(anom_batch.out_p_x[3]) &&
        std::isfinite(anom_batch.out_p_y[3]) &&
        std::isfinite(anom_batch.out_p_z[3]) &&
        std::isfinite(anom_batch.out_flight_time_s[3]) &&
        (anom_batch.out_flight_time_s[3] > 0.0f);
    const bool l4_compact_ok =
        traj3_p1_provenance_ok &&
        traj3_state_finite &&
        l4_energy_trigger_ok &&
        l4_fail_closed_ok &&
        (anom_batch.out_pass2_rerun[0] == 0U) &&
        (anom_batch.out_anomaly_flags[0] == kAnomalyNone) &&
        (anom_batch.out_pass2_rerun[2] == 0U) &&
        (anom_batch.out_anomaly_flags[2] == kAnomalyNone) &&
        (anom_batch.out_pass2_rerun[1] == 1U) &&
        ((anom_batch.out_anomaly_flags[1] & kAnomalyNonFinite) != 0U) &&
        ((anom_batch.out_anomaly_flags[1] & kAnomalyPass2Diverged) != 0U) &&
        (anom_batch.out_pass2_rerun[3] == 1U) &&
        (anom_batch.out_anomaly_flags[3] == kAnomalyNone) &&
        (anom_sum.pass1_flagged == 2U) &&
        (anom_sum.pass2_rerun == 2U) &&
        (anom_sum.pass2_recovered == 1U) &&
        (anom_sum.final_anomalous == 1U);
    rep.l4_passed = l4_nominal_ok && l4_compact_ok;

    return rep;
}

}  // namespace

int main(int argc, char** argv) {
    bool json_mode = false;
    bool use_cuda = false;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--json") == 0) {
            json_mode = true;
        } else if (std::strcmp(argv[i], "--cuda") == 0) {
            use_cuda = true;
        } else {
            std::fprintf(stderr, "ERROR: Unknown argument: %s\n", argv[i]);
            return 2;
        }
    }

    try {
        const ParityReport r = run_parity_suite(use_cuda);
        const bool ok = r.all_passed();
        if (json_mode) {
            std::printf(
                "{"
                "\"all_passed\":%s,"
                "\"backend\":\"%s\","
                "\"device_major\":%d,"
                "\"device_minor\":%d,"
                "\"tf32_override_off\":%s,"
                "\"l1_single_rhs\":{"
                  "\"passed\":%s,"
                  "\"aic_res_fp64\":%.3e,"
                  "\"aic_res_fp32\":%.3e,"
                  "\"max_bound_ratio\":%.4f"
                "},"
                "\"l2_rk4_step\":{"
                  "\"passed\":%s,"
                  "\"max_bound_ratio\":%.4f,"
                  "\"fp32_quat_norm_err\":%.3e"
                "},"
                "\"l3_multistep_glide\":{"
                  "\"passed\":%s,"
                  "\"n_trajectories\":%u,"
                  "\"min_flight_time_s\":%.4f,"
                  "\"max_flight_time_s\":%.4f,"
                  "\"max_time_bound_ratio\":%.4f,"
                  "\"max_pos_abs_err_m\":%.4e,"
                  "\"max_quat_norm_err\":%.3e"
                "},"
                "\"l4_energy_and_compaction\":{"
                  "\"passed\":%s,"
                  "\"fp64_max_delta_e_pos\":%.3e,"
                  "\"fp32_max_delta_e_pos\":%.3e,"
                  "\"compaction_flagged\":%u,"
                  "\"compaction_rerun\":%u,"
                  "\"compaction_recovered\":%u,"
                  "\"compaction_final_anomalous\":%u"
                "}"
                "}\n",
                ok ? "true" : "false",
                r.backend.c_str(),
                r.device_major,
                r.device_minor,
                r.tf32_override_off ? "true" : "false",
                r.l1_passed ? "true" : "false",
                r.l1_aic_res_fp64,
                r.l1_aic_res_fp32,
                r.l1_max_bound_ratio,
                r.l2_passed ? "true" : "false",
                r.l2_max_bound_ratio,
                r.l2_fp32_quat_norm_err,
                r.l3_passed ? "true" : "false",
                r.l3_n_trajectories,
                r.l3_min_flight_time_s,
                r.l3_max_flight_time_s,
                r.l3_max_time_bound_ratio,
                r.l3_max_pos_abs_err_m,
                r.l3_max_quat_norm_err,
                r.l4_passed ? "true" : "false",
                r.l4_fp64_max_delta_e_pos,
                r.l4_fp32_max_delta_e_pos,
                r.l4_compaction_flagged,
                r.l4_compaction_rerun,
                r.l4_compaction_recovered,
                r.l4_compaction_final_anomalous);
        } else {
            std::printf("[GATE-B PARITY:%s] L1(rhs/aic)=%s (aic64=%.2e, aic32=%.2e, ratio=%.3f)\n",
                        r.backend.c_str(), r.l1_passed ? "PASS" : "FAIL",
                        r.l1_aic_res_fp64, r.l1_aic_res_fp32, r.l1_max_bound_ratio);
            std::printf("[GATE-B PARITY:%s] L2(1-step)=%s (ratio=%.3f, q_err=%.2e)\n",
                        r.backend.c_str(), r.l2_passed ? "PASS" : "FAIL",
                        r.l2_max_bound_ratio, r.l2_fp32_quat_norm_err);
            std::printf("[GATE-B PARITY:%s] L3(glide N=%u T=%.2f..%.2fs)=%s (t_ratio=%.3f, pos_err=%.3em, q_err=%.2e)\n",
                        r.backend.c_str(), r.l3_n_trajectories,
                        r.l3_min_flight_time_s, r.l3_max_flight_time_s,
                        r.l3_passed ? "PASS" : "FAIL",
                        r.l3_max_time_bound_ratio, r.l3_max_pos_abs_err_m,
                        r.l3_max_quat_norm_err);
            std::printf("[GATE-B PARITY:%s] L4(energy+dt/2)=%s (dE64=%.2e, dE32=%.2e, flag=%u, rerun=%u, rec=%u, rej=%u)\n",
                        r.backend.c_str(), r.l4_passed ? "PASS" : "FAIL",
                        r.l4_fp64_max_delta_e_pos, r.l4_fp32_max_delta_e_pos,
                        r.l4_compaction_flagged, r.l4_compaction_rerun,
                        r.l4_compaction_recovered, r.l4_compaction_final_anomalous);
        }
        return ok ? 0 : 1;
    } catch (const std::exception& ex) {
        std::fprintf(stderr, "ERROR: %s\n", ex.what());
        return 2;
    }
}
