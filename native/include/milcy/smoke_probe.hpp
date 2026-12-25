// Single <typename Real> physics-free smoke probe kernel (ADR-3 / T-12).
// Strictly avoids implicit FP64 promotions when Real == float.

#pragma once

#include <cmath>
#include <cstddef>
#include <type_traits>

#ifdef MILCY_HAS_EIGEN
#include <Eigen/Core>
#endif

#if defined(__CUDACC__)
#define MILCY_HD __host__ __device__
#else
#define MILCY_HD
#endif

namespace milcy {

template <typename Real>
MILCY_HD inline Real math_sqrt(Real x) noexcept {
    static_assert(std::is_floating_point_v<Real>, "Real must be float or double");
#if defined(__CUDA_ARCH__)
    if constexpr (std::is_same_v<Real, float>) {
        return ::sqrtf(x);
    } else {
        return ::sqrt(x);
    }
#else
    return std::sqrt(x);
#endif
}

template <typename Real>
MILCY_HD inline Real math_sin(Real x) noexcept {
    static_assert(std::is_floating_point_v<Real>, "Real must be float or double");
#if defined(__CUDA_ARCH__)
    if constexpr (std::is_same_v<Real, float>) {
        return ::sinf(x);
    } else {
        return ::sin(x);
    }
#else
    return std::sin(x);
#endif
}

template <typename Real>
MILCY_HD inline Real math_cos(Real x) noexcept {
    static_assert(std::is_floating_point_v<Real>, "Real must be float or double");
#if defined(__CUDA_ARCH__)
    if constexpr (std::is_same_v<Real, float>) {
        return ::cosf(x);
    } else {
        return ::cos(x);
    }
#else
    return std::cos(x);
#endif
}

// Physics-free linear + division + sqrt + sin/cos probe for Stage N0 (T-12).
template <typename Real>
MILCY_HD inline Real smoke_probe_scalar(Real x, Real a, Real b) noexcept {
    static_assert(std::is_floating_point_v<Real>, "Real must be float or double");
    const Real lin = a * x + b;
    const Real denom = Real(1) + lin * lin;
    const Real norm = math_sqrt(denom);
    const Real s = math_sin(lin);
    const Real c = math_cos(lin);
    return (lin / norm) + Real(0.25) * (s * c);
}

// CPU SoA batch entrypoints (declared here, defined in smoke_probe_cpu.cpp).
void smoke_probe_cpu_f64(
    const double* x,
    double* out,
    std::size_t n,
    double a,
    double b
);

void smoke_probe_cpu_f32(
    const float* x,
    float* out,
    std::size_t n,
    float a,
    float b
);

// Returns true iff host rounding mode is FE_TONEAREST.
bool host_rounding_is_tonearest() noexcept;

}  // namespace milcy
