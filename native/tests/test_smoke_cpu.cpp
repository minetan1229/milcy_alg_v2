// Standalone C++20 CPU smoke test for Stage N0 (T-12).

#include "milcy/smoke_probe.hpp"

#include <cmath>
#include <cstddef>
#include <iostream>
#include <vector>

namespace {

int run_batch(std::size_t batch_size) {
    std::vector<double> x64(batch_size);
    std::vector<float> x32(batch_size);
    std::vector<double> out64(batch_size, 0.0);
    std::vector<float> out32(batch_size, 0.0f);

    for (std::size_t i = 0; i < batch_size; ++i) {
        const double v = -2.0 + 4.0 * (static_cast<double>(i) / static_cast<double>(batch_size));
        x64[i] = v;
        x32[i] = static_cast<float>(v);
    }

    milcy::smoke_probe_cpu_f64(x64.data(), out64.data(), batch_size, 1.25, -0.5);
    milcy::smoke_probe_cpu_f32(x32.data(), out32.data(), batch_size, 1.25f, -0.5f);

    double max_abs_err = 0.0;
    for (std::size_t i = 0; i < batch_size; ++i) {
        if (!std::isfinite(out64[i]) || !std::isfinite(out32[i])) {
            std::cerr << "Non-finite output at index " << i << "\n";
            return 1;
        }
        const double err = std::abs(out64[i] - static_cast<double>(out32[i]));
        if (err > max_abs_err) {
            max_abs_err = err;
        }
    }
    if (max_abs_err > 1e-6) {
        std::cerr << "Batch " << batch_size << " FP64/FP32 diff too large: "
                  << max_abs_err << "\n";
        return 1;
    }
    std::cout << "PASS batch=" << batch_size << " max_abs_err=" << max_abs_err << "\n";
    return 0;
}

}  // namespace

int main() {
    if (!milcy::host_rounding_is_tonearest()) {
        std::cerr << "FAIL: host rounding mode is not FE_TONEAREST\n";
        return 1;
    }
    if (run_batch(1) != 0) {
        return 1;
    }
    if (run_batch(4096) != 0) {
        return 1;
    }
    return 0;
}
