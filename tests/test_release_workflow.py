"""Validation tests for the multi-platform GitHub Actions release workflow."""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
RELEASE_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "release.yml"


def test_release_workflow_is_valid_yaml_and_matches_contract() -> None:
    assert RELEASE_WORKFLOW_PATH.is_file()
    raw = RELEASE_WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "secrets." not in raw
    assert "GEMINI_API_KEY" not in raw

    parsed = yaml.safe_load(raw)
    assert isinstance(parsed, dict)

    # PyYAML parses bare `on:` as boolean True (YAML 1.1).
    triggers = parsed.get("on", parsed.get(True))
    assert isinstance(triggers, dict)
    assert triggers["push"]["tags"] == ["v*"]
    assert "workflow_dispatch" in triggers

    jobs = parsed["jobs"]
    assert "build" in jobs
    assert "release" in jobs

    build_job = jobs["build"]
    include = build_job["strategy"]["matrix"]["include"]
    os_to_artifact = {entry["os"]: entry["artifact_name"] for entry in include}
    assert os_to_artifact == {
        "ubuntu-latest": "resume-forge-linux",
        "macos-latest": "resume-forge-macos",
        "windows-latest": "resume-forge-windows.exe",
    }

    steps = build_job["steps"]
    assert any(str(s.get("uses", "")).startswith("astral-sh/setup-uv") for s in steps)
    assert any(str(s.get("uses", "")).startswith("actions/upload-artifact") for s in steps)

    commands = "\n".join(str(s.get("run", "")) for s in steps)
    assert "uv sync --dev --group packaging" in commands
    assert "templates/build_templates.py" in commands
    assert "pyinstaller packaging/resume-forge.spec" in commands
    assert "--help" in commands
    assert "init" in commands
    assert "render" in commands
    assert "output/smoke_classic.docx" in commands

    unix_smoke = next(
        str(s.get("run", ""))
        for s in steps
        if "Smoke-test compiled binary offline (Unix)" in str(s.get("name", ""))
    )
    windows_smoke = next(
        str(s.get("run", ""))
        for s in steps
        if "Smoke-test compiled binary offline (Windows)" in str(s.get("name", ""))
    )
    for asset in ("templates/ats_classic.docx", "templates/ats_modern.docx", ".env.example"):
        assert f'test -s "{asset}"' in unix_smoke
        assert asset in windows_smoke
        assert "Length -eq 0" in windows_smoke

    release_job = jobs["release"]
    assert release_job["needs"] == "build"
    assert "refs/tags/v" in str(release_job["if"])
    assert release_job["permissions"]["contents"] == "write"
    release_uses = [str(s.get("uses", "")) for s in release_job["steps"]]
    assert any(u.startswith("actions/download-artifact") for u in release_uses)
    assert any(u.startswith("softprops/action-gh-release") for u in release_uses)
