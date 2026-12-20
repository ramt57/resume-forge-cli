"""Typer + Rich command-line interface for resume-forge."""

from __future__ import annotations

import importlib.metadata
import json
import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, Literal

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.markup import escape as rich_escape
from rich.panel import Panel
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeElapsedColumn
from rich.table import Table

from resume_forge import __version__
from resume_forge.cache import (
    CACHE_FILENAME,
    CacheFlags,
    build_cache_entry,
    compute_cache_key,
    load_cache_manifest,
    lookup_cache_hit,
    save_cache_manifest,
)
from resume_forge.llm import LLMProvider, LLMProviderError, create_provider
from resume_forge.pdf import (
    PDFExportError,
    PDFStyle,
    count_pdf_pages,
    normalize_pdf_style,
    render_resume_pdf,
)
from resume_forge.profile_importer import (
    DEFAULT_PROFILE_OUTPUT,
    ProfileImportError,
    import_profile,
)
from resume_forge.renderer import RenderError, load_resume_input, render_resume
from resume_forge.resources import read_starter_bytes, resolve_template_path
from resume_forge.schema import MasterProfile, TailoredResume
from resume_forge.tailor import TailoringError, load_job_description, tailor_resume
from resume_forge.template_importer import (
    MappingMode,
    TemplateATSBlockedError,
    TemplateImportError,
    TemplateImportResult,
    import_template,
)
from resume_forge.validator import ValidationResult, format_pydantic_errors, validate_profile_file
from resume_forge.verifier import (
    CheckStatus,
    VerificationError,
    VerificationReport,
    format_grounding_detail,
    format_keyword_detail,
    format_pdf_detail,
    format_template_detail,
    load_keywords_file,
    report_path_for,
    verify_artifacts,
    write_markdown_report,
)

DEFAULT_PROFILE_PATH = Path("data/master_profile.json")
EXAMPLE_PROFILE_PATH = Path("data/master_profile.example.json")
DEFAULT_ENV_PATH = Path(".env")
EXAMPLE_ENV_PATH = Path(".env.example")
DEFAULT_JDS_DIR = Path("jds")
DEFAULT_TEMPLATE_PATH = Path("templates/ats_classic.docx")
DEFAULT_MODERN_TEMPLATE_PATH = Path("templates/ats_modern.docx")
DEFAULT_OUTPUT_PATH = Path("output/resume.docx")
DEFAULT_OUTPUT_DIR = Path("output")
WORKSPACE_DIRS: tuple[Path, ...] = (
    Path("data"),
    DEFAULT_JDS_DIR,
    DEFAULT_OUTPUT_DIR,
    Path("templates"),
)
_SUPPORTED_JD_EXTENSIONS = frozenset({".txt", ".md"})
_STARTER_TARGETS: tuple[tuple[Path, Path, str], ...] = (
    (DEFAULT_PROFILE_PATH, EXAMPLE_PROFILE_PATH, "master_profile.example.json"),
    (DEFAULT_ENV_PATH, EXAMPLE_ENV_PATH, ".env.example"),
    (EXAMPLE_ENV_PATH, EXAMPLE_ENV_PATH, ".env.example"),
    (DEFAULT_TEMPLATE_PATH, DEFAULT_TEMPLATE_PATH, "ats_classic.docx"),
    (DEFAULT_MODERN_TEMPLATE_PATH, DEFAULT_MODERN_TEMPLATE_PATH, "ats_modern.docx"),
)

BatchStatus = Literal["DONE", "SKIPPED", "FAILED"]


class InitError(Exception):
    """Raised when workspace initialization cannot locate starter files or write outputs."""


@dataclass(frozen=True)
class InitResult:
    """Summary of workspace directories and starter files handled by `init`."""

    created_dirs: list[Path] = field(default_factory=list)
    existing_dirs: list[Path] = field(default_factory=list)
    created_files: list[Path] = field(default_factory=list)
    overwritten_files: list[Path] = field(default_factory=list)
    skipped_files: list[Path] = field(default_factory=list)
    sources_used: dict[Path, str] = field(default_factory=dict)


@dataclass(frozen=True)
class TailorPipelineResult:
    """Structured outcome from executing the single-JD tailor/render/pdf/verify pipeline."""

    tailored: TailoredResume
    rendered_path: Path
    json_path: Path | None
    pdf_path: Path | None
    pdf_page_count: int | None
    report_path: Path | None
    verification: VerificationReport
    model_name: str


@dataclass(frozen=True)
class BatchItemResult:
    """Summary record for a single JD processed in `resume-forge batch`."""

    jd_filename: str
    status: BatchStatus
    output_path: Path | None = None
    keyword_coverage_pct: float | None = None
    pdf_page_count: int | None = None
    pdf_warning: bool = False
    pdf_strict_failed: bool = False
    error: str | None = None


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
            f"[yellow]-[/yellow] [bold]{warning.path}[/bold]: unexpected key (ignored)"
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
            f"[yellow]-[/yellow] [bold]{warning.path}[/bold]: "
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
            console.print(f"  [red]-[/red] {err}")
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
                f"  [red]-[/red] [bold]{issue.field_path}[/bold]: "
                f"got [cyan]{issue.actual}[/cyan] (expected {issue.expected})"
            )

    if report.template_issues:
        console.print("[bold red]Unrendered template markers:[/bold red]")
        for issue in report.template_issues:
            console.print(
                f"  [red]-[/red] [bold]{issue.location}[/bold] ({issue.part}): "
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


def _get_version() -> str:
    try:
        return importlib.metadata.version("resume-forge")
    except importlib.metadata.PackageNotFoundError:
        return __version__


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"resume-forge {_get_version()}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            callback=_version_callback,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """Local-first ATS-safe resume CLI."""


def _read_starter_bytes(
    local_src: Path,
    bundled_name: str,
    *,
    prefer_local: bool = True,
) -> tuple[bytes, str]:
    try:
        return read_starter_bytes(local_src, bundled_name, prefer_local=prefer_local)
    except FileNotFoundError as exc:
        raise InitError(str(exc)) from exc


def initialize_workspace(*, force: bool = False) -> InitResult:
    """Create workspace directories and copy starter configuration files safely."""
    created_dirs: list[Path] = []
    existing_dirs: list[Path] = []
    created_files: list[Path] = []
    overwritten_files: list[Path] = []
    skipped_files: list[Path] = []
    sources_used: dict[Path, str] = {}

    for directory in WORKSPACE_DIRS:
        if directory.exists():
            if not directory.is_dir():
                raise InitError(f"Expected directory path is occupied by a file: {directory}")
            existing_dirs.append(directory)
        else:
            directory.mkdir(parents=True, exist_ok=True)
            created_dirs.append(directory)

    for dest, local_src, bundled_name in _STARTER_TARGETS:
        if dest.is_dir():
            raise InitError(f"Expected file path is occupied by a directory: {dest}")
        if dest.exists() and not force:
            skipped_files.append(dest)
            continue

        existed = dest.exists()
        # Self-named starter targets (e.g. templates/*.docx, .env.example) must read from
        # bundled assets so `--force` restores defaults instead of copying the file onto itself.
        starter_bytes, origin = _read_starter_bytes(
            local_src,
            bundled_name,
            prefer_local=(dest != local_src),
        )
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(starter_bytes)
        sources_used[dest] = origin
        if existed:
            overwritten_files.append(dest)
        else:
            created_files.append(dest)

    return InitResult(
        created_dirs=created_dirs,
        existing_dirs=existing_dirs,
        created_files=created_files,
        overwritten_files=overwritten_files,
        skipped_files=skipped_files,
        sources_used=sources_used,
    )


def discover_jd_files(jd_dir: Path) -> list[Path]:
    """Return sorted `.txt` and `.md` regular files directly inside `jd_dir`."""
    candidates = [
        entry
        for entry in jd_dir.iterdir()
        if entry.is_file() and entry.suffix.lower() in _SUPPORTED_JD_EXTENSIONS
    ]
    return sorted(candidates, key=lambda path: path.name)


def _resolve_provider_name(llm_provider: Any, requested_provider: str | None) -> str:
    attr = getattr(llm_provider, "provider_name", None)
    if isinstance(attr, str) and attr.strip():
        return attr.strip().lower()
    if requested_provider and requested_provider.strip():
        return requested_provider.strip().lower()
    env_provider = os.getenv("RESUME_FORGE_PROVIDER")
    if env_provider and env_provider.strip():
        return env_provider.strip().lower()
    return type(llm_provider).__name__.strip().lower()


def _execute_tailor_pipeline(
    *,
    profile: MasterProfile,
    jd_path: Path,
    llm_provider: LLMProvider,
    template_path: Path,
    output_path: Path,
    save_json: bool,
    pdf: bool,
    report: bool,
    strict: bool,
    pdf_style: PDFStyle = "classic",
    extra_keywords: Sequence[str] | None = None,
) -> TailorPipelineResult:
    """Run tailor -> render -> optional json/pdf -> verify -> optional report without printing."""
    jd_text = load_job_description(jd_path)
    tailored = tailor_resume(profile, jd_text, llm_provider)
    rendered_path = render_resume(tailored, template_path, output_path)

    json_path: Path | None = None
    if save_json:
        json_path = output_path.with_suffix(".json")
        json_path.write_text(tailored.model_dump_json(indent=2), encoding="utf-8")

    pdf_path: Path | None = None
    pdf_page_count: int | None = None
    if pdf:
        pdf_result = render_resume_pdf(tailored, output_path.with_suffix(".pdf"), style=pdf_style)
        pdf_path = pdf_result.output_path
        pdf_page_count = pdf_result.page_count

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
        extra_keywords=extra_keywords,
    )

    saved_report: Path | None = None
    if report:
        saved_report = write_markdown_report(verification, report_path_for(output_path))

    return TailorPipelineResult(
        tailored=tailored,
        rendered_path=rendered_path,
        json_path=json_path,
        pdf_path=pdf_path,
        pdf_page_count=pdf_page_count,
        report_path=saved_report,
        verification=verification,
        model_name=llm_provider.model_name,
    )


def _summarize_verification_failures(report: VerificationReport) -> str:
    reasons: list[str] = []
    if report.grounding_issues:
        reasons.append(f"Grounding failed ({len(report.grounding_issues)} issue(s))")
    if report.template_issues:
        reasons.append(f"Unrendered template markers ({len(report.template_issues)} found)")
    if report.strict and report.pdf_page_count is not None and report.pdf_page_count > 1:
        reasons.append(f"PDF exceeds 1 page ({report.pdf_page_count} pages) under --strict")
    return "; ".join(reasons) or "Verification failed"


def _format_keywords_cell(coverage_pct: float | None) -> str:
    if coverage_pct is None:
        return "N/A"
    return f"{coverage_pct:.1f}%"


def _format_pages_cell(item: BatchItemResult, *, pdf_enabled: bool) -> str:
    if not pdf_enabled or item.pdf_page_count is None:
        return "-"
    if item.pdf_strict_failed:
        return f"[bold red]{item.pdf_page_count} (STRICT)[/bold red]"
    if item.pdf_warning:
        return f"[bold yellow]{item.pdf_page_count} (WARN)[/bold yellow]"
    return str(item.pdf_page_count)


_BATCH_STATUS_STYLES: dict[BatchStatus, str] = {
    "DONE": "bold green",
    "SKIPPED": "cyan",
    "FAILED": "bold red",
}


def _print_batch_summary(results: list[BatchItemResult], *, pdf_enabled: bool) -> None:
    table = Table(title="Batch Summary", show_header=True, header_style="bold")
    table.add_column("JD", style="bold")
    table.add_column("Status")
    table.add_column("Output")
    table.add_column("Keywords")
    table.add_column("Pages")
    table.add_column("Error")

    for item in results:
        style = _BATCH_STATUS_STYLES[item.status]
        status_text = f"[{style}]{item.status}[/{style}]"
        output_text = str(item.output_path) if item.output_path is not None else "-"
        error_text = " ".join(item.error.split()) if item.error else "-"
        table.add_row(
            item.jd_filename,
            status_text,
            output_text,
            _format_keywords_cell(item.keyword_coverage_pct),
            _format_pages_cell(item, pdf_enabled=pdf_enabled),
            error_text,
        )

    console.print(table)


@app.command("init")
def init(
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help=(
                "Overwrite existing starter files (data/master_profile.json, .env, .env.example) "
                "and default templates (templates/ats_classic.docx, templates/ats_modern.docx)."
            ),
        ),
    ] = False,
) -> None:
    """Scaffold workspace directories and starter configuration files safely."""
    try:
        result = initialize_workspace(force=force)
    except (InitError, OSError) as exc:
        console.print(f"[bold red]Init failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    for directory in result.created_dirs:
        console.print(f"[green]Created directory[/green] [cyan]{directory}/[/cyan]")
    for path in result.created_files:
        origin = result.sources_used.get(path, "local")
        suffix = " (from bundled starter)" if origin == "bundled" else ""
        console.print(f"[green]Created[/green] [cyan]{path}[/cyan]{suffix}")
    for path in result.overwritten_files:
        origin = result.sources_used.get(path, "local")
        suffix = " (from bundled starter)" if origin == "bundled" else ""
        console.print(f"[yellow]Overwrote[/yellow] [cyan]{path}[/cyan]{suffix}")
    for path in result.skipped_files:
        console.print(
            f"[dim]Skipped existing[/dim] [cyan]{path}[/cyan] [dim](use --force to overwrite)[/dim]"
        )

    console.print(
        Panel(
            "1. Create [cyan]data/master_profile.json[/cyan] with "
            "[bold]resume-forge import-profile resume.docx[/bold] (or fill it manually)\n"
            "2. Configure [cyan].env[/cyan] with a local model (Ollama/LM Studio) or cloud "
            "provider ([bold]gemini[/bold], [bold]openai[/bold], [bold]anthropic[/bold])\n"
            "3. Drop job descriptions (.txt or .md) into [cyan]jds/[/cyan]\n"
            "4. Run [bold]resume-forge batch[/bold]",
            title="[bold green]Next Steps[/bold green]",
            border_style="green",
        )
    )


@app.command("import-profile")
def import_profile_cmd(
    input_file: Annotated[
        Path,
        typer.Argument(
            help="Path to an existing resume file (.docx, or .pdf when pypdf is installed)."
        ),
    ],
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Destination path for the validated MasterProfile JSON file.",
        ),
    ] = DEFAULT_PROFILE_OUTPUT,
    provider: Annotated[
        str | None,
        typer.Option(
            "--provider",
            "-p",
            help=(
                "LLM provider ('local', 'gemini', 'openai', or 'anthropic'). "
                "Defaults to RESUME_FORGE_PROVIDER."
            ),
        ),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            "-m",
            help="Optional model override for the active provider.",
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Overwrite the output file if it already exists.",
        ),
    ] = False,
) -> None:
    """Import an existing .docx (or .pdf) resume into a validated master_profile.json."""
    try:
        result = import_profile(
            input_file,
            output_path=output,
            provider_name=provider,
            model=model,
            force=force,
        )
    except ProfileImportError as exc:
        console.print(f"[bold red]Import failed:[/bold red] {rich_escape(str(exc))}")
        raise typer.Exit(code=1) from exc

    console.print(
        Panel(
            f"[bold green]Saved MasterProfile[/bold green] to "
            f"[cyan]{result.output_path}[/cyan]\n"
            f"Provider: [bold]{result.provider_name}[/bold] "
            f"([dim]{result.model_name}[/dim]) · "
            f"{result.experience_count} experience, "
            f"{result.projects_count} projects, "
            f"{result.education_count} education\n"
            "Review facts for accuracy, then run "
            "[bold]resume-forge validate[/bold].",
            title="[bold green]Profile Imported[/bold green]",
            border_style="green",
        )
    )


@app.command("validate")
def validate(
    path: Annotated[
        Path,
        typer.Argument(help="Path to the master profile JSON file."),
    ] = DEFAULT_PROFILE_PATH,
) -> None:
    """Validate a master_profile.json file against the MasterProfile schema."""
    profile = _require_valid_profile(path)
    owner = (
        profile.meta.owner
        if profile.meta is not None and profile.meta.owner
        else profile.basics.name
    )
    console.print(
        f"[bold green]Valid MasterProfile[/bold green] for "
        f"[bold]{owner}[/bold] ([cyan]{path}[/cyan]) - "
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
    pdf: Annotated[
        bool,
        typer.Option(
            "--pdf",
            help="Also render an ATS-safe .pdf directly in pure Python.",
        ),
    ] = False,
    style: Annotated[
        str,
        typer.Option(
            "--style",
            help="PDF visual style ('classic' or 'modern').",
        ),
    ] = "classic",
) -> None:
    """Render a MasterProfile or TailoredResume JSON deterministically into a .docx resume."""
    try:
        resolved_style = normalize_pdf_style(style)
    except PDFExportError as exc:
        console.print(f"[bold red]Render failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    try:
        resume, source_kind = load_resume_input(input_path)
        resolved_template = resolve_template_path(template_path)
        rendered_path = render_resume(resume, resolved_template, output_path)
        pdf_result = (
            render_resume_pdf(resume, output_path.with_suffix(".pdf"), style=resolved_style)
            if pdf
            else None
        )
    except RenderError as exc:
        console.print(f"[bold red]Render failed:[/bold red] {exc}")
        if not input_path.exists() and input_path == DEFAULT_PROFILE_PATH:
            console.print(
                f"[dim]Tip: Copy {EXAMPLE_PROFILE_PATH} to {DEFAULT_PROFILE_PATH} "
                "or pass --input with an explicit file path.[/dim]"
            )
        raise typer.Exit(code=1) from exc
    except PDFExportError as exc:
        console.print(f"[bold red]PDF export failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    source_label = "MasterProfile" if source_kind == "master_profile" else "TailoredResume"
    pdf_note = ""
    if pdf_result is not None:
        page_label = "page" if pdf_result.page_count == 1 else "pages"
        pdf_note = (
            f" (PDF: [cyan]{pdf_result.output_path}[/cyan], {pdf_result.page_count} {page_label})"
        )
    console.print(
        f"[bold green]Rendered {source_label}[/bold green] for "
        f"[bold]{resume.basics.name}[/bold] -> [cyan]{rendered_path}[/cyan]{pdf_note}"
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
            help=(
                "LLM provider ('local', 'gemini', 'openai', or 'anthropic'). "
                "Defaults to RESUME_FORGE_PROVIDER."
            ),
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
    style: Annotated[
        str,
        typer.Option(
            "--style",
            help="PDF visual style ('classic' or 'modern').",
        ),
    ] = "classic",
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
    keywords_path: Annotated[
        Path | None,
        typer.Option(
            "--keywords",
            help="Optional plain-text file of extra JD keywords (one term per line).",
        ),
    ] = None,
) -> None:
    """Tailor a MasterProfile to a Job Description via a pluggable LLM and render a .docx."""
    try:
        resolved_style = normalize_pdf_style(style)
        extra_keywords = load_keywords_file(keywords_path) if keywords_path is not None else None
    except PDFExportError as exc:
        console.print(f"[bold red]Tailor failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc
    except VerificationError as exc:
        console.print(f"[bold red]Tailor failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    profile = _require_valid_profile(input_path)
    resolved_output = output_path or (DEFAULT_OUTPUT_DIR / f"{jd_path.stem}_Resume.docx")
    resolved_template = resolve_template_path(template_path)

    try:
        llm_provider = create_provider(provider_name=provider_name, model=model)
        pipeline_result = _execute_tailor_pipeline(
            profile=profile,
            jd_path=jd_path,
            llm_provider=llm_provider,
            template_path=resolved_template,
            output_path=resolved_output,
            save_json=save_json,
            pdf=pdf,
            report=report,
            strict=strict,
            pdf_style=resolved_style,
            extra_keywords=extra_keywords,
        )
    except (TailoringError, LLMProviderError, RenderError) as exc:
        console.print(f"[bold red]Tailor failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc
    except PDFExportError as exc:
        console.print(f"[bold red]PDF export failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc
    except VerificationError as exc:
        console.print(f"[bold red]Verification failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    notes: list[str] = []
    if pipeline_result.json_path is not None:
        notes.append(f"JSON: [cyan]{pipeline_result.json_path}[/cyan]")
    if pipeline_result.pdf_path is not None:
        notes.append(f"PDF: [cyan]{pipeline_result.pdf_path}[/cyan]")
    if pipeline_result.report_path is not None:
        notes.append(f"Report: [cyan]{pipeline_result.report_path}[/cyan]")

    extra = f" ({', '.join(notes)})" if notes else ""
    console.print(
        f"[bold green]Tailored resume[/bold green] for "
        f"[bold]{pipeline_result.tailored.basics.name}[/bold] using "
        f"[cyan]{pipeline_result.model_name}[/cyan] "
        f"-> [cyan]{pipeline_result.rendered_path}[/cyan]{extra}"
    )
    _print_verification_summary(pipeline_result.verification)

    if pipeline_result.verification.has_failures:
        raise typer.Exit(code=1)


@app.command("batch")
def batch(
    jd_dir: Annotated[
        Path,
        typer.Argument(help="Directory containing .txt and/or .md job descriptions."),
    ] = DEFAULT_JDS_DIR,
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
            help=(
                "LLM provider ('local', 'gemini', 'openai', or 'anthropic'). "
                "Defaults to RESUME_FORGE_PROVIDER."
            ),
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
    output_dir: Annotated[
        Path,
        typer.Option(
            "--output-dir",
            "-o",
            help="Directory for generated resumes, reports, and .cache.json.",
        ),
    ] = DEFAULT_OUTPUT_DIR,
    pdf: Annotated[
        bool,
        typer.Option(
            "--pdf",
            help="Also render an ATS-safe .pdf directly in pure Python and check page count.",
        ),
    ] = False,
    style: Annotated[
        str,
        typer.Option(
            "--style",
            help="PDF visual style ('classic' or 'modern').",
        ),
    ] = "classic",
    save_json: Annotated[
        bool,
        typer.Option(
            "--save-json",
            help="Also write the validated TailoredResume JSON alongside each .docx.",
        ),
    ] = False,
    report: Annotated[
        bool,
        typer.Option(
            "--report/--no-report",
            help="Write a Markdown quality gate report alongside each rendered resume.",
        ),
    ] = True,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Mark any JD whose PDF exceeds 1 page as FAILED and exit non-zero.",
        ),
    ] = False,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Bypass .cache.json hits and regenerate all discovered JDs.",
        ),
    ] = False,
    keywords_path: Annotated[
        Path | None,
        typer.Option(
            "--keywords",
            help="Optional plain-text file of extra JD keywords (one term per line).",
        ),
    ] = None,
) -> None:
    """Process all .txt/.md job descriptions in a directory with caching and fault isolation."""
    try:
        resolved_style = normalize_pdf_style(style)
        extra_keywords = load_keywords_file(keywords_path) if keywords_path is not None else None
    except (PDFExportError, VerificationError) as exc:
        console.print(f"[bold red]Batch failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    if not jd_dir.exists():
        console.print(f"[bold red]Batch failed:[/bold red] Directory not found: {jd_dir}")
        raise typer.Exit(code=1)
    if not jd_dir.is_dir():
        console.print(f"[bold red]Batch failed:[/bold red] Path is not a directory: {jd_dir}")
        raise typer.Exit(code=1)

    jd_files = discover_jd_files(jd_dir)
    if not jd_files:
        console.print(
            f"[bold red]Batch failed:[/bold red] No .txt or .md job description files found in "
            f"[cyan]{jd_dir}[/cyan]."
        )
        raise typer.Exit(code=1)

    validation = validate_profile_file(input_path)
    if not validation.is_valid or validation.profile is None:
        console.print(f"[bold red]Validation failed[/bold red] for [cyan]{input_path}[/cyan]:")
        for err in validation.errors:
            console.print(f"  [red]-[/red] {err}")
        raise typer.Exit(code=1)
    profile = validation.profile

    template_path = resolve_template_path(template_path)
    if not template_path.exists() or not template_path.is_file():
        console.print(
            f"[bold red]Batch failed:[/bold red] Template file not found: {template_path}"
        )
        raise typer.Exit(code=1)

    try:
        llm_provider = create_provider(provider_name=provider_name, model=model)
    except LLMProviderError as exc:
        console.print(f"[bold red]Batch failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    resolved_provider = _resolve_provider_name(llm_provider, provider_name)
    resolved_model = llm_provider.model_name
    cache_flags = CacheFlags(
        pdf=pdf,
        save_json=save_json,
        report=report,
        pdf_style=resolved_style,
    )

    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        console.print(
            f"[bold red]Batch failed:[/bold red] Could not create output directory {output_dir}: "
            f"{exc}"
        )
        raise typer.Exit(code=1) from exc

    cache_path = output_dir / CACHE_FILENAME
    manifest, cache_warning = load_cache_manifest(cache_path)
    if cache_warning:
        console.print(f"[bold yellow]Warning:[/bold yellow] {cache_warning}")

    results: list[BatchItemResult] = []
    seen_outputs: set[str] = set()

    with Progress(
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task_id = progress.add_task("Processing JDs", total=len(jd_files))

        for jd_path in jd_files:
            progress.update(task_id, description=f"Processing {jd_path.name}")
            resolved_output = output_dir / f"{jd_path.stem}_Resume.docx"
            collision_key = os.path.normcase(str(resolved_output.resolve()))

            if collision_key in seen_outputs:
                results.append(
                    BatchItemResult(
                        jd_filename=jd_path.name,
                        status="FAILED",
                        output_path=None,
                        error=(
                            f"Output path collision with another JD sharing stem '{jd_path.stem}'."
                        ),
                    )
                )
                progress.advance(task_id)
                continue
            seen_outputs.add(collision_key)

            try:
                cache_key = compute_cache_key(
                    profile_path=input_path,
                    jd_path=jd_path,
                    template_path=template_path,
                    provider=resolved_provider,
                    model=resolved_model,
                    flags=cache_flags,
                )
            except OSError as exc:
                results.append(
                    BatchItemResult(
                        jd_filename=jd_path.name,
                        status="FAILED",
                        output_path=None,
                        error=f"Could not read JD file: {exc}",
                    )
                )
                progress.advance(task_id)
                continue

            cached = lookup_cache_hit(
                manifest,
                jd_filename=jd_path.name,
                cache_key=cache_key,
                output_dir=output_dir,
                force=force,
            )
            if cached is not None:
                cached_pages = cached.pdf_page_count
                if pdf and strict and cached_pages is not None and cached_pages > 1:
                    results.append(
                        BatchItemResult(
                            jd_filename=jd_path.name,
                            status="FAILED",
                            output_path=resolved_output,
                            keyword_coverage_pct=cached.keyword_coverage_pct,
                            pdf_page_count=cached_pages,
                            pdf_strict_failed=True,
                            error=f"PDF exceeds 1 page ({cached_pages} pages) under --strict.",
                        )
                    )
                else:
                    results.append(
                        BatchItemResult(
                            jd_filename=jd_path.name,
                            status="SKIPPED",
                            output_path=resolved_output,
                            keyword_coverage_pct=cached.keyword_coverage_pct,
                            pdf_page_count=cached_pages,
                            pdf_warning=(pdf and cached_pages is not None and cached_pages > 1),
                        )
                    )
                progress.advance(task_id)
                continue

            try:
                pipeline_result = _execute_tailor_pipeline(
                    profile=profile,
                    jd_path=jd_path,
                    llm_provider=llm_provider,
                    template_path=template_path,
                    output_path=resolved_output,
                    save_json=save_json,
                    pdf=pdf,
                    report=report,
                    strict=strict,
                    pdf_style=resolved_style,
                    extra_keywords=extra_keywords,
                )
            except (
                TailoringError,
                LLMProviderError,
                RenderError,
                PDFExportError,
                VerificationError,
                OSError,
                UnicodeDecodeError,
            ) as exc:
                results.append(
                    BatchItemResult(
                        jd_filename=jd_path.name,
                        status="FAILED",
                        output_path=None,
                        error=str(exc),
                    )
                )
                progress.advance(task_id)
                continue

            coverage_pct = (
                pipeline_result.verification.keyword_coverage.coverage_percent
                if pipeline_result.verification.keyword_coverage is not None
                else None
            )
            page_count = pipeline_result.pdf_page_count

            if pipeline_result.verification.has_failures:
                strict_failed = strict and page_count is not None and page_count > 1
                results.append(
                    BatchItemResult(
                        jd_filename=jd_path.name,
                        status="FAILED",
                        output_path=pipeline_result.rendered_path,
                        keyword_coverage_pct=coverage_pct,
                        pdf_page_count=page_count,
                        pdf_strict_failed=strict_failed,
                        error=_summarize_verification_failures(pipeline_result.verification),
                    )
                )
                progress.advance(task_id)
                continue

            manifest.entries[jd_path.name] = build_cache_entry(
                jd_filename=jd_path.name,
                cache_key=cache_key,
                docx_path=pipeline_result.rendered_path,
                output_dir=output_dir,
                flags=cache_flags,
                keyword_coverage_pct=coverage_pct,
                pdf_page_count=page_count,
            )
            try:
                save_cache_manifest(manifest, cache_path)
            except OSError as exc:
                manifest.entries.pop(jd_path.name, None)
                results.append(
                    BatchItemResult(
                        jd_filename=jd_path.name,
                        status="FAILED",
                        output_path=pipeline_result.rendered_path,
                        keyword_coverage_pct=coverage_pct,
                        pdf_page_count=page_count,
                        error=f"Could not write cache manifest {cache_path}: {exc}",
                    )
                )
                progress.advance(task_id)
                continue

            results.append(
                BatchItemResult(
                    jd_filename=jd_path.name,
                    status="DONE",
                    output_path=pipeline_result.rendered_path,
                    keyword_coverage_pct=coverage_pct,
                    pdf_page_count=page_count,
                    pdf_warning=(pdf and page_count is not None and page_count > 1),
                )
            )
            progress.advance(task_id)

    _print_batch_summary(results, pdf_enabled=pdf)

    if any(item.status == "FAILED" for item in results):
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
    keywords_path: Annotated[
        Path | None,
        typer.Option(
            "--keywords",
            help="Optional plain-text file of extra JD keywords (one term per line).",
        ),
    ] = None,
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
        extra_keywords = load_keywords_file(keywords_path) if keywords_path is not None else None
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
            extra_keywords=extra_keywords,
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


_MAPPING_MODE_LABELS: dict[MappingMode, str] = {
    "heuristic": "Offline Heuristic",
    "llm": "LLM-Assisted",
    "heuristic_fallback": "Offline Heuristic (LLM fallback)",
}


def _print_import_summary(result: TemplateImportResult, *, force: bool = False) -> None:
    """Print a concise Rich summary for `resume-forge import-template`."""
    table = Table(title="Template Import Summary", show_header=True, header_style="bold")
    table.add_column("Field", style="bold")
    table.add_column("Value")

    table.add_row("Sample", str(result.sample_path))
    table.add_row(
        "Output",
        str(result.output_path) if result.wrote_output else "[yellow]Not written[/yellow]",
    )
    table.add_row("Mapping Mode", _MAPPING_MODE_LABELS[result.mapping_mode])
    table.add_row(
        "Detected Sections",
        ", ".join(result.detected_sections) if result.detected_sections else "None",
    )
    table.add_row(
        "Mapped Tags",
        ", ".join(result.mapped_tags) if result.mapped_tags else "None",
    )
    if result.skipped_sections:
        table.add_row("Skipped Sections", ", ".join(result.skipped_sections))
    table.add_row(
        "Self-Check",
        "[bold green]PASS[/bold green] (example + minimal profile, 0 unrendered markers)"
        if result.self_check_passed
        else "[bold red]FAIL[/bold red]",
    )
    console.print(table)

    if result.ats_warnings:
        warning_lines = [
            f"- {rich_escape(f'[{item.code}] ({item.location}) {item.message}')}"
            for item in result.ats_warnings
        ]
        if result.wrote_output and force:
            warning_lines.append(
                "\nWritten with --force despite ATS layout warnings. "
                "Review reading order carefully."
            )
            title = "ATS-Safety Warnings (Written with --force)"
        else:
            warning_lines.append(
                "\nNothing was written. Re-run with --force to write despite ATS layout warnings."
            )
            title = "ATS-Safety Warnings (Output Blocked)"
        console.print(
            Panel(
                "\n".join(warning_lines),
                title=title,
                border_style="yellow",
            )
        )

    if result.warnings:
        console.print(
            Panel(
                "\n".join(f"- {rich_escape(note)}" for note in result.warnings),
                title="Notes & Warnings",
                border_style="cyan",
            )
        )

    if result.wrote_output:
        console.print(f"[bold green]Template ready:[/bold green] [cyan]{result.output_path}[/cyan]")
        console.print(f"[dim]Test it with:[/dim] [bold]{result.test_command}[/bold]")
        if result.output_path.parts and result.output_path.parts[0] == "templates":
            console.print(
                "[dim]Note: `templates/*.docx` is tracked in Git - inspect imported templates "
                "or write to `output/` before committing if your sample had personal content.[/dim]"
            )


@app.command("import-template")
def import_template_cmd(
    sample_docx: Annotated[
        Path,
        typer.Argument(help="Path to a sample resume .docx file to convert into a template."),
    ],
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Destination template path (default: templates/<sample_stem>.docx).",
        ),
    ] = None,
    provider: Annotated[
        str | None,
        typer.Option(
            "--provider",
            "-p",
            help=(
                "Optional LLM provider ('local', 'gemini', 'openai', or 'anthropic') "
                "to assist section mapping. Default: offline heuristic mode (zero LLM calls)."
            ),
        ),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            "-m",
            help="Optional model override when --provider is set.",
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Allow overwriting an existing output file or writing despite ATS warnings.",
        ),
    ] = False,
) -> None:
    """Convert a sample .docx resume into a reusable, ATS-validated docxtpl template."""
    try:
        result = import_template(
            sample_docx,
            output_path=output,
            provider=provider,
            model=model,
            force=force,
        )
    except TemplateATSBlockedError as exc:
        _print_import_summary(exc.result, force=False)
        raise typer.Exit(code=1) from exc
    except TemplateImportError as exc:
        console.print(f"[bold red]Import failed:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    _print_import_summary(result, force=force)
