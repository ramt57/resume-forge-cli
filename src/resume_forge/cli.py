"""Typer + Rich command-line interface for resume-forge."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel

from resume_forge.llm import LLMProviderError, create_provider
from resume_forge.renderer import RenderError, load_resume_input, render_resume
from resume_forge.schema import MasterProfile
from resume_forge.tailor import TailoringError, load_job_description, tailor_resume
from resume_forge.validator import ValidationResult, validate_profile_file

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

    json_note = ""
    if save_json:
        json_path = resolved_output.with_suffix(".json")
        json_path.write_text(tailored.model_dump_json(indent=2), encoding="utf-8")
        json_note = f" (JSON saved to [cyan]{json_path}[/cyan])"

    console.print(
        f"[bold green]Tailored resume[/bold green] for "
        f"[bold]{tailored.basics.name}[/bold] using [cyan]{llm_provider.model_name}[/cyan] "
        f"→ [cyan]{rendered_path}[/cyan]{json_note}"
    )
