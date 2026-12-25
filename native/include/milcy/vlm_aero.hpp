#pragma once

// Stage P0 Symmetric / Antisymmetric Mode-Decomposed VLM Aerodynamics
// (REQ-PHY-001/002/003, T-10 sec 2.1):
// - Half-wing panel cap N <= 64 (recommended N <= 32).
// - Precomputes symmetric & antisymmetric N x N AIC LU once per design ->
//   6-DOF linear circulation operator K_gamma[N][6] (zero O(N^3) in RHS!).
// - Per-RHS O(N) evaluation with C^2 quintic high-AoA stall blending,
//   separated drag floor (~ sin^2 alpha), laminar C_D0(Re), and exact
//   left/right mirror summation (beta = 0 roll/yaw moment <= 1e-10 N*m).

#include <cstdint>

#include "milcy/kirchhoff_6dof.hpp"
#include "milcy/math_ops.hpp"

namespace milcy {

constexpr int kMaxHalfPanels = 64;

template <typename Real>
struct HalfWingPanel {
    Vec3<Real> a{};      // Inboard bound vortex endpoint (FRD, y >= 0) [m]
    Vec3<Real> b{};      // Outboard bound vortex endpoint (FRD, y >= 0) [m]
    Vec3<Real> cp{};     // 3/4-chord collocation point (FRD, y >= 0) [m]
    Vec3<Real> n{};      // Unit panel normal (upward ~ -z_b in FRD)
    Real area_m2{Real(0)};
    Real chord_m{Real(0.05)};
};

template <typename Real>
struct AeroEnvParams {
    Real rho_kgm3{Real(1.225)};
    Real nu_m2ps{Real(1.5e-5)};
    Real core_eps_m{Real(2.0e-3)};
    Real s_ref_m2{Real(0.025)};
    Real c_ref_m{Real(0.15)};
    Real b_ref_m{Real(0.16)};
    Real cd0_base{Real(0.018)};
    Real cd_sep_max{Real(1.15)};
    Real stall_start_deg{Real(16.0)};
    Real stall_end_deg{Real(28.0)};
    Real cm0_trim{Real(0.035)};
    Real c_damp_p{Real(0.18)};
    Real c_damp_q{Real(0.22)};
    Real c_damp_r{Real(0.08)};
};

// Regularized Biot-Savart induced velocity by a finite vortex segment p1 -> p2
// with unit circulation (Gamma = 1) and core radius eps.
template <typename Real>
MILCY_HD inline Vec3<Real> biot_savart_segment(const Vec3<Real>& x,
                                               const Vec3<Real>& p1,
                                               const Vec3<Real>& p2,
                                               Real eps) noexcept {
    const Vec3<Real> r1 = x - p1;
    const Vec3<Real> r2 = x - p2;
    const Vec3<Real> r0 = p2 - p1;
    const Vec3<Real> c = cross(r1, r2);
    const Real r1_n = norm(r1);
    const Real r2_n = norm(r2);
    const Real eps2 = eps * eps;
    const Real denom = norm2(c) + eps2 * norm2(r0);
    if (denom <= Real(1e-24) || r1_n <= Real(1e-12) || r2_n <= Real(1e-12)) {
        return {Real(0), Real(0), Real(0)};
    }
    const Real factor =
        (dot(r0, r1) / r1_n - dot(r0, r2) / r2_n) / (Real(4) * m_pi<Real>() * denom);
    return c * factor;
}

// Semi-infinite trailing vortex starting at p0 going aft along -x_b in FRD
// with unit circulation (sign = +1 means directed along -x_b, -1 along +x_b).
template <typename Real>
MILCY_HD inline Vec3<Real> biot_savart_semi_inf_aft(const Vec3<Real>& x,
                                                    const Vec3<Real>& p0,
                                                    Real dir_sign,
                                                    Real eps) noexcept {
    // Direction unit vector d = (-1, 0, 0) in FRD (wake goes aft)
    const Vec3<Real> d{Real(-1), Real(0), Real(0)};
    const Vec3<Real> r = x - p0;
    const Real r_n = norm(r);
    const Vec3<Real> c = cross(d, r);
    const Real c2 = norm2(c) + eps * eps;
    if (c2 <= Real(1e-24) || r_n <= Real(1e-12)) {
        return {Real(0), Real(0), Real(0)};
    }
    const Real proj = dot(d, r) / r_n;  // in [-1, 1]
    const Real factor =
        dir_sign * (Real(1) + proj) / (Real(4) * m_pi<Real>() * c2);
    return c * factor;
}

// Horseshoe vortex induced velocity (unit Gamma) for panel (a -> b):
// trailing leg in (-x_b to a), bound leg (a -> b), trailing leg out (b to -x_b).
template <typename Real>
MILCY_HD inline Vec3<Real> horseshoe_induced_vel(const Vec3<Real>& x,
                                                 const Vec3<Real>& a,
                                                 const Vec3<Real>& b,
                                                 Real eps) noexcept {
    const Vec3<Real> v_bound = biot_savart_segment(x, a, b, eps);
    const Vec3<Real> v_leg_b = biot_savart_semi_inf_aft(x, b, Real(1), eps);
    const Vec3<Real> v_leg_a = biot_savart_semi_inf_aft(x, a, Real(-1), eps);
    return v_bound + v_leg_b + v_leg_a;
}

template <typename Real>
MILCY_HD inline Vec3<Real> mirror_y(const Vec3<Real>& v) noexcept {
    return {v.x, -v.y, v.z};
}

// Partial-pivoting Gaussian elimination for dense N x N system A * X = B
// with M right-hand sides (N <= kMaxHalfPanels). Host-side design precompute.
template <typename Real>
inline bool solve_linear_multi_rhs(int n,
                                   int m_rhs,
                                   Real A[kMaxHalfPanels][kMaxHalfPanels],
                                   Real B[kMaxHalfPanels][3],
                                   Real& max_pivot_ratio_out) noexcept {
    Real max_piv = Real(0);
    Real min_piv = Real(1e30);
    for (int col = 0; col < n; ++col) {
        if (!m_isfinite(A[col][col])) {
            return false;
        }
        int piv = col;
        Real best = m_abs(A[col][col]);
        for (int r = col + 1; r < n; ++r) {
            if (!m_isfinite(A[r][col])) {
                return false;
            }
            const Real val = m_abs(A[r][col]);
            if (val > best) {
                best = val;
                piv = r;
            }
        }
        if (!m_isfinite(best) || best <= Real(1e-12)) {
            return false;
        }
        if (best > max_piv) {
            max_piv = best;
        }
        if (best < min_piv) {
            min_piv = best;
        }
        if (piv != col) {
            for (int c = col; c < n; ++c) {
                const Real tmp = A[col][c];
                A[col][c] = A[piv][c];
                A[piv][c] = tmp;
            }
            for (int j = 0; j < m_rhs; ++j) {
                const Real tmp = B[col][j];
                B[col][j] = B[piv][j];
                B[piv][j] = tmp;
            }
        }
        const Real diag = A[col][col];
        for (int r = col + 1; r < n; ++r) {
            const Real f = A[r][col] / diag;
            A[r][col] = Real(0);
            for (int c = col + 1; c < n; ++c) {
                A[r][c] -= f * A[col][c];
            }
            for (int j = 0; j < m_rhs; ++j) {
                B[r][j] -= f * B[col][j];
            }
        }
    }
    for (int r = n - 1; r >= 0; --r) {
        const Real diag = A[r][r];
        if (!m_isfinite(diag) || m_abs(diag) <= Real(1e-12)) {
            return false;
        }
        for (int j = 0; j < m_rhs; ++j) {
            Real sum = B[r][j];
            for (int c = r + 1; c < n; ++c) {
                sum -= A[r][c] * B[c][j];
            }
            B[r][j] = sum / diag;
            if (!m_isfinite(B[r][j])) {
                return false;
            }
        }
    }
    max_pivot_ratio_out = (min_piv > Real(0)) ? (max_piv / min_piv) : Real(1e30);
    return m_isfinite(max_pivot_ratio_out);
}

// Precomputed per-design VLM cache: stores half-wing panels + 6-DOF linear
// circulation operator K_gamma[N][6] (columns: [u, v, w, p, q, r]).
template <typename Real>
struct VLMDesignCache {
    int n_panels{0};
    HalfWingPanel<Real> panels[kMaxHalfPanels]{};
    // K_gamma[i][0..5]: right-wing panel i circulation per unit [u,v,w,p,q,r]
    // Symmetric modes: cols {0(u), 2(w), 4(q)}; Antisymmetric: cols {1(v), 3(p), 5(r)}.
    Real K_gamma[kMaxHalfPanels][6]{};
    Real cond_sym{Real(0)};
    Real cond_anti{Real(0)};
    AeroEnvParams<Real> env{};
    uint8_t valid{0};

    // Host-side design precomputation (called ONCE per design, never in RHS).
    inline bool build(int n,
                      const HalfWingPanel<Real>* in_panels,
                      const AeroEnvParams<Real>& env_in) noexcept {
        valid = 0;
        if (n < 1 || n > kMaxHalfPanels || in_panels == nullptr) {
            return false;
        }
        // Fail-closed validation on AeroEnvParams
        if (!m_isfinite(env_in.rho_kgm3) || env_in.rho_kgm3 < Real(0) ||
            !m_isfinite(env_in.nu_m2ps) || env_in.nu_m2ps <= Real(0) ||
            !m_isfinite(env_in.core_eps_m) || env_in.core_eps_m <= Real(0) ||
            !m_isfinite(env_in.s_ref_m2) || env_in.s_ref_m2 <= Real(0) ||
            !m_isfinite(env_in.c_ref_m) || env_in.c_ref_m <= Real(0) ||
            !m_isfinite(env_in.b_ref_m) || env_in.b_ref_m <= Real(0) ||
            !m_isfinite(env_in.cd0_base) || env_in.cd0_base < Real(0) ||
            !m_isfinite(env_in.cd_sep_max) || env_in.cd_sep_max < Real(0) ||
            !m_isfinite(env_in.stall_start_deg) ||
            !m_isfinite(env_in.stall_end_deg) ||
            env_in.stall_start_deg <= Real(0) ||
            env_in.stall_end_deg <= env_in.stall_start_deg ||
            !m_isfinite(env_in.cm0_trim) || !m_isfinite(env_in.c_damp_p) ||
            !m_isfinite(env_in.c_damp_q) || !m_isfinite(env_in.c_damp_r) ||
            env_in.c_damp_p < Real(0) || env_in.c_damp_q < Real(0) ||
            env_in.c_damp_r < Real(0)) {
            return false;
        }
        n_panels = n;
        env = env_in;
        for (int i = 0; i < n; ++i) {
            const HalfWingPanel<Real>& p = in_panels[i];
            if (!is_finite_vec(p.a) || !is_finite_vec(p.b) ||
                !is_finite_vec(p.cp) || !is_finite_vec(p.n) ||
                !m_isfinite(p.area_m2) || !m_isfinite(p.chord_m) ||
                p.area_m2 <= Real(0) || p.chord_m <= Real(0) ||
                norm(p.b - p.a) <= Real(1e-9) ||
                m_abs(norm(p.n) - Real(1)) > Real(1e-3)) {
                return false;
            }
            panels[i] = p;
        }

        Real A_sym[kMaxHalfPanels][kMaxHalfPanels]{};
        Real A_anti[kMaxHalfPanels][kMaxHalfPanels]{};
        for (int i = 0; i < n; ++i) {
            const Vec3<Real>& x = panels[i].cp;
            const Vec3<Real>& ni = panels[i].n;
            for (int j = 0; j < n; ++j) {
                const Vec3<Real> vr = horseshoe_induced_vel(
                    x, panels[j].a, panels[j].b, env.core_eps_m);
                // Mirrored left-wing panel has bound vortex from b_L -> a_L
                // so positive circulation gives upward lift on both wings.
                const Vec3<Real> a_l = mirror_y(panels[j].b);
                const Vec3<Real> b_l = mirror_y(panels[j].a);
                const Vec3<Real> vl =
                    horseshoe_induced_vel(x, a_l, b_l, env.core_eps_m);
                A_sym[i][j] = dot(vr + vl, ni);
                A_anti[i][j] = dot(vr - vl, ni);
            }
        }

        // Tangency condition: (V_ind + V_air) . n = 0, where V_air = -(v_b + omega x r)
        // => A * Gamma = (v_b + omega x r) . n
        Real B_sym[kMaxHalfPanels][3]{};   // cols: u(0), w(2), q(4)
        Real B_anti[kMaxHalfPanels][3]{};  // cols: v(1), p(3), r(5)
        for (int i = 0; i < n; ++i) {
            const Vec3<Real>& r = panels[i].cp;
            const Vec3<Real>& ni = panels[i].n;
            // Unit basis v_b = e_x, e_y, e_z
            B_sym[i][0] = ni.x;
            B_anti[i][0] = ni.y;
            B_sym[i][1] = ni.z;
            // Unit basis omega_b = e_x (p), e_y (q), e_z (r) -> (e_k x r) . n
            B_anti[i][1] = dot(cross(Vec3<Real>{Real(1), Real(0), Real(0)}, r), ni);
            B_sym[i][2] = dot(cross(Vec3<Real>{Real(0), Real(1), Real(0)}, r), ni);
            B_anti[i][2] = dot(cross(Vec3<Real>{Real(0), Real(0), Real(1)}, r), ni);
        }

        if (!solve_linear_multi_rhs(n, 3, A_sym, B_sym, cond_sym)) {
            return false;
        }
        if (!solve_linear_multi_rhs(n, 3, A_anti, B_anti, cond_anti)) {
            return false;
        }
        const Real max_cond = (sizeof(Real) <= 4) ? Real(1e6) : Real(1e8);
        if (cond_sym > max_cond || cond_anti > max_cond) {
            return false;
        }

        for (int i = 0; i < n; ++i) {
            K_gamma[i][0] = B_sym[i][0];   // u
            K_gamma[i][1] = B_anti[i][0];  // v
            K_gamma[i][2] = B_sym[i][1];   // w
            K_gamma[i][3] = B_anti[i][1];  // p
            K_gamma[i][4] = B_sym[i][2];   // q
            K_gamma[i][5] = B_anti[i][2];  // r
        }
        valid = 1;
        return true;
    }
};

// C^2 quintic smootherstep in [0, 1]: 6t^5 - 15t^4 + 10t^3
// (continuous first and second derivatives for smooth RK4 integration)
template <typename Real>
MILCY_HD inline Real smootherstep_c2(Real edge0, Real edge1, Real x) noexcept {
    const Real span = m_max(edge1 - edge0, Real(1e-6));
    const Real t = m_clamp((x - edge0) / span, Real(0), Real(1));
    return t * t * t * (t * (t * Real(6) - Real(15)) + Real(10));
}

// Per-RHS O(N) aerodynamic evaluation (zero O(N^3) inside RHS).
template <typename Real>
MILCY_HD inline Wrench6<Real> eval_vlm_aero(
    const State6DOF<Real>& s, const VLMDesignCache<Real>& cache) noexcept {
    Wrench6<Real> out{};
    const Real rho = cache.env.rho_kgm3;
    if (!cache.valid || !m_isfinite(rho) || rho <= Real(0) ||
        !is_finite_vec(s.v_b) || !is_finite_vec(s.omega_b)) {
        return out;
    }

    const Real speed = norm(s.v_b);
    if (!m_isfinite(speed) || speed <= Real(1e-6)) {
        return out;
    }
    const Real q_dyn = Real(0.5) * rho * speed * speed;
    out.q_dyn_pa = q_dyn;

    // Smooth angle of attack alpha = atan2(w, u) in FRD (well-defined since speed > 1e-6)
    const Real alpha_rad = m_atan2(s.v_b.z, s.v_b.x);
    const Real abs_alpha_deg = m_abs(alpha_rad) * (Real(180) / m_pi<Real>());
    out.stall_margin_deg = cache.env.stall_start_deg - abs_alpha_deg;

    // C^2 high-AoA stall blending factor in [0, 1] (0 = attached, 1 = deep stall)
    const Real stall_blend = smootherstep_c2(
        cache.env.stall_start_deg, cache.env.stall_end_deg, abs_alpha_deg);
    const Real attached_gain = Real(1) - Real(0.65) * stall_blend;

    Vec3<Real> f_vlm{Real(0), Real(0), Real(0)};
    Vec3<Real> m_vlm{Real(0), Real(0), Real(0)};

    for (int i = 0; i < cache.n_panels; ++i) {
        const HalfWingPanel<Real>& p = cache.panels[i];
        // Symmetric & antisymmetric circulation decomposition
        const Real g_sym = cache.K_gamma[i][0] * s.v_b.x +
                           cache.K_gamma[i][2] * s.v_b.z +
                           cache.K_gamma[i][4] * s.omega_b.y;
        const Real g_anti = cache.K_gamma[i][1] * s.v_b.y +
                            cache.K_gamma[i][3] * s.omega_b.x +
                            cache.K_gamma[i][5] * s.omega_b.z;

        const Real gamma_r = attached_gain * (g_sym + g_anti);
        const Real gamma_l = attached_gain * (g_sym - g_anti);

        // Right-wing panel force via Kutta-Joukowski: F = rho * V_air x (Gamma * dl)
        const Vec3<Real> r_mid_r = (p.a + p.b) * Real(0.5);
        const Vec3<Real> v_air_r = -(s.v_b + cross(s.omega_b, r_mid_r));
        const Vec3<Real> dl_r = p.b - p.a;
        const Vec3<Real> f_r = cross(v_air_r, dl_r) * (rho * gamma_r);
        const Vec3<Real> m_r = cross(r_mid_r, f_r);

        // Mirrored left-wing panel (exact mirror guarantees beta=0 symmetry)
        const Vec3<Real> a_l = mirror_y(p.b);
        const Vec3<Real> b_l = mirror_y(p.a);
        const Vec3<Real> r_mid_l = (a_l + b_l) * Real(0.5);
        const Vec3<Real> v_air_l = -(s.v_b + cross(s.omega_b, r_mid_l));
        const Vec3<Real> dl_l = b_l - a_l;
        const Vec3<Real> f_l = cross(v_air_l, dl_l) * (rho * gamma_l);
        const Vec3<Real> m_l = cross(r_mid_l, f_l);

        f_vlm += (f_r + f_l);
        m_vlm += (m_r + m_l);
    }

    // Parasitic + laminar Re-scaled C_D0 + induced drag + separated sin^2(alpha) floor
    const Real re =
        m_max(Real(1e3), speed * cache.env.c_ref_m / cache.env.nu_m2ps);
    const Real cd0_laminar =
        cache.env.cd0_base + Real(1.328) / m_sqrt(re);
    const Real sin_a = m_sin(alpha_rad);
    const Real cd_sep = cache.env.cd_sep_max * sin_a * sin_a * stall_blend;

    // Induced drag from lift component perpendicular to v_b
    const Vec3<Real> v_hat = s.v_b / speed;
    const Vec3<Real> f_lift_vec = f_vlm - v_hat * dot(f_vlm, v_hat);
    const Real lift_mag = norm(f_lift_vec);
    const Real cl_est = lift_mag / m_max(q_dyn * cache.env.s_ref_m2, Real(1e-9));
    const Real ar = m_max(
        Real(1e-3),
        (cache.env.b_ref_m * cache.env.b_ref_m) /
            m_max(cache.env.s_ref_m2, Real(1e-9)));
    const Real cdi = (cl_est * cl_est) / (m_pi<Real>() * Real(0.85) * ar);

    const Real drag_mag =
        q_dyn * cache.env.s_ref_m2 * (cd0_laminar + cdi + cd_sep);
    // Pure dissipative drag strictly opposes body velocity v_b -> v_b . F_drag <= 0
    const Vec3<Real> f_drag = -v_hat * drag_mag;

    // Static pitch trim reflex (cm0_trim)
    const Real m_trim_y =
        q_dyn * cache.env.s_ref_m2 * cache.env.c_ref_m * cache.env.cm0_trim;

    // Pure dissipative rotational damping strictly opposes omega_b -> omega . M_damp <= 0
    const Real b_over_2v = cache.env.b_ref_m / (Real(2) * speed);
    const Real c_over_2v = cache.env.c_ref_m / (Real(2) * speed);
    const Vec3<Real> m_damp{
        -q_dyn * cache.env.s_ref_m2 * cache.env.b_ref_m * cache.env.c_damp_p *
            (s.omega_b.x * b_over_2v),
        -q_dyn * cache.env.s_ref_m2 * cache.env.c_ref_m * cache.env.c_damp_q *
            (s.omega_b.y * c_over_2v),
        -q_dyn * cache.env.s_ref_m2 * cache.env.b_ref_m * cache.env.c_damp_r *
            (s.omega_b.z * b_over_2v),
    };

    out.drag_b = f_drag;
    out.damp_b = m_damp;
    out.force_b = f_vlm + f_drag;
    out.moment_b = m_vlm + Vec3<Real>{Real(0), m_trim_y, Real(0)} + m_damp;
    return out;
}

}  // namespace milcy
