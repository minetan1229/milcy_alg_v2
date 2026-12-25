// CUDA SM89 FP32 compile-only verification for single-<typename Real> 6DOF + VLM
// headers (T-17 / Gate A build-only zero-warning & 0-implicit-FP64 SASS target).

#include "milcy/kirchhoff_6dof.hpp"
#include "milcy/math_ops.hpp"
#include "milcy/vlm_aero.hpp"

namespace milcy {

__global__ void physics_rk4_step_f32_kernel(
    const KirchhoffModel<float>* __restrict__ model,
    const VLMDesignCache<float>* __restrict__ vlm,
    State6DOF<float>* __restrict__ states,
    StepDiagnostics<float>* __restrict__ diags,
    float dt,
    int n_trajectories) {
    const int idx = blockIdx.x * blockDim.x + threadIdx.x;
    if (idx >= n_trajectories || model == nullptr || vlm == nullptr ||
        states == nullptr || diags == nullptr) {
        return;
    }
    auto aero_fn = [vlm](const State6DOF<float>& s) -> Wrench6<float> {
        return eval_vlm_aero(s, *vlm);
    };
    states[idx] = rk4_step_6dof(states[idx], dt, *model, aero_fn, diags[idx]);
}

}  // namespace milcy
