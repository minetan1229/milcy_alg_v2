#!/usr/bin/env python3
"""Gate B native artifact license & linking checker (ADR-3 / T-08 sec 3.3 & 6.1).

Verifies with forced ``LC_ALL=C``:
1. ``readelf -d``:
   - When ``--require-cudart`` is set, ``DT_NEEDED`` contains ``libcudart.so.<ver>``.
   - ``DT_RPATH`` / ``DT_RUNPATH`` allow ONLY ``$ORIGIN`` or ``$ORIGIN/<subpath>``
     with zero ``..`` traversal components and zero empty/absolute entries.
2. ``nm -D --defined-only`` AND ``nm --defined-only``:
   - Core CUDA runtime APIs are NOT statically linked (defined ``[TtWw]``).
3. ``.whl`` archive inspection:
   - Zero bundled CUDA shared/static libraries.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath

_NEEDED_RE = re.compile(r"\(NEEDED\)\s+Shared library:\s+\[([^\]]+)\]")
_RPATH_RE = re.compile(
    r"\((?:RPATH|RUNPATH)\)\s+Library (?:rpath|runpath):\s+\[([^\]]+)\]"
)
_CUDART_SO_RE = re.compile(r"^libcudart\.so\.\d+(?:\.\d+)*$")

# Defined text/weak symbol for core cudart APIs indicates accidental static linking.
_STATIC_CUDART_SYM_RE = re.compile(
    r"^[0-9a-fA-F]+\s+[TtWw]\s+(?:cudaMalloc|cudaMemcpy|cudaLaunchKernel|"
    r"cudaDeviceSynchronize|cudaFree|cudaGetLastError)\b"
)

_FORBIDDEN_WHEEL_LIB_RE = re.compile(
    r"(?:^|/)(?:"
    r"lib(?:cudart|cublas|cublasLt|curand|nvrtc|cusolver|cusparse|"
    r"cufft|cufftw|cufile|cupti|cudnn|nccl|nvJitLink|nvfatbin|"
    r"nvToolsExt|npp[a-z]*|cuda)[^/]*\.(?:so(?:\.\d+)*|a)|"
    r"nvidia[^/]*\.so(?:\.\d+)*"
    r")$",
    re.IGNORECASE,
)


def _is_safe_origin_rpath(entry: str) -> bool:
    if entry == "$ORIGIN":
        return True
    if not entry.startswith("$ORIGIN/"):
        return False
    rel = entry[len("$ORIGIN/") :]
    if not rel or rel.startswith("/"):
        return False
    parts = PurePosixPath(rel).parts
    return not any(part in {"..", "."} for part in parts)


def check_readelf_dynamic(
    readelf_output: str,
    *,
    require_cudart: bool = True,
) -> list[str]:
    """Check ``readelf -d`` output for dynamic cudart & safe $ORIGIN RPATH."""
    errors: list[str] = []
    needed = _NEEDED_RE.findall(readelf_output)
    rpaths = _RPATH_RE.findall(readelf_output)

    if require_cudart and not any(_CUDART_SO_RE.match(lib) for lib in needed):
        errors.append(
            f"DT_NEEDED missing versioned libcudart.so.<N> (found: {needed}); "
            "verify CMAKE_CUDA_RUNTIME_LIBRARY=Shared"
        )

    for raw_rpath in rpaths:
        for entry in raw_rpath.split(":"):
            if not entry:
                errors.append("Forbidden empty RPATH/RUNPATH entry (CWD search risk)")
                continue
            if not _is_safe_origin_rpath(entry):
                errors.append(
                    f"Forbidden non-$ORIGIN or traversal RPATH/RUNPATH entry: {entry!r}"
                )
    return errors


def check_nm_no_static_cudart(nm_output: str) -> list[str]:
    """Fail if ``nm`` output shows defined cudart text/weak symbols (static link)."""
    errors: list[str] = []
    for line in nm_output.splitlines():
        if _STATIC_CUDART_SYM_RE.match(line.strip()):
            errors.append(
                f"Accidental static libcudart symbol detected: {line.strip()}"
            )
    return errors


def check_wheel_no_cuda_libs(wheel_path: Path) -> list[str]:
    """Inspect a ``.whl`` zip archive and fail if any CUDA lib is bundled."""
    if not wheel_path.is_file():
        return [f"Wheel file not found: {wheel_path}"]
    errors: list[str] = []
    with zipfile.ZipFile(wheel_path, "r") as zf:
        for member in zf.namelist():
            if _FORBIDDEN_WHEEL_LIB_RE.search(member):
                errors.append(f"Forbidden CUDA binary bundled in wheel: {member}")
    return errors


def _run_cmd(cmd: list[str], *, allow_no_symbols: bool = False) -> str:
    env = {**os.environ, "LC_ALL": "C", "LANG": "C"}
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        if allow_no_symbols and "no symbols" in proc.stderr.lower():
            return ""
        raise RuntimeError(
            f"{cmd[0]} failed (rc={proc.returncode}): {proc.stderr.strip()}"
        )
    return proc.stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify readelf/nm dynamic CUDA linking and wheel non-bundling."
    )
    parser.add_argument("--so", type=Path, help="Path to compiled ELF binary/.so")
    parser.add_argument(
        "--require-cudart",
        action="store_true",
        help="Require DT_NEEDED libcudart.so.<N> in --so",
    )
    parser.add_argument("--wheel", type=Path, help="Optional path to .whl archive")
    args = parser.parse_args(argv)

    if args.so is None and args.wheel is None:
        parser.error("at least one of --so or --wheel is required")

    errors: list[str] = []
    try:
        if args.so is not None:
            if not args.so.is_file():
                errors.append(f"Binary not found: {args.so}")
            else:
                re_out = _run_cmd(["readelf", "-d", str(args.so)])
                errors.extend(
                    check_readelf_dynamic(re_out, require_cudart=args.require_cudart)
                )
                nm_dyn = _run_cmd(
                    ["nm", "-D", "--defined-only", str(args.so)],
                    allow_no_symbols=True,
                )
                errors.extend(check_nm_no_static_cudart(nm_dyn))
                nm_sym = _run_cmd(
                    ["nm", "--defined-only", str(args.so)],
                    allow_no_symbols=True,
                )
                errors.extend(check_nm_no_static_cudart(nm_sym))
        if args.wheel is not None:
            errors.extend(check_wheel_no_cuda_libs(args.wheel))
    except Exception as exc:  # noqa: BLE001
        print(f"[ARTIFACT-GATE ERROR] {exc}", file=sys.stderr)
        return 2

    if errors:
        print("[ARTIFACT-GATE FAIL] Native artifact violations found:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("[ARTIFACT-GATE PASS] readelf/nm/wheel checks OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
