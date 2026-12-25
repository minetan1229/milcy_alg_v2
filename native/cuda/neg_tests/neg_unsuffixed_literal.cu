// Negative Test 1 (T-08 section 6.1): Unsuffixed non-binary-exact double literals.
// Gate B SASS checker MUST FAIL on this translation unit.

#include <cstddef>

__global__ void neg_unsuffixed_literal_kernel(
    const float* __restrict__ x,
    float* __restrict__ out,
    std::size_t n
) {
    const std::size_t idx =
        static_cast<std::size_t>(blockIdx.x) * static_cast<std::size_t>(blockDim.x) +
        static_cast<std::size_t>(threadIdx.x);
    if (idx < n) {
        // Intentional FP64 promotion via non-exact binary double literals 0.1 and 1/3
        out[idx] = static_cast<float>(x[idx] * 0.1 + (1.0 / 3.0));
    }
}
