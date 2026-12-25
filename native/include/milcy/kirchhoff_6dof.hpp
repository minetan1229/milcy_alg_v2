#pragma once

// Kirchhoff 6x6 coupled 6DOF rigid-body + added-mass dynamics & fixed-step RK4
// integrator in NED inertial / FRD body coordinates (REQ-PHY-001, T-10 sec 2.1).

#include <cstdint>

#include "milcy/math_ops.hpp"

namespace milcy {

template <typename Real>
struct RigidBodyParams {
    Real mass_kg{Real(4.9896e-3)};
    Real I_xx{Real(1.2e-5)};
    Real I_yy{Real(2.4e-5)};
    Real I_zz{Real(3.4e-5)};
    Real I_xz{Real(0)};
    Real g_mps2{Real(9.80665)};
    Mat6<Real> M_added{};  // Symmetric positive semi-definite 6x6 added mass
};

template <typename Real>
struct State6DOF {
    Vec3<Real> p_I{};      // Inertial NED position [m] (+x N/fwd, +y E/right, +z down)
    Vec3<Real> v_b{};      // Body FRD velocity [m/s]
    Quat<Real> q_bi{};     // Body-to-inertial unit quaternion [w, x, y, z]
    Vec3<Real> omega_b{};  // Body FRD angular velocity [rad/s]
};

template <typename Real>
struct Wrench6 {
    Vec3<Real> force_b{};   // Total body-frame aero force [N]
    Vec3<Real> moment_b{};  // Total body-frame aero moment about CG [N*m]
    Vec3<Real> drag_b{};    // Pure dissipative drag component [N]
    Vec3<Real> damp_b{};    // Pure dissipative rotational damping component [N*m]
    Real q_dyn_pa{Real(0)};
    Real stall_margin_deg{Real(90)};
};

// Stage 2 extensibility diagnostics (REQ-PHY-003). Uses uint8_t flags at tail
// for clean ABI alignment. max_energy_excess is populated by outer trajectory
// callers when tracking energy balance across multi-step runs.
template <typename Real>
struct StepDiagnostics {
    Real max_quat_norm_err{Real(0)};
    Real q_max_pa{Real(0)};
    Real min_stall_margin_deg{Real(90)};
    Real max_energy_excess{Real(0)};
    uint8_t rigid_body_valid{1};
};

template <typename Real>
struct KirchhoffModel {
    RigidBodyParams<Real> params{};
    Mat6<Real> M_rb{};
    Mat6<Real> M_tot{};
    Mat6<Real> L_tot{};  // Cholesky factor of M_tot
    uint8_t valid{0};

    MILCY_HD inline bool init(const RigidBodyParams<Real>& p) noexcept {
        params = p;
        valid = 0;

        if (!m_isfinite(p.mass_kg) || p.mass_kg <= Real(0)) {
            return false;
        }
        if (!m_isfinite(p.g_mps2) || p.g_mps2 < Real(0)) {
            return false;
        }
        if (!m_isfinite(p.I_xx) || !m_isfinite(p.I_yy) || !m_isfinite(p.I_zz) ||
            !m_isfinite(p.I_xz) || p.I_xx <= Real(0) || p.I_yy <= Real(0) ||
            p.I_zz <= Real(0)) {
            return false;
        }
        // Rigid-body inertia positive-definiteness & triangle inequalities
        const Real det_xz = p.I_xx * p.I_zz - p.I_xz * p.I_xz;
        if (!m_isfinite(det_xz) || det_xz <= Real(0)) {
            return false;
        }
        const Real trace_xz = p.I_xx + p.I_zz;
        const Real disc = m_sqrt(
            m_max(Real(0), trace_xz * trace_xz - Real(4) * det_xz));
        const Real I1 = Real(0.5) * (trace_xz - disc);
        const Real I3 = Real(0.5) * (trace_xz + disc);
        const Real I2 = p.I_yy;
        const Real tri_scale = Real(1) - m_tri_tol<Real>();
        if (I1 + I2 < I3 * tri_scale || I1 + I3 < I2 * tri_scale ||
            I2 + I3 < I1 * tri_scale) {
            return false;
        }

        M_rb.set_zero();
        M_rb.m[0][0] = p.mass_kg;
        M_rb.m[1][1] = p.mass_kg;
        M_rb.m[2][2] = p.mass_kg;
        M_rb.m[3][3] = p.I_xx;
        M_rb.m[4][4] = p.I_yy;
        M_rb.m[5][5] = p.I_zz;
        M_rb.m[3][5] = -p.I_xz;
        M_rb.m[5][3] = -p.I_xz;

        Mat6<Real> L_rb{};
        if (!M_rb.cholesky(L_rb)) {
            return false;
        }

        M_tot.set_zero();
        for (int i = 0; i < 6; ++i) {
            for (int j = 0; j < 6; ++j) {
                M_tot.m[i][j] = M_rb.m[i][j] + p.M_added.m[i][j];
            }
        }
        if (!M_tot.cholesky(L_tot)) {
            return false;
        }
        valid = 1;
        return true;
    }

    // Kirchhoff Coriolis + Munk moment coupling:
    //   F_k = -omega x p,   M_k = -v x p - omega x L
    // Strictly satisfies inviscid zero-power identity:
    //   v . F_k + omega . M_k == 0.
    MILCY_HD inline Vec6<Real> kirchhoff_inertial_wrench(
        const Vec3<Real>& v_b, const Vec3<Real>& omega_b) const noexcept {
        Vec6<Real> nu{};
        nu[0] = v_b.x;
        nu[1] = v_b.y;
        nu[2] = v_b.z;
        nu[3] = omega_b.x;
        nu[4] = omega_b.y;
        nu[5] = omega_b.z;

        const Vec6<Real> mom = M_tot.mul(nu);
        const Vec3<Real> p_lin{mom[0], mom[1], mom[2]};
        const Vec3<Real> L_ang{mom[3], mom[4], mom[5]};

        const Vec3<Real> f_k = -cross(omega_b, p_lin);
        const Vec3<Real> m_k = -cross(v_b, p_lin) - cross(omega_b, L_ang);

        Vec6<Real> out{};
        out[0] = f_k.x;
        out[1] = f_k.y;
        out[2] = f_k.z;
        out[3] = m_k.x;
        out[4] = m_k.y;
        out[5] = m_k.z;
        return out;
    }

    MILCY_HD inline Real total_energy(const State6DOF<Real>& s) const noexcept {
        Vec6<Real> nu{};
        nu[0] = s.v_b.x;
        nu[1] = s.v_b.y;
        nu[2] = s.v_b.z;
        nu[3] = s.omega_b.x;
        nu[4] = s.omega_b.y;
        nu[5] = s.omega_b.z;
        const Vec6<Real> mom = M_tot.mul(nu);
        Real ke = Real(0);
        for (int i = 0; i < 6; ++i) {
            ke += nu[i] * mom[i];
        }
        ke *= Real(0.5);
        // NED altitude h = -p_I.z
        const Real pe = params.mass_kg * params.g_mps2 * (-s.p_I.z);
        return ke + pe;
    }
};

template <typename Real>
struct StateDeriv6DOF {
    Vec3<Real> dp_I{};
    Vec3<Real> dv_b{};
    Quat<Real> dq_bi{Real(0), Real(0), Real(0), Real(0)};
    Vec3<Real> domega_b{};
};

template <typename Real>
MILCY_HD inline bool normalize_quat_checked(Quat<Real>& q,
                                            Real& pre_norm_err) noexcept {
    if (!q.is_finite()) {
        return false;
    }
    const Real n = q.norm();
    const Real eps = Real(1e-6);
    if (!m_isfinite(n) || n < eps) {
        return false;
    }
    pre_norm_err = m_abs(n - Real(1));
    const Real inv = Real(1) / n;
    q.w *= inv;
    q.x *= inv;
    q.y *= inv;
    q.z *= inv;
    return true;
}

template <typename Real>
MILCY_HD inline State6DOF<Real> add_scaled_state(
    const State6DOF<Real>& s, const StateDeriv6DOF<Real>& k, Real scale) noexcept {
    State6DOF<Real> out{};
    out.p_I = s.p_I + k.dp_I * scale;
    out.v_b = s.v_b + k.dv_b * scale;
    out.q_bi = {
        s.q_bi.w + k.dq_bi.w * scale,
        s.q_bi.x + k.dq_bi.x * scale,
        s.q_bi.y + k.dq_bi.y * scale,
        s.q_bi.z + k.dq_bi.z * scale,
    };
    out.omega_b = s.omega_b + k.domega_b * scale;
    return out;
}

template <typename Real, typename AeroFn>
MILCY_HD inline StateDeriv6DOF<Real> eval_rhs_6dof(
    const State6DOF<Real>& s,
    const KirchhoffModel<Real>& model,
    const AeroFn& aero_fn,
    Wrench6<Real>& wrench_out) noexcept {
    wrench_out = aero_fn(s);

    const Vec3<Real> g_I{Real(0), Real(0), model.params.g_mps2};
    const Vec3<Real> g_b = s.q_bi.rotate_i2b(g_I);
    const Vec3<Real> f_grav = g_b * model.params.mass_kg;

    const Vec6<Real> kirch = model.kirchhoff_inertial_wrench(s.v_b, s.omega_b);

    Vec6<Real> rhs{};
    rhs[0] = kirch[0] + f_grav.x + wrench_out.force_b.x;
    rhs[1] = kirch[1] + f_grav.y + wrench_out.force_b.y;
    rhs[2] = kirch[2] + f_grav.z + wrench_out.force_b.z;
    rhs[3] = kirch[3] + wrench_out.moment_b.x;
    rhs[4] = kirch[4] + wrench_out.moment_b.y;
    rhs[5] = kirch[5] + wrench_out.moment_b.z;

    const Vec6<Real> acc = Mat6<Real>::solve_cholesky(model.L_tot, rhs);

    StateDeriv6DOF<Real> d{};
    d.dp_I = s.q_bi.rotate_b2i(s.v_b);
    d.dv_b = {acc[0], acc[1], acc[2]};
    d.dq_bi = s.q_bi.derivative(s.omega_b);
    d.domega_b = {acc[3], acc[4], acc[5]};
    return d;
}

// Fixed-step RK4 with quaternion renormalization before k2..k4 and at step end.
template <typename Real, typename AeroFn>
MILCY_HD inline State6DOF<Real> rk4_step_6dof(
    const State6DOF<Real>& s0,
    Real dt,
    const KirchhoffModel<Real>& model,
    const AeroFn& aero_fn,
    StepDiagnostics<Real>& diag,
    Real* aero_work_out = nullptr) noexcept {
    if (!model.valid || !m_isfinite(dt) || dt <= Real(0) ||
        !is_finite_vec(s0.p_I) || !is_finite_vec(s0.v_b) ||
        !is_finite_vec(s0.omega_b) || !s0.q_bi.is_finite()) {
        diag.rigid_body_valid = 0;
        return s0;
    }

    auto record_aero = [&](const Wrench6<Real>& w) noexcept {
        if (w.q_dyn_pa > diag.q_max_pa) {
            diag.q_max_pa = w.q_dyn_pa;
        }
        if (w.stall_margin_deg < diag.min_stall_margin_deg) {
            diag.min_stall_margin_deg = w.stall_margin_deg;
        }
    };

    Real q_err = Real(0);
    Wrench6<Real> w1{};
    const StateDeriv6DOF<Real> k1 = eval_rhs_6dof(s0, model, aero_fn, w1);
    record_aero(w1);

    State6DOF<Real> s2 = add_scaled_state(s0, k1, dt * Real(0.5));
    if (!normalize_quat_checked(s2.q_bi, q_err)) {
        diag.rigid_body_valid = 0;
        return s0;
    }
    Wrench6<Real> w2{};
    const StateDeriv6DOF<Real> k2 = eval_rhs_6dof(s2, model, aero_fn, w2);
    record_aero(w2);

    State6DOF<Real> s3 = add_scaled_state(s0, k2, dt * Real(0.5));
    if (!normalize_quat_checked(s3.q_bi, q_err)) {
        diag.rigid_body_valid = 0;
        return s0;
    }
    Wrench6<Real> w3{};
    const StateDeriv6DOF<Real> k3 = eval_rhs_6dof(s3, model, aero_fn, w3);
    record_aero(w3);

    State6DOF<Real> s4 = add_scaled_state(s0, k3, dt);
    if (!normalize_quat_checked(s4.q_bi, q_err)) {
        diag.rigid_body_valid = 0;
        return s0;
    }
    Wrench6<Real> w4{};
    const StateDeriv6DOF<Real> k4 = eval_rhs_6dof(s4, model, aero_fn, w4);
    record_aero(w4);

    const Real sixth = dt / Real(6);
    State6DOF<Real> next{};
    next.p_I = s0.p_I + (k1.dp_I + k2.dp_I * Real(2) + k3.dp_I * Real(2) +
                         k4.dp_I) * sixth;
    next.v_b = s0.v_b + (k1.dv_b + k2.dv_b * Real(2) + k3.dv_b * Real(2) +
                         k4.dv_b) * sixth;
    next.q_bi = {
        s0.q_bi.w +
            (k1.dq_bi.w + k2.dq_bi.w * Real(2) + k3.dq_bi.w * Real(2) +
             k4.dq_bi.w) *
                sixth,
        s0.q_bi.x +
            (k1.dq_bi.x + k2.dq_bi.x * Real(2) + k3.dq_bi.x * Real(2) +
             k4.dq_bi.x) *
                sixth,
        s0.q_bi.y +
            (k1.dq_bi.y + k2.dq_bi.y * Real(2) + k3.dq_bi.y * Real(2) +
             k4.dq_bi.y) *
                sixth,
        s0.q_bi.z +
            (k1.dq_bi.z + k2.dq_bi.z * Real(2) + k3.dq_bi.z * Real(2) +
             k4.dq_bi.z) *
                sixth,
    };
    next.omega_b =
        s0.omega_b + (k1.domega_b + k2.domega_b * Real(2) +
                      k3.domega_b * Real(2) + k4.domega_b) *
                         sixth;

    if (!normalize_quat_checked(next.q_bi, q_err)) {
        diag.rigid_body_valid = 0;
        return s0;
    }
    if (q_err > diag.max_quat_norm_err) {
        diag.max_quat_norm_err = q_err;
    }

    if (!is_finite_vec(next.p_I) || !is_finite_vec(next.v_b) ||
        !is_finite_vec(next.omega_b) || !next.q_bi.is_finite()) {
        diag.rigid_body_valid = 0;
        return s0;
    }

    if (aero_work_out != nullptr) {
        const Real p1 = dot(s0.v_b, w1.force_b) + dot(s0.omega_b, w1.moment_b);
        const Real p2 = dot(s2.v_b, w2.force_b) + dot(s2.omega_b, w2.moment_b);
        const Real p3 = dot(s3.v_b, w3.force_b) + dot(s3.omega_b, w3.moment_b);
        const Real p4 = dot(s4.v_b, w4.force_b) + dot(s4.omega_b, w4.moment_b);
        *aero_work_out = (p1 + Real(2) * p2 + Real(2) * p3 + p4) * sixth;
    }

    return next;
}

}  // namespace milcy
