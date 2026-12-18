"""CLI unit tests for `resume-forge validate`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from docx import Document
from typer.testing import CliRunner

from resume_forge.cli import app
from resume_forge.llm.base import LLMConnectionError, LLMProvider, SchemaValidationError, T
from resume_forge.renderer import find_unrendered_markers
from resume_forge.schema import TailoredResume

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


class _FakeCLIProvider(LLMProvider):
    model_name = "mock-tailor-model"

    def __init__(self, outcomes: list[Any]) -> None:
        self._outcomes = list(outcomes)

    def generate_structured(self, prompt: str, response_model: type[T]) -> T:
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, TailoredResume):
            return outcome  # type: ignore[return-value]
        return response_model.model_validate(outcome)


def _sample_tailored_resume() -> TailoredResume:
    return TailoredResume.model_validate(
        {
            "basics": _valid_payload()["basics"],
            "summary": "Backend engineer building reliable platforms.",
            "summary_angle": "general",
            "target_role": "Senior Backend Engineer",
            "skills": {
                "ai_llm_and_pipelines": ["Structured Outputs", "Prompt Evaluation"],
                "languages": ["Python"],
            },
            "experience": [
                {
                    "id": "exp-1",
                    "role": "Senior Engineer",
                    "company": "Acme Cloud",
                    "location": "Remote",
                    "dates": "2022 - Present",
                    "bullets": ["Improved service throughput by 25%."],
                }
            ],
            "projects": [],
            "education": _valid_payload()["education"],
            "certifications": [],
        }
    )


def test_cli_tailor_default_output_and_save_json_with_ats_template(
    tmp_path: Path, monkeypatch: Any
) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    ats_template = repo_root / "templates" / "ats_classic.docx"
    assert ats_template.exists()

    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "master_profile.json").write_text(
        json.dumps(_valid_payload()),
        encoding="utf-8",
    )
    jd_dir = tmp_path / "jds"
    jd_dir.mkdir()
    jd_file = jd_dir / "sample_jd.txt"
    jd_file.write_text("Seeking a Senior Backend Engineer with Python skills.", encoding="utf-8")

    captured: dict[str, Any] = {}

    def _fake_create_provider(
        provider_name: str | None = None, model: str | None = None
    ) -> LLMProvider:
        captured["provider_name"] = provider_name
        captured["model"] = model
        return _FakeCLIProvider([_sample_tailored_resume()])

    monkeypatch.setattr("resume_forge.cli.create_provider", _fake_create_provider)
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "--provider",
            "local",
            "--model",
            "qwen2.5:14b",
            "--template",
            str(ats_template),
            "--save-json",
        ],
    )

    assert result.exit_code == 0, result.output
    assert captured == {"provider_name": "local", "model": "qwen2.5:14b"}

    expected_docx = tmp_path / "output" / "sample_jd_Resume.docx"
    expected_json = tmp_path / "output" / "sample_jd_Resume.json"
    assert expected_docx.exists()
    assert expected_json.exists()
    assert find_unrendered_markers(expected_docx.read_bytes()) == []

    doc = Document(str(expected_docx))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Alex Rivera" in full_text
    assert "AI, LLM & Pipelines" in full_text
    assert "Senior Engineer" in full_text
    assert "2022 - Present" in full_text

    saved_payload = json.loads(expected_json.read_text(encoding="utf-8"))
    validated = TailoredResume.model_validate(saved_payload)
    assert validated.target_role == "Senior Backend Engineer"


def test_cli_tailor_custom_output_with_multidot_save_json(
    tmp_path: Path, monkeypatch: Any
) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(_valid_payload()), encoding="utf-8")
    jd_file = tmp_path / "role.md"
    jd_file.write_text("# Backend Role\nPython & APIs.", encoding="utf-8")
    template = _build_fixture_template(tmp_path / "tpl.docx")
    custom_out = tmp_path / "out" / "my.v2.docx"

    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: _FakeCLIProvider([_sample_tailored_resume()]),
    )

    result = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(custom_out),
            "--save-json",
        ],
    )

    assert result.exit_code == 0, result.output
    assert custom_out.exists()
    assert (tmp_path / "out" / "my.v2.json").exists()


def test_cli_tailor_error_paths_exit_1_and_write_no_files(
    tmp_path: Path, monkeypatch: Any
) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(_valid_payload()), encoding="utf-8")
    jd_file = tmp_path / "jd.txt"
    jd_file.write_text("Backend role", encoding="utf-8")
    template = _build_fixture_template(tmp_path / "tpl.docx")
    out_docx = tmp_path / "out" / "resume.docx"
    out_json = tmp_path / "out" / "resume.json"

    # 1. Invalid JD extension
    bad_jd = tmp_path / "jd.pdf"
    bad_jd.write_text("Backend", encoding="utf-8")
    res_bad_jd = runner.invoke(
        app,
        ["tailor", str(bad_jd), "-i", str(profile), "-t", str(template), "-o", str(out_docx)],
    )
    assert res_bad_jd.exit_code == 1
    assert not out_docx.exists()

    # 2. Missing provider configuration
    for var in (
        "RESUME_FORGE_PROVIDER",
        "LOCAL_LLM_BASE_URL",
        "LOCAL_LLM_MODEL",
        "GEMINI_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)
    (tmp_path / ".env").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    res_no_provider = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_docx),
            "--save-json",
        ],
    )
    assert res_no_provider.exit_code == 1
    assert not out_docx.exists()
    assert not out_json.exists()

    # 3. Unreachable endpoint
    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: _FakeCLIProvider(
            [LLMConnectionError("Connection refused")]
        ),
    )
    res_unreachable = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_docx),
            "--save-json",
        ],
    )
    assert res_unreachable.exit_code == 1
    assert "Connection refused" in res_unreachable.output
    assert not out_docx.exists()
    assert not out_json.exists()

    # 4. Retry exhaustion on repeated schema failures
    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: _FakeCLIProvider(
            [
                SchemaValidationError("extra key"),
                SchemaValidationError("extra key"),
            ]
        ),
    )
    res_exhausted = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_docx),
            "--save-json",
        ],
    )
    assert res_exhausted.exit_code == 1
    normalized_output = " ".join(res_exhausted.output.split())
    assert "2 attempts" in normalized_output
    assert not out_docx.exists()
    assert not out_json.exists()
