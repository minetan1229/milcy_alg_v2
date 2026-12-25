// CPU reference implementation for Stage N0 smoke probe (T-12).

#include "milcy/smoke_probe.hpp"

#include <cfenv>
#include <stdexcept>

namespace milcy {

bool host_rounding_is_tonearest() noexcept {
    return std::fegetround() == FE_TONEAREST;
}

void smoke_probe_cpu_f64(
    const double* x,
    double* out,
    std::size_t n,
    double a,
    double b
) {
    if (n > 0 && (x == nullptr || out == nullptr)) {
        throw std::invalid_argument("smoke_probe_cpu_f64: null buffer for n > 0");
    }
    if (!host_rounding_is_tonearest()) {
        throw std::runtime_error("smoke_probe_cpu_f64: host rounding mode != FE_TONEAREST");
    }
    for (std::size_t i = 0; i < n; ++i) {
        out[i] = smoke_probe_scalar<double>(x[i], a, b);
    }
}

void smoke_probe_cpu_f32(
    const float* x,
    float* out,
    std::size_t n,
    float a,
    float b
) {
    if (n > 0 && (x == nullptr || out == nullptr)) {
        throw std::invalid_argument("smoke_probe_cpu_f32: null buffer for n > 0");
    }
    if (!host_rounding_is_tonearest()) {
        throw std::runtime_error("smoke_probe_cpu_f32: host rounding mode != FE_TONEAREST");
    }
    for (std::size_t i = 0; i < n; ++i) {
        out[i] = smoke_probe_scalar<float>(x[i], a, b);
    }
}

}  // namespace milcy
