"""Deterministic resume text extraction and LLM-assisted MasterProfile import."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docx import Document

from resume_forge.llm.base import LLMProvider, LLMProviderError, SchemaValidationError
from resume_forge.llm.factory import create_provider
from resume_forge.schema import MasterProfile

DEFAULT_PROFILE_OUTPUT = Path("data/master_profile.json")
SUPPORTED_INPUT_EXTENSIONS = (".docx", ".pdf")


class ProfileImportError(Exception):
    """Raised when resume extraction, validation, or overwrite guards fail."""


@dataclass(frozen=True)
class ProfileImportResult:
    """Summary metadata for a completed master profile import."""

    input_path: Path
    output_path: Path
    provider_name: str
    model_name: str
    experience_count: int
    projects_count: int
    education_count: int


def _extract_docx_text(path: Path) -> str:
    """Deterministically extract plain text from headers, body paragraphs, tables, and footers."""
    try:
        document = Document(str(path))
    except Exception as exc:
        raise ProfileImportError(f"Could not read .docx file {path}: {exc}") from exc

    chunks: list[str] = []
    seen_hf: set[str] = set()

    def _add_hf(container: Any) -> None:
        for para in container.paragraphs:
            text = para.text.strip()
            if text and text not in seen_hf:
                seen_hf.add(text)
                chunks.append(text)
        for table in container.tables:
            for row in table.rows:
                row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                row_text = " | ".join(dict.fromkeys(row_cells))
                if row_text and row_text not in seen_hf:
                    seen_hf.add(row_text)
                    chunks.append(row_text)

    for section in document.sections:
        _add_hf(section.header)

    for para in document.paragraphs:
        text = para.text.strip()
        if text:
            chunks.append(text)

    for table in document.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            row_text = " | ".join(dict.fromkeys(row_cells))
            if row_text:
                chunks.append(row_text)

    for section in document.sections:
        _add_hf(section.footer)

    return "\n".join(chunks)


def _extract_pdf_text(path: Path) -> str:
    """Extract plain text from a .pdf resume when pypdf is installed."""
    try:
        import pypdf
    except ImportError as exc:
        raise ProfileImportError(
            "PDF support requires 'pypdf', which is not installed in this environment. "
            "Export your resume as a .docx file and pass that instead."
        ) from exc

    try:
        reader = pypdf.PdfReader(str(path))
        pages_text: list[str] = []
        for page in reader.pages:
            extracted = (page.extract_text() or "").strip()
            if extracted:
                pages_text.append(extracted)
    except Exception as exc:
        raise ProfileImportError(f"Could not read .pdf file {path}: {exc}") from exc

    return "\n".join(pages_text)


def extract_resume_text(input_path: Path) -> str:
    """Validate input path/extension and deterministically extract plain text."""
    if not input_path.exists():
        raise ProfileImportError(f"Input resume file not found: {input_path}")
    if input_path.is_dir():
        raise ProfileImportError(f"Input path is a directory, expected a resume file: {input_path}")

    suffix = input_path.suffix.lower()
    if suffix not in SUPPORTED_INPUT_EXTENSIONS:
        supported = ", ".join(SUPPORTED_INPUT_EXTENSIONS)
        raise ProfileImportError(
            f"Unsupported resume format '{suffix or '<none>'}' for {input_path}. "
            f"Supported formats: ({supported})."
        )

    raw_text = (
        _extract_docx_text(input_path) if suffix == ".docx" else _extract_pdf_text(input_path)
    )
    if not raw_text.strip():
        raise ProfileImportError(
            f"No readable text could be extracted from {input_path}. "
            "Verify the file is not empty or scanned as an image."
        )

    return raw_text.strip()


def build_import_prompt(resume_text: str) -> str:
    """Build a strictly grounded prompt that emits MasterProfile JSON."""
    schema_json = json.dumps(MasterProfile.model_json_schema(), indent=2)

    return (
        "You are a precise resume parser. Convert the plain-text resume below into a single "
        "valid JSON object conforming strictly to the MasterProfile JSON Schema.\n\n"
        "### STRICT FACTUALITY & OMISSION RULES\n"
        "- Extract ONLY facts explicitly stated in the resume text.\n"
        "- NEVER invent job titles, employers, dates, degrees, metrics, email addresses, "
        "phone numbers, or URLs.\n"
        "- If an optional field (such as `meta`, `email`, `phone`, `linkedin`, `github`, "
        "`location`, or `summary_pool`) is missing from the resume text, omit it or set it "
        "to null / empty list / empty object instead of inventing placeholder values.\n"
        "- Assign short, unique, deterministic `id` strings to experience entries, bullets, "
        "and projects (e.g., `exp-1`, `exp-1-b1`, `proj-1`).\n"
        "- Set `include_by_default` to true for core education and primary projects.\n"
        "- Respond with ONLY valid JSON — no prose or explanation.\n\n"
        "### TARGET JSON SCHEMA (MasterProfile)\n"
        f"```json\n{schema_json}\n```\n\n"
        "### RESUME PLAIN TEXT\n"
        f"{resume_text}\n"
    )


def import_profile(
    input_path: Path,
    output_path: Path = DEFAULT_PROFILE_OUTPUT,
    provider_name: str | None = None,
    model: str | None = None,
    force: bool = False,
    provider: LLMProvider | None = None,
) -> ProfileImportResult:
    """Extract resume text, invoke an LLM to emit MasterProfile JSON, validate, and save."""
    if output_path.exists() and not force:
        raise ProfileImportError(
            f"Output file already exists: {output_path}. "
            "Pass --force to overwrite it."
        )

    resume_text = extract_resume_text(input_path)
    prompt = build_import_prompt(resume_text)

    try:
        resolved_provider = (
            provider
            if provider is not None
            else create_provider(provider_name=provider_name, model=model)
        )
        raw_profile = resolved_provider.generate_structured(prompt, MasterProfile)
        validated = MasterProfile.model_validate(raw_profile)
    except SchemaValidationError as exc:
        raise ProfileImportError(str(exc)) from exc
    except LLMProviderError as exc:
        raise ProfileImportError(str(exc)) from exc

    serialized = json.dumps(validated.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(serialized, encoding="utf-8")

    return ProfileImportResult(
        input_path=input_path,
        output_path=output_path,
        provider_name=getattr(resolved_provider, "provider_name", provider_name or "configured"),
        model_name=resolved_provider.model_name,
        experience_count=len(validated.experience_pool),
        projects_count=len(validated.projects_pool),
        education_count=len(validated.education),
    )
