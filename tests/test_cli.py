"""CLI unit tests for `resume-forge validate`."""

from __future__ import annotations

import json
import re
import time
import zipfile
from pathlib import Path
from typing import Any

import pytest
from docx import Document
from typer.testing import CliRunner

from resume_forge.cli import InitError, app, initialize_workspace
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
    del payload["basics"]["name"]

    profile = tmp_path / "invalid.json"
    profile.write_text(json.dumps(payload), encoding="utf-8")

    result = runner.invoke(app, ["validate", str(profile)])

    assert result.exit_code == 1
    assert "basics.name" in result.output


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
    assert "Ai Llm & Pipelines" in full_text
    assert "Senior Engineer" in full_text
    assert "2022 - Present" in full_text

    saved_payload = json.loads(expected_json.read_text(encoding="utf-8"))
    validated = TailoredResume.model_validate(saved_payload)
    assert validated.target_role == "Senior Backend Engineer"


def test_cli_tailor_custom_output_with_multidot_save_json(tmp_path: Path, monkeypatch: Any) -> None:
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


def test_cli_tailor_error_paths_exit_1_and_write_no_files(tmp_path: Path, monkeypatch: Any) -> None:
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
    assert "Docker" not in report_text  # Not in profile or --keywords; no hardcoded tech dict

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


# ---------------------------------------------------------------------------
# Phase 5 tests: `init`, `batch`, and idempotent caching (100% offline)
# ---------------------------------------------------------------------------


def _docx_zip_contents(path: Path) -> dict[str, bytes]:
    """Read DOCX archive entries ignoring ZIP timestamps/headers for CI rebuild parity."""
    with zipfile.ZipFile(path) as zf:
        return {name: zf.read(name) for name in sorted(zf.namelist())}


def test_starter_fallback_files_match_repo_root_examples() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    starter_dir = repo_root / "src" / "resume_forge" / "starter"
    assert (starter_dir / "master_profile.example.json").read_bytes() == (
        repo_root / "data" / "master_profile.example.json"
    ).read_bytes()
    assert (starter_dir / ".env.example").read_bytes() == (repo_root / ".env.example").read_bytes()
    assert _docx_zip_contents(starter_dir / "ats_classic.docx") == _docx_zip_contents(
        repo_root / "templates" / "ats_classic.docx"
    )
    assert _docx_zip_contents(starter_dir / "ats_modern.docx") == _docx_zip_contents(
        repo_root / "templates" / "ats_modern.docx"
    )


def test_cli_init_empty_dir_uses_bundled_starter_and_prints_checklist(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["init"])

    assert result.exit_code == 0, result.output
    for dirname in ("data", "jds", "output", "templates"):
        assert (tmp_path / dirname).is_dir()

    repo_root = Path(__file__).resolve().parent.parent
    assert (tmp_path / "data" / "master_profile.json").read_bytes() == (
        repo_root / "data" / "master_profile.example.json"
    ).read_bytes()
    assert (tmp_path / ".env").read_bytes() == (repo_root / ".env.example").read_bytes()
    assert (tmp_path / ".env.example").read_bytes() == (repo_root / ".env.example").read_bytes()
    assert _docx_zip_contents(tmp_path / "templates" / "ats_classic.docx") == _docx_zip_contents(
        repo_root / "templates" / "ats_classic.docx"
    )
    assert _docx_zip_contents(tmp_path / "templates" / "ats_modern.docx") == _docx_zip_contents(
        repo_root / "templates" / "ats_modern.docx"
    )
    assert "Next Steps" in result.output
    assert "data/master_profile.json" in result.output
    assert ".env" in result.output
    assert "jds/" in result.output
    assert "resume-forge batch" in result.output


def test_cli_init_templates_wheel_fallback_skip_and_force_restore(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """Simulate a pip/uv wheel install (`_REPO_ROOT` has no templates) with skip & --force."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("resume_forge.resources._REPO_ROOT", tmp_path / "no_repo_checkout")

    res_create = runner.invoke(app, ["init"])
    assert res_create.exit_code == 0, res_create.output

    classic_dest = tmp_path / "templates" / "ats_classic.docx"
    modern_dest = tmp_path / "templates" / "ats_modern.docx"
    env_example_dest = tmp_path / ".env.example"
    orig_classic = _docx_zip_contents(classic_dest)
    orig_modern = _docx_zip_contents(modern_dest)
    orig_env_example = env_example_dest.read_bytes()
    assert classic_dest.is_file() and modern_dest.is_file() and env_example_dest.is_file()

    # User modifies classic template and .env.example -> `init` without --force must preserve both.
    classic_dest.write_bytes(b"USER_MODIFIED_CLASSIC")
    env_example_dest.write_text("# user customized example\n", encoding="utf-8")
    res_skip = runner.invoke(app, ["init"])
    assert res_skip.exit_code == 0, res_skip.output
    assert classic_dest.read_bytes() == b"USER_MODIFIED_CLASSIC"
    assert env_example_dest.read_text(encoding="utf-8") == "# user customized example\n"
    assert "Skipped existing" in res_skip.output

    # `init --force` must restore genuine bundled defaults (not self-overwrite).
    res_force = runner.invoke(app, ["init", "--force"])
    assert res_force.exit_code == 0, res_force.output
    assert _docx_zip_contents(classic_dest) == orig_classic
    assert _docx_zip_contents(modern_dest) == orig_modern
    assert env_example_dest.read_bytes() == orig_env_example
    assert "Overwrote" in res_force.output


def test_cli_init_fails_when_starter_target_is_a_directory(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.chdir(tmp_path)
    colliding_dir = tmp_path / "templates" / "ats_classic.docx"
    colliding_dir.mkdir(parents=True)

    with pytest.raises(InitError, match="occupied by a directory"):
        initialize_workspace(force=False)
    with pytest.raises(InitError, match="occupied by a directory"):
        initialize_workspace(force=True)

    res_no_force = runner.invoke(app, ["init"])
    assert res_no_force.exit_code == 1
    assert "occupied by a directory" in res_no_force.output
    assert "templates/ats_classic.docx" in res_no_force.output
    assert colliding_dir.is_dir()

    res_force = runner.invoke(app, ["init", "--force"])
    assert res_force.exit_code == 1
    assert "occupied by a directory" in res_force.output
    assert colliding_dir.is_dir()


def test_cli_init_prefers_local_examples_skips_existing_and_force_overwrites(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "jds").mkdir()
    (tmp_path / "output").mkdir()
    (tmp_path / "templates").mkdir()

    local_profile_example = tmp_path / "data" / "master_profile.example.json"
    local_profile_example.write_text('{"local": "profile-example"}', encoding="utf-8")
    local_env_example = tmp_path / ".env.example"
    local_env_example.write_text("RESUME_FORGE_PROVIDER=gemini\n", encoding="utf-8")

    # Partial existing state: master_profile.json exists, .env does not
    profile_dest = tmp_path / "data" / "master_profile.json"
    profile_dest.write_text('{"user": "existing-data"}', encoding="utf-8")
    unrelated_jd = tmp_path / "jds" / "keep_me.txt"
    unrelated_jd.write_text("Keep this JD", encoding="utf-8")

    res_partial = runner.invoke(app, ["init"])
    assert res_partial.exit_code == 0, res_partial.output
    assert profile_dest.read_text(encoding="utf-8") == '{"user": "existing-data"}'
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "RESUME_FORGE_PROVIDER=gemini\n"
    assert "Skipped existing" in res_partial.output

    # Both exist -> neither overwritten without --force
    (tmp_path / ".env").write_text("USER_SECRET=keep\n", encoding="utf-8")
    res_skip = runner.invoke(app, ["init"])
    assert res_skip.exit_code == 0, res_skip.output
    assert profile_dest.read_text(encoding="utf-8") == '{"user": "existing-data"}'
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "USER_SECRET=keep\n"

    # --force overwrites both starter targets while keeping unrelated files intact
    res_force = runner.invoke(app, ["init", "--force"])
    assert res_force.exit_code == 0, res_force.output
    assert profile_dest.read_text(encoding="utf-8") == '{"local": "profile-example"}'
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "RESUME_FORGE_PROVIDER=gemini\n"
    assert unrelated_jd.read_text(encoding="utf-8") == "Keep this JD"
    assert "Overwrote" in res_force.output


def test_cli_init_handles_missing_sources_and_oserror(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.chdir(tmp_path)

    # Missing both local and bundled starter files exits 1 cleanly
    class _EmptyFiles:
        def joinpath(self, name: str) -> Any:
            return self

        def is_file(self) -> bool:
            return False

    monkeypatch.setattr(
        "resume_forge.resources.importlib_resources.files", lambda pkg: _EmptyFiles()
    )
    monkeypatch.setattr("resume_forge.resources._REPO_ROOT", tmp_path)
    res_missing = runner.invoke(app, ["init"])
    assert res_missing.exit_code == 1
    assert "Starter file not found" in res_missing.output

    # OSError during workspace creation prints clean error without traceback
    def _boom(*, force: bool = False) -> Any:
        raise PermissionError("read-only filesystem")

    monkeypatch.setattr("resume_forge.cli.initialize_workspace", _boom)
    res_perm = runner.invoke(app, ["init"])
    assert res_perm.exit_code == 1
    assert "Init failed:" in res_perm.output
    assert "read-only filesystem" in res_perm.output
    assert "Traceback" not in res_perm.output


class _RecordingFakeProvider(LLMProvider):
    def __init__(
        self,
        outcomes_by_jd: dict[str, Any] | list[Any],
        *,
        provider_name: str = "local",
        model_name: str = "mock-batch-model",
    ) -> None:
        self._outcomes = outcomes_by_jd
        self.provider_name = provider_name
        self.model_name = model_name
        self.calls: list[str] = []

    def generate_structured(self, prompt: str, response_model: type[T]) -> T:
        self.calls.append(prompt)
        if isinstance(self._outcomes, list):
            outcome = self._outcomes.pop(0) if self._outcomes else _sample_tailored_resume()
        else:
            outcome = next(
                (val for marker, val in self._outcomes.items() if marker in prompt),
                _sample_tailored_resume(),
            )
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, TailoredResume):
            return outcome  # type: ignore[return-value]
        return response_model.model_validate(outcome)


def _setup_batch_workspace(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    profile = tmp_path / "data" / "master_profile.json"
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text(json.dumps(_valid_payload()), encoding="utf-8")

    jd_dir = tmp_path / "jds"
    jd_dir.mkdir(parents=True, exist_ok=True)

    template = _build_fixture_template(tmp_path / "templates" / "ats_classic.docx")
    out_dir = tmp_path / "output"
    return profile, jd_dir, template, out_dir


def test_cli_batch_preflight_errors(tmp_path: Path, monkeypatch: Any) -> None:
    profile, jd_dir, template, out_dir = _setup_batch_workspace(tmp_path)

    # Missing directory
    res_missing = runner.invoke(app, ["batch", str(tmp_path / "nope"), "-i", str(profile)])
    assert res_missing.exit_code == 1
    assert "Directory not found" in res_missing.output

    # Regular file instead of directory
    not_dir = tmp_path / "file.txt"
    not_dir.write_text("hi", encoding="utf-8")
    res_file = runner.invoke(app, ["batch", str(not_dir), "-i", str(profile)])
    assert res_file.exit_code == 1
    assert "not a directory" in res_file.output

    # Empty directory (contains only ignored files and subdir)
    (jd_dir / ".gitkeep").write_text("", encoding="utf-8")
    (jd_dir / "notes.pdf").write_bytes(b"%PDF")
    (jd_dir / "subdir").mkdir()
    res_empty = runner.invoke(app, ["batch", str(jd_dir), "-i", str(profile)])
    assert res_empty.exit_code == 1
    assert "No .txt or .md" in res_empty.output

    # Invalid profile
    (jd_dir / "one.txt").write_text("Python role", encoding="utf-8")
    bad_profile = tmp_path / "bad.json"
    bad_profile.write_text("{", encoding="utf-8")
    res_bad_prof = runner.invoke(
        app, ["batch", str(jd_dir), "-i", str(bad_profile), "-t", str(template), "-o", str(out_dir)]
    )
    assert res_bad_prof.exit_code == 1
    assert "Validation failed" in res_bad_prof.output

    # Missing template
    res_no_tpl = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(tmp_path / "missing.docx"),
            "-o",
            str(out_dir),
        ],
    )
    assert res_no_tpl.exit_code == 1
    assert "Template file not found" in res_no_tpl.output

    # Invalid provider config
    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: (_ for _ in ()).throw(
            LLMConnectionError("bad provider")
        ),
    )
    res_bad_prov = runner.invoke(
        app, ["batch", str(jd_dir), "-i", str(profile), "-t", str(template), "-o", str(out_dir)]
    )
    assert res_bad_prov.exit_code == 1
    assert "bad provider" in res_bad_prov.output


def test_cli_batch_processes_sorted_jds_and_isolates_failures(
    tmp_path: Path, monkeypatch: Any
) -> None:
    profile, jd_dir, template, out_dir = _setup_batch_workspace(tmp_path)
    (jd_dir / ".gitkeep").write_text("", encoding="utf-8")
    (jd_dir / "ignore.csv").write_text("a,b", encoding="utf-8")
    (jd_dir / "nested").mkdir()
    (jd_dir / "nested" / "skip.txt").write_text("nested", encoding="utf-8")
    (jd_dir / "c_third.MD").write_text("MARKER_C Senior Python backend role", encoding="utf-8")
    (jd_dir / "a_first.txt").write_text("MARKER_A Python cloud role", encoding="utf-8")
    (jd_dir / "b_fail.txt").write_text("MARKER_B Failing role", encoding="utf-8")

    # Bad grounding on a fourth JD verifies post-render failure retains _report.md & omits cache
    bad_grounded = _sample_tailored_resume().model_dump(mode="json")
    bad_grounded["certifications"] = ["Invented Cert"]
    (jd_dir / "d_grounding.txt").write_text("MARKER_D Grounding role", encoding="utf-8")

    fake_provider = _RecordingFakeProvider(
        {
            "MARKER_A": _sample_tailored_resume(),
            "MARKER_B": SchemaValidationError("bad model JSON"),
            "MARKER_C": _sample_tailored_resume(),
            "MARKER_D": TailoredResume.model_validate(bad_grounded),
        }
    )
    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: fake_provider,
    )

    res = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--save-json",
            "--pdf",
        ],
    )

    assert res.exit_code == 1
    assert "Batch Summary" in res.output
    # Per-JD verification tables are suppressed during batch runs
    assert "Quality Gate Summary" not in res.output

    # Deterministic sorted order (MARKER_B retries once on SchemaValidationError)
    ordered_markers = [
        next(m for m in ("MARKER_A", "MARKER_B", "MARKER_C", "MARKER_D") if m in prompt)
        for prompt in fake_provider.calls
    ]
    assert ordered_markers == ["MARKER_A", "MARKER_B", "MARKER_B", "MARKER_C", "MARKER_D"]

    # Passing JDs created all artifacts
    for stem in ("a_first", "c_third"):
        assert (out_dir / f"{stem}_Resume.docx").is_file()
        assert (out_dir / f"{stem}_Resume.json").is_file()
        assert (out_dir / f"{stem}_Resume.pdf").is_file()
        assert (out_dir / f"{stem}_Resume_report.md").is_file()

    # Post-render grounding failure retained artifacts (including _report.md) for inspection
    assert (out_dir / "d_grounding_Resume.docx").is_file()
    assert (out_dir / "d_grounding_Resume_report.md").is_file()

    # Cache manifest recorded ONLY the passing JDs
    cache_data = json.loads((out_dir / ".cache.json").read_text(encoding="utf-8"))
    assert sorted(cache_data["entries"].keys()) == ["a_first.txt", "c_third.MD"]
    flat_output = " ".join(res.output.replace("│", " ").split())
    assert "DONE" in flat_output
    assert "FAILED" in flat_output
    assert "bad model JSON" in flat_output
    assert "Grounding failed" in flat_output


def test_cli_batch_duplicate_stem_collision_and_multipage_pdf_modes(
    tmp_path: Path, monkeypatch: Any
) -> None:
    profile, jd_dir, template, out_dir = _setup_batch_workspace(tmp_path)
    (jd_dir / "role.md").write_text("MARKER_MD Python role", encoding="utf-8")
    (jd_dir / "role.txt").write_text("MARKER_TXT Python role", encoding="utf-8")

    long_data = _sample_tailored_resume().model_dump(mode="json")
    long_data["experience"][0]["bullets"] = [
        f"Scaled distributed backend pipeline #{i + 1}." for i in range(90)
    ]
    long_resume = TailoredResume.model_validate(long_data)

    provider_a = _RecordingFakeProvider({"MARKER_MD": long_resume, "MARKER_TXT": long_resume})
    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: provider_a,
    )

    res_coll = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--pdf",
        ],
    )
    assert res_coll.exit_code == 1
    assert "collision" in res_coll.output.lower()
    assert "WARN" in res_coll.output
    # Sorted order: role.md ran first, role.txt failed with collision
    assert len(provider_a.calls) == 1
    assert "MARKER_MD" in provider_a.calls[0]

    # Remove colliding file; non-strict re-run skips cached multi-page PDF with exit 0
    (jd_dir / "role.txt").unlink()
    provider_b = _RecordingFakeProvider({})
    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: provider_b,
    )
    res_skip_warn = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--pdf",
        ],
    )
    assert res_skip_warn.exit_code == 0, res_skip_warn.output
    assert "SKIPPED" in res_skip_warn.output
    assert "WARN" in res_skip_warn.output
    assert provider_b.calls == []

    # Same cached multi-page PDF under --strict fails WITHOUT calling the LLM
    res_strict_cached = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--pdf",
            "--strict",
        ],
    )
    assert res_strict_cached.exit_code == 1
    assert "FAILED" in res_strict_cached.output
    assert "STRICT" in res_strict_cached.output
    assert provider_b.calls == []


def test_cli_batch_cache_skip_speed_invalidation_force_and_corrupt_recovery(
    tmp_path: Path, monkeypatch: Any
) -> None:
    profile, jd_dir, template, out_dir = _setup_batch_workspace(tmp_path)
    jd_a = jd_dir / "alpha.txt"
    jd_b = jd_dir / "beta.md"
    jd_a.write_text("MARKER_ALPHA Python backend", encoding="utf-8")
    jd_b.write_text("MARKER_BETA Android Kotlin", encoding="utf-8")

    state: dict[str, Any] = {"provider": _RecordingFakeProvider({})}
    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: state["provider"],
    )

    # First run generates both JDs
    res1 = runner.invoke(
        app,
        ["batch", str(jd_dir), "-i", str(profile), "-t", str(template), "-o", str(out_dir)],
    )
    assert res1.exit_code == 0, res1.output
    assert len(state["provider"].calls) == 2

    # Second run skips both JDs with zero LLM calls in under 1 second
    # (also exercises C1: normalized output paths match across `output` vs `./output`)
    monkeypatch.chdir(tmp_path)
    state["provider"] = _RecordingFakeProvider({})
    t0 = time.perf_counter()
    res2 = runner.invoke(
        app,
        ["batch", "jds", "-i", "data/master_profile.json", "-t", str(template), "-o", "./output"],
    )
    elapsed = time.perf_counter() - t0
    assert res2.exit_code == 0, res2.output
    assert elapsed < 1.0
    assert state["provider"].calls == []
    assert res2.output.count("SKIPPED") == 2

    # Mutating only beta.md invalidates only beta.md
    jd_b.write_text("MARKER_BETA Android Jetpack Compose", encoding="utf-8")
    state["provider"] = _RecordingFakeProvider({})
    res3 = runner.invoke(
        app,
        ["batch", str(jd_dir), "-i", str(profile), "-t", str(template), "-o", str(out_dir)],
    )
    assert res3.exit_code == 0, res3.output
    assert len(state["provider"].calls) == 1
    assert "MARKER_BETA" in state["provider"].calls[0]

    # Deleting an expected output file forces regeneration for alpha.txt only
    (out_dir / "alpha_Resume_report.md").unlink()
    state["provider"] = _RecordingFakeProvider({})
    res4 = runner.invoke(
        app,
        ["batch", str(jd_dir), "-i", str(profile), "-t", str(template), "-o", str(out_dir)],
    )
    assert res4.exit_code == 0, res4.output
    assert len(state["provider"].calls) == 1
    assert "MARKER_ALPHA" in state["provider"].calls[0]

    # Changing --model invalidates all JDs
    state["provider"] = _RecordingFakeProvider({}, model_name="other-model")
    res5 = runner.invoke(
        app,
        ["batch", str(jd_dir), "-i", str(profile), "-t", str(template), "-o", str(out_dir)],
    )
    assert res5.exit_code == 0, res5.output
    assert len(state["provider"].calls) == 2

    # Changing --no-report invalidates all JDs
    state["provider"] = _RecordingFakeProvider({}, model_name="other-model")
    res6 = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--no-report",
        ],
    )
    assert res6.exit_code == 0, res6.output
    assert len(state["provider"].calls) == 2

    # --force bypasses cache completely
    state["provider"] = _RecordingFakeProvider({}, model_name="other-model")
    res7 = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--no-report",
            "--force",
        ],
    )
    assert res7.exit_code == 0, res7.output
    assert len(state["provider"].calls) == 2

    # Corrupt .cache.json warns and recovers cleanly
    (out_dir / ".cache.json").write_text("{broken", encoding="utf-8")
    state["provider"] = _RecordingFakeProvider({}, model_name="other-model")
    res8 = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--no-report",
        ],
    )
    assert res8.exit_code == 0, res8.output
    assert "Warning:" in res8.output
    assert len(state["provider"].calls) == 2

    # Mutating profile contents invalidates all JDs
    updated_profile = _valid_payload()
    updated_profile["summary_pool"]["general"] = "Updated backend engineer summary."
    profile.write_text(json.dumps(updated_profile), encoding="utf-8")
    state["provider"] = _RecordingFakeProvider({}, model_name="other-model")
    res9 = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--no-report",
        ],
    )
    assert res9.exit_code == 0, res9.output
    assert len(state["provider"].calls) == 2

    # Mutating template file bytes invalidates all JDs
    tpl_doc = Document(str(template))
    tpl_doc.add_paragraph("")
    tpl_doc.save(str(template))
    state["provider"] = _RecordingFakeProvider({}, model_name="other-model")
    res10 = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--no-report",
        ],
    )
    assert res10.exit_code == 0, res10.output
    assert len(state["provider"].calls) == 2

    # Switching provider invalidates all JDs
    state["provider"] = _RecordingFakeProvider({}, provider_name="gemini", model_name="other-model")
    res11 = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--no-report",
        ],
    )
    assert res11.exit_code == 0, res11.output
    assert len(state["provider"].calls) == 2

    # Enabling --pdf invalidates all JDs and creates PDFs
    state["provider"] = _RecordingFakeProvider({}, provider_name="gemini", model_name="other-model")
    res12 = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--no-report",
            "--pdf",
        ],
    )
    assert res12.exit_code == 0, res12.output
    assert len(state["provider"].calls) == 2
    assert (out_dir / "alpha_Resume.pdf").is_file()
    assert (out_dir / "beta_Resume.pdf").is_file()

    # Enabling --save-json invalidates all JDs and creates JSONs
    state["provider"] = _RecordingFakeProvider({}, provider_name="gemini", model_name="other-model")
    res13 = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(template),
            "-o",
            str(out_dir),
            "--no-report",
            "--pdf",
            "--save-json",
        ],
    )
    assert res13.exit_code == 0, res13.output
    assert len(state["provider"].calls) == 2
    assert (out_dir / "alpha_Resume.json").is_file()
    assert (out_dir / "beta_Resume.json").is_file()


def test_render_modern_template_passes_verify(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    example_profile = repo_root / "data" / "master_profile.example.json"
    modern_template = repo_root / "templates" / "ats_modern.docx"
    out_docx = tmp_path / "example_modern.docx"

    render_res = runner.invoke(
        app,
        [
            "render",
            "--input",
            str(example_profile),
            "--template",
            str(modern_template),
            "--output",
            str(out_docx),
        ],
    )
    assert render_res.exit_code == 0, render_res.output
    assert out_docx.is_file()

    verify_res = runner.invoke(
        app,
        ["verify", str(out_docx), "--profile", str(example_profile)],
    )
    assert verify_res.exit_code == 0, verify_res.output


def test_render_pdf_and_style_options_offline(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    example_profile = repo_root / "data" / "master_profile.example.json"
    out_docx = tmp_path / "out.docx"
    out_pdf = tmp_path / "out.pdf"

    res_pdf = runner.invoke(
        app,
        [
            "render",
            "--input",
            str(example_profile),
            "--output",
            str(out_docx),
            "--pdf",
            "--style",
            "modern",
        ],
    )
    assert res_pdf.exit_code == 0, res_pdf.output
    assert out_docx.is_file()
    assert out_pdf.is_file()
    assert "out.pdf" in res_pdf.output
    assert "page" in res_pdf.output
    assert "→" not in res_pdf.output

    # Invalid --style exits with code 1
    bad_docx = tmp_path / "bad.docx"
    res_bad = runner.invoke(
        app,
        [
            "render",
            "--input",
            str(example_profile),
            "--output",
            str(bad_docx),
            "--style",
            "invalid",
        ],
    )
    assert res_bad.exit_code == 1
    assert not bad_docx.exists()

    # Omitting --pdf writes only the .docx (no sibling .pdf)
    docx_only = tmp_path / "docx_only.docx"
    res_only = runner.invoke(
        app,
        [
            "render",
            "--input",
            str(example_profile),
            "--output",
            str(docx_only),
        ],
    )
    assert res_only.exit_code == 0, res_only.output
    assert docx_only.is_file()
    assert not docx_only.with_suffix(".pdf").exists()


def test_tailor_and_batch_pdf_style_validation_and_cache_invalidation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    modern_template = repo_root / "templates" / "ats_modern.docx"

    profile = tmp_path / "data" / "master_profile.json"
    jd_dir = tmp_path / "jds"
    out_dir = tmp_path / "output"
    profile.parent.mkdir(parents=True)
    jd_dir.mkdir(parents=True)
    profile.write_text(json.dumps(_valid_payload()), encoding="utf-8")
    jd_file = jd_dir / "backend.txt"
    jd_file.write_text("Seeking Python backend engineer with FastAPI experience.", encoding="utf-8")

    # Invalid --style fails early before create_provider is called
    def _fail_if_called(provider_name: str | None = None, model: str | None = None) -> object:
        raise AssertionError("create_provider should not be called for invalid --style")

    monkeypatch.setattr("resume_forge.cli.create_provider", _fail_if_called)

    bad_tailor = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "-i",
            str(profile),
            "-t",
            str(modern_template),
            "--pdf",
            "--style",
            "fancy",
        ],
    )
    assert bad_tailor.exit_code == 1
    assert "Invalid PDF style" in bad_tailor.output

    bad_batch = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(modern_template),
            "-o",
            str(out_dir),
            "--pdf",
            "--style",
            "fancy",
        ],
    )
    assert bad_batch.exit_code == 1
    assert "Invalid PDF style" in bad_batch.output

    # Valid --style classic vs modern on tailor yields distinct PDF bytes
    state = {"provider": _RecordingFakeProvider({})}
    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: state["provider"],
    )

    classic_docx = out_dir / "single_classic.docx"
    modern_docx = out_dir / "single_modern.docx"
    res_classic = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "-i",
            str(profile),
            "-t",
            str(modern_template),
            "-o",
            str(classic_docx),
            "--pdf",
            "--style",
            "classic",
            "--no-report",
        ],
    )
    res_modern = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "-i",
            str(profile),
            "-t",
            str(modern_template),
            "-o",
            str(modern_docx),
            "--pdf",
            "--style",
            "modern",
            "--no-report",
        ],
    )
    assert res_classic.exit_code == 0, res_classic.output
    assert res_modern.exit_code == 0, res_modern.output
    assert classic_docx.with_suffix(".pdf").read_bytes() != modern_docx.with_suffix(
        ".pdf"
    ).read_bytes()

    # Batch cache invalidates when --pdf is enabled and --style switches classic -> modern
    batch_out = tmp_path / "batch_out"
    state["provider"] = _RecordingFakeProvider({})
    b1 = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(modern_template),
            "-o",
            str(batch_out),
            "--pdf",
            "--style",
            "classic",
            "--no-report",
        ],
    )
    assert b1.exit_code == 0, b1.output
    assert len(state["provider"].calls) == 1

    state["provider"] = _RecordingFakeProvider({})
    b2 = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(modern_template),
            "-o",
            str(batch_out),
            "--pdf",
            "--style",
            "modern",
            "--no-report",
        ],
    )
    assert b2.exit_code == 0, b2.output
    assert len(state["provider"].calls) == 1

    state["provider"] = _RecordingFakeProvider({})
    b3 = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile),
            "-t",
            str(modern_template),
            "-o",
            str(batch_out),
            "--pdf",
            "--style",
            "modern",
            "--no-report",
        ],
    )
    assert b3.exit_code == 0, b3.output
    assert state["provider"].calls == []
    assert "SKIPPED" in b3.output


def _write_cli_sample_docx(path: Path, *, with_table: bool = False) -> Path:
    from docx import Document as DocxDocument
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.shared import Inches, Pt

    doc = DocxDocument()
    for section in doc.sections:
        section.top_margin = Inches(0.55)
        section.bottom_margin = Inches(0.55)
        section.left_margin = Inches(0.55)
        section.right_margin = Inches(0.55)

    name_p = doc.add_paragraph()
    name_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    nr = name_p.add_run("Jordan Sample")
    nr.bold = True
    nr.font.name = "Arial"
    nr.font.size = Pt(16)
    doc.add_paragraph("Austin, TX | jordan@example.com | +1 555-321-0000")

    def _hdr(text: str) -> None:
        hp = doc.add_paragraph()
        r = hp.add_run(text)
        r.bold = True
        r.font.name = "Arial"

    _hdr("SUMMARY")
    doc.add_paragraph("SECRET_SAMPLE_SUMMARY_TEXT about building reliable services.")
    _hdr("SKILLS")
    sp = doc.add_paragraph()
    sp.add_run("Languages: ").bold = True
    sp.add_run("Python, Kotlin")
    _hdr("EXPERIENCE")
    ep = doc.add_paragraph()
    ep.paragraph_format.tab_stops.add_tab_stop(Inches(7.4), WD_TAB_ALIGNMENT.RIGHT)
    ep.add_run("Senior Engineer").bold = True
    ep.add_run(" — Acme | Austin, TX\t2021 – Present")
    doc.add_paragraph("Built offline tools.", style="List Bullet")
    _hdr("EDUCATION")
    doc.add_paragraph("B.S. CS — State U, Austin, TX\t2015 – 2019")
    _hdr("INTERESTS")
    doc.add_paragraph("Chess and cycling")

    if with_table:
        tbl = doc.add_table(rows=1, cols=2)
        tbl.cell(0, 0).paragraphs[0].text = "Left col"
        tbl.cell(0, 1).paragraphs[0].text = "Right col"

    doc.save(str(path))
    return path


def test_import_template_cli_happy_path_and_default_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    sample = _write_cli_sample_docx(tmp_path / "my_resume.docx")

    def _fail_if_called(*args: object, **kwargs: object) -> object:
        raise AssertionError("create_provider must not be called without --provider")

    monkeypatch.setattr("resume_forge.template_importer.create_provider", _fail_if_called)

    res = runner.invoke(app, ["import-template", str(sample)])
    assert res.exit_code == 0, res.output
    default_out = tmp_path / "templates" / "my_resume.docx"
    assert default_out.is_file()
    assert "Offline Heuristic" in res.output
    assert "header" in res.output
    assert "summary" in res.output
    assert "INTERESTS" in res.output
    assert "SECRET_SAMPLE_SUMMARY_TEXT" not in res.output
    assert "jordan@example.com" not in res.output
    assert "uv run resume-forge render --template templates/my_resume.docx" in res.output

    # Explicit -o and follow-up render with bundled example profile
    custom_out = tmp_path / "custom" / "custom_tpl.docx"
    res2 = runner.invoke(app, ["import-template", str(sample), "-o", str(custom_out)])
    assert res2.exit_code == 0, res2.output
    assert custom_out.is_file()
    rendered = tmp_path / "out" / "test_custom.docx"
    example_profile = (
        Path(__file__).resolve().parent.parent / "data" / "master_profile.example.json"
    )
    render_res = runner.invoke(
        app,
        [
            "render",
            "--input",
            str(example_profile),
            "--template",
            str(custom_out),
            "--output",
            str(rendered),
        ],
    )
    assert render_res.exit_code == 0, render_res.output
    assert rendered.is_file()


def test_import_template_cli_overwrite_ats_and_invalid_inputs(tmp_path: Path) -> None:
    clean = _write_cli_sample_docx(tmp_path / "clean.docx")
    risky = _write_cli_sample_docx(tmp_path / "risky.docx", with_table=True)
    target = tmp_path / "existing.docx"
    target.write_bytes(b"KEEP_ME")

    # Overwrite refused without --force
    refused = runner.invoke(app, ["import-template", str(clean), "-o", str(target)])
    assert refused.exit_code == 1
    assert "already exists" in refused.output
    assert target.read_bytes() == b"KEEP_ME"

    # Overwrite allowed with --force
    overwritten = runner.invoke(app, ["import-template", str(clean), "-o", str(target), "--force"])
    assert overwritten.exit_code == 0, overwritten.output
    assert target.read_bytes() != b"KEEP_ME"

    # ATS warnings block without --force
    risky_out = tmp_path / "risky_out.docx"
    blocked = runner.invoke(app, ["import-template", str(risky), "-o", str(risky_out)])
    assert blocked.exit_code == 1
    assert not risky_out.exists()
    assert "multi_column_table" in blocked.output
    assert "--force" in blocked.output

    # ATS warnings warn clearly and write with --force
    forced = runner.invoke(app, ["import-template", str(risky), "-o", str(risky_out), "--force"])
    assert forced.exit_code == 0, forced.output
    assert risky_out.is_file()
    assert "multi_column_table" in forced.output
    assert "Written with --force" in forced.output

    # Missing, non-.docx, corrupt
    bad_txt = tmp_path / "notes.txt"
    bad_txt.write_text("hi", encoding="utf-8")
    corrupt = tmp_path / "broken.docx"
    corrupt.write_bytes(b"not-a-zip")
    for bad in (tmp_path / "missing.docx", bad_txt, corrupt):
        r = runner.invoke(app, ["import-template", str(bad), "-o", str(tmp_path / "never.docx")])
        assert r.exit_code == 1
        assert not (tmp_path / "never.docx").exists()


def test_import_template_cli_provider_mock_fallback_and_flag_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from resume_forge.llm import LLMConnectionError
    from resume_forge.template_importer import (
        LLMMappedSection,
        LLMSectionMappingResponse,
        inspect_sample_docx,
    )

    sample = _write_cli_sample_docx(tmp_path / "sample.docx")

    # Unsupported --provider and --model without --provider
    bad_prov = runner.invoke(
        app,
        ["import-template", str(sample), "-o", str(tmp_path / "a.docx"), "-p", "cohere"],
    )
    assert bad_prov.exit_code == 1
    assert "Unsupported provider" in bad_prov.output

    bad_model = runner.invoke(
        app,
        ["import-template", str(sample), "-o", str(tmp_path / "b.docx"), "-m", "qwen2.5:14b"],
    )
    assert bad_model.exit_code == 1
    assert "--model requires --provider" in bad_model.output

    # Valid mocked --provider gemini --model custom-gemini
    inspection = inspect_sample_docx(sample)
    by_text = {b.text.strip(): b.index for b in inspection.blocks if not b.is_empty}
    valid_resp = LLMSectionMappingResponse(
        header_block_indices=[by_text["Austin, TX | jordan@example.com | +1 555-321-0000"]],
        name_block_index=by_text["Jordan Sample"],
        target_role_block_index=None,
        languages_block_index=None,
        sections=[
            LLMMappedSection(
                section_type="summary",
                heading_label="SUMMARY",
                heading_block_index=by_text["SUMMARY"],
                body_block_indices=[
                    by_text["SECRET_SAMPLE_SUMMARY_TEXT about building reliable services."]
                ],
            ),
            LLMMappedSection(
                section_type="education",
                heading_label="EDUCATION",
                heading_block_index=by_text["EDUCATION"],
                body_block_indices=[by_text["B.S. CS — State U, Austin, TX\t2015 – 2019"]],
            ),
        ],
    )
    captured: list[tuple[str | None, str | None]] = []

    class _FakeImporterProvider:
        model_name = "custom-gemini"

        def generate_structured(self, prompt: str, response_model: object) -> object:
            return valid_resp

    def _fake_factory(provider_name: str | None = None, model: str | None = None) -> object:
        captured.append((provider_name, model))
        return _FakeImporterProvider()

    monkeypatch.setattr("resume_forge.template_importer.create_provider", _fake_factory)
    llm_out = tmp_path / "llm_tpl.docx"
    ok = runner.invoke(
        app,
        [
            "import-template",
            str(sample),
            "-o",
            str(llm_out),
            "-p",
            "gemini",
            "-m",
            "custom-gemini",
        ],
    )
    assert ok.exit_code == 0, ok.output
    assert captured == [("gemini", "custom-gemini")]
    assert "LLM-Assisted" in ok.output
    assert llm_out.is_file()

    # Failing provider falls back cleanly with warning
    def _failing_factory(provider_name: str | None = None, model: str | None = None) -> object:
        raise LLMConnectionError("Local server offline")

    monkeypatch.setattr("resume_forge.template_importer.create_provider", _failing_factory)
    fb_out = tmp_path / "fb_tpl.docx"
    fb = runner.invoke(app, ["import-template", str(sample), "-o", str(fb_out), "-p", "local"])
    assert fb.exit_code == 0, fb.output
    assert "LLM fallback" in fb.output
    assert "Local server offline" in fb.output
    assert fb_out.is_file()


def test_cli_keywords_flag_on_verify_tailor_and_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile_data = _valid_payload()
    profile_data["meta"]["primary_domain"] = "Healthcare"
    profile_data["meta"]["primary_focus"] = "Patient Care"
    profile_data["basics"]["name"] = "Casey Morgan"
    profile_data["basics"]["location"] = "Phoenix, AZ"
    profile_data["basics"]["email"] = "casey.morgan@example.com"
    profile_data["summary_pool"] = {
        "general": "Registered nurse experienced in triage and patient assessment."
    }
    profile_data["skills_pool"] = {
        "patient_care_and_triage": ["Patient Assessment", "IV Therapy"],
        "OSHA Compliance": ["Infection Control"],
    }
    profile_data["experience_pool"] = [
        {
            "id": "exp-rn-1",
            "role": "Registered Nurse",
            "company": "Valley Medical Center",
            "location": "Phoenix, AZ",
            "dates": "2021 - Present",
            "bullets": [
                {
                    "id": "b1",
                    "text": "Provided patient assessment and CPR response in urgent care.",
                    "tags": ["nursing"],
                    "priority": 1,
                }
            ],
        }
    ]
    profile_data["projects_pool"] = []
    profile_data["education"] = [
        {
            "degree": "BSN Nursing",
            "institution": "Arizona State University",
            "location": "Tempe, AZ",
            "dates": "2017 - 2021",
            "include_by_default": True,
        }
    ]
    profile_data["certifications"] = ["BLS"]
    profile_path = tmp_path / "nurse_profile.json"
    profile_path.write_text(json.dumps(profile_data), encoding="utf-8")

    tailored_data = {
        "basics": dict(profile_data["basics"]),
        "summary": "Registered nurse experienced in triage and patient assessment.",
        "summary_angle": "general",
        "target_role": "Registered Nurse",
        "skills": {
            "Patient Care & Triage": ["Patient Assessment", "IV Therapy"],
            "OSHA Compliance": ["Infection Control"],
        },
        "experience": [
            {
                "id": "exp-rn-1",
                "role": "Registered Nurse",
                "company": "Valley Medical Center",
                "location": "Phoenix, AZ",
                "dates": "2021 - Present",
                "bullets": ["Provided patient assessment and CPR response in urgent care."],
            }
        ],
        "projects": [],
        "education": [
            {
                "degree": "BSN Nursing",
                "institution": "Arizona State University",
                "location": "Tempe, AZ",
                "dates": "2017 - 2021",
                "include_by_default": True,
            }
        ],
        "certifications": ["BLS"],
    }
    resume_json = tmp_path / "nurse_resume.json"
    resume_json.write_text(json.dumps(tailored_data), encoding="utf-8")

    jd_dir = tmp_path / "jds"
    jd_dir.mkdir()
    jd_file = jd_dir / "rn_role.txt"
    jd_file.write_text(
        "Seeking Registered Nurse with CPR, OSHA, HVAC-safe clinical room checks, "
        "Patient Assessment, and Wound Care experience.",
        encoding="utf-8",
    )

    kw_file = tmp_path / "nursing_keywords.txt"
    kw_file.write_text("# Nursing custom terms\nWound Care\n", encoding="utf-8")
    missing_kw = tmp_path / "missing_keywords.txt"

    # verify with valid --keywords detects custom term in Markdown report
    res_verify = runner.invoke(
        app,
        [
            "verify",
            str(resume_json),
            "--profile",
            str(profile_path),
            "--jd",
            str(jd_file),
            "--keywords",
            str(kw_file),
            "--report",
        ],
    )
    assert res_verify.exit_code == 0, res_verify.output
    report_text = (tmp_path / "nurse_resume_report.md").read_text(encoding="utf-8")
    assert "Wound Care" in report_text
    assert "CPR" in report_text
    assert "OSHA" in report_text
    assert "HVAC" in report_text

    # Missing --keywords fails cleanly on verify, tailor, and batch before calling LLM
    def _fail_provider(provider_name: str | None = None, model: str | None = None) -> object:
        raise AssertionError("create_provider must not be called when --keywords is missing")

    monkeypatch.setattr("resume_forge.cli.create_provider", _fail_provider)

    bad_verify = runner.invoke(
        app,
        ["verify", str(resume_json), "--profile", str(profile_path), "--keywords", str(missing_kw)],
    )
    assert bad_verify.exit_code == 1
    assert "Keywords file not found" in bad_verify.output

    bad_tailor = runner.invoke(
        app,
        ["tailor", str(jd_file), "-i", str(profile_path), "--keywords", str(missing_kw)],
    )
    assert bad_tailor.exit_code == 1
    assert "Keywords file not found" in bad_tailor.output

    bad_batch = runner.invoke(
        app,
        ["batch", str(jd_dir), "-i", str(profile_path), "--keywords", str(missing_kw)],
    )
    assert bad_batch.exit_code == 1
    assert "Keywords file not found" in bad_batch.output

    tailored_model = TailoredResume.model_validate(tailored_data)
    monkeypatch.setattr(
        "resume_forge.cli.create_provider",
        lambda provider_name=None, model=None: _FakeCLIProvider([tailored_model]),
    )

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    tailor_docx = out_dir / "rn_single.docx"
    ok_tailor = runner.invoke(
        app,
        [
            "tailor",
            str(jd_file),
            "-i",
            str(profile_path),
            "-o",
            str(tailor_docx),
            "--keywords",
            str(kw_file),
        ],
    )
    assert ok_tailor.exit_code == 0, ok_tailor.output
    assert "Wound Care" in (out_dir / "rn_single_report.md").read_text(encoding="utf-8")

    batch_out = tmp_path / "batch_out"
    ok_batch = runner.invoke(
        app,
        [
            "batch",
            str(jd_dir),
            "-i",
            str(profile_path),
            "-o",
            str(batch_out),
            "--keywords",
            str(kw_file),
        ],
    )
    assert ok_batch.exit_code == 0, ok_batch.output
    assert "Wound Care" in (batch_out / "rn_role_Resume_report.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_cli_version_flag(flag: str) -> None:
    result = runner.invoke(app, [flag])

    assert result.exit_code == 0, result.output
    assert result.output.strip() == "resume-forge 0.2.0"


def test_cli_version_fallback_without_metadata(monkeypatch: Any) -> None:
    import importlib.metadata

    def _raise_not_found(name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", _raise_not_found)

    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0, result.output
    assert result.output.strip() == "resume-forge 0.2.0"


def test_cli_help_lists_version_option() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0, result.output
    plain_output = re.sub(r"\x1b\[[0-9;]*m", "", result.output)
    assert "--version" in plain_output
    assert "-V" in plain_output
