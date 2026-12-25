cmake_minimum_required(VERSION 3.24)
project(milcy_native LANGUAGES CXX)

option(MILCY_ENABLE_CUDA "Enable CUDA SM89 targets (Compute PC OCI only)" OFF)
option(MILCY_BUILD_PYTHON "Build nanobind Python extension module" OFF)
option(MILCY_BUILD_TESTS "Build C++ native smoke tests" ON)
option(MILCY_BUILD_SASS_NEG_TESTS "Build 3 negative-test CUDA kernels for SASS gate" OFF)
option(MILCY_REQUIRE_EIGEN "Require Eigen3 headers (-DEIGEN_MPL2_ONLY)" OFF)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# Fail-closed guard against forbidden external fast-math / fmad=true injection
foreach(_cuda_flag_var CMAKE_CUDA_FLAGS CMAKE_CUDA_FLAGS_RELEASE CMAKE_CUDA_FLAGS_DEBUG)
    if(${_cuda_flag_var} MATCHES "(--use_fast_math|-use_fast_math|--fmad=true|-fmad=true)")
        message(FATAL_ERROR "Forbidden CUDA fast-math or fmad=true flag detected in ${_cuda_flag_var}")
    endif()
endforeach()
foreach(_cxx_flag_var CMAKE_CXX_FLAGS CMAKE_CXX_FLAGS_RELEASE CMAKE_CXX_FLAGS_DEBUG)
    if(${_cxx_flag_var} MATCHES "(-ffast-math|-Ofast)")
        message(FATAL_ERROR "Forbidden C++ fast-math flag detected in ${_cxx_flag_var}")
    endif()
endforeach()

# Layer 1: Eigen3 header resolution (MPL-2.0 only, isolated via SYSTEM include)
find_package(Eigen3 3.4 QUIET NO_MODULE)
if(NOT Eigen3_FOUND)
    find_path(EIGEN3_INCLUDE_DIR NAMES Eigen/Core PATHS /usr/include/eigen3)
endif()

if(MILCY_REQUIRE_EIGEN AND NOT Eigen3_FOUND AND NOT EIGEN3_INCLUDE_DIR)
    message(FATAL_ERROR "Eigen3 is required (MILCY_REQUIRE_EIGEN=ON) but was not found.")
endif()

# Symmetric CPU FP64/FP32 determinism flags (T-08 section 3.2)
include(CheckCXXCompilerFlag)
set(MILCY_CXX_WARN_AND_FP_FLAGS
    -Wall
    -Wextra
    -Werror
    -Wdouble-promotion
    -ffp-contract=off
    -fno-fast-math
)
# GCC 12 (Debian 12) does not support -fexcess-precision=standard in C++ (GCC 13+).
check_cxx_compiler_flag("-fexcess-precision=standard" MILCY_HAS_EXCESS_PRECISION_STANDARD)
if(MILCY_HAS_EXCESS_PRECISION_STANDARD)
    list(APPEND MILCY_CXX_WARN_AND_FP_FLAGS -fexcess-precision=standard)
elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|AMD64)$")
    list(APPEND MILCY_CXX_WARN_AND_FP_FLAGS -mfpmath=sse)
endif()

# ---------------------------------------------------------------------------
# Layer 1: Physical Core (CPU FP64/FP32 header + library)
# ---------------------------------------------------------------------------
add_library(milcy_core STATIC
    src/smoke_probe_cpu.cpp
)
target_include_directories(milcy_core
    PUBLIC
        $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
)
target_compile_definitions(milcy_core PUBLIC EIGEN_MPL2_ONLY)
target_compile_options(milcy_core PRIVATE ${MILCY_CXX_WARN_AND_FP_FLAGS})
set_target_properties(milcy_core PROPERTIES POSITION_INDEPENDENT_CODE ON)

if(Eigen3_FOUND)
    target_link_libraries(milcy_core PUBLIC Eigen3::Eigen)
    target_compile_definitions(milcy_core PUBLIC MILCY_HAS_EIGEN=1)
elseif(EIGEN3_INCLUDE_DIR)
    target_include_directories(milcy_core SYSTEM PUBLIC "${EIGEN3_INCLUDE_DIR}")
    target_compile_definitions(milcy_core PUBLIC MILCY_HAS_EIGEN=1)
endif()

# ---------------------------------------------------------------------------
# Layer 2: CUDA SM89 Kernel (only when MILCY_ENABLE_CUDA=ON)
# ---------------------------------------------------------------------------
if(MILCY_ENABLE_CUDA)
    # Must be set BEFORE enable_language(CUDA)
    set(CMAKE_CUDA_RUNTIME_LIBRARY Shared)
    set(CMAKE_CUDA_ARCHITECTURES 89-real)
    enable_language(CUDA)
    set(CMAKE_CUDA_STANDARD 20)
    set(CMAKE_CUDA_STANDARD_REQUIRED ON)
    set(CMAKE_CUDA_EXTENSIONS OFF)

    find_package(CUDAToolkit REQUIRED)

    string(JOIN "," MILCY_CUDA_HOST_FLAGS_CSV ${MILCY_CXX_WARN_AND_FP_FLAGS})
    set(MILCY_CUDA_FLAGS
        --ftz=false
        --prec-div=true
        --prec-sqrt=true
        --fmad=false
        "-Xcompiler=${MILCY_CUDA_HOST_FLAGS_CSV}"
    )

    add_library(milcy_cuda_smoke SHARED
        cuda/smoke_kernel.cu
    )
    target_include_directories(milcy_cuda_smoke
        PUBLIC
            $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
            $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/cuda>
    )
    target_compile_definitions(milcy_cuda_smoke PUBLIC EIGEN_MPL2_ONLY MILCY_CUDA_ENABLED=1)
    target_compile_options(milcy_cuda_smoke PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:${MILCY_CUDA_FLAGS}>)
    target_link_libraries(milcy_cuda_smoke PUBLIC CUDA::cudart)
    if(Eigen3_FOUND)
        target_link_libraries(milcy_cuda_smoke PRIVATE Eigen3::Eigen)
        target_compile_definitions(milcy_cuda_smoke PRIVATE MILCY_HAS_EIGEN=1)
    elseif(EIGEN3_INCLUDE_DIR)
        target_include_directories(milcy_cuda_smoke SYSTEM PRIVATE "${EIGEN3_INCLUDE_DIR}")
        target_compile_definitions(milcy_cuda_smoke PRIVATE MILCY_HAS_EIGEN=1)
    endif()
    set_target_properties(milcy_cuda_smoke PROPERTIES
        CUDA_RUNTIME_LIBRARY Shared
        CUDA_ARCHITECTURES 89-real
        BUILD_RPATH "$ORIGIN"
        INSTALL_RPATH "$ORIGIN"
    )

    add_library(milcy_cuda_physics SHARED
        cuda/physics_batch_kernel.cu
    )
    target_include_directories(milcy_cuda_physics
        PUBLIC
            $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
            $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/cuda>
    )
    target_compile_definitions(milcy_cuda_physics PUBLIC EIGEN_MPL2_ONLY MILCY_CUDA_ENABLED=1)
    target_compile_options(milcy_cuda_physics PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:${MILCY_CUDA_FLAGS}>)
    target_link_libraries(milcy_cuda_physics PUBLIC CUDA::cudart)
    if(Eigen3_FOUND)
        target_link_libraries(milcy_cuda_physics PRIVATE Eigen3::Eigen)
        target_compile_definitions(milcy_cuda_physics PRIVATE MILCY_HAS_EIGEN=1)
    elseif(EIGEN3_INCLUDE_DIR)
        target_include_directories(milcy_cuda_physics SYSTEM PRIVATE "${EIGEN3_INCLUDE_DIR}")
        target_compile_definitions(milcy_cuda_physics PRIVATE MILCY_HAS_EIGEN=1)
    endif()
    set_target_properties(milcy_cuda_physics PROPERTIES
        CUDA_RUNTIME_LIBRARY Shared
        CUDA_ARCHITECTURES 89-real
        BUILD_RPATH "$ORIGIN"
        INSTALL_RPATH "$ORIGIN"
    )

    add_library(milcy_cuda_physics_check OBJECT
        cuda/physics_compile_check.cu
    )
    target_include_directories(milcy_cuda_physics_check
        PRIVATE $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
    )
    target_compile_definitions(milcy_cuda_physics_check PRIVATE EIGEN_MPL2_ONLY MILCY_CUDA_ENABLED=1)
    target_compile_options(milcy_cuda_physics_check PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:${MILCY_CUDA_FLAGS}>)
    set_target_properties(milcy_cuda_physics_check PROPERTIES
        CUDA_RUNTIME_LIBRARY Shared
        CUDA_ARCHITECTURES 89-real
    )

    if(MILCY_BUILD_SASS_NEG_TESTS)
        # 3-pattern negative tests for Gate B SASS 0-implicit-FP64 verification.
        # Keep identical codegen flags (89-real, ftz/prec/fmad) while omitting
        # -Wdouble-promotion so nvcc emits FP64 SASS for the gate to catch.
        set(MILCY_CUDA_NEG_FLAGS
            --ftz=false
            --prec-div=true
            --prec-sqrt=true
            --fmad=false
        )
        foreach(neg_name unsuffixed_literal double_transcendental inline_double_tmp)
            add_library(milcy_sass_neg_${neg_name} OBJECT
                cuda/neg_tests/neg_${neg_name}.cu
            )
            target_compile_options(milcy_sass_neg_${neg_name}
                PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:${MILCY_CUDA_NEG_FLAGS}>
            )
            set_target_properties(milcy_sass_neg_${neg_name} PROPERTIES
                CUDA_RUNTIME_LIBRARY Shared
                CUDA_ARCHITECTURES 89-real
            )
        endforeach()
    endif()
endif()

# ---------------------------------------------------------------------------
# Layer 3: nanobind Python Extension (optional)
# ---------------------------------------------------------------------------
if(MILCY_BUILD_PYTHON)
    find_package(Python 3.11 COMPONENTS Interpreter Development.Module REQUIRED)
    execute_process(
        COMMAND "${Python_EXECUTABLE}" -m nanobind --cmake_dir
        OUTPUT_STRIP_TRAILING_WHITESPACE
        OUTPUT_VARIABLE nanobind_ROOT
        RESULT_VARIABLE _nb_rc
    )
    if(NOT _nb_rc EQUAL 0)
        message(FATAL_ERROR "Failed to locate nanobind cmake_dir via Python.")
    endif()
    find_package(nanobind CONFIG REQUIRED)

    nanobind_add_module(_milcy_native NB_STATIC python/bindings.cpp)
    target_link_libraries(_milcy_native PRIVATE milcy_core)
    target_compile_definitions(_milcy_native PRIVATE EIGEN_MPL2_ONLY)
    target_compile_options(_milcy_native PRIVATE ${MILCY_CXX_WARN_AND_FP_FLAGS})
    set_target_properties(_milcy_native PROPERTIES
        BUILD_RPATH "$ORIGIN"
        INSTALL_RPATH "$ORIGIN"
    )
    if(MILCY_ENABLE_CUDA)
        target_link_libraries(_milcy_native PRIVATE milcy_cuda_smoke milcy_cuda_physics CUDA::cudart)
        target_compile_definitions(_milcy_native PRIVATE MILCY_CUDA_ENABLED=1)
    endif()
endif()

# ---------------------------------------------------------------------------
# Native C++ CPU Smoke & Physics Gate Test Executables
# ---------------------------------------------------------------------------
if(MILCY_BUILD_TESTS)
    enable_testing()
    add_executable(milcy_core_smoke_test tests/test_smoke_cpu.cpp)
    target_link_libraries(milcy_core_smoke_test PRIVATE milcy_core)
    target_compile_options(milcy_core_smoke_test PRIVATE ${MILCY_CXX_WARN_AND_FP_FLAGS})
    set_target_properties(milcy_core_smoke_test PROPERTIES
        BUILD_RPATH "$ORIGIN"
        INSTALL_RPATH "$ORIGIN"
    )
    add_test(NAME milcy_core_smoke_test COMMAND milcy_core_smoke_test)

    add_executable(milcy_test_physics_gate_a tests/test_physics_gate_a.cpp)
    target_link_libraries(milcy_test_physics_gate_a PRIVATE milcy_core)
    target_compile_options(milcy_test_physics_gate_a PRIVATE ${MILCY_CXX_WARN_AND_FP_FLAGS})
    set_target_properties(milcy_test_physics_gate_a PROPERTIES
        BUILD_RPATH "$ORIGIN"
        INSTALL_RPATH "$ORIGIN"
    )
    add_test(NAME milcy_test_physics_gate_a COMMAND milcy_test_physics_gate_a)

    add_executable(milcy_test_physics_gate_b_parity tests/test_physics_gate_b_parity.cpp)
    target_link_libraries(milcy_test_physics_gate_b_parity PRIVATE milcy_core)
    target_compile_options(milcy_test_physics_gate_b_parity PRIVATE ${MILCY_CXX_WARN_AND_FP_FLAGS})
    if(MILCY_ENABLE_CUDA)
        target_link_libraries(milcy_test_physics_gate_b_parity PRIVATE milcy_cuda_physics CUDA::cudart)
        target_compile_definitions(milcy_test_physics_gate_b_parity PRIVATE MILCY_CUDA_ENABLED=1)
    endif()
    set_target_properties(milcy_test_physics_gate_b_parity PROPERTIES
        BUILD_RPATH "$ORIGIN"
        INSTALL_RPATH "$ORIGIN"
    )
    add_test(NAME milcy_test_physics_gate_b_parity COMMAND milcy_test_physics_gate_b_parity)
endif()
