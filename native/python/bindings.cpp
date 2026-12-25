// Layer 3: nanobind strict Python <-> C++/CUDA boundary (ADR-3 / T-12).
// Enforces 1D c_contig CPU ndarray + strict float32/float64 dtype (no implicit copy)
// and exception-safe unique_ptr -> nb::capsule ownership handoff.

#include "milcy/smoke_probe.hpp"

#ifdef MILCY_CUDA_ENABLED
#include "smoke_kernel.cuh"
#endif

#include <nanobind/nanobind.h>
#include <nanobind/ndarray.h>

#include <cstddef>
#include <memory>

namespace nb = nanobind;

using ArrayF64 = nb::ndarray<const double, nb::ndim<1>, nb::c_contig, nb::device::cpu>;
using ArrayF32 = nb::ndarray<const float, nb::ndim<1>, nb::c_contig, nb::device::cpu>;
using OutArrayF64 = nb::ndarray<nb::numpy, double, nb::ndim<1>>;
using OutArrayF32 = nb::ndarray<nb::numpy, float, nb::ndim<1>>;

namespace {

OutArrayF64 py_smoke_probe_cpu_f64(ArrayF64 x, double a, double b) {
    const std::size_t n = x.shape(0);
    auto buf = std::make_unique<double[]>(n);
    milcy::smoke_probe_cpu_f64(x.data(), buf.get(), n, a, b);
    double* raw = buf.get();
    nb::capsule owner(raw, [](void* p) noexcept { delete[] static_cast<double*>(p); });
    buf.release();
    const std::size_t shape[1] = {n};
    return OutArrayF64(raw, 1, shape, owner);
}

OutArrayF32 py_smoke_probe_cpu_f32(ArrayF32 x, float a, float b) {
    const std::size_t n = x.shape(0);
    auto buf = std::make_unique<float[]>(n);
    milcy::smoke_probe_cpu_f32(x.data(), buf.get(), n, a, b);
    float* raw = buf.get();
    nb::capsule owner(raw, [](void* p) noexcept { delete[] static_cast<float*>(p); });
    buf.release();
    const std::size_t shape[1] = {n};
    return OutArrayF32(raw, 1, shape, owner);
}

#ifdef MILCY_CUDA_ENABLED
nb::tuple py_smoke_probe_cuda_f32(ArrayF32 x, float a, float b) {
    const std::size_t n = x.shape(0);
    auto buf = std::make_unique<float[]>(n);
    const auto timing = milcy::cuda::smoke_probe_cuda_f32(x.data(), buf.get(), n, a, b);
    float* raw = buf.get();
    nb::capsule owner(raw, [](void* p) noexcept { delete[] static_cast<float*>(p); });
    buf.release();
    const std::size_t shape[1] = {n};
    OutArrayF32 out(raw, 1, shape, owner);
    nb::dict meta;
    meta["total_wall_ms"] = timing.total_wall_ms;
    meta["device_major"] = timing.device_major;
    meta["device_minor"] = timing.device_minor;
    meta["tf32_override_off"] = timing.tf32_override_off;
    return nb::make_tuple(out, meta);
}
#endif

nb::dict py_build_info() {
    nb::dict info;
#ifdef MILCY_CUDA_ENABLED
    info["cuda_enabled"] = true;
    info["tf32_override_off"] = milcy::cuda::is_tf32_override_disabled();
#else
    info["cuda_enabled"] = false;
    info["tf32_override_off"] = false;
#endif
#ifdef MILCY_HAS_EIGEN
    info["eigen_mpl2_only"] = true;
#else
    info["eigen_mpl2_only"] = false;
#endif
    info["host_tonearest"] = milcy::host_rounding_is_tonearest();
    return info;
}

}  // namespace

NB_MODULE(_milcy_native, m) {
    m.doc() = "milcy_alg_v2 Stage N0 native C++20/CUDA smoke boundary";
    m.def("smoke_probe_cpu_f64", &py_smoke_probe_cpu_f64, nb::arg("x").noconvert(),
          nb::arg("a"), nb::arg("b"));
    m.def("smoke_probe_cpu_f32", &py_smoke_probe_cpu_f32, nb::arg("x").noconvert(),
          nb::arg("a"), nb::arg("b"));
#ifdef MILCY_CUDA_ENABLED
    m.def("smoke_probe_cuda_f32", &py_smoke_probe_cuda_f32, nb::arg("x").noconvert(),
          nb::arg("a"), nb::arg("b"));
#endif
    m.def("build_info", &py_build_info);
}
