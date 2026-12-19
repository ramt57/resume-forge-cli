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


def test_cli_tailor_writes_report_and_pdf_and_supports_no_report(
    tmp_path: Path, monkeypatch: Any
) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    ats_template = repo_root / "templates" / "ats_classic.docx"
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(_valid_payload()), encoding="utf-8")
    jd_file = tmp_path / "backend_jd.txt"
    jd_file.write_text("Seeking a Senior Backend Engineer skilled in Python and Docker.", "utf-8")
    out_docx = tmp_path / "out" / "alex.v2.resume.docx"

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
            str(ats_template),
            "-o",
            str(out_docx),
            "--save-json",
            "--pdf",
        ],
    )

    assert result.exit_code == 0, result.output
    report_file = tmp_path / "out" / "alex.v2.resume_report.md"
    pdf_file = tmp_path / "out" / "alex.v2.resume.pdf"
    assert report_file.exists()
    assert pdf_file.exists()
    assert "Quality Gate Summary" in result.output
    report_text = report_file.read_text(encoding="utf-8")
    assert "Python" in report_text
    assert "Docker" in report_text

    # --no-report suppresses report creation while keeping summary table
    out_no_rep = tmp_path / "out_norep" / "resume.docx"
    res_no_rep = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "-i",
            str(profile),
            "-t",
            str(ats_template),
            "-o",
            str(out_no_rep),
            "--no-report",
        ],
    )
    assert res_no_rep.exit_code == 0, res_no_rep.output
    assert "Quality Gate Summary" in res_no_rep.output
    assert not (tmp_path / "out_norep" / "resume_report.md").exists()


def test_cli_tailor_grounding_failure_exits_1_and_writes_report(
    tmp_path: Path, monkeypatch: Any
) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(_valid_payload()), encoding="utf-8")
    jd_file = tmp_path / "jd.txt"
    jd_file.write_text("Python backend role.", encoding="utf-8")
    template = _build_fixture_template(tmp_path / "tpl.docx")
    out_docx = tmp_path / "out" / "grounded_fail.docx"

    altered = _sample_tailored_resume().model_dump(mode="json")
    altered["experience"][0]["dates"] = "2018 - 2020"
    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: _FakeCLIProvider(
            [TailoredResume.model_validate(altered)]
        ),
    )

    result = runner.invoke(
        app,
        ["tailor", str(jd_file), "-i", str(profile), "-t", str(template), "-o", str(out_docx)],
    )

    assert result.exit_code == 1
    assert "experience[0].dates" in result.output
    report_file = tmp_path / "out" / "grounded_fail_report.md"
    assert report_file.exists()
    assert "experience[0].dates" in report_file.read_text(encoding="utf-8")


def test_cli_verify_json_sibling_docx_jd_and_pdf_strict(tmp_path: Path) -> None:
    from resume_forge.pdf import render_resume_pdf

    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(_valid_payload()), encoding="utf-8")
    jd_file = tmp_path / "jd.txt"
    jd_file.write_text("Looking for Python and Kubernetes experience.", encoding="utf-8")

    resume = _sample_tailored_resume()
    resume_json = tmp_path / "candidate.json"
    resume_json.write_text(resume.model_dump_json(indent=2), encoding="utf-8")

    # Clean sibling DOCX
    clean_docx = tmp_path / "candidate.docx"
    doc = Document()
    doc.add_paragraph("Alex Rivera")
    doc.save(str(clean_docx))

    # 1-page PDF passes
    one_page_pdf = render_resume_pdf(resume, tmp_path / "one.pdf").output_path
    res_ok = runner.invoke(
        app,
        [
            "verify",
            str(resume_json),
            "--profile",
            str(profile),
            "--jd",
            str(jd_file),
            "--pdf",
            str(one_page_pdf),
            "--report",
        ],
    )
    assert res_ok.exit_code == 0, res_ok.output
    assert (tmp_path / "candidate_report.md").exists()
    assert "PASS" in res_ok.output

    # Multi-page PDF warns (exit 0) by default and fails (exit 1) under --strict
    long_data = resume.model_dump(mode="json")
    long_data["experience"][0]["bullets"] = [f"Bullet {i}" for i in range(90)]
    long_pdf = render_resume_pdf(
        TailoredResume.model_validate(long_data), tmp_path / "two.pdf"
    ).output_path

    res_warn = runner.invoke(
        app,
        ["verify", str(resume_json), "-i", str(profile), "--pdf", str(long_pdf)],
    )
    assert res_warn.exit_code == 0, res_warn.output
    assert "WARN" in res_warn.output

    res_strict = runner.invoke(
        app,
        ["verify", str(resume_json), "-i", str(profile), "--pdf", str(long_pdf), "--strict"],
    )
    assert res_strict.exit_code == 1
    assert "FAIL" in res_strict.output

    # Dirty sibling DOCX causes failure when verifying JSON
    dirty_doc = Document()
    dirty_doc.add_paragraph("Unrendered {{ leftover }} tag")
    dirty_doc.save(str(clean_docx))
    res_dirty = runner.invoke(app, ["verify", str(resume_json), "-i", str(profile)])
    assert res_dirty.exit_code == 1
    assert "{{ leftover }}" in res_dirty.output


def test_cli_verify_grounding_failure_and_standalone_docx(tmp_path: Path) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(_valid_payload()), encoding="utf-8")

    # Grounding failure on JSON exits 1
    bad = _sample_tailored_resume().model_dump(mode="json")
    bad["certifications"] = ["Fake Cert"]
    bad_json = tmp_path / "bad.json"
    bad_json.write_text(json.dumps(bad), encoding="utf-8")
    res_bad = runner.invoke(app, ["verify", str(bad_json), "-i", str(profile)])
    assert res_bad.exit_code == 1
    assert "certifications[0]" in res_bad.output

    # Standalone clean DOCX skips grounding & does NOT fail even under --strict
    standalone_docx = tmp_path / "only.docx"
    clean_doc = Document()
    clean_doc.add_paragraph("Clean Resume")
    clean_doc.save(str(standalone_docx))
    res_standalone = runner.invoke(app, ["verify", str(standalone_docx), "--strict"])
    assert res_standalone.exit_code == 0, res_standalone.output
    assert "SKIP" in res_standalone.output

    # Standalone dirty DOCX exits 1
    dirty_docx = tmp_path / "dirty.docx"
    dirty_doc = Document()
    dirty_doc.sections[0].footer.paragraphs[0].text = "Bad {% endif %}"
    dirty_doc.save(str(dirty_docx))
    res_dirty_docx = runner.invoke(app, ["verify", str(dirty_docx)])
    assert res_dirty_docx.exit_code == 1
    assert "footer" in res_dirty_docx.output

    # MasterProfile JSON passed to verify is rejected cleanly
    res_master = runner.invoke(app, ["verify", str(profile), "-i", str(profile)])
    assert res_master.exit_code == 1
    assert "MasterProfile" in res_master.output

    # Unsupported extension exits 1
    bad_ext = tmp_path / "notes.txt"
    bad_ext.write_text("hi", encoding="utf-8")
    res_ext = runner.invoke(app, ["verify", str(bad_ext)])
    assert res_ext.exit_code == 1
    assert "Unsupported file extension" in res_ext.output


def test_cli_tailor_pdf_multipage_warns_by_default_and_fails_with_strict(
    tmp_path: Path, monkeypatch: Any
) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(_valid_payload()), encoding="utf-8")
    jd_file = tmp_path / "jd.txt"
    jd_file.write_text("Seeking a Senior Backend Engineer with Python experience.", "utf-8")
    template = _build_fixture_template(tmp_path / "tpl.docx")

    long_resume = _sample_tailored_resume().model_dump(mode="json")
    long_resume["experience"][0]["bullets"] = [
        f"Delivered scalable backend improvement #{i + 1}." for i in range(90)
    ]
    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: _FakeCLIProvider(
            [TailoredResume.model_validate(long_resume)]
        ),
    )

    out_warn = tmp_path / "out_warn" / "long.docx"
    res_warn = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_warn),
            "--pdf",
        ],
    )
    assert res_warn.exit_code == 0, res_warn.output
    assert "WARN" in res_warn.output
    assert "exceeds 1-page target" in res_warn.output
    assert (tmp_path / "out_warn" / "long.pdf").exists()

    out_strict = tmp_path / "out_strict" / "long.docx"
    res_strict = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_strict),
            "--pdf",
            "--strict",
        ],
    )
    assert res_strict.exit_code == 1
    assert "FAIL" in res_strict.output
    assert "exceeds 1-page target" in res_strict.output
