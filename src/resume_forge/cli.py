"""Typer + Rich command-line interface for resume-forge."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from resume_forge.llm import LLMProviderError, create_provider
from resume_forge.pdf import PDFExportError, count_pdf_pages, render_resume_pdf
from resume_forge.renderer import RenderError, load_resume_input, render_resume
from resume_forge.schema import MasterProfile, TailoredResume
from resume_forge.tailor import TailoringError, load_job_description, tailor_resume
from resume_forge.validator import ValidationResult, format_pydantic_errors, validate_profile_file
from resume_forge.verifier import (
    CheckStatus,
    VerificationError,
    VerificationReport,
    format_grounding_detail,
    format_keyword_detail,
    format_pdf_detail,
    format_template_detail,
    report_path_for,
    verify_artifacts,
    write_markdown_report,
)

DEFAULT_PROFILE_PATH = Path("data/master_profile.json")
EXAMPLE_PROFILE_PATH = Path("data/master_profile.example.json")
DEFAULT_TEMPLATE_PATH = Path("templates/ats_classic.docx")
DEFAULT_OUTPUT_PATH = Path("output/resume.docx")
DEFAULT_OUTPUT_DIR = Path("output")

app = typer.Typer(
    name="resume-forge",
    help="Local-first CLI for validating master career profiles and forging ATS-safe resumes.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


def _print_validation_warnings(result: ValidationResult) -> None:
    if result.unknown_key_warnings:
        lines = [
            f"[yellow]•[/yellow] [bold]{warning.path}[/bold]: unexpected key (ignored)"
            for warning in result.unknown_key_warnings
        ]
        console.print(
            Panel(
                "\n".join(lines),
                title="[yellow]Unknown Key Warnings[/yellow]",
                border_style="yellow",
            )
        )

    if result.placeholder_warnings:
        lines = [
            f"[yellow]•[/yellow] [bold]{warning.path}[/bold]: "
            f"unfilled placeholder [cyan]{warning.match}[/cyan]"
            for warning in result.placeholder_warnings
        ]
        console.print(
            Panel(
                "\n".join(lines),
                title="[yellow]Placeholder Warnings[/yellow]",
                border_style="yellow",
            )
        )


def _require_valid_profile(path: Path) -> MasterProfile:
    result = validate_profile_file(path)
    if not result.is_valid or result.profile is None:
        console.print(f"[bold red]Validation failed[/bold red] for [cyan]{path}[/cyan]:")
        for err in result.errors:
            console.print(f"  [red]•[/red] {err}")
        if not path.exists() and path == DEFAULT_PROFILE_PATH:
            console.print(
                f"[dim]Tip: Copy {EXAMPLE_PROFILE_PATH} to {DEFAULT_PROFILE_PATH} "
                "or pass an explicit file path.[/dim]"
            )
        raise typer.Exit(code=1)

    _print_validation_warnings(result)
    return result.profile


_STATUS_STYLES: dict[CheckStatus, str] = {
    "PASS": "bold green",
    "WARN": "bold yellow",
    "FAIL": "bold red",
    "SKIP": "dim",
}
_MASTER_DISCRIMINATOR_KEYS = frozenset({"meta", "summary_pool", "skills_pool", "experience_pool"})


def _styled_status(status: CheckStatus) -> str:
    style = _STATUS_STYLES[status]
    return f"[{style}]{status}[/{style}]"


def _print_verification_summary(report: VerificationReport) -> None:
    table = Table(title="Quality Gate Summary", show_header=True, header_style="bold")
    table.add_column("Check", style="bold")
    table.add_column("Status")
    table.add_column("Details")

    table.add_row(
        "Grounding", _styled_status(report.grounding_status), format_grounding_detail(report)
    )
    table.add_row(
        "Template Tags", _styled_status(report.template_status), format_template_detail(report)
    )
    table.add_row("PDF Pages", _styled_status(report.pdf_status), format_pdf_detail(report))
    table.add_row(
        "JD Keywords", _styled_status(report.keyword_status), format_keyword_detail(report)
    )
    console.print(table)

    if report.grounding_issues:
        console.print("[bold red]Grounding issues:[/bold red]")
        for issue in report.grounding_issues:
            console.print(
                f"  [red]•[/red] [bold]{issue.field_path}[/bold]: "
                f"got [cyan]{issue.actual}[/cyan] (expected {issue.expected})"
            )

    if report.template_issues:
        console.print("[bold red]Unrendered template markers:[/bold red]")
        for issue in report.template_issues:
            console.print(
                f"  [red]•[/red] [bold]{issue.location}[/bold] ({issue.part}): "
                f"[cyan]{issue.marker}[/cyan]"
            )

    for warning in report.warnings:
        prefix = (
            "[bold red]Error:[/bold red]"
            if report.strict
            else "[bold yellow]Warning:[/bold yellow]"
        )
        console.print(f"{prefix} {warning}")


def _load_tailored_json(path: Path) -> TailoredResume:
    try:
        raw_text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise VerificationError(f"Could not read resume JSON {path}: {exc}") from exc

    if not raw_text.strip():
        raise VerificationError(f"Resume JSON file is empty: {path}")

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise VerificationError(
            f"Invalid JSON in {path} (line {exc.lineno}, column {exc.colno}): {exc.msg}"
        ) from exc

    if not isinstance(payload, dict):
        raise VerificationError(
            f"Invalid resume JSON in {path}: Expected a JSON object matching TailoredResume."
        )

    if any(key in payload for key in _MASTER_DISCRIMINATOR_KEYS):
        raise VerificationError(
            f"{path} looks like a MasterProfile JSON. "
            "Pass a TailoredResume JSON (or rendered .docx) to `verify`."
        )

    try:
        return TailoredResume.model_validate(payload)
    except ValidationError as exc:
        details = "\n".join(f"  - {err}" for err in format_pydantic_errors(exc))
        raise VerificationError(f"Invalid TailoredResume in {path}:\n{details}") from exc


@app.callback()
def main() -> None:
    """Local-first ATS-safe resume CLI."""


@app.command("validate")
def validate(
    path: Annotated[
        Path,
        typer.Argument(help="Path to the master profile JSON file."),
    ] = DEFAULT_PROFILE_PATH,
) -> None:
    """Validate a master_profile.json file against the MasterProfile schema."""
    profile = _require_valid_profile(path)
    console.print(
        f"[bold green]Valid MasterProfile[/bold green] for "
        f"[bold]{profile.meta.owner}[/bold] ([cyan]{path}[/cyan]) — "
        f"{len(profile.experience_pool)} experience, "
        f"{len(profile.projects_pool)} projects, "
        f"{len(profile.education)} education entries."
    )


@app.command("render")
def render(
    input_path: Annotated[
        Path,
        typer.Option(
            "--input",
            "-i",
            help="Path to a MasterProfile or TailoredResume JSON file.",
        ),
    ] = DEFAULT_PROFILE_PATH,
    template_path: Annotated[
        Path,
        typer.Option(
            "--template",
            "-t",
            help="Path to the .docx template file.",
        ),
    ] = DEFAULT_TEMPLATE_PATH,
    output_path: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Destination path for the rendered .docx resume.",
        ),
    ] = DEFAULT_OUTPUT_PATH,
) -> None:
    """Render a MasterProfile or TailoredResume JSON deterministically into a .docx resume."""
    try:
        resume, source_kind = load_resume_input(input_path)
        rendered_path = render_resume(resume, template_path, output_path)
    except RenderError as exc:
        console.print(f"[bold red]Render failed:[/bold red] {exc}")
        if not input_path.exists() and input_path == DEFAULT_PROFILE_PATH:
            console.print(
                f"[dim]Tip: Copy {EXAMPLE_PROFILE_PATH} to {DEFAULT_PROFILE_PATH} "
                "or pass --input with an explicit file path.[/dim]"
            )
        raise typer.Exit(code=1) from exc

    source_label = "MasterProfile" if source_kind == "master_profile" else "TailoredResume"
    console.print(
        f"[bold green]Rendered {source_label}[/bold green] for "
        f"[bold]{resume.basics.name}[/bold] → [cyan]{rendered_path}[/cyan]"
    )


@app.command("tailor")
def tailor(
    jd_path: Annotated[
        Path,
        typer.Argument(help="Path to the target job description file (.txt or .md)."),
    ],
    input_path: Annotated[
        Path,
        typer.Option(
            "--input",
            "-i",
            help="Path to the validated MasterProfile JSON file.",
        ),
    ] = DEFAULT_PROFILE_PATH,
    provider_name: Annotated[
        str | None,
        typer.Option(
            "--provider",
            "-p",
            help="LLM provider ('local' or 'gemini'). Defaults to RESUME_FORGE_PROVIDER.",
        ),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            "-m",
            help="Optional model identifier override for the active provider.",
        ),
    ] = None,
    template_path: Annotated[
        Path,
        typer.Option(
            "--template",
            "-t",
            help="Path to the .docx template file.",
        ),
    ] = DEFAULT_TEMPLATE_PATH,
    output_path: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Destination .docx path (defaults to output/<jd_stem>_Resume.docx).",
        ),
    ] = None,
    save_json: Annotated[
        bool,
        typer.Option(
            "--save-json",
            help="Also write the validated TailoredResume JSON alongside the .docx.",
        ),
    ] = False,
    pdf: Annotated[
        bool,
        typer.Option(
            "--pdf",
            help="Also render an ATS-safe .pdf directly in pure Python and check page count.",
        ),
    ] = False,
    report: Annotated[
        bool,
        typer.Option(
            "--report/--no-report",
            help="Write a Markdown quality gate report alongside the rendered resume.",
        ),
    ] = True,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Exit non-zero if the generated PDF exceeds 1 page.",
        ),
    ] = False,
) -> None:
    """Tailor a MasterProfile to a Job Description via a pluggable LLM and render a .docx."""
    profile = _require_valid_profile(input_path)
    resolved_output = output_path or (DEFAULT_OUTPUT_DIR / f"{jd_path.stem}_Resume.docx")

    try:
        jd_text = load_job_description(jd_path)
        llm_provider = create_provider(provider_name=provider_name, model=model)
        tailored = tailor_resume(profile, jd_text, llm_provider)
        rendered_path = render_resume(tailored, template_path, resolved_output)
    except (TailoringError, LLMProviderError, RenderError) as exc:
        console.print(f"[bold red]Tailor failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    notes: list[str] = []
    if save_json:
        json_path = resolved_output.with_suffix(".json")
        json_path.write_text(tailored.model_dump_json(indent=2), encoding="utf-8")
        notes.append(f"JSON: [cyan]{json_path}[/cyan]")

    pdf_path: Path | None = None
    pdf_page_count: int | None = None
    if pdf:
        try:
            pdf_result = render_resume_pdf(tailored, resolved_output.with_suffix(".pdf"))
        except PDFExportError as exc:
            console.print(f"[bold red]PDF export failed:[/bold red] {exc}")
            raise typer.Exit(code=1) from exc
        pdf_path = pdf_result.output_path
        pdf_page_count = pdf_result.page_count
        notes.append(f"PDF: [cyan]{pdf_path}[/cyan]")

    try:
        verification = verify_artifacts(
            target_path=rendered_path,
            tailored=tailored,
            profile=profile,
            docx_path=rendered_path,
            jd_text=jd_text,
            jd_path=jd_path,
            pdf_path=pdf_path,
            pdf_page_count=pdf_page_count,
            strict=strict,
        )
    except VerificationError as exc:
        console.print(f"[bold red]Verification failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    if report:
        saved_report = write_markdown_report(verification, report_path_for(resolved_output))
        notes.append(f"Report: [cyan]{saved_report}[/cyan]")

    extra = f" ({', '.join(notes)})" if notes else ""
    console.print(
        f"[bold green]Tailored resume[/bold green] for "
        f"[bold]{tailored.basics.name}[/bold] using [cyan]{llm_provider.model_name}[/cyan] "
        f"→ [cyan]{rendered_path}[/cyan]{extra}"
    )
    _print_verification_summary(verification)

    if verification.has_failures:
        raise typer.Exit(code=1)


@app.command("verify")
def verify(
    resume_path: Annotated[
        Path,
        typer.Argument(help="Path to a TailoredResume .json file or a rendered .docx file."),
    ],
    profile_path: Annotated[
        Path,
        typer.Option(
            "--profile",
            "-i",
            help="Path to the source MasterProfile JSON file.",
        ),
    ] = DEFAULT_PROFILE_PATH,
    jd_path: Annotated[
        Path | None,
        typer.Option(
            "--jd",
            help="Optional path to a .txt or .md job description for keyword coverage.",
        ),
    ] = None,
    pdf_path: Annotated[
        Path | None,
        typer.Option(
            "--pdf",
            help="Optional path to an existing .pdf file for page-count verification.",
        ),
    ] = None,
    report: Annotated[
        bool,
        typer.Option(
            "--report/--no-report",
            help="Write a Markdown quality gate report alongside the verified file.",
        ),
    ] = False,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Exit non-zero if the verified PDF exceeds 1 page.",
        ),
    ] = False,
) -> None:
    """Verify grounding, template-tag integrity, PDF pages, and JD coverage without an LLM."""
    if not resume_path.exists():
        console.print(f"[bold red]Verify failed:[/bold red] File not found: {resume_path}")
        raise typer.Exit(code=1)
    if resume_path.is_dir():
        console.print(
            f"[bold red]Verify failed:[/bold red] Path is a directory, expected .json or .docx: "
            f"{resume_path}"
        )
        raise typer.Exit(code=1)

    ext = resume_path.suffix.lower()
    if ext not in {".json", ".docx"}:
        console.print(
            f"[bold red]Verify failed:[/bold red] Unsupported file extension '{ext or '<none>'}'. "
            "Expected .json or .docx."
        )
        raise typer.Exit(code=1)

    tailored: TailoredResume | None = None
    profile: MasterProfile | None = None
    docx_to_check: Path | None = None

    try:
        if ext == ".json":
            tailored = _load_tailored_json(resume_path)
            profile = _require_valid_profile(profile_path)
            sibling_docx = resume_path.with_suffix(".docx")
            if sibling_docx.exists() and sibling_docx.is_file():
                docx_to_check = sibling_docx
        else:
            docx_to_check = resume_path
            sibling_json = resume_path.with_suffix(".json")
            if sibling_json.exists() and sibling_json.is_file():
                tailored = _load_tailored_json(sibling_json)
                profile = _require_valid_profile(profile_path)

        jd_text = load_job_description(jd_path) if jd_path is not None else None
        pdf_page_count = count_pdf_pages(pdf_path) if pdf_path is not None else None

        verification = verify_artifacts(
            target_path=resume_path,
            tailored=tailored,
            profile=profile,
            docx_path=docx_to_check,
            jd_text=jd_text,
            jd_path=jd_path,
            pdf_path=pdf_path,
            pdf_page_count=pdf_page_count,
            strict=strict,
        )
    except (VerificationError, TailoringError, PDFExportError) as exc:
        console.print(f"[bold red]Verify failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    if report:
        saved_report = write_markdown_report(verification, report_path_for(resume_path))
        console.print(f"[dim]Report written to [cyan]{saved_report}[/cyan][/dim]")

    _print_verification_summary(verification)

    if verification.has_failures:
        raise typer.Exit(code=1)
