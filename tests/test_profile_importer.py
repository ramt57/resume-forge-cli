"""Offline unit and CLI tests for `resume-forge import-profile`."""

from __future__ import annotations

import builtins
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from docx import Document
from typer.testing import CliRunner

from resume_forge.cli import app
from resume_forge.llm.base import LLMConfigError, LLMProvider, SchemaValidationError
from resume_forge.profile_importer import (
    ProfileImportError,
    extract_resume_text,
    import_profile,
)
from resume_forge.schema import MasterProfile

runner = CliRunner()


def _make_sample_docx(path: Path, *, include_table: bool = True, empty: bool = False) -> Path:
    doc = Document()
    if not empty:
        for section in doc.sections:
            section.header.paragraphs[0].text = "Alex Rivera | Header Contact"
            section.footer.paragraphs[0].text = "Confidential Resume"
        doc.add_paragraph("Alex Rivera")
        doc.add_paragraph("Senior Backend Engineer")
        doc.add_paragraph("Built Python microservices handling 50k RPS.")
        if include_table:
            table = doc.add_table(rows=1, cols=2)
            table.cell(0, 0).text = "Languages"
            table.cell(0, 1).text = "Python, Go, SQL"
    doc.save(str(path))
    return path


def _valid_profile_dict(*, minimal: bool = False) -> dict[str, Any]:
    if minimal:
        return {
            "basics": {"name": "Alex Rivera"},
            "experience_pool": [
                {
                    "id": "exp-1",
                    "role": "Senior Backend Engineer",
                    "company": "Acme Cloud",
                    "location": "Remote",
                    "dates": "2021 - Present",
                    "bullets": [
                        {
                            "id": "exp-1-b1",
                            "tags": ["python"],
                            "text": "Built Python microservices handling 50k RPS.",
                        }
                    ],
                }
            ],
            "education": [],
        }

    return {
        "meta": {
            "schema_version": "1.0",
            "owner": "Alex Rivera",
            "status": "draft",
        },
        "basics": {
            "name": "Alex Rivera",
            "location": "Austin, TX",
            "email": "alex.rivera@example.com",
            "phone": "+1-555-010-0199",
            "linkedin": "https://www.linkedin.com/in/alex-rivera-example",
            "github": "https://github.com/alex-rivera-example",
        },
        "summary_pool": {"general": "Senior Backend Engineer."},
        "skills_pool": {"languages": ["Python", "Go", "SQL"]},
        "experience_pool": [
            {
                "id": "exp-1",
                "role": "Senior Backend Engineer",
                "company": "Acme Cloud",
                "location": "Remote",
                "dates": "2021 - Present",
                "bullets": [
                    {
                        "id": "exp-1-b1",
                        "tags": ["python"],
                        "text": "Built Python microservices handling 50k RPS.",
                    }
                ],
            }
        ],
        "education": [
            {
                "degree": "B.S. Computer Science",
                "institution": "State University",
                "location": "Austin, TX",
                "dates": "2016 - 2020",
                "include_by_default": True,
            }
        ],
    }


class _StubProvider(LLMProvider):
    provider_name = "stub"

    def __init__(self, outcome: Any, model_name: str = "stub-model") -> None:
        self._outcome = outcome
        self.model_name = model_name
        self.prompts: list[str] = []
        self.called = False

    def generate_structured(self, prompt: str, response_model: type[Any]) -> Any:
        self.called = True
        self.prompts.append(prompt)
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return response_model.model_validate(self._outcome)


def test_extract_docx_reads_headers_body_tables_and_deduplicates(tmp_path: Path) -> None:
    docx_path = _make_sample_docx(tmp_path / "resume.docx", include_table=True)
    doc = Document(str(docx_path))
    sec2 = doc.add_section()
    sec2.header.is_linked_to_previous = False
    sec2.header.paragraphs[0].text = "Alex Rivera | Header Contact"
    sec2.footer.is_linked_to_previous = False
    sec2.footer.paragraphs[0].text = "Confidential Resume"
    doc.save(str(docx_path))

    text = extract_resume_text(docx_path)

    assert "Senior Backend Engineer" in text
    assert "Languages | Python, Go, SQL" in text
    assert text.count("Alex Rivera | Header Contact") == 1
    assert text.count("Confidential Resume") == 1


def test_extract_pdf_succeeds_with_pypdf_and_fails_cleanly_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf_path = tmp_path / "resume.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 dummy")

    fake_reader = SimpleNamespace(
        pages=[SimpleNamespace(extract_text=lambda: "Jordan Lee\nStaff Engineer")]
    )
    fake_pypdf = SimpleNamespace(PdfReader=lambda _p: fake_reader)
    monkeypatch.setitem(sys.modules, "pypdf", fake_pypdf)

    assert "Jordan Lee" in extract_resume_text(pdf_path)

    monkeypatch.delitem(sys.modules, "pypdf", raising=False)
    real_import = builtins.__import__

    def _block_pypdf(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "pypdf":
            raise ImportError("No module named 'pypdf'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _block_pypdf)

    with pytest.raises(ProfileImportError, match=r"\.docx"):
        extract_resume_text(pdf_path)


def test_cli_import_profile_saves_valid_master_profile_and_prints_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docx_path = _make_sample_docx(tmp_path / "resume.docx")
    out_path = tmp_path / "nested" / "master_profile.json"
    stub = _StubProvider(_valid_profile_dict(minimal=True), model_name="local-qwen")
    captured: dict[str, Any] = {}

    def _fake_create_provider(provider_name: str | None = None, model: str | None = None) -> Any:
        captured["provider"] = provider_name
        captured["model"] = model
        return stub

    monkeypatch.setattr("resume_forge.profile_importer.create_provider", _fake_create_provider)

    result = runner.invoke(
        app,
        [
            "import-profile",
            str(docx_path),
            "-o",
            str(out_path),
            "-p",
            "local",
            "-m",
            "local-qwen",
        ],
    )

    assert result.exit_code == 0, result.output
    assert captured == {"provider": "local", "model": "local-qwen"}
    assert stub.called
    assert out_path.is_file()
    saved = MasterProfile.model_validate_json(out_path.read_text(encoding="utf-8"))
    assert saved.basics.name == "Alex Rivera"
    assert saved.meta is None
    assert saved.summary_pool == {}
    compact_output = re.sub(r"[│╭╮╰╯─\s]+", "", result.output)
    assert (
        re.sub(r"\s+", "", str(out_path)) in compact_output
        or "master_profile.json" in compact_output
    )
    assert "resume-forge validate" in result.output


def test_cli_import_profile_defaults_output_to_data_master_profile_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docx_path = _make_sample_docx(tmp_path / "resume.docx")
    stub = _StubProvider(_valid_profile_dict())
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "resume_forge.profile_importer.create_provider",
        lambda provider_name=None, model=None: stub,
    )

    result = runner.invoke(app, ["import-profile", str(docx_path)])

    assert result.exit_code == 0, result.output
    default_out = tmp_path / "data" / "master_profile.json"
    assert default_out.is_file()
    saved = json.loads(default_out.read_text(encoding="utf-8"))
    assert saved["basics"]["email"] == "alex.rivera@example.com"


def test_cli_import_profile_invalid_json_exits_1_without_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docx_path = _make_sample_docx(tmp_path / "resume.docx")
    out_path = tmp_path / "never_created" / "master_profile.json"
    stub = _StubProvider(SchemaValidationError("Model output failed MasterProfile validation."))
    monkeypatch.setattr(
        "resume_forge.profile_importer.create_provider",
        lambda provider_name=None, model=None: stub,
    )

    result = runner.invoke(app, ["import-profile", str(docx_path), "-o", str(out_path)])

    assert result.exit_code == 1
    assert not out_path.exists()
    assert not out_path.parent.exists()
    assert "MasterProfile validation" in result.output


def test_cli_import_profile_existing_file_requires_force_and_skips_llm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docx_path = _make_sample_docx(tmp_path / "resume.docx")
    out_path = tmp_path / "master_profile.json"
    out_path.write_text('{"keep": true}\n', encoding="utf-8")
    stub = _StubProvider(_valid_profile_dict())
    monkeypatch.setattr(
        "resume_forge.profile_importer.create_provider",
        lambda provider_name=None, model=None: stub,
    )

    blocked = runner.invoke(app, ["import-profile", str(docx_path), "-o", str(out_path)])
    assert blocked.exit_code == 1
    assert not stub.called
    assert out_path.read_text(encoding="utf-8") == '{"keep": true}\n'
    assert "--force" in blocked.output

    forced = runner.invoke(
        app, ["import-profile", str(docx_path), "-o", str(out_path), "--force"]
    )
    assert forced.exit_code == 0, forced.output
    assert stub.called
    overwritten = json.loads(out_path.read_text(encoding="utf-8"))
    assert overwritten["basics"]["name"] == "Alex Rivera"


def test_import_profile_rejects_missing_unsupported_empty_and_config_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out_path = tmp_path / "out.json"

    with pytest.raises(ProfileImportError, match="not found"):
        import_profile(tmp_path / "missing.docx", output_path=out_path)

    txt_file = tmp_path / "resume.txt"
    txt_file.write_text("plain text resume", encoding="utf-8")
    with pytest.raises(ProfileImportError, match=r"\(\.docx, \.pdf\)"):
        import_profile(txt_file, output_path=out_path)

    empty_docx = _make_sample_docx(tmp_path / "empty.docx", empty=True)
    with pytest.raises(ProfileImportError, match="No readable text"):
        import_profile(empty_docx, output_path=out_path)

    valid_docx = _make_sample_docx(tmp_path / "valid.docx")
    monkeypatch.setattr(
        "resume_forge.profile_importer.create_provider",
        lambda provider_name=None, model=None: (_ for _ in ()).throw(
            LLMConfigError("Missing provider config")
        ),
    )
    with pytest.raises(ProfileImportError, match="Missing provider config"):
        import_profile(valid_docx, output_path=out_path)

    assert not out_path.exists()
