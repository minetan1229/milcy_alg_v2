#pragma once

// Single <typename Real> math & linear algebra primitives for CPU FP64 (Gate A)
// and CUDA FP32 (Gate B). Zero bare floating-point literals; zero unqualified
// std::sin/std::sqrt to guarantee 0-implicit-FP64 SASS on SM89 (REQ-PHY-001).

#include <cmath>
#include <cstdint>

#if defined(__CUDACC__)
#define MILCY_HD __host__ __device__
#else
#define MILCY_HD
#endif

namespace milcy {

template <typename Real>
MILCY_HD inline Real m_sin(Real x) noexcept;
template <>
MILCY_HD inline float m_sin<float>(float x) noexcept {
    return ::sinf(x);
}
template <>
MILCY_HD inline double m_sin<double>(double x) noexcept {
    return ::sin(x);
}

template <typename Real>
MILCY_HD inline Real m_cos(Real x) noexcept;
template <>
MILCY_HD inline float m_cos<float>(float x) noexcept {
    return ::cosf(x);
}
template <>
MILCY_HD inline double m_cos<double>(double x) noexcept {
    return ::cos(x);
}

template <typename Real>
MILCY_HD inline Real m_sqrt(Real x) noexcept;
template <>
MILCY_HD inline float m_sqrt<float>(float x) noexcept {
    return ::sqrtf(x);
}
template <>
MILCY_HD inline double m_sqrt<double>(double x) noexcept {
    return ::sqrt(x);
}

template <typename Real>
MILCY_HD inline Real m_atan2(Real y, Real x) noexcept;
template <>
MILCY_HD inline float m_atan2<float>(float y, float x) noexcept {
    return ::atan2f(y, x);
}
template <>
MILCY_HD inline double m_atan2<double>(double y, double x) noexcept {
    return ::atan2(y, x);
}

template <typename Real>
MILCY_HD inline Real m_abs(Real x) noexcept;
template <>
MILCY_HD inline float m_abs<float>(float x) noexcept {
    return ::fabsf(x);
}
template <>
MILCY_HD inline double m_abs<double>(double x) noexcept {
    return ::fabs(x);
}

template <typename Real>
MILCY_HD inline Real m_exp(Real x) noexcept;
template <>
MILCY_HD inline float m_exp<float>(float x) noexcept {
    return ::expf(x);
}
template <>
MILCY_HD inline double m_exp<double>(double x) noexcept {
    return ::exp(x);
}

template <typename Real>
MILCY_HD inline bool m_isfinite(Real x) noexcept {
#if defined(__CUDA_ARCH__)
    return ::isfinite(x) != 0;
#else
    return std::isfinite(x);
#endif
}

template <typename Real>
MILCY_HD inline Real m_min(Real a, Real b) noexcept {
    return (a < b) ? a : b;
}

template <typename Real>
MILCY_HD inline Real m_max(Real a, Real b) noexcept {
    return (a > b) ? a : b;
}

template <typename Real>
MILCY_HD inline Real m_clamp(Real x, Real lo, Real hi) noexcept {
    return m_min(m_max(x, lo), hi);
}

template <typename Real>
MILCY_HD inline constexpr Real m_pi() noexcept {
    return Real(3.14159265358979323846);
}

template <typename Real>
MILCY_HD inline constexpr Real m_sym_tol() noexcept {
    if constexpr (sizeof(Real) <= 4) {
        return Real(1e-5);
    } else {
        return Real(1e-10);
    }
}

template <typename Real>
MILCY_HD inline constexpr Real m_tri_tol() noexcept {
    if constexpr (sizeof(Real) <= 4) {
        return Real(1e-5);
    } else {
        return Real(1e-9);
    }
}

template <typename Real>
struct Vec3 {
    Real x{Real(0)};
    Real y{Real(0)};
    Real z{Real(0)};

    MILCY_HD constexpr Vec3() noexcept = default;
    MILCY_HD constexpr Vec3(Real x_, Real y_, Real z_) noexcept
        : x(x_), y(y_), z(z_) {}

    MILCY_HD inline Vec3 operator+(const Vec3& o) const noexcept {
        return {x + o.x, y + o.y, z + o.z};
    }
    MILCY_HD inline Vec3 operator-(const Vec3& o) const noexcept {
        return {x - o.x, y - o.y, z - o.z};
    }
    MILCY_HD inline Vec3 operator-() const noexcept { return {-x, -y, -z}; }
    MILCY_HD inline Vec3 operator*(Real s) const noexcept {
        return {x * s, y * s, z * s};
    }
    MILCY_HD inline Vec3 operator/(Real s) const noexcept {
        return {x / s, y / s, z / s};
    }
    MILCY_HD inline Vec3& operator+=(const Vec3& o) noexcept {
        x += o.x;
        y += o.y;
        z += o.z;
        return *this;
    }
};

template <typename Real>
MILCY_HD inline Vec3<Real> operator*(Real s, const Vec3<Real>& v) noexcept {
    return {s * v.x, s * v.y, s * v.z};
}

template <typename Real>
MILCY_HD inline Real dot(const Vec3<Real>& a, const Vec3<Real>& b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

template <typename Real>
MILCY_HD inline Vec3<Real> cross(const Vec3<Real>& a,
                                 const Vec3<Real>& b) noexcept {
    return {
        a.y * b.z - a.z * b.y,
        a.z * b.x - a.x * b.z,
        a.x * b.y - a.y * b.x,
    };
}

template <typename Real>
MILCY_HD inline Real norm2(const Vec3<Real>& v) noexcept {
    return dot(v, v);
}

template <typename Real>
MILCY_HD inline Real norm(const Vec3<Real>& v) noexcept {
    return m_sqrt(norm2(v));
}

template <typename Real>
MILCY_HD inline bool is_finite_vec(const Vec3<Real>& v) noexcept {
    return m_isfinite(v.x) && m_isfinite(v.y) && m_isfinite(v.z);
}

// Body-to-inertial quaternion q_bi = [w, x, y, z] (FRD -> NED).
template <typename Real>
struct Quat {
    Real w{Real(1)};
    Real x{Real(0)};
    Real y{Real(0)};
    Real z{Real(0)};

    MILCY_HD constexpr Quat() noexcept = default;
    MILCY_HD constexpr Quat(Real w_, Real x_, Real y_, Real z_) noexcept
        : w(w_), x(x_), y(y_), z(z_) {}

    MILCY_HD inline Real norm() const noexcept {
        return m_sqrt(w * w + x * x + y * y + z * z);
    }

    MILCY_HD inline bool is_finite() const noexcept {
        return m_isfinite(w) && m_isfinite(x) && m_isfinite(y) && m_isfinite(z);
    }

    // Rotate vector from body (FRD) to inertial (NED): v_I = R_bi * v_b
    MILCY_HD inline Vec3<Real> rotate_b2i(const Vec3<Real>& v) const noexcept {
        const Real two = Real(2);
        const Real xx = x * x;
        const Real yy = y * y;
        const Real zz = z * z;
        const Real xy = x * y;
        const Real xz = x * z;
        const Real yz = y * z;
        const Real wx = w * x;
        const Real wy = w * y;
        const Real wz = w * z;
        return {
            (Real(1) - two * (yy + zz)) * v.x + two * (xy - wz) * v.y +
                two * (xz + wy) * v.z,
            two * (xy + wz) * v.x + (Real(1) - two * (xx + zz)) * v.y +
                two * (yz - wx) * v.z,
            two * (xz - wy) * v.x + two * (yz + wx) * v.y +
                (Real(1) - two * (xx + yy)) * v.z,
        };
    }

    // Rotate vector from inertial (NED) to body (FRD): v_b = R_bi^T * v_I
    MILCY_HD inline Vec3<Real> rotate_i2b(const Vec3<Real>& v) const noexcept {
        const Real two = Real(2);
        const Real xx = x * x;
        const Real yy = y * y;
        const Real zz = z * z;
        const Real xy = x * y;
        const Real xz = x * z;
        const Real yz = y * z;
        const Real wx = w * x;
        const Real wy = w * y;
        const Real wz = w * z;
        return {
            (Real(1) - two * (yy + zz)) * v.x + two * (xy + wz) * v.y +
                two * (xz - wy) * v.z,
            two * (xy - wz) * v.x + (Real(1) - two * (xx + zz)) * v.y +
                two * (yz + wx) * v.z,
            two * (xz + wy) * v.x + two * (yz - wx) * v.y +
                (Real(1) - two * (xx + yy)) * v.z,
        };
    }

    // Quaternion kinematic derivative: q_dot = 0.5 * q (*) [0, omega_b]
    MILCY_HD inline Quat derivative(const Vec3<Real>& omega_b) const noexcept {
        const Real half = Real(0.5);
        return {
            half * (-x * omega_b.x - y * omega_b.y - z * omega_b.z),
            half * (w * omega_b.x + y * omega_b.z - z * omega_b.y),
            half * (w * omega_b.y - x * omega_b.z + z * omega_b.x),
            half * (w * omega_b.z + x * omega_b.y - y * omega_b.x),
        };
    }

    // Build from ZYX Euler angles (yaw psi, pitch theta, roll phi) in radians.
    MILCY_HD static inline Quat from_euler_zyx(Real roll_phi,
                                               Real pitch_theta,
                                               Real yaw_psi) noexcept {
        const Real half = Real(0.5);
        const Real cr = m_cos(roll_phi * half);
        const Real sr = m_sin(roll_phi * half);
        const Real cp = m_cos(pitch_theta * half);
        const Real sp = m_sin(pitch_theta * half);
        const Real cy = m_cos(yaw_psi * half);
        const Real sy = m_sin(yaw_psi * half);
        return {
            cr * cp * cy + sr * sp * sy,
            sr * cp * cy - cr * sp * sy,
            cr * sp * cy + sr * cp * sy,
            cr * cp * sy - sr * sp * cy,
        };
    }
};

template <typename Real>
struct Vec6 {
    Real d[6]{Real(0), Real(0), Real(0), Real(0), Real(0), Real(0)};

    MILCY_HD inline Real& operator[](int i) noexcept { return d[i]; }
    MILCY_HD inline const Real& operator[](int i) const noexcept { return d[i]; }
};

template <typename Real>
struct Mat6 {
    Real m[6][6]{};

    MILCY_HD inline void set_zero() noexcept {
        for (int i = 0; i < 6; ++i) {
            for (int j = 0; j < 6; ++j) {
                m[i][j] = Real(0);
            }
        }
    }

    MILCY_HD inline Vec6<Real> mul(const Vec6<Real>& v) const noexcept {
        Vec6<Real> out{};
        for (int i = 0; i < 6; ++i) {
            Real sum = Real(0);
            for (int j = 0; j < 6; ++j) {
                sum += m[i][j] * v[j];
            }
            out[i] = sum;
        }
        return out;
    }

    // Lower-triangular Cholesky factorization A = L * L^T.
    // Fails closed on any non-finite entry (upper or lower triangle),
    // asymmetry beyond precision-aware tolerance, or non-positive pivot.
    MILCY_HD inline bool cholesky(Mat6<Real>& L) const noexcept {
        L.set_zero();
        const Real sym_tol = m_sym_tol<Real>();
        for (int i = 0; i < 6; ++i) {
            for (int j = 0; j < 6; ++j) {
                if (!m_isfinite(m[i][j])) {
                    return false;
                }
            }
        }
        for (int i = 0; i < 6; ++i) {
            for (int j = i + 1; j < 6; ++j) {
                const Real scale = m_max(m_abs(m[i][j]), m_abs(m[j][i]));
                if (m_abs(m[i][j] - m[j][i]) > sym_tol * m_max(scale, Real(1e-12))) {
                    return false;
                }
            }
        }
        for (int i = 0; i < 6; ++i) {
            for (int j = 0; j <= i; ++j) {
                Real sum = m[i][j];
                for (int k = 0; k < j; ++k) {
                    sum -= L.m[i][k] * L.m[j][k];
                }
                if (i == j) {
                    if (!m_isfinite(sum) || sum <= Real(0)) {
                        return false;
                    }
                    L.m[i][j] = m_sqrt(sum);
                } else {
                    L.m[i][j] = sum / L.m[j][j];
                }
            }
        }
        return true;
    }

    // Solve (L * L^T) x = b given Cholesky factor L.
    MILCY_HD static inline Vec6<Real> solve_cholesky(
        const Mat6<Real>& L, const Vec6<Real>& b) noexcept {
        Vec6<Real> y{};
        for (int i = 0; i < 6; ++i) {
            Real sum = b[i];
            for (int k = 0; k < i; ++k) {
                sum -= L.m[i][k] * y[k];
            }
            y[i] = sum / L.m[i][i];
        }
        Vec6<Real> x{};
        for (int i = 5; i >= 0; --i) {
            Real sum = y[i];
            for (int k = i + 1; k < 6; ++k) {
                sum -= L.m[k][i] * x[k];
            }
            x[i] = sum / L.m[i][i];
        }
        return x;
    }
};

}  // namespace milcy
