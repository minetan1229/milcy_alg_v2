"""12+1 Crockford Base32 Luhn mod 32 ID contract and canonical design_id derivation.

Implements REQ-DAT-003 (T-09/T-11):
- Alphabet (32 chars, values 0..31): ``0123456789ABCDEFGHJKMNPQRSTVWXYZ``
  (excludes ambiguous ``I``, ``L``, ``O``, ``U``).
- Check character: Luhn mod 32 over the 12-character payload walking right-to-left
  with alternating factors ``2, 1, 2, 1, ...`` starting at ``d_11``.
- Known mathematical exception: adjacent transposition of ``0Z`` <-> ``Z0``
  (values 0 and 31, ``|v_a - v_b| == 31``) leaves the check character invariant.
- Strict canonical validator (stored JSONL/manifests/paths): lowercase 13 chars only.
- Forgiving human parser (CLI/labels): strips whitespace/hyphens, uppercases,
  normalizes ``O->0``, ``I->1``, ``L->1``, rejects ``U``.
- Canonical design_id: deterministic Python JSON normalization (sorted keys,
  compact separators, finite floats quantized to ``1e-9`` round-half-even for
  ``|x| < 1e16``, ``-0.0 -> 0.0``, ``int`` and ``float`` preserved distinctly)
  hashed with SHA-256 (top 60 bits MSB-first).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

CROCKFORD_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_CROCKFORD_LOWER = CROCKFORD_ALPHABET.lower()
_CHAR_TO_VAL = {ch: idx for idx, ch in enumerate(CROCKFORD_ALPHABET)}
_LOWER_SET = frozenset(_CROCKFORD_LOWER)
_QUANT_STEP = Decimal("1e-9")
_QUANT_MAX_ABS = 1e16
_STRIP_HUMAN_RE = re.compile(r"[-\s]+")


def compute_luhn_mod32_check_char(payload12: str) -> str:
    """Compute the uppercase Luhn mod 32 check character for a 12-char payload."""
    if not isinstance(payload12, str) or len(payload12) != 12:
        raise ValueError("payload12 must be a 12-character string")
    total = 0
    factor = 2
    for ch in reversed(payload12):
        val = _CHAR_TO_VAL.get(ch)
        if val is None:
            raise ValueError(f"invalid Crockford Base32 character: {ch!r}")
        product = val * factor
        total += (product // 32) + (product % 32)
        factor = 1 if factor == 2 else 2
    check_val = (32 - (total % 32)) % 32
    return CROCKFORD_ALPHABET[check_val]


def verify_luhn_mod32(id13_upper: str) -> bool:
    """Verify a 13-character uppercase Crockford Base32 ID with Luhn mod 32."""
    if not isinstance(id13_upper, str) or len(id13_upper) != 13:
        return False
    if any(ch not in _CHAR_TO_VAL for ch in id13_upper):
        return False
    return compute_luhn_mod32_check_char(id13_upper[:12]) == id13_upper[12]


def validate_canonical_id(value: object) -> str:
    """Strictly validate a stored canonical ID (lowercase 13 chars, no hyphens)."""
    if not isinstance(value, str):
        raise ValueError("canonical ID must be a string")
    if len(value) != 13:
        raise ValueError(f"canonical ID must be 13 characters, got {len(value)}")
    if any(ch not in _LOWER_SET for ch in value):
        raise ValueError(
            "canonical ID must use strictly lowercase Crockford Base32 characters"
        )
    if not verify_luhn_mod32(value.upper()):
        raise ValueError(f"invalid Luhn mod 32 check character in ID: {value!r}")
    return value


def parse_human_id(raw: object) -> str:
    """Parse human/label ID input into canonical lowercase 13-char Crockford ID."""
    if not isinstance(raw, str):
        raise ValueError("human ID input must be a string")
    cleaned = _STRIP_HUMAN_RE.sub("", raw)
    upper = cleaned.upper()
    if "U" in upper:
        raise ValueError("character 'U' is forbidden in Crockford Base32 IDs")
    normalized = upper.replace("O", "0").replace("I", "1").replace("L", "1")
    if len(normalized) != 13:
        raise ValueError(f"normalized ID must be 13 characters, got {len(normalized)}")
    if any(ch not in _CHAR_TO_VAL for ch in normalized):
        raise ValueError(f"invalid character in ID input: {raw!r}")
    if not verify_luhn_mod32(normalized):
        raise ValueError(f"Luhn mod 32 checksum mismatch for ID input: {raw!r}")
    return normalized.lower()


def format_label_id(canonical_id: str) -> str:
    """Format a canonical ID as uppercase 4-4-4-1 for A4 printed labels."""
    valid = validate_canonical_id(canonical_id).upper()
    return f"{valid[0:4]}-{valid[4:8]}-{valid[8:12]}-{valid[12]}"


def _encode_60bit_to_id13(bits60: int) -> str:
    """Encode an unsigned 60-bit integer (MSB-first) into lowercase 12+1 ID."""
    if bits60 < 0 or bits60 >= (1 << 60):
        raise ValueError("bits60 must be in [0, 2^60)")
    chars = []
    for shift in range(55, -1, -5):
        chars.append(CROCKFORD_ALPHABET[(bits60 >> shift) & 0x1F])
    payload12 = "".join(chars)
    check = compute_luhn_mod32_check_char(payload12)
    return (payload12 + check).lower()


def generate_random_id() -> str:
    """Generate a CSPRNG 60-bit 12+1 Crockford Base32 Luhn mod 32 ID."""
    raw_int = int.from_bytes(os.urandom(8), byteorder="big")
    bits60 = raw_int >> 4
    return _encode_60bit_to_id13(bits60)


def _quantize_float(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError(f"non-finite float is forbidden in canonical JSON: {value!r}")
    if value == 0.0:
        return 0.0
    # IEEE 754 binary64 has no fractional precision above 2^53 (~9e15);
    # skip Decimal.quantize(1e-9) to avoid default 28-digit InvalidOperation.
    if abs(value) >= _QUANT_MAX_ABS:
        return value
    dec = Decimal(str(value)).quantize(_QUANT_STEP, rounding=ROUND_HALF_EVEN)
    if dec == 0:
        return 0.0
    return float(dec)


def _normalize_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return _quantize_float(value)
    if isinstance(value, list):
        return [_normalize_value(item) for item in value]
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key in sorted(value.keys()):
            if not isinstance(key, str):
                raise ValueError(f"JSON object key must be str, got {type(key)}")
            out[key] = _normalize_value(value[key])
        return out
    raise ValueError(f"unsupported type in canonical JSON: {type(value)}")


def canonicalize_json_bytes(obj: object) -> bytes:
    """Serialize a JSON-compatible object to deterministic UTF-8 canonical bytes."""
    normalized = _normalize_value(obj)
    text = json.dumps(
        normalized,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return text.encode("utf-8")


def derive_design_id(ast_params: dict[str, object]) -> str:
    """Derive a deterministic content-addressed design_id from normalized AST params."""
    if not isinstance(ast_params, dict):
        raise ValueError("ast_params must be a dictionary")
    ver = ast_params.get("ast_schema_version")
    if not isinstance(ver, str) or not ver.strip():
        raise ValueError("ast_params must contain non-empty string ast_schema_version")
    digest = hashlib.sha256(canonicalize_json_bytes(ast_params)).digest()
    # First 60 bits, big-endian MSB-first (top 60 bits of the first 8 bytes)
    top64 = int.from_bytes(digest[:8], byteorder="big")
    bits60 = top64 >> 4
    return _encode_60bit_to_id13(bits60)
