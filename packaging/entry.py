"""Minimal PyInstaller entry point targeting the resume-forge CLI."""

import contextlib
import sys

from resume_forge.cli import app


def _configure_stdio_utf8() -> None:
    """Reconfigure stdout/stderr to UTF-8 with replacement to avoid cp1252 crashes on Windows."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            with contextlib.suppress(OSError, ValueError):
                reconfigure(encoding="utf-8", errors="replace")


if __name__ == "__main__":
    _configure_stdio_utf8()
    app()
