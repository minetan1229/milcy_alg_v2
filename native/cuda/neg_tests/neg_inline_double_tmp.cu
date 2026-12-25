// Negative Test 3 (T-08 section 6.1): Inline double intermediate in float kernel.
// Gate B SASS checker MUST FAIL on this translation unit.

#include <cstddef>

__global__ void neg_inline_double_tmp_kernel(
    const float* __restrict__ x,
    float* __restrict__ out,
    std::size_t n
) {
    const std::size_t idx =
        static_cast<std::size_t>(blockIdx.x) * static_cast<std::size_t>(blockDim.x) +
        static_cast<std::size_t>(threadIdx.x);
    if (idx < n) {
        // Intentional inline double intermediate
        const double tmp = static_cast<double>(x[idx]) * static_cast<double>(x[idx]);
        out[idx] = static_cast<float>(tmp > 1.0 ? tmp : 1.0);
    }
}
