// Gate A (CPU FP64) mandatory 5 physical sanity checks + float32 L2 parity
// + negative/stall/sideslip regime checks (T-17, REQ-PHY-001..003, T-10 sec 2.2).

#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>

#include "milcy/kirchhoff_6dof.hpp"
#include "milcy/math_ops.hpp"
#include "milcy/vlm_aero.hpp"

using namespace milcy;

namespace {

// Build a clean symmetric trapezoidal paper-airplane half-wing mesh (N = n_chord * n_span <= 32).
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
bool build_default_glider(KirchhoffModel<Real>& km,
                          VLMDesignCache<Real>& vlm,
                          Real core_eps_m = Real(2.0e-3)) noexcept {
    RigidBodyParams<Real> rb{};
    rb.mass_kg = Real(4.9896e-3);
    rb.I_xx = Real(1.10e-5);
    rb.I_yy = Real(2.60e-5);
    rb.I_zz = Real(3.40e-5);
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
    const int n = build_reference_half_wing<Real>(
        panels, 2, 8, Real(0.085), Real(0.140), Real(0.070), Real(0.025),
        Real(-0.015), Real(8.0));

    AeroEnvParams<Real> env{};
    env.rho_kgm3 = Real(1.225);
    env.nu_m2ps = Real(1.5e-5);
    env.core_eps_m = core_eps_m;
    env.s_ref_m2 = Real(0.085) * Real(0.105) * Real(2.0);
    env.c_ref_m = Real(0.108);
    env.b_ref_m = Real(0.170);
    env.cd0_base = Real(0.018);
    env.cd_sep_max = Real(1.15);
    env.stall_start_deg = Real(16.0);
    env.stall_end_deg = Real(28.0);
    env.cm0_trim = Real(0.022);
    return vlm.build(n, panels, env);
}

// Check 1: Zero-air limit (rho = 0 => M_a = 0) parabolic trajectory + 3D gravity
// tumbling energy conservation, PLUS inviscid Kirchhoff (M_a != 0, g = 0)
// Munk zero-power identity & kinetic energy conservation.
bool run_check1_zero_air(double& max_rel_e_err,
                         double& max_parabola_err,
                         double& munk_power_err) {
    KirchhoffModel<double> km{};
    VLMDesignCache<double> vlm{};
    if (!build_default_glider<double>(km, vlm)) {
        return false;
    }

    auto zero_aero = [](const State6DOF<double>&) -> Wrench6<double> {
        return Wrench6<double>{};
    };

    RigidBodyParams<double> rb_vac = km.params;
    rb_vac.M_added.set_zero();
    KirchhoffModel<double> km_vac{};
    if (!km_vac.init(rb_vac)) {
        return false;
    }
    State6DOF<double> sb{};
    sb.p_I = {0.0, 0.0, -2.0};
    sb.v_b = {4.0, 0.0, -1.5};
    sb.q_bi = {1.0, 0.0, 0.0, 0.0};
    sb.omega_b = {0.0, 0.0, 0.0};
    StepDiagnostics<double> diag_b{};
    const double dt = 0.002;
    const int n_steps = 500;
    for (int i = 0; i < n_steps; ++i) {
        sb = rk4_step_6dof(sb, dt, km_vac, zero_aero, diag_b);
    }
    const double t_end = n_steps * dt;
    const double x_exact = 4.0 * t_end;
    const double z_exact =
        -2.0 + (-1.5) * t_end + 0.5 * rb_vac.g_mps2 * t_end * t_end;
    max_parabola_err =
        m_max(m_abs(sb.p_I.x - x_exact), m_abs(sb.p_I.z - z_exact));

    State6DOF<double> s_vac{};
    s_vac.p_I = {0.0, 0.0, -3.0};
    s_vac.v_b = {3.5, 0.6, -0.4};
    s_vac.q_bi = Quat<double>::from_euler_zyx(0.25, -0.15, 0.4);
    s_vac.omega_b = {1.2, -0.8, 0.5};
    const double e0_vac = km_vac.total_energy(s_vac);
    max_rel_e_err = 0.0;
    StepDiagnostics<double> diag_vac{};
    for (int i = 0; i < 1000; ++i) {
        s_vac = rk4_step_6dof(s_vac, 0.002, km_vac, zero_aero, diag_vac);
        const double e_now = km_vac.total_energy(s_vac);
        const double rel = m_abs(e_now - e0_vac) / m_max(m_abs(e0_vac), 1e-12);
        if (rel > max_rel_e_err) {
            max_rel_e_err = rel;
        }
    }

    RigidBodyParams<double> rb_invisc = km.params;
    rb_invisc.g_mps2 = 0.0;
    KirchhoffModel<double> km_invisc{};
    if (!km_invisc.init(rb_invisc)) {
        return false;
    }
    State6DOF<double> s_inv{};
    s_inv.p_I = {0.0, 0.0, -3.0};
    s_inv.v_b = {3.5, 0.6, -0.4};
    s_inv.q_bi = Quat<double>::from_euler_zyx(0.25, -0.15, 0.4);
    s_inv.omega_b = {1.2, -0.8, 0.5};

    const Vec6<double> wk =
        km_invisc.kirchhoff_inertial_wrench(s_inv.v_b, s_inv.omega_b);
    const double p_munk = s_inv.v_b.x * wk[0] + s_inv.v_b.y * wk[1] +
                          s_inv.v_b.z * wk[2] + s_inv.omega_b.x * wk[3] +
                          s_inv.omega_b.y * wk[4] + s_inv.omega_b.z * wk[5];
    munk_power_err = m_abs(p_munk);

    const double e0_inv = km_invisc.total_energy(s_inv);
    StepDiagnostics<double> diag_inv{};
    for (int i = 0; i < 1000; ++i) {
        s_inv = rk4_step_6dof(s_inv, 0.002, km_invisc, zero_aero, diag_inv);
        const double e_now = km_invisc.total_energy(s_inv);
        const double rel = m_abs(e_now - e0_inv) / m_max(m_abs(e0_inv), 1e-12);
        if (rel > max_rel_e_err) {
            max_rel_e_err = rel;
        }
    }

    return diag_b.rigid_body_valid == 1 && diag_vac.rigid_body_valid == 1 &&
           diag_inv.rigid_body_valid == 1 && max_rel_e_err <= 1e-6 &&
           max_parabola_err <= 1e-10 && munk_power_err <= 1e-15;
}

// Check 2: Dissipative work-energy budget & core-radius sensitivity
bool run_check2_work_energy(double& max_drag_power,
                            double& max_damp_power,
                            double& work_balance_rel_err,
                            double& eps_lift_rel_diff) {
    KirchhoffModel<double> km{};
    VLMDesignCache<double> vlm{};
    if (!build_default_glider<double>(km, vlm, 2.0e-3)) {
        return false;
    }

    auto aero = [&](const State6DOF<double>& st) {
        return eval_vlm_aero(st, vlm);
    };

    State6DOF<double> s{};
    s.p_I = {0.0, 0.0, -2.5};
    s.v_b = {4.8, 0.3, 0.45};
    s.q_bi = Quat<double>::from_euler_zyx(0.08, -0.05, 0.0);
    s.omega_b = {0.4, -0.3, 0.2};

    const double e0 = km.total_energy(s);
    double total_work = 0.0;
    max_drag_power = -1e30;
    max_damp_power = -1e30;
    StepDiagnostics<double> diag{};

    const double dt = 0.002;
    for (int i = 0; i < 400; ++i) {
        const Wrench6<double> w_now = aero(s);
        const double p_drag = dot(s.v_b, w_now.drag_b);
        const double p_damp = dot(s.omega_b, w_now.damp_b);
        if (p_drag > max_drag_power) {
            max_drag_power = p_drag;
        }
        if (p_damp > max_damp_power) {
            max_damp_power = p_damp;
        }
        double step_work = 0.0;
        s = rk4_step_6dof(s, dt, km, aero, diag, &step_work);
        total_work += step_work;
    }
    const double delta_e = km.total_energy(s) - e0;
    work_balance_rel_err =
        m_abs(delta_e - total_work) / m_max(m_abs(e0), 1e-12);

    KirchhoffModel<double> km2{};
    VLMDesignCache<double> vlm2{};
    if (!build_default_glider<double>(km2, vlm2, 4.0e-3)) {
        return false;
    }
    State6DOF<double> s_ref{};
    s_ref.v_b = {5.0, 0.0, 0.5};
    const Wrench6<double> w_e1 = eval_vlm_aero(s_ref, vlm);
    const Wrench6<double> w_e2 = eval_vlm_aero(s_ref, vlm2);
    eps_lift_rel_diff =
        m_abs(w_e1.force_b.z - w_e2.force_b.z) /
        m_max(m_abs(w_e1.force_b.z), 1e-12);

    return diag.rigid_body_valid == 1 && max_drag_power <= 0.0 &&
           max_damp_power <= 0.0 && work_balance_rel_err <= 1e-5 &&
           m_abs(w_e1.force_b.z) > 1e-4 && m_isfinite(eps_lift_rel_diff) &&
           eps_lift_rel_diff < 0.15;
}

// Check 3: Left-right symmetry (beta = 0, FP64): |Mx|, |Mz| <= 1e-10 N*m
bool run_check3_symmetry(double& max_fy, double& max_mx, double& max_mz) {
    KirchhoffModel<double> km{};
    VLMDesignCache<double> vlm{};
    if (!build_default_glider<double>(km, vlm)) {
        return false;
    }
    auto aero = [&](const State6DOF<double>& st) {
        return eval_vlm_aero(st, vlm);
    };

    State6DOF<double> s{};
    s.p_I = {0.0, 0.0, -2.0};
    s.v_b = {5.2, 0.0, 0.45};
    s.q_bi = Quat<double>::from_euler_zyx(0.0, -0.06, 0.0);
    s.omega_b = {0.0, 0.15, 0.0};

    max_fy = 0.0;
    max_mx = 0.0;
    max_mz = 0.0;
    StepDiagnostics<double> diag{};
    for (int i = 0; i < 400; ++i) {
        const Wrench6<double> w = aero(s);
        max_fy = m_max(max_fy, m_abs(w.force_b.y));
        max_mx = m_max(max_mx, m_abs(w.moment_b.x));
        max_mz = m_max(max_mz, m_abs(w.moment_b.z));
        s = rk4_step_6dof(s, 0.002, km, aero, diag);
    }

    return diag.rigid_body_valid == 1 && max_fy <= 1e-12 && max_mx <= 1e-10 &&
           max_mz <= 1e-10;
}

// Check 4: Steady glide trim & static longitudinal stability (dCm/dalpha < 0)
bool run_check4_steady_trim(double& v_trim,
                            double& alpha_trim_deg,
                            double& gamma_trim_deg,
                            double& dcm_dalpha,
                            double& max_trim_residual) {
    KirchhoffModel<double> km{};
    VLMDesignCache<double> vlm{};
    if (!build_default_glider<double>(km, vlm)) {
        return false;
    }

    auto eval_pitch_moment = [&](double v, double alpha_rad) -> double {
        State6DOF<double> s{};
        s.v_b = {v * m_cos(alpha_rad), 0.0, v * m_sin(alpha_rad)};
        return eval_vlm_aero(s, vlm).moment_b.y;
    };

    double a_lo = 0.0;
    double a_hi = 14.0 * m_pi<double>() / 180.0;
    if (!(eval_pitch_moment(4.0, a_lo) > 0.0 &&
          eval_pitch_moment(4.0, a_hi) < 0.0)) {
        return false;
    }
    for (int it = 0; it < 60; ++it) {
        const double a_mid = 0.5 * (a_lo + a_hi);
        if (eval_pitch_moment(4.0, a_mid) > 0.0) {
            a_lo = a_mid;
        } else {
            a_hi = a_mid;
        }
    }
    const double alpha_trim = 0.5 * (a_lo + a_hi);

    const double weight = km.params.mass_kg * km.params.g_mps2;
    auto aero_mag = [&](double v) -> double {
        State6DOF<double> s{};
        s.v_b = {v * m_cos(alpha_trim), 0.0, v * m_sin(alpha_trim)};
        return norm(eval_vlm_aero(s, vlm).force_b);
    };
    double v_lo = 0.5;
    double v_hi = 20.0;
    for (int it = 0; it < 60; ++it) {
        const double v_mid = 0.5 * (v_lo + v_hi);
        if (aero_mag(v_mid) < weight) {
            v_lo = v_mid;
        } else {
            v_hi = v_mid;
        }
    }
    v_trim = 0.5 * (v_lo + v_hi);

    a_lo = 0.0;
    a_hi = 14.0 * m_pi<double>() / 180.0;
    for (int it = 0; it < 60; ++it) {
        const double a_mid = 0.5 * (a_lo + a_hi);
        if (eval_pitch_moment(v_trim, a_mid) > 0.0) {
            a_lo = a_mid;
        } else {
            a_hi = a_mid;
        }
    }
    const double alpha_f = 0.5 * (a_lo + a_hi);

    State6DOF<double> s_trim{};
    s_trim.v_b = {v_trim * m_cos(alpha_f), 0.0, v_trim * m_sin(alpha_f)};
    const Wrench6<double> w_trim = eval_vlm_aero(s_trim, vlm);
    const Vec3<double> v_hat = s_trim.v_b / v_trim;
    const double drag = -dot(w_trim.force_b, v_hat);
    const Vec3<double> lift_vec = w_trim.force_b + v_hat * drag;
    const double lift = norm(lift_vec);
    const double gamma_trim = -m_atan2(drag, lift);

    const double res_l = m_abs(lift - weight * m_cos(gamma_trim)) / weight;
    const double res_d = m_abs(drag - (-weight * m_sin(gamma_trim))) / weight;
    const double res_m = m_abs(w_trim.moment_b.y) / (weight * vlm.env.c_ref_m);
    max_trim_residual = m_max(res_l, m_max(res_d, res_m));

    const double da = 0.5 * m_pi<double>() / 180.0;
    const double q_dyn = 0.5 * vlm.env.rho_kgm3 * v_trim * v_trim;
    const double denom = q_dyn * vlm.env.s_ref_m2 * vlm.env.c_ref_m;
    const double cm_plus = eval_pitch_moment(v_trim, alpha_f + da) / denom;
    const double cm_minus = eval_pitch_moment(v_trim, alpha_f - da) / denom;
    dcm_dalpha = (cm_plus - cm_minus) / (2.0 * da);

    alpha_trim_deg = alpha_f * 180.0 / m_pi<double>();
    gamma_trim_deg = gamma_trim * 180.0 / m_pi<double>();

    return lift_vec.z < 0.0 && gamma_trim < 0.0 && max_trim_residual <= 1e-5 &&
           dcm_dalpha < -0.05;
}

// Check 5: RK4 time-step convergence order >= 3.5 (including quaternion q_bi)
bool run_check5_rk4_convergence(double& observed_order) {
    KirchhoffModel<double> km{};
    VLMDesignCache<double> vlm{};
    if (!build_default_glider<double>(km, vlm)) {
        return false;
    }
    auto aero = [&](const State6DOF<double>& st) {
        return eval_vlm_aero(st, vlm);
    };

    bool all_valid = true;
    auto integrate = [&](double dt, int n_steps) -> State6DOF<double> {
        State6DOF<double> s{};
        s.p_I = {0.0, 0.0, -3.0};
        s.v_b = {5.0, 0.2, 0.4};
        s.q_bi = Quat<double>::from_euler_zyx(0.05, -0.08, 0.0);
        s.omega_b = {0.2, -0.25, 0.1};
        StepDiagnostics<double> diag{};
        for (int i = 0; i < n_steps; ++i) {
            s = rk4_step_6dof(s, dt, km, aero, diag);
        }
        if (diag.rigid_body_valid != 1) {
            all_valid = false;
        }
        return s;
    };

    const State6DOF<double> s_dt1 = integrate(0.008, 50);
    const State6DOF<double> s_dt2 = integrate(0.004, 100);
    const State6DOF<double> s_dt4 = integrate(0.002, 200);
    const State6DOF<double> s_ref = integrate(0.0005, 800);
    if (!all_valid) {
        return false;
    }

    auto state_err = [](const State6DOF<double>& a,
                        const State6DOF<double>& b) -> double {
        const double ep = norm(a.p_I - b.p_I);
        const double ev = norm(a.v_b - b.v_b);
        const double ew = norm(a.omega_b - b.omega_b);
        const double dq_minus = m_sqrt(
            (a.q_bi.w - b.q_bi.w) * (a.q_bi.w - b.q_bi.w) +
            (a.q_bi.x - b.q_bi.x) * (a.q_bi.x - b.q_bi.x) +
            (a.q_bi.y - b.q_bi.y) * (a.q_bi.y - b.q_bi.y) +
            (a.q_bi.z - b.q_bi.z) * (a.q_bi.z - b.q_bi.z));
        const double dq_plus = m_sqrt(
            (a.q_bi.w + b.q_bi.w) * (a.q_bi.w + b.q_bi.w) +
            (a.q_bi.x + b.q_bi.x) * (a.q_bi.x + b.q_bi.x) +
            (a.q_bi.y + b.q_bi.y) * (a.q_bi.y + b.q_bi.y) +
            (a.q_bi.z + b.q_bi.z) * (a.q_bi.z + b.q_bi.z));
        const double eq = m_min(dq_minus, dq_plus);
        return m_sqrt(ep * ep + ev * ev + ew * ew + eq * eq);
    };

    const double e1 = state_err(s_dt1, s_ref);
    const double e2 = state_err(s_dt2, s_ref);
    const double e4 = state_err(s_dt4, s_ref);
    if (e2 <= 1e-15 || e4 <= 1e-15) {
        return false;
    }
    const double order_12 = std::log2(e1 / e2);
    const double order_24 = std::log2(e2 / e4);
    observed_order = m_min(order_12, order_24);
    return observed_order >= 3.5;
}

// Check 6: float32 L2 single-step parity (including q_bi components)
bool run_float32_parity_check(double& max_l2_rel_err,
                              double& float_max_quat_err) {
    KirchhoffModel<double> km_d{};
    VLMDesignCache<double> vlm_d{};
    KirchhoffModel<float> km_f{};
    VLMDesignCache<float> vlm_f{};
    if (!build_default_glider<double>(km_d, vlm_d) ||
        !build_default_glider<float>(km_f, vlm_f)) {
        return false;
    }

    State6DOF<double> sd{};
    sd.p_I = {0.0, 0.0, -2.0};
    sd.v_b = {5.0, 0.1, 0.45};
    sd.q_bi = Quat<double>::from_euler_zyx(0.05, -0.05, 0.0);
    sd.omega_b = {0.2, -0.15, 0.1};

    State6DOF<float> sf{};
    sf.p_I = {0.0f, 0.0f, -2.0f};
    sf.v_b = {5.0f, 0.1f, 0.45f};
    sf.q_bi = Quat<float>::from_euler_zyx(0.05f, -0.05f, 0.0f);
    sf.omega_b = {0.2f, -0.15f, 0.1f};

    StepDiagnostics<double> dd{};
    StepDiagnostics<float> df{};
    sd = rk4_step_6dof(
        sd, 0.005, km_d,
        [&](const State6DOF<double>& s) { return eval_vlm_aero(s, vlm_d); },
        dd);
    sf = rk4_step_6dof(
        sf, 0.005f, km_f,
        [&](const State6DOF<float>& s) { return eval_vlm_aero(s, vlm_f); },
        df);

    auto rel_close = [](double a, double b) -> double {
        const double diff = m_abs(a - b);
        const double scale = m_max(m_abs(a), m_abs(b));
        return diff / (1e-6 + scale);
    };
    max_l2_rel_err = 0.0;
    max_l2_rel_err = m_max(max_l2_rel_err, rel_close(sd.p_I.x, double(sf.p_I.x)));
    max_l2_rel_err = m_max(max_l2_rel_err, rel_close(sd.p_I.y, double(sf.p_I.y)));
    max_l2_rel_err = m_max(max_l2_rel_err, rel_close(sd.p_I.z, double(sf.p_I.z)));
    max_l2_rel_err = m_max(max_l2_rel_err, rel_close(sd.v_b.x, double(sf.v_b.x)));
    max_l2_rel_err = m_max(max_l2_rel_err, rel_close(sd.v_b.y, double(sf.v_b.y)));
    max_l2_rel_err = m_max(max_l2_rel_err, rel_close(sd.v_b.z, double(sf.v_b.z)));
    max_l2_rel_err =
        m_max(max_l2_rel_err, rel_close(sd.omega_b.x, double(sf.omega_b.x)));
    max_l2_rel_err =
        m_max(max_l2_rel_err, rel_close(sd.omega_b.y, double(sf.omega_b.y)));
    max_l2_rel_err =
        m_max(max_l2_rel_err, rel_close(sd.omega_b.z, double(sf.omega_b.z)));
    max_l2_rel_err =
        m_max(max_l2_rel_err, rel_close(sd.q_bi.w, double(sf.q_bi.w)));
    max_l2_rel_err =
        m_max(max_l2_rel_err, rel_close(sd.q_bi.x, double(sf.q_bi.x)));
    max_l2_rel_err =
        m_max(max_l2_rel_err, rel_close(sd.q_bi.y, double(sf.q_bi.y)));
    max_l2_rel_err =
        m_max(max_l2_rel_err, rel_close(sd.q_bi.z, double(sf.q_bi.z)));

    float_max_quat_err = double(df.max_quat_norm_err);
    return dd.rigid_body_valid == 1 && df.rigid_body_valid == 1 &&
           max_l2_rel_err <= 1e-4 && float_max_quat_err <= 1e-6;
}

// Check 7: Fail-closed negative inputs, high-AoA stall regime, & +/-beta antisymmetry
bool run_negative_and_regime_checks(double& sideslip_antisym_err) {
    const double qnan = std::numeric_limits<double>::quiet_NaN();

    // 7a. Upper-triangle NaN in M_added must fail Cholesky/init
    RigidBodyParams<double> rb_nan{};
    rb_nan.M_added.m[0][5] = qnan;
    KirchhoffModel<double> km_bad{};
    if (km_bad.init(rb_nan)) {
        return false;
    }

    // 7b. Triangle inequality violation & negative gravity must fail init
    RigidBodyParams<double> rb_tri{};
    rb_tri.I_xx = 1.0e-5;
    rb_tri.I_yy = 1.0e-5;
    rb_tri.I_zz = 5.0e-5;
    if (km_bad.init(rb_tri)) {
        return false;
    }
    RigidBodyParams<double> rb_neg_g{};
    rb_neg_g.g_mps2 = -9.8;
    if (km_bad.init(rb_neg_g)) {
        return false;
    }

    // 7c. Non-positive dt must set rigid_body_valid = 0
    KirchhoffModel<double> km{};
    VLMDesignCache<double> vlm{};
    if (!build_default_glider<double>(km, vlm)) {
        return false;
    }
    State6DOF<double> s0{};
    s0.v_b = {4.0, 0.0, 0.3};
    StepDiagnostics<double> diag_dt{};
    (void)rk4_step_6dof(
        s0, -0.002, km,
        [&](const State6DOF<double>& s) { return eval_vlm_aero(s, vlm); },
        diag_dt);
    if (diag_dt.rigid_body_valid != 0) {
        return false;
    }

    // 7d. Degenerate VLM panel (a == b) must fail build
    HalfWingPanel<double> deg_panel{};
    deg_panel.a = {0.0, 0.05, 0.0};
    deg_panel.b = {0.0, 0.05, 0.0};
    deg_panel.cp = {-0.02, 0.05, 0.0};
    deg_panel.n = {0.0, 0.0, -1.0};
    deg_panel.area_m2 = 1e-4;
    deg_panel.chord_m = 0.05;
    VLMDesignCache<double> vlm_bad{};
    if (vlm_bad.build(1, &deg_panel, vlm.env)) {
        return false;
    }

    // 7e. High-AoA stall regime (alpha = 20 deg and 35 deg): finite, negative
    // stall margin, dissipative drag, and separated drag higher than attached
    auto eval_at_alpha_deg = [&](double deg) {
        const double rad = deg * m_pi<double>() / 180.0;
        State6DOF<double> st{};
        st.v_b = {5.0 * m_cos(rad), 0.0, 5.0 * m_sin(rad)};
        return eval_vlm_aero(st, vlm);
    };
    const Wrench6<double> w_att = eval_at_alpha_deg(8.0);
    const Wrench6<double> w_mid = eval_at_alpha_deg(20.0);
    const Wrench6<double> w_deep = eval_at_alpha_deg(35.0);
    if (!is_finite_vec(w_mid.force_b) || !is_finite_vec(w_deep.force_b) ||
        w_mid.stall_margin_deg >= 0.0 || w_deep.stall_margin_deg >= 0.0 ||
        norm(w_deep.drag_b) <= norm(w_att.drag_b)) {
        return false;
    }

    // 7f. Non-zero sideslip (+/-beta) antisymmetry
    State6DOF<double> sp{};
    sp.v_b = {5.0, 0.5, 0.4};
    State6DOF<double> sm{};
    sm.v_b = {5.0, -0.5, 0.4};
    const Wrench6<double> wp = eval_vlm_aero(sp, vlm);
    const Wrench6<double> wm = eval_vlm_aero(sm, vlm);
    sideslip_antisym_err = 0.0;
    sideslip_antisym_err =
        m_max(sideslip_antisym_err, m_abs(wp.force_b.y + wm.force_b.y));
    sideslip_antisym_err =
        m_max(sideslip_antisym_err, m_abs(wp.moment_b.x + wm.moment_b.x));
    sideslip_antisym_err =
        m_max(sideslip_antisym_err, m_abs(wp.moment_b.z + wm.moment_b.z));
    sideslip_antisym_err =
        m_max(sideslip_antisym_err, m_abs(wp.force_b.x - wm.force_b.x));
    sideslip_antisym_err =
        m_max(sideslip_antisym_err, m_abs(wp.force_b.z - wm.force_b.z));
    sideslip_antisym_err =
        m_max(sideslip_antisym_err, m_abs(wp.moment_b.y - wm.moment_b.y));

    return sideslip_antisym_err <= 1e-12;
}

}  // namespace

int main(int argc, char** argv) {
    const bool json_mode = (argc > 1 && std::strcmp(argv[1], "--json") == 0);

    double c1_e = 0.0, c1_para = 0.0, c1_munk = 0.0;
    const bool ok1 = run_check1_zero_air(c1_e, c1_para, c1_munk);

    double c2_drag = 0.0, c2_damp = 0.0, c2_bal = 0.0, c2_eps = 0.0;
    const bool ok2 = run_check2_work_energy(c2_drag, c2_damp, c2_bal, c2_eps);

    double c3_fy = 0.0, c3_mx = 0.0, c3_mz = 0.0;
    const bool ok3 = run_check3_symmetry(c3_fy, c3_mx, c3_mz);

    double c4_v = 0.0, c4_a = 0.0, c4_g = 0.0, c4_cm = 0.0, c4_res = 0.0;
    const bool ok4 = run_check4_steady_trim(c4_v, c4_a, c4_g, c4_cm, c4_res);

    double c5_ord = 0.0;
    const bool ok5 = run_check5_rk4_convergence(c5_ord);

    double f32_err = 0.0, f32_qerr = 0.0;
    const bool ok6 = run_float32_parity_check(f32_err, f32_qerr);

    double c7_beta_err = 0.0;
    const bool ok7 = run_negative_and_regime_checks(c7_beta_err);

    const bool all_ok = ok1 && ok2 && ok3 && ok4 && ok5 && ok6 && ok7;

    if (json_mode) {
        std::printf(
            "{"
            "\"all_passed\":%s,"
            "\"check1_zero_air\":{\"passed\":%s,\"max_rel_energy_err\":%.3e,"
            "\"max_parabola_err_m\":%.3e,\"munk_power_err\":%.3e},"
            "\"check2_work_energy\":{\"passed\":%s,\"max_drag_power\":%.3e,"
            "\"max_damp_power\":%.3e,\"work_balance_rel_err\":%.3e,"
            "\"eps_lift_rel_diff\":%.4f},"
            "\"check3_symmetry\":{\"passed\":%s,\"max_fy_n\":%.3e,"
            "\"max_mx_nm\":%.3e,\"max_mz_nm\":%.3e},"
            "\"check4_steady_trim\":{\"passed\":%s,\"v_trim_mps\":%.4f,"
            "\"alpha_trim_deg\":%.4f,\"gamma_trim_deg\":%.4f,"
            "\"dcm_dalpha\":%.4f,\"max_trim_residual\":%.3e},"
            "\"check5_rk4_convergence\":{\"passed\":%s,\"observed_order\":%.4f},"
            "\"float32_l2_parity\":{\"passed\":%s,\"max_l2_rel_err\":%.3e,"
            "\"max_quat_norm_err\":%.3e},"
            "\"negative_and_regimes\":{\"passed\":%s,\"sideslip_antisym_err\":%.3e}"
            "}\n",
            all_ok ? "true" : "false",
            ok1 ? "true" : "false", c1_e, c1_para, c1_munk,
            ok2 ? "true" : "false", c2_drag, c2_damp, c2_bal, c2_eps,
            ok3 ? "true" : "false", c3_fy, c3_mx, c3_mz,
            ok4 ? "true" : "false", c4_v, c4_a, c4_g, c4_cm, c4_res,
            ok5 ? "true" : "false", c5_ord,
            ok6 ? "true" : "false", f32_err, f32_qerr,
            ok7 ? "true" : "false", c7_beta_err);
    } else {
        std::printf("[GATE-A PHYSICS] Check1(zero_air)=%s (dE/E0=%.2e, para=%.2e, munk=%.2e)\n",
                    ok1 ? "PASS" : "FAIL", c1_e, c1_para, c1_munk);
        std::printf("[GATE-A PHYSICS] Check2(work_energy)=%s (bal=%.2e, eps_diff=%.3f)\n",
                    ok2 ? "PASS" : "FAIL", c2_bal, c2_eps);
        std::printf("[GATE-A PHYSICS] Check3(symmetry)=%s (|Mx|=%.2e, |Mz|=%.2e)\n",
                    ok3 ? "PASS" : "FAIL", c3_mx, c3_mz);
        std::printf("[GATE-A PHYSICS] Check4(steady_trim)=%s (V=%.2f m/s, a=%.2f deg, g=%.2f deg, dCm/da=%.3f, res=%.2e)\n",
                    ok4 ? "PASS" : "FAIL", c4_v, c4_a, c4_g, c4_cm, c4_res);
        std::printf("[GATE-A PHYSICS] Check5(rk4_order)=%s (order=%.3f)\n",
                    ok5 ? "PASS" : "FAIL", c5_ord);
        std::printf("[GATE-A PHYSICS] Check6(float32_L2)=%s (rel=%.2e, q_err=%.2e)\n",
                    ok6 ? "PASS" : "FAIL", f32_err, f32_qerr);
        std::printf("[GATE-A PHYSICS] Check7(neg_regimes)=%s (beta_err=%.2e)\n",
                    ok7 ? "PASS" : "FAIL", c7_beta_err);
    }
    return all_ok ? 0 : 1;
}
