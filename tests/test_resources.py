"""Unit tests for frozen-aware bundled asset and template resolution."""

from __future__ import annotations

from pathlib import Path

import pytest

from resume_forge.cli import initialize_workspace
from resume_forge.resources import (
    BUNDLED_ASSET_PATHS,
    bundle_root,
    is_frozen,
    read_starter_bytes,
    resolve_asset,
    resolve_template_path,
)


def _write_fake_bundle(bundle_dir: Path) -> None:
    """Populate a fake PyInstaller _MEIPASS directory with read-only starter assets."""
    (bundle_dir / "templates").mkdir(parents=True, exist_ok=True)
    (bundle_dir / "data").mkdir(parents=True, exist_ok=True)
    (bundle_dir / "templates" / "ats_classic.docx").write_bytes(b"BUNDLED_CLASSIC")
    (bundle_dir / "templates" / "ats_modern.docx").write_bytes(b"BUNDLED_MODERN")
    (bundle_dir / "data" / "master_profile.example.json").write_text(
        '{"basics": {"name": "Bundled User"}}', encoding="utf-8"
    )
    (bundle_dir / ".env.example").write_text("RESUME_FORGE_PROVIDER=local\n", encoding="utf-8")


def test_is_frozen_and_bundle_root_in_normal_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr("sys.frozen", raising=False)
    monkeypatch.delattr("sys._MEIPASS", raising=False)

    assert is_frozen() is False
    assert bundle_root() is None


def test_is_frozen_and_bundle_root_in_frozen_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle_dir = tmp_path / "meipass"
    bundle_dir.mkdir()
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys._MEIPASS", str(bundle_dir), raising=False)

    assert is_frozen() is True
    assert bundle_root() == bundle_dir


def test_resolve_asset_frozen_fallback_for_all_bundled_assets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle_dir = tmp_path / "meipass"
    work_dir = tmp_path / "empty_cwd"
    work_dir.mkdir()
    _write_fake_bundle(bundle_dir)

    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys._MEIPASS", str(bundle_dir), raising=False)
    monkeypatch.chdir(work_dir)

    for rel in BUNDLED_ASSET_PATHS:
        resolved = resolve_asset(rel)
        assert resolved == bundle_dir / rel
        assert resolved.is_file()


def test_resolve_asset_prefers_cwd_over_frozen_bundle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle_dir = tmp_path / "meipass"
    work_dir = tmp_path / "custom_cwd"
    (work_dir / "templates").mkdir(parents=True)
    _write_fake_bundle(bundle_dir)

    custom_template = work_dir / "templates" / "ats_classic.docx"
    custom_template.write_bytes(b"CUSTOM_CLASSIC")

    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys._MEIPASS", str(bundle_dir), raising=False)
    monkeypatch.chdir(work_dir)

    resolved = resolve_asset(Path("templates/ats_classic.docx"))
    assert resolved.resolve() == custom_template.resolve()
    assert resolved.read_bytes() == b"CUSTOM_CLASSIC"


def test_resolve_asset_missing_raises_file_not_found(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle_dir = tmp_path / "meipass"
    work_dir = tmp_path / "empty_cwd"
    bundle_dir.mkdir()
    work_dir.mkdir()

    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys._MEIPASS", str(bundle_dir), raising=False)
    monkeypatch.chdir(work_dir)

    with pytest.raises(FileNotFoundError, match="missing_file\\.docx"):
        resolve_asset(Path("templates/missing_file.docx"))


def test_resolve_template_path_custom_missing_not_substituted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle_dir = tmp_path / "meipass"
    work_dir = tmp_path / "empty_cwd"
    work_dir.mkdir()
    _write_fake_bundle(bundle_dir)

    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys._MEIPASS", str(bundle_dir), raising=False)
    monkeypatch.chdir(work_dir)

    custom_missing = Path("custom/nonexistent.docx")
    assert resolve_template_path(custom_missing) == custom_missing


def test_resolve_template_path_default_falls_back_to_bundle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle_dir = tmp_path / "meipass"
    work_dir = tmp_path / "empty_cwd"
    work_dir.mkdir()
    _write_fake_bundle(bundle_dir)

    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys._MEIPASS", str(bundle_dir), raising=False)
    monkeypatch.chdir(work_dir)

    resolved_classic = resolve_template_path(Path("templates/ats_classic.docx"))
    resolved_modern = resolve_template_path(Path("templates/ats_modern.docx"))
    assert resolved_classic == bundle_dir / "templates" / "ats_classic.docx"
    assert resolved_modern == bundle_dir / "templates" / "ats_modern.docx"


def test_read_starter_bytes_cwd_first_and_frozen_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle_dir = tmp_path / "meipass"
    work_dir = tmp_path / "cwd"
    work_dir.mkdir()
    _write_fake_bundle(bundle_dir)

    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys._MEIPASS", str(bundle_dir), raising=False)
    monkeypatch.chdir(work_dir)

    data, origin = read_starter_bytes(
        Path("data/master_profile.example.json"), "master_profile.example.json"
    )
    assert origin == "bundled"
    assert b"Bundled User" in data

    local_example = work_dir / "data" / "master_profile.example.json"
    local_example.parent.mkdir(parents=True, exist_ok=True)
    local_example.write_text('{"basics": {"name": "Local Override"}}', encoding="utf-8")

    data, origin = read_starter_bytes(
        Path("data/master_profile.example.json"), "master_profile.example.json"
    )
    assert origin == "local"
    assert b"Local Override" in data


def test_read_starter_bytes_prefer_local_false_uses_bundled_in_frozen_and_normal_modes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle_dir = tmp_path / "meipass"
    work_dir = tmp_path / "cwd"
    work_dir.mkdir()
    _write_fake_bundle(bundle_dir)

    local_env = work_dir / ".env.example"
    local_env.write_text("USER_MODIFIED=1\n", encoding="utf-8")

    # Frozen mode with prefer_local=False must ignore modified CWD copy
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys._MEIPASS", str(bundle_dir), raising=False)
    monkeypatch.chdir(work_dir)

    data, origin = read_starter_bytes(
        Path(".env.example"), ".env.example", prefer_local=False
    )
    assert origin == "bundled"
    assert data == b"RESUME_FORGE_PROVIDER=local\n"

    # Non-frozen mode with prefer_local=False must also ignore modified CWD copy
    monkeypatch.delattr("sys.frozen", raising=False)
    monkeypatch.delattr("sys._MEIPASS", raising=False)

    data_normal, origin_normal = read_starter_bytes(
        Path(".env.example"), ".env.example", prefer_local=False
    )
    assert origin_normal == "bundled"
    assert b"USER_MODIFIED=1" not in data_normal
    assert b"RESUME_FORGE_PROVIDER=local" in data_normal


def test_init_in_empty_dir_uses_frozen_bundle_assets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bundle_dir = tmp_path / "meipass"
    work_dir = tmp_path / "user_workspace"
    work_dir.mkdir()
    _write_fake_bundle(bundle_dir)

    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys._MEIPASS", str(bundle_dir), raising=False)
    monkeypatch.chdir(work_dir)

    result = initialize_workspace(force=False)

    assert (work_dir / "data").is_dir()
    assert (work_dir / "jds").is_dir()
    assert (work_dir / "output").is_dir()
    assert (work_dir / "templates").is_dir()
    assert (work_dir / "data" / "master_profile.json").is_file()
    assert (work_dir / ".env").is_file()
    assert (work_dir / ".env.example").read_bytes() == b"RESUME_FORGE_PROVIDER=local\n"
    assert (work_dir / "templates" / "ats_classic.docx").read_bytes() == b"BUNDLED_CLASSIC"
    assert (work_dir / "templates" / "ats_modern.docx").read_bytes() == b"BUNDLED_MODERN"
    assert "Bundled User" in (work_dir / "data" / "master_profile.json").read_text(encoding="utf-8")
    assert result.sources_used[Path("data/master_profile.json")] == "bundled"
    assert result.sources_used[Path(".env")] == "bundled"
    assert result.sources_used[Path(".env.example")] == "bundled"
    assert result.sources_used[Path("templates/ats_classic.docx")] == "bundled"
    assert result.sources_used[Path("templates/ats_modern.docx")] == "bundled"

    # Modifying bundled templates or .env.example in place is preserved without force and
    # restored with force.
    (work_dir / "templates" / "ats_classic.docx").write_bytes(b"USER_CLASSIC")
    (work_dir / ".env.example").write_bytes(b"USER_ENV_EXAMPLE\n")
    skip_res = initialize_workspace(force=False)
    assert (work_dir / "templates" / "ats_classic.docx").read_bytes() == b"USER_CLASSIC"
    assert (work_dir / ".env.example").read_bytes() == b"USER_ENV_EXAMPLE\n"
    assert Path("templates/ats_classic.docx") in skip_res.skipped_files
    assert Path(".env.example") in skip_res.skipped_files

    force_res = initialize_workspace(force=True)
    assert (work_dir / "templates" / "ats_classic.docx").read_bytes() == b"BUNDLED_CLASSIC"
    assert (work_dir / ".env.example").read_bytes() == b"RESUME_FORGE_PROVIDER=local\n"
    assert Path("templates/ats_classic.docx") in force_res.overwritten_files
    assert Path(".env.example") in force_res.overwritten_files


def test_pyinstaller_spec_bundles_templates_and_starter_files() -> None:
    spec_path = Path(__file__).resolve().parents[1] / "packaging" / "resume-forge.spec"
    spec_text = spec_path.read_text(encoding="utf-8")

    assert '"templates" / "ats_classic.docx"' in spec_text
    assert '"templates" / "ats_modern.docx"' in spec_text
    assert '"data" / "master_profile.example.json"' in spec_text
    assert '".env.example"' in spec_text
