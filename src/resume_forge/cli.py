"""Typer + Rich command-line interface for resume-forge."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel

from resume_forge.validator import validate_profile_file

DEFAULT_PROFILE_PATH = Path("data/master_profile.json")
EXAMPLE_PROFILE_PATH = Path("data/master_profile.example.json")

app = typer.Typer(
    name="resume-forge",
    help="Local-first CLI for validating master career profiles and forging ATS-safe resumes.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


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

    profile = result.profile
    console.print(
        f"[bold green]Valid MasterProfile[/bold green] for "
        f"[bold]{profile.meta.owner}[/bold] ([cyan]{path}[/cyan]) — "
        f"{len(profile.experience_pool)} experience, "
        f"{len(profile.projects_pool)} projects, "
        f"{len(profile.education)} education entries."
    )
