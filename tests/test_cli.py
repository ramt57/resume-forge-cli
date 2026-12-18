"""CLI unit tests for `resume-forge validate`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from docx import Document
from typer.testing import CliRunner

from resume_forge.cli import app

runner = CliRunner()


def _valid_payload() -> dict[str, Any]:
    return {
        "meta": {
            "schema_version": "1.0",
            "owner": "Alex Rivera",
            "years_of_experience": 6,
            "primary_focus": "Backend Engineering",
            "primary_domain": "Cloud Platforms",
            "career_interests": ["Distributed Systems"],
            "secondary_strengths": ["CI/CD"],
            "description": "Synthetic profile for CLI tests.",
            "tailoring_rules": {"max_pages": 1},
            "status": "ready",
        },
        "basics": {
            "name": "Alex Rivera",
            "location": "Austin, TX",
            "email": "alex.rivera@example.com",
            "phone": "+1-555-010-0199",
            "linkedin": "https://www.linkedin.com/in/alex-rivera-example",
            "github": "https://github.com/alex-rivera-example",
            "languages_spoken": ["English"],
            "target_titles": ["Senior Backend Engineer"],
        },
        "summary_pool": {"general": "Backend engineer building reliable platforms."},
        "skills_pool": {"languages": ["Python"]},
        "experience_pool": [
            {
                "id": "exp-1",
                "role": "Senior Engineer",
                "company": "Acme Cloud",
                "location": "Remote",
                "dates": "2022 - Present",
                "bullets": [
                    {
                        "id": "b-1",
                        "tags": ["python"],
                        "text": "Improved service throughput by 25%.",
                    }
                ],
            }
        ],
        "projects_pool": [],
        "education": [
            {
                "degree": "B.S. Computer Science",
                "institution": "State University",
                "location": "Austin, TX",
                "dates": "2015 - 2019",
                "include_by_default": True,
            }
        ],
        "certifications": [],
    }


def test_cli_validate_explicit_valid_path(tmp_path: Path) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(_valid_payload()), encoding="utf-8")

    result = runner.invoke(app, ["validate", str(profile)])

    assert result.exit_code == 0
    assert "Alex Rivera" in result.output


def test_cli_validate_default_path(tmp_path: Path, monkeypatch: Any) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "master_profile.json").write_text(
        json.dumps(_valid_payload()),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["validate"])

    assert result.exit_code == 0
    assert "Alex Rivera" in result.output


def test_cli_validate_default_path_missing_shows_tip(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["validate"])

    assert result.exit_code == 1
    assert "master_profile.example.json" in result.output


def test_cli_validate_warns_on_placeholders_and_unknown_keys_with_exit_0(tmp_path: Path) -> None:
    payload = _valid_payload()
    payload["basics"]["name"] = "[Your Name]"
    payload["experience_pool"][0]["bullets"][0]["text"] = "Cut latency by [XX]%."
    payload["extra_section"] = {"note": "typo"}

    profile = tmp_path / "warn_profile.json"
    profile.write_text(json.dumps(payload), encoding="utf-8")

    result = runner.invoke(app, ["validate", str(profile)])

    assert result.exit_code == 0
    assert "basics.name" in result.output
    assert "experience_pool[0].bullets[0].text" in result.output
    assert "extra_section" in result.output


def test_cli_validate_schema_error_exits_1(tmp_path: Path) -> None:
    payload = _valid_payload()
    del payload["basics"]["email"]

    profile = tmp_path / "invalid.json"
    profile.write_text(json.dumps(payload), encoding="utf-8")

    result = runner.invoke(app, ["validate", str(profile)])

    assert result.exit_code == 1
    assert "basics.email" in result.output


def _build_fixture_template(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    doc.add_paragraph("{{ basics.name }}")
    doc.add_paragraph("{%p if target_role %}")
    doc.add_paragraph("{{ target_role }}")
    doc.add_paragraph("{%p endif %}")
    doc.add_paragraph("{{ summary }}")
    doc.save(str(path))
    return path


def test_cli_render_explicit_flags_and_nested_output(tmp_path: Path) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(_valid_payload()), encoding="utf-8")
    template = _build_fixture_template(tmp_path / "template.docx")
    output = tmp_path / "nested" / "dir" / "out.docx"

    result = runner.invoke(
        app,
        ["render", "-i", str(profile), "-t", str(template), "-o", str(output)],
    )

    assert result.exit_code == 0
    assert output.exists()
    doc = Document(str(output))
    rendered_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Alex Rivera" in rendered_text
    assert "Senior Backend Engineer" in rendered_text


def test_cli_render_uses_default_paths(tmp_path: Path, monkeypatch: Any) -> None:
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "master_profile.json").write_text(
        json.dumps(_valid_payload()),
        encoding="utf-8",
    )
    _build_fixture_template(tmp_path / "templates" / "ats_classic.docx")
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["render"])

    assert result.exit_code == 0
    expected_out = tmp_path / "output" / "resume.docx"
    assert expected_out.exists()
    doc = Document(str(expected_out))
    assert "Alex Rivera" in "\n".join(p.text for p in doc.paragraphs)


def test_cli_render_error_paths_exit_1_and_preserve_output(tmp_path: Path) -> None:
    valid_input = tmp_path / "profile.json"
    valid_input.write_text(json.dumps(_valid_payload()), encoding="utf-8")
    out = tmp_path / "resume.docx"

    # Missing template
    res_missing_tpl = runner.invoke(
        app,
        [
            "render",
            "--input",
            str(valid_input),
            "--template",
            str(tmp_path / "nope.docx"),
            "-o",
            str(out),
        ],
    )
    assert res_missing_tpl.exit_code == 1
    assert "not found" in res_missing_tpl.output
    assert not out.exists()

    # Corrupt template
    bad_tpl = tmp_path / "bad.docx"
    bad_tpl.write_text("garbage", encoding="utf-8")
    res_bad_tpl = runner.invoke(
        app,
        ["render", "--input", str(valid_input), "--template", str(bad_tpl), "-o", str(out)],
    )
    assert res_bad_tpl.exit_code == 1
    assert not out.exists()

    # Unrendered marker leaves existing output untouched
    raw_tpl = tmp_path / "raw_marker.docx"
    doc = Document()
    doc.add_paragraph("{% raw %}{{ leftover_var }}{% endraw %}")
    doc.save(str(raw_tpl))
    out.write_bytes(b"KEEP_ME")

    res_marker = runner.invoke(
        app,
        ["render", "--input", str(valid_input), "--template", str(raw_tpl), "-o", str(out)],
    )
    assert res_marker.exit_code == 1
    assert "unrendered" in res_marker.output.lower()
    assert out.read_bytes() == b"KEEP_ME"

    # Invalid JSON input
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{", encoding="utf-8")
    res_bad_json = runner.invoke(
        app,
        ["render", "--input", str(bad_json), "--template", str(raw_tpl), "-o", str(out)],
    )
    assert res_bad_json.exit_code == 1
    assert "Invalid JSON" in res_bad_json.output
