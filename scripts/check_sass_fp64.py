#!/usr/bin/env python3
"""Gate B symbol-level SM89 0-implicit-FP64 SASS checker (ADR-3 / T-08 sec 6.1).

Parses ``cuobjdump --dump-sass`` output per architecture (``code for sm_XX``) and
per function symbol, failing closed if any targeted ``float`` kernel symbol contains
FP64 instructions or parses zero instructions.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

_ARCH_HEADER_RE = re.compile(r"^\s*code\s+for\s+(sm_[0-9a-zA-Z_]+)")
_FUNC_HEADER_RE = re.compile(r"^\s*Function\s*:\s*(\S+)")
_INST_LINE_RE = re.compile(
    r"^\s*/\*[0-9a-fA-F]+\*/\s*(?:@!?U?P(?:\d+|T)\s+)?([A-Z][A-Z0-9_.]*)"
)
_FORBIDDEN_MNEMONIC_RE = re.compile(
    r"^(?:"
    r"DADD(?:32I)?|"
    r"DMUL(?:32I)?|"
    r"DFMA(?:32I)?|"
    r"DSET(?:P)?|"
    r"DMNMX|"
    r"DMOV|"
    r"DMMA|"
    r"MUFU\.(?:RCP64H|RSQ64H)|"
    r"(?:F2FP?|I2FP?|F2IP?|FRND)\.(?:[A-Z0-9_]+\.)*F64(?:\.[A-Z0-9_]+)*"
    r")(?:\.|$)"
)


@dataclass(frozen=True)
class SassViolation:
    symbol: str
    line_no: int
    mnemonic: str
    raw_line: str


def inspect_sass_text(
    sass_text: str,
    *,
    symbol_regex: str | None = None,
    target_arch: str = "sm_89",
) -> tuple[dict[str, int], list[SassViolation]]:
    """Inspect ``cuobjdump --dump-sass`` text per arch and symbol.

    Returns ``(symbol_inst_counts, violations)``.
    If ``code for sm_*`` headers appear in the dump, ONLY sections matching
    ``target_arch`` (unless ``target_arch == "any"``) are inspected.
    """
    compiled_filter = re.compile(symbol_regex) if symbol_regex else None
    symbol_inst_counts: dict[str, int] = {}
    violations: list[SassViolation] = []

    current_arch: str | None = None
    arch_active = True
    current_symbol: str | None = None
    symbol_active = False

    for line_no, raw_line in enumerate(sass_text.splitlines(), start=1):
        m_arch = _ARCH_HEADER_RE.match(raw_line)
        if m_arch:
            current_arch = m_arch.group(1)
            arch_active = target_arch == "any" or current_arch == target_arch
            current_symbol = None
            symbol_active = False
            continue

        m_func = _FUNC_HEADER_RE.match(raw_line)
        if m_func:
            if not arch_active:
                current_symbol = None
                symbol_active = False
                continue
            current_symbol = m_func.group(1)
            symbol_active = compiled_filter is None or bool(
                compiled_filter.search(current_symbol)
            )
            if symbol_active:
                symbol_inst_counts.setdefault(current_symbol, 0)
            continue

        if not arch_active or not symbol_active or current_symbol is None:
            continue

        m_inst = _INST_LINE_RE.match(raw_line)
        if not m_inst:
            continue
        symbol_inst_counts[current_symbol] += 1
        mnemonic = m_inst.group(1)
        if _FORBIDDEN_MNEMONIC_RE.match(mnemonic):
            violations.append(
                SassViolation(
                    symbol=current_symbol,
                    line_no=line_no,
                    mnemonic=mnemonic,
                    raw_line=raw_line.strip(),
                )
            )

    return symbol_inst_counts, violations


def dump_sass_from_binary(binary_path: Path, *, target_arch: str = "sm_89") -> str:
    """Invoke ``cuobjdump --dump-sass`` on a compiled CUDA object/shared lib."""
    if not binary_path.is_file():
        raise FileNotFoundError(f"CUDA artifact not found: {binary_path}")
    cmd = ["cuobjdump", "--dump-sass"]
    if target_arch != "any":
        cmd.extend(["-arch", target_arch])
    cmd.append(str(binary_path))
    env = {**os.environ, "LC_ALL": "C", "LANG": "C"}
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        raise RuntimeError(
            f"cuobjdump failed (rc={proc.returncode}): {proc.stderr.strip()}"
        )
    return proc.stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify 0-implicit-FP64 SASS per symbol on SM89 binaries."
    )
    src_group = parser.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--binary", type=Path, help="Path to .o / .so CUDA binary")
    src_group.add_argument("--sass-file", type=Path, help="Pre-dumped SASS text file")
    parser.add_argument(
        "--arch",
        default="sm_89",
        help="Target CUDA SM architecture (default: sm_89; use 'any' to disable)",
    )
    parser.add_argument(
        "--symbol-regex",
        default=None,
        help="Optional regex to restrict checked kernel symbols",
    )
    parser.add_argument(
        "--expect-fail",
        action="store_true",
        help="Negative test mode: require >= 1 FP64 SASS violation to PASS",
    )
    args = parser.parse_args(argv)

    try:
        if args.binary is not None:
            sass_text = dump_sass_from_binary(args.binary, target_arch=args.arch)
        else:
            sass_text = args.sass_file.read_text(encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        print(f"[SASS-GATE ERROR] {exc}", file=sys.stderr)
        return 2

    sym_counts, violations = inspect_sass_text(
        sass_text, symbol_regex=args.symbol_regex, target_arch=args.arch
    )
    if not sym_counts:
        print(
            f"[SASS-GATE FAIL] Zero matching CUDA symbols for arch={args.arch!r}.",
            file=sys.stderr,
        )
        return 1

    empty_syms = [s for s, cnt in sym_counts.items() if cnt == 0]
    if empty_syms:
        print(
            f"[SASS-GATE FAIL] Parsed 0 SASS instructions in symbol(s): {empty_syms}",
            file=sys.stderr,
        )
        return 1

    if args.expect_fail:
        if violations:
            print(
                f"[SASS-NEG-TEST PASS] Detected {len(violations)} expected FP64 SASS "
                f"instruction(s) across {len(sym_counts)} symbol(s) "
                f"({violations[0].mnemonic})."
            )
            return 0
        print(
            "[SASS-NEG-TEST FAIL] Expected FP64 SASS violations, but found 0!",
            file=sys.stderr,
        )
        return 1

    if violations:
        print(
            f"[SASS-GATE FAIL] Found {len(violations)} forbidden FP64 SASS "
            f"instruction(s) across {len(sym_counts)} symbol(s):",
            file=sys.stderr,
        )
        for v in violations[:20]:
            print(
                f"  - {v.symbol} (line {v.line_no}): {v.mnemonic} | {v.raw_line}",
                file=sys.stderr,
            )
        return 1

    print(
        f"[SASS-GATE PASS] 0 implicit FP64 SASS instructions across "
        f"{len(sym_counts)} symbol(s) (arch={args.arch})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
