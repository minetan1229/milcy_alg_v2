// Negative Test 2 (T-08 section 6.1): Double-precision transcendental in float kernel.
// Gate B SASS checker MUST FAIL on this translation unit.

#include <cmath>
#include <cstddef>

__global__ void neg_double_transcendental_kernel(
    const float* __restrict__ x,
    float* __restrict__ out,
    std::size_t n
) {
    const std::size_t idx =
        static_cast<std::size_t>(blockIdx.x) * static_cast<std::size_t>(blockDim.x) +
        static_cast<std::size_t>(threadIdx.x);
    if (idx < n) {
        // Intentional FP64 transcendental call
        out[idx] = static_cast<float>(::sin(static_cast<double>(x[idx])));
    }
}
