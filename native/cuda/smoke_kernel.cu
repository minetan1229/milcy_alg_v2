// CUDA SM89 Stage N0 float32 smoke kernel (ADR-3 / T-12).
// Compiled with: -cudart=shared, sm_89-real, --ftz=false --prec-div=true
// --prec-sqrt=true --fmad=false, -DEIGEN_MPL2_ONLY, -Wdouble-promotion.

#include "smoke_kernel.cuh"
#include "milcy/smoke_probe.hpp"

#include <cuda_runtime.h>

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <string>

namespace milcy::cuda {

namespace {

void check_cuda(cudaError_t err, const char* what) {
    if (err != cudaSuccess) {
        throw std::runtime_error(
            std::string("CUDA error in ") + what + ": " + cudaGetErrorString(err)
        );
    }
}

struct DeviceFloatBuffer {
    float* ptr = nullptr;
    explicit DeviceFloatBuffer(std::size_t count) {
        if (count > 0) {
            check_cuda(
                cudaMalloc(reinterpret_cast<void**>(&ptr), count * sizeof(float)),
                "cudaMalloc"
            );
        }
    }
    ~DeviceFloatBuffer() {
        if (ptr != nullptr) {
            cudaFree(ptr);
        }
    }
    DeviceFloatBuffer(const DeviceFloatBuffer&) = delete;
    DeviceFloatBuffer& operator=(const DeviceFloatBuffer&) = delete;
};

__global__ void milcy_smoke_probe_f32_kernel(
    const float* __restrict__ x,
    float* __restrict__ out,
    std::size_t n,
    float a,
    float b
) {
    const std::size_t start =
        static_cast<std::size_t>(blockIdx.x) * static_cast<std::size_t>(blockDim.x) +
        static_cast<std::size_t>(threadIdx.x);
    const std::size_t stride =
        static_cast<std::size_t>(gridDim.x) * static_cast<std::size_t>(blockDim.x);
    for (std::size_t idx = start; idx < n; idx += stride) {
        out[idx] = milcy::smoke_probe_scalar<float>(x[idx], a, b);
    }
}

}  // namespace

bool is_tf32_override_disabled() noexcept {
    const char* val = std::getenv("NVIDIA_TF32_OVERRIDE");
    return val != nullptr && std::strcmp(val, "0") == 0;
}

CudaSmokeTiming smoke_probe_cuda_f32(
    const float* h_x,
    float* h_out,
    std::size_t n,
    float a,
    float b
) {
    if (n > 0 && (h_x == nullptr || h_out == nullptr)) {
        throw std::invalid_argument("smoke_probe_cuda_f32: null host buffer");
    }
    const bool tf32_off = is_tf32_override_disabled();
    if (!tf32_off) {
        throw std::runtime_error(
            "TF32=off contract violated: set NVIDIA_TF32_OVERRIDE=0"
        );
    }

    int dev = 0;
    check_cuda(cudaGetDevice(&dev), "cudaGetDevice");
    cudaDeviceProp prop{};
    check_cuda(cudaGetDeviceProperties(&prop, dev), "cudaGetDeviceProperties");

    CudaSmokeTiming timing{};
    timing.device_major = prop.major;
    timing.device_minor = prop.minor;
    timing.tf32_override_off = tf32_off;

    if (n == 0) {
        return timing;
    }

    // Diagnose any pre-existing sticky CUDA error before launching
    check_cuda(cudaGetLastError(), "pre-launch sticky CUDA error");

    DeviceFloatBuffer d_x(n);
    DeviceFloatBuffer d_out(n);

    const auto t0 = std::chrono::steady_clock::now();

    check_cuda(
        cudaMemcpy(d_x.ptr, h_x, n * sizeof(float), cudaMemcpyHostToDevice),
        "cudaMemcpy H2D"
    );

    constexpr std::size_t kThreads = 256U;
    const std::size_t needed_blocks = ((n - 1U) / kThreads) + 1U;
    const std::size_t max_grid = static_cast<std::size_t>(prop.maxGridSize[0]);
    const unsigned int blocks =
        static_cast<unsigned int>(std::min(needed_blocks, max_grid));
    milcy_smoke_probe_f32_kernel<<<blocks, static_cast<unsigned int>(kThreads)>>>(
        d_x.ptr, d_out.ptr, n, a, b
    );
    check_cuda(cudaGetLastError(), "milcy_smoke_probe_f32_kernel launch");
    check_cuda(cudaDeviceSynchronize(), "cudaDeviceSynchronize");

    check_cuda(
        cudaMemcpy(h_out, d_out.ptr, n * sizeof(float), cudaMemcpyDeviceToHost),
        "cudaMemcpy D2H"
    );

    const auto t1 = std::chrono::steady_clock::now();
    timing.total_wall_ms =
        std::chrono::duration<double, std::milli>(t1 - t0).count();
    return timing;
}

}  // namespace milcy::cuda
