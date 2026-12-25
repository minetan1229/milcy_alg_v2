"""Tests for T-12 native/ C++20 boundary, SASS FP64 gate, and artifact checker."""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

from milcy.native_bridge import smoke_probe_cpu_f32, smoke_probe_cpu_f64

REPO_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import check_native_artifacts as art_mod  # noqa: E402
import check_sass_fp64 as sass_mod  # noqa: E402


@pytest.mark.skipif(
    shutil.which("cmake") is None or shutil.which("g++") is None,
    reason="cmake and g++ required for native CPU build smoke",
)
def test_native_cmake_cpu_build_and_smoke_executable(tmp_path: Path) -> None:
    """native/ builds cleanly with CUDA=OFF, -Werror, -Wdouble-promotion & readelf."""
    build_dir = tmp_path / "build"
    cfg = subprocess.run(
        [
            "cmake",
            "-S",
            str(REPO_ROOT / "native"),
            "-B",
            str(build_dir),
            "-DCMAKE_BUILD_TYPE=Release",
            "-DMILCY_ENABLE_CUDA=OFF",
            "-DMILCY_BUILD_PYTHON=OFF",
            "-DMILCY_BUILD_TESTS=ON",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert cfg.returncode == 0, cfg.stderr + cfg.stdout

    bld = subprocess.run(
        ["cmake", "--build", str(build_dir)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert bld.returncode == 0, bld.stderr + bld.stdout

    run = subprocess.run(
        ["ctest", "--test-dir", str(build_dir), "--output-on-failure"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, run.stderr + run.stdout

    # Run real readelf & nm checks on the compiled ELF smoke binary
    if shutil.which("readelf") and shutil.which("nm"):
        smoke_bin = build_dir / "milcy_core_smoke_test"
        assert smoke_bin.is_file()
        assert art_mod.main(["--so", str(smoke_bin)]) == 0


def test_sass_checker_clean_sm89_and_three_negative_patterns(tmp_path: Path) -> None:
    """SASS gate handles sm_89 arch scoping, @PT, MUFU.RCP64H, FRND & 3 neg tests."""
    clean_sass = """\
        code for sm_86
        Function : _Z27milcy_smoke_probe_f32_kernelPKfPfiff
        /*0000*/                   DADD R4, R4, R6 ;
        code for sm_89
        Function : _Z27milcy_smoke_probe_f32_kernelPKfPfiff
        /*0000*/                   IMAD.MOV.U32 R1, RZ, RZ, c[0x0][0x28] ;
        /*0010*/                   FMUL R4, R2, c[0x0][0x170] ;
        /*0020*/                   FADD R4, R4, c[0x0][0x174] ;
        /*0030*/                   MUFU.SQRT R5, R4 ;
        /*0040*/                   MUFU.SIN R6, R4 ;
        /*0050*/                   MUFU.COS R7, R4 ;
        /*0060*/                   EXIT ;
"""
    # sm_86 has DADD, but sm_89 is clean -> arch="sm_89" MUST pass with 0 violations
    sym_counts, viols = sass_mod.inspect_sass_text(
        clean_sass,
        symbol_regex="milcy_smoke_probe_f32_kernel",
        target_arch="sm_89",
    )
    assert list(sym_counts.keys()) == ["_Z27milcy_smoke_probe_f32_kernelPKfPfiff"]
    assert sym_counts["_Z27milcy_smoke_probe_f32_kernelPKfPfiff"] == 7
    assert viols == []

    # 3 negative patterns + @PT predicate + MUFU.RCP64H + FRND.F64
    neg_samples = {
        "unsuffixed_literal": """\
        code for sm_89
        Function : _Z29neg_unsuffixed_literal_kernelPKfPfm
        /*0010*/                   F2F.F64.F32 R4, R2 ;
        /*0020*/                   DMUL R4, R4, c[0x2][0x0] ;
        /*0030*/                   F2F.F32.F64 R2, R4 ;
""",
        "double_transcendental": """\
        code for sm_89
        Function : _Z32neg_double_transcendental_kernelPKfPfm
        /*0010*/              @PT  DFMA R4, R4, R6, R8 ;
        /*0020*/                   MUFU.RCP64H R6, R4 ;
""",
        "inline_double_tmp": """\
        code for sm_89
        Function : _Z28neg_inline_double_tmp_kernelPKfPfm
        /*0010*/             @!PT  DSETP.GT.AND P1, PT, R4, c[0x2][0x0], PT ;
        /*0020*/             @UPT  FRND.F64.F64 R4, R4 ;
""",
    }
    for name, sass_text in neg_samples.items():
        sass_file = tmp_path / f"{name}.sass"
        sass_file.write_text(sass_text, encoding="utf-8")
        rc_fail = sass_mod.main(["--sass-file", str(sass_file), "--arch", "sm_89"])
        assert rc_fail == 1, f"{name} must fail normal SASS gate"
        rc_neg = sass_mod.main(
            ["--sass-file", str(sass_file), "--arch", "sm_89", "--expect-fail"]
        )
        assert rc_neg == 0, f"{name} must pass --expect-fail"

    # Unmatched symbol filter fails closed (rc=1)
    clean_file = tmp_path / "clean.sass"
    clean_file.write_text(clean_sass, encoding="utf-8")
    rc_none = sass_mod.main(
        ["--sass-file", str(clean_file), "--symbol-regex", "none"]
    )
    assert rc_none == 1

    # Empty symbol (0 instructions parsed) fails closed (rc=1)
    empty_file = tmp_path / "empty.sass"
    empty_file.write_text("code for sm_89\nFunction : empty_kern\n", encoding="utf-8")
    assert sass_mod.main(["--sass-file", str(empty_file)]) == 1


def test_native_artifact_readelf_nm_and_wheel_checks(tmp_path: Path) -> None:
    """Checks versioned libcudart, strict $ORIGIN RPATH, nm hidden static & wheel."""
    good_readelf = """\
 0x0000000000000001 (NEEDED)             Shared library: [libcudart.so.12]
 0x0000000000000001 (NEEDED)             Shared library: [libstdc++.so.6]
 0x000000000000001d (RUNPATH)            Library runpath: [$ORIGIN:$ORIGIN/lib]
"""
    assert art_mod.check_readelf_dynamic(good_readelf, require_cudart=True) == []

    bad_missing_cudart = """\
 0x0000000000000001 (NEEDED)             Shared library: [libstdc++.so.6]
"""
    errs_missing = art_mod.check_readelf_dynamic(
        bad_missing_cudart, require_cudart=True
    )
    assert any("libcudart" in e for e in errs_missing)

    for bad_rp in (
        "/usr/local/cuda/lib64",
        "$ORIGIN/../../etc",
        "$ORIGIN_evil",
        ":$ORIGIN",
    ):
        re_bad = (
            " 0x01 (NEEDED) Shared library: [libcudart.so.12]\n"
            f" 0x1d (RUNPATH) Library runpath: [{bad_rp}]\n"
        )
        errs_rpath = art_mod.check_readelf_dynamic(re_bad, require_cudart=True)
        assert errs_rpath, f"must reject RPATH {bad_rp!r}"

    # nm static cudart detection (both global T and hidden local t)
    assert art_mod.check_nm_no_static_cudart("0000000000001234 T milcy_foo\n") == []
    assert (
        len(art_mod.check_nm_no_static_cudart("0000000000005678 t cudaMalloc\n")) == 1
    )
    assert (
        len(art_mod.check_nm_no_static_cudart("0000000000005678 T cudaLaunchKernel\n"))
        == 1
    )

    # Wheel non-bundling check (including cufft / cudart_static.a)
    good_whl = tmp_path / "milcy-0.1.0-cp312-linux_x86_64.whl"
    with zipfile.ZipFile(good_whl, "w") as zf:
        zf.writestr("milcy/__init__.py", "")
        zf.writestr("milcy/_milcy_native.cpython-312-x86_64-linux-gnu.so", b"ELF")
    assert art_mod.check_wheel_no_cuda_libs(good_whl) == []

    bad_whl = tmp_path / "milcy_bad-0.1.0-cp312-linux_x86_64.whl"
    with zipfile.ZipFile(bad_whl, "w") as zf:
        zf.writestr("milcy.libs/libcudart.so.12", b"ELF")
        zf.writestr("milcy.libs/libcufft.so.11", b"ELF")
        zf.writestr("milcy/libcudart_static.a", b"AR")
    bad_whl_errs = art_mod.check_wheel_no_cuda_libs(bad_whl)
    assert len(bad_whl_errs) == 3


def test_python_native_bridge_strict_contract_and_soa_parity() -> None:
    """Strict 1D C-contiguous dtype contract, n=0/edge batches, NaN & MaskedArray."""
    for batch in (0, 1, 33, 4096, 4097):
        x64 = np.linspace(-2.0, 2.0, batch, dtype=np.float64)
        x32 = np.ascontiguousarray(x64.astype(np.float32))
        y64 = smoke_probe_cpu_f64(x64, 1.25, -0.5)
        y32 = smoke_probe_cpu_f32(x32, 1.25, -0.5)
        assert y64.dtype == np.float64 and y32.dtype == np.float32
        assert y64.shape == (batch,) and y32.shape == (batch,)
        if batch > 0:
            assert np.max(np.abs(y64 - y32.astype(np.float64))) < 1e-6

    # NaN propagation
    nan_out = smoke_probe_cpu_f32(np.array([np.nan, 0.0], dtype=np.float32), 1.0, 0.0)
    assert np.isnan(nan_out[0]) and np.isfinite(nan_out[1])

    with pytest.raises(TypeError, match="dtype"):
        smoke_probe_cpu_f32(np.zeros(4, dtype=np.float64), 1.0, 0.0)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="C-contiguous"):
        smoke_probe_cpu_f32(np.arange(8, dtype=np.float32)[::2], 1.0, 0.0)
    with pytest.raises(TypeError, match="1D"):
        smoke_probe_cpu_f64(np.zeros((2, 2), dtype=np.float64), 1.0, 0.0)
    with pytest.raises(TypeError, match="exact numpy.ndarray"):
        smoke_probe_cpu_f32(
            np.ma.array([1.0, 2.0], dtype=np.float32), 1.0, 0.0  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError, match="real scalar"):
        smoke_probe_cpu_f32(np.zeros(2, dtype=np.float32), True, 0.0)
