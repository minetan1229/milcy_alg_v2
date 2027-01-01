# tools/setup_local.py の単体テスト。
# Git設定・REQ-DAT-001 4領域作成・パス逸脱/クラウド同期拒否・doctor診断を検証する。

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tools import setup_local


def _init_temp_git_repo(repo_dir: Path) -> Path:
    repo_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    return repo_dir


def test_apply_git_config_sets_local_keys(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = _init_temp_git_repo(tmp_path / "repo")
    rc = setup_local.main(["--repo-root", str(repo), "--apply-git-config"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "[OK  ] git:core.autocrlf: set to false" in out
    assert "[OK  ] git:core.quotepath: set to false" in out

    for key, expected in setup_local.REQUIRED_GIT_CONFIG:
        proc = subprocess.run(
            ["git", "config", "--local", "--get", key],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        )
        assert proc.stdout.strip() == expected


def test_apply_git_config_fails_on_non_git_dir(tmp_path: Path) -> None:
    non_git = tmp_path / "not_a_repo"
    non_git.mkdir()
    results, rc = setup_local.apply_git_config(non_git)
    assert rc == 1
    assert any(r.status == "fail" for r in results)


def test_init_data_root_creates_four_zones_idempotently(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = _init_temp_git_repo(tmp_path / "repo")
    data_root = tmp_path / "milcy_data"

    rc1 = setup_local.main(
        ["--repo-root", str(repo), "--init-data-root", "--data-root", str(data_root)]
    )
    rc2 = setup_local.main(
        ["--repo-root", str(repo), "--init-data-root", "--data-root", str(data_root)]
    )
    assert rc1 == 0
    assert rc2 == 0
    capsys.readouterr()
    for zone in setup_local.DATA_ZONES:
        assert (data_root / zone).is_dir()


def test_init_data_root_requires_path_or_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = _init_temp_git_repo(tmp_path / "repo")
    monkeypatch.delenv("MILCY_DATA_ROOT", raising=False)
    rc = setup_local.main(["--repo-root", str(repo), "--init-data-root", "--json"])
    assert rc == 1
    items = json.loads(capsys.readouterr().out)
    assert items[0]["name"] == "data_root"
    assert items[0]["status"] == "fail"


@pytest.mark.parametrize(
    ("bad_path", "expected_substr"),
    [
        ("", "empty"),
        ("   ", "empty"),
        ("  /tmp/milcy_data", "whitespace"),
        ("/tmp/milcy_data  ", "whitespace"),
        ("\\\\server\\share\\milcy_data", "UNC"),
        ("//server/share/milcy_data", "UNC"),
        ("\\/server/share/milcy_data", "UNC"),
        ("/\\server\\share\\milcy_data", "UNC"),
        ("/tmp/milcy/../escape", "parent traversal"),
        ("/tmp/milcy:ads_stream", "colon"),
        ("C:\\milcy_data:stream", "colon"),
        ("/C:/milcy_data", "colon"),
        ("\\C:\\milcy_data", "colon"),
        ("C:", "colon"),
        ("C:milcy_data", "colon"),
        ("/tmp/bad\x00path", "control"),
        ("/tmp/bad\npath", "control"),
        ("/tmp/bad\x7fpath", "control"),
        ("/tmp/bad\u202epath", "control"),
        ("/tmp/bad*path", "OS-forbidden"),
    ],
)
def test_validate_data_root_rejects_bad_syntax(
    tmp_path: Path,
    bad_path: str,
    expected_substr: str,
) -> None:
    repo = _init_temp_git_repo(tmp_path / "repo")
    resolved, errors, _warnings = setup_local.validate_data_root(bad_path, repo)
    assert resolved is None
    assert any(expected_substr in err for err in errors), errors


@pytest.mark.parametrize("win_path", ["C:\\milcy_data", "C:/milcy_data", "d:\\data"])
def test_raw_path_syntax_accepts_valid_windows_drive(win_path: str) -> None:
    assert setup_local._check_raw_path_syntax(win_path) is None


def test_validate_data_root_revalidates_expanduser_and_relative_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _init_temp_git_repo(tmp_path / "repo")

    monkeypatch.setenv("HOME", "//server/roaming")
    resolved_unc, err_unc, _ = setup_local.validate_data_root("~/milcy_data", repo)
    assert resolved_unc is None
    assert any("UNC" in err for err in err_unc)

    fake_home = tmp_path / "home_ok"
    fake_home.mkdir()
    monkeypatch.setenv("HOME", str(fake_home))
    resolved_home, err_home, _ = setup_local.validate_data_root("~/milcy_data", repo)
    assert resolved_home == (fake_home / "milcy_data").resolve()
    assert not err_home

    monkeypatch.chdir(tmp_path)
    resolved_rel, err_rel, _ = setup_local.validate_data_root("rel_data", repo)
    assert resolved_rel == (tmp_path / "rel_data").resolve()
    assert not err_rel

    monkeypatch.chdir(repo)
    resolved_in, err_in, _ = setup_local.validate_data_root("sub_data", repo)
    assert resolved_in is None
    assert any("outside the repository" in err for err in err_in)


@pytest.mark.parametrize(
    "folder_name",
    [
        "OneDrive",
        "OneDrive - Personal",
        "onedrive",
        "Dropbox",
        "Dropbox.",
        "Dropbox (Personal)",
        "Google Drive",
        "Google Drive - Work",
        "GoogleDrive",
        "iCloud Drive",
        "Mobile Documents",
        "Box Sync",
        "Box Drive",
        "Nextcloud",
    ],
)
def test_validate_data_root_rejects_cloud_sync(
    tmp_path: Path,
    folder_name: str,
) -> None:
    repo = _init_temp_git_repo(tmp_path / "repo")
    cloud_path = tmp_path / folder_name / "milcy_data"
    resolved, errors, _warnings = setup_local.validate_data_root(str(cloud_path), repo)
    assert resolved is None
    assert any("cloud-sync" in err for err in errors)


def test_validate_data_root_rejects_onedrive_env_and_allows_benign_names(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _init_temp_git_repo(tmp_path / "repo")
    custom_sync = tmp_path / "custom_sync_root"
    custom_sync.mkdir()
    monkeypatch.setenv("OneDrive", str(custom_sync))
    res_env, err_env, _ = setup_local.validate_data_root(
        str(custom_sync / "milcy"), repo
    )
    assert res_env is None
    assert any("OneDrive" in err for err in err_env)

    monkeypatch.delenv("OneDrive", raising=False)
    for benign in ("sandbox_data", "box", "mybox_data"):
        res_ok, err_ok, _ = setup_local.validate_data_root(str(tmp_path / benign), repo)
        assert res_ok is not None
        assert not err_ok


def test_validate_data_root_rejects_inside_equal_or_parent_of_repo(
    tmp_path: Path,
) -> None:
    repo = _init_temp_git_repo(tmp_path / "workspace" / "repo")

    for target, substr in [
        (repo / "data", "outside the repository"),
        (repo, "outside the repository"),
        (tmp_path / "workspace", "ancestor of the repository"),
    ]:
        res, errs, _ = setup_local.validate_data_root(str(target), repo)
        assert res is None
        assert any(substr in err for err in errs)


def test_validate_and_init_reject_symlinks_junctions_and_files_atomically(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _init_temp_git_repo(tmp_path / "repo")
    real_dir = tmp_path / "real_storage"
    real_dir.mkdir()
    link_dir = tmp_path / "link_storage"
    link_dir.symlink_to(real_dir, target_is_directory=True)

    resolved, errors, _ = setup_local.validate_data_root(
        str(link_dir / "milcy_data"), repo
    )
    assert resolved is None
    assert any("symlink" in err for err in errors)

    regular_file = tmp_path / "not_a_dir"
    regular_file.write_text("x", encoding="utf-8")
    res_f, err_f, _ = setup_local.validate_data_root(str(regular_file), repo)
    assert res_f is None
    assert any("not a directory" in err for err in err_f)

    # Pre-validation prevents partial zone creation when holdout_final is a symlink
    atomic_root = tmp_path / "atomic_root"
    atomic_root.mkdir()
    (atomic_root / "holdout_final").symlink_to(real_dir, target_is_directory=True)
    results, rc = setup_local.init_data_root(str(atomic_root), repo)
    assert rc == 1
    assert any(r.name == "zone:holdout_final" and r.status == "fail" for r in results)
    assert not (atomic_root / "provisional").exists()

    # Pre-validation prevents partial zone creation when a zone is a regular file
    file_zone_root = tmp_path / "file_zone_root"
    file_zone_root.mkdir()
    (file_zone_root / "calibrated_fit").write_text("x", encoding="utf-8")
    res_fz, rc_fz = setup_local.init_data_root(str(file_zone_root), repo)
    assert rc_fz == 1
    assert any(r.name == "zone:calibrated_fit" and r.status == "fail" for r in res_fz)
    assert not (file_zone_root / "provisional").exists()

    # Simulated junction detection
    junc_root = tmp_path / "junc_root"
    monkeypatch.setattr(setup_local, "_is_junction", lambda p: p == junc_root)
    res_j, err_j, _ = setup_local.validate_data_root(str(junc_root / "sub"), repo)
    assert res_j is None
    assert any("junction" in err for err in err_j)


def test_validate_data_root_utf16_boundary_80_vs_81(tmp_path: Path) -> None:
    repo = _init_temp_git_repo(tmp_path / "repo")
    base_len = setup_local._utf16_code_units(str(tmp_path.resolve()) + "/")
    exact_80 = tmp_path / ("a" * max(1, 80 - base_len))
    res80, err80, warn80 = setup_local.validate_data_root(str(exact_80), repo)
    assert res80 is not None
    assert not err80
    assert not warn80

    over_81 = tmp_path / ("a" * max(1, 81 - base_len))
    res81, err81, warn81 = setup_local.validate_data_root(str(over_81), repo)
    assert res81 is not None
    assert not err81
    assert any("UTF-16" in warn for warn in warn81)


def test_check_python_version_requires_3_12(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(setup_local, "_python_version_tuple", lambda: (3, 11, 9))
    assert setup_local._check_python_version().status == "fail"

    monkeypatch.setattr(setup_local, "_python_version_tuple", lambda: (3, 12, 8))
    assert setup_local._check_python_version().status == "ok"


def test_doctor_is_read_only_and_covers_negative_cases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(setup_local, "_python_version_tuple", lambda: (3, 12, 8))
    repo = _init_temp_git_repo(tmp_path / "repo")
    monkeypatch.delenv("MILCY_DATA_ROOT", raising=False)

    # --doctor --data-root on non-existent path must NOT create directories
    uninit = tmp_path / "should_not_be_created"
    rc_ro = setup_local.main(
        ["--repo-root", str(repo), "--doctor", "--data-root", str(uninit), "--json"]
    )
    assert rc_ro == 1
    assert not uninit.exists()
    items_ro = json.loads(capsys.readouterr().out)
    assert any(
        i["name"] == "data_root" and "missing zones" in i["detail"] for i in items_ro
    )

    # Apply git config, then default no-arg invocation runs read-only doctor (warn only)
    assert setup_local.main(["--repo-root", str(repo), "--apply-git-config"]) == 0
    capsys.readouterr()
    rc_default = setup_local.main(["--repo-root", str(repo), "--json"])
    assert rc_default == 0
    items_def = json.loads(capsys.readouterr().out)
    assert any(i["name"] == "data_root" and i["status"] == "warn" for i in items_def)

    # --data-root "" must NOT fall back to MILCY_DATA_ROOT
    valid_root = tmp_path / "data_ok"
    assert (
        setup_local.main(
            [
                "--repo-root",
                str(repo),
                "--init-data-root",
                "--data-root",
                str(valid_root),
            ]
        )
        == 0
    )
    capsys.readouterr()
    monkeypatch.setenv("MILCY_DATA_ROOT", str(valid_root))
    rc_empty = setup_local.main(
        ["--repo-root", str(repo), "--doctor", "--data-root", "", "--json"]
    )
    assert rc_empty == 1
    items_empty = json.loads(capsys.readouterr().out)
    assert any(i["name"] == "data_root" and "empty" in i["detail"] for i in items_empty)

    # Full pass via MILCY_DATA_ROOT
    rc_ok = setup_local.main(
        ["--repo-root", str(repo), "--doctor", "--require-data-root", "--json"]
    )
    assert rc_ok == 0
    items_ok = json.loads(capsys.readouterr().out)
    assert not any(i["status"] == "fail" for i in items_ok)
    assert any(
        i["name"] == "git:core.quotepath" and i["status"] == "ok" for i in items_ok
    )
    assert any(
        i["name"] == "data_root" and "4 zones verified" in i["detail"] for i in items_ok
    )


def test_doctor_detects_missing_repo_missing_git_and_bad_zones(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(setup_local, "_python_version_tuple", lambda: (3, 12, 8))

    # Non-existent --repo-root returns structured JSON fail instead of traceback
    rc_no_repo = setup_local.main(
        ["--repo-root", str(tmp_path / "does_not_exist"), "--doctor", "--json"]
    )
    assert rc_no_repo == 1
    items_nr = json.loads(capsys.readouterr().out)
    assert items_nr[0]["name"] == "repo_root"
    assert items_nr[0]["status"] == "fail"

    # Symlink zone and file zone detected in --doctor
    repo = _init_temp_git_repo(tmp_path / "repo")
    assert setup_local.main(["--repo-root", str(repo), "--apply-git-config"]) == 0
    capsys.readouterr()

    bad_root = tmp_path / "bad_zones"
    bad_root.mkdir()
    real_target = tmp_path / "real_target"
    real_target.mkdir()
    (bad_root / "provisional").mkdir()
    (bad_root / "smoke_only").write_text("file", encoding="utf-8")
    (bad_root / "calibrated_fit").symlink_to(real_target, target_is_directory=True)
    rc_bz = setup_local.main(
        ["--repo-root", str(repo), "--doctor", "--data-root", str(bad_root), "--json"]
    )
    assert rc_bz == 1
    items_bz = json.loads(capsys.readouterr().out)
    assert any(
        i["name"] == "zone:smoke_only" and i["status"] == "fail" for i in items_bz
    )
    assert any(
        i["name"] == "zone:calibrated_fit" and i["status"] == "fail" for i in items_bz
    )

    # Missing git executable handled gracefully
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    res_nogit = setup_local._check_git_settings(repo)
    assert res_nogit[0].name == "git"
    assert res_nogit[0].status == "fail"


def test_run_git_handles_missing_binary_and_timeout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _raise_fnf(*_args: object, **_kwargs: object) -> object:
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", _raise_fnf)
    proc_fnf = setup_local._run_git(tmp_path, ["status"])
    assert proc_fnf.returncode == 127

    def _raise_timeout(*_args: object, **_kwargs: object) -> object:
        raise subprocess.TimeoutExpired(cmd=["git", "status"], timeout=15)

    monkeypatch.setattr(subprocess, "run", _raise_timeout)
    proc_to = setup_local._run_git(tmp_path, ["status"])
    assert proc_to.returncode == 124


def test_isolated_mode_cli_smoke() -> None:
    script = Path(__file__).resolve().parents[2] / "tools" / "setup_local.py"
    proc = subprocess.run(
        [sys.executable, "-I", str(script), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0
    assert "--init-data-root" in proc.stdout
    assert "--doctor" in proc.stdout
