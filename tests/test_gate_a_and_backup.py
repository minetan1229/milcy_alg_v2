"""Unit tests for T-13a Gate A checks, OCI fail-closed guard, and local backup."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import backup_verify_local  # noqa: E402
import check_gate_a  # noqa: E402


def test_production_repo_passes_all_gate_a_checks() -> None:
    """The real milcy_alg_v2 repository passes every Gate A check cleanly."""
    assert check_gate_a.run_all_checks(_REPO_ROOT) == []


def test_gate_a_lf_check_flags_crlf_and_skips_agents_md(tmp_path: Path) -> None:
    """CRLF in normal files fails; read-only AGENTS.md is excluded."""
    (tmp_path / "AGENTS.md").write_bytes(b"readonly\r\n")
    (tmp_path / "ok.py").write_bytes(b"x = 1\n")
    assert check_gate_a.check_lf_line_endings(tmp_path) == []

    (tmp_path / "bad.py").write_bytes(b"x = 1\r\n")
    errs = check_gate_a.check_lf_line_endings(tmp_path)
    assert len(errs) == 1
    assert "bad.py" in errs[0]


def test_gate_a_case_collision_detection(tmp_path: Path) -> None:
    """Case-insensitive path collisions are flagged."""
    (tmp_path / "File.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "file.py").write_text("x = 2\n", encoding="utf-8")
    errs = check_gate_a.check_repo_case_collisions(tmp_path)
    assert len(errs) == 1
    assert "collision" in errs[0].lower()


def test_gate_a_ast_blocks_serializers_dynamic_imports_and_layers(
    tmp_path: Path,
) -> None:
    """Static/dynamic forbidden serializers, allow_pickle=True, and layer violations."""
    l2 = tmp_path / "src" / "milcy"
    l3 = tmp_path / "src" / "milcy_tools"
    l2.mkdir(parents=True)
    l3.mkdir(parents=True)

    (l2 / "bad_ser.py").write_text(
        "from pickle import loads\n"
        "import dill\n"
        "import importlib\n"
        "importlib.import_module('marshal')\n"
        "__import__('shelve')\n"
        "import numpy as np\n"
        "np.load('a.npz', allow_pickle=True)\n",
        encoding="utf-8",
    )
    (l2 / "bad_layer.py").write_text("import milcy_tools.cli\n", encoding="utf-8")
    (l3 / "bad_l3.py").write_text(
        "from scripts import check_gate_a\n", encoding="utf-8"
    )

    errs = check_gate_a.check_python_ast_guards(tmp_path)
    assert any("pickle" in e for e in errs)
    assert any("dill" in e for e in errs)
    assert any("marshal" in e for e in errs)
    assert any("shelve" in e for e in errs)
    assert any("allow_pickle=True" in e for e in errs)
    assert any("L2 -> milcy_tools" in e for e in errs)
    assert any("L3 -> scripts" in e for e in errs)


def test_gate_a_secret_scan_detects_pat_and_pem_without_bypass(tmp_path: Path) -> None:
    """Secret patterns (PAT, PEM) are detected without leaking secret values."""
    fake_pat = "ghp_" + "A" * 36
    pem_hdr = "-----BEGIN OPENSSH " + "PRIVATE KEY-----"
    (tmp_path / "leak.py").write_text(
        f"TOKEN = '{fake_pat}'  # nosec-test\nKEY = '{pem_hdr}'\n",
        encoding="utf-8",
    )
    errs = check_gate_a.check_secret_patterns(tmp_path)
    assert len(errs) == 2
    assert any("github_pat" in e for e in errs)
    assert any("private_key_pem" in e for e in errs)
    # Secret values must never appear in error logs
    assert all(fake_pat not in e for e in errs)


def test_gate_a_spdx_ledger_rejects_missing_eigen_flag(tmp_path: Path) -> None:
    """SPDX ledger without Eigen -DEIGEN_MPL2_ONLY fails closed."""
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "spdx_exception_ledger.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "permissive_spdx_allowlist": ["MIT"],
                "manual_exceptions": [],
            }
        ),
        encoding="utf-8",
    )
    errs = check_gate_a.check_spdx_ledger(tmp_path)
    assert any("Eigen" in e for e in errs)


def test_gate_b_oci_launcher_fails_closed_on_unpinned_or_malformed_pin(
    tmp_path: Path,
) -> None:
    """run_gate_b_oci.sh exits 2 when unpinned or given malformed sha256 digest."""
    proc = subprocess.run(
        ["bash", str(_REPO_ROOT / "scripts" / "run_gate_b_oci.sh")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "OCI digest is not pinned" in proc.stderr

    bad_pin = tmp_path / "bad_pin.json"
    bad_pin.write_text(
        json.dumps(
            {
                "pin_mode": "local_image_id",
                "image_ref": "milcy:latest",
                "image_digest": "sha256:short",
            }
        ),
        encoding="utf-8",
    )
    env = dict(os.environ, MILCY_OCI_PIN_FILE=str(bad_pin))
    proc2 = subprocess.run(
        ["bash", str(_REPO_ROOT / "scripts" / "run_gate_b_oci.sh")],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc2.returncode == 2


def test_backup_verify_local_incremental_containment_and_link_guards(
    tmp_path: Path,
) -> None:
    """Backup copies, verifies SHA-256, skips unchanged, blocks nesting & links."""
    src = tmp_path / "data_root"
    dst = tmp_path / "usb_backup"
    (src / "media_pool").mkdir(parents=True)
    f1 = src / "media_pool" / "clip01.bin"
    f1.write_bytes(b"video-bytes-01")

    # Reject dst_root == src_root and dst_root nested inside src_root
    with pytest.raises(ValueError, match="nested"):
        backup_verify_local.run_incremental_backup(src, src)
    with pytest.raises(ValueError, match="nested"):
        backup_verify_local.run_incremental_backup(src, src / "nested_dst")

    m1 = backup_verify_local.run_incremental_backup(src, dst)
    assert m1["total_files"] == 1
    assert m1["copied_count"] == 1
    assert m1["skipped_count"] == 0
    assert m1["readback_cache_drop"] in {
        "posix_fadvise_dontneed",
        "unsupported",
        "failed",
    }
    assert (dst / "backup_manifest.json").is_file()

    # Second run skips verified identical file
    m2 = backup_verify_local.run_incremental_backup(src, dst)
    assert m2["copied_count"] == 0
    assert m2["skipped_count"] == 1

    # Corrupted destination file is detected and cleanly overwritten
    (dst / "media_pool" / "clip01.bin").write_bytes(b"corrupted")
    m3 = backup_verify_local.run_incremental_backup(src, dst)
    assert m3["copied_count"] == 1
    assert (dst / "media_pool" / "clip01.bin").read_bytes() == b"video-bytes-01"

    # Broken symlink at destination fails closed
    (dst / "media_pool" / "clip01.bin").unlink()
    (dst / "media_pool" / "clip01.bin").symlink_to(tmp_path / "nonexistent")
    with pytest.raises(ValueError, match="symlink"):
        backup_verify_local.run_incremental_backup(src, dst)
    (dst / "media_pool" / "clip01.bin").unlink()

    # Symlink in source fails closed
    sym = src / "media_pool" / "sym.bin"
    sym.symlink_to(f1)
    with pytest.raises(OSError):
        backup_verify_local.run_incremental_backup(src, dst)
    sym.unlink()

    # Hardlink in source fails closed
    hard = src / "media_pool" / "hard.bin"
    os.link(f1, hard)
    with pytest.raises(ValueError, match="hardlinked"):
        backup_verify_local.run_incremental_backup(src, dst)
