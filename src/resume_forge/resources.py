"""Frozen-aware bundled asset and template resolution helpers."""

from __future__ import annotations

import sys
from importlib import resources as importlib_resources
from pathlib import Path

BUNDLED_ASSET_PATHS: tuple[Path, ...] = (
    Path("templates/ats_classic.docx"),
    Path("templates/ats_modern.docx"),
    Path("data/master_profile.example.json"),
    Path(".env.example"),
)

BUNDLED_TEMPLATE_PATHS: frozenset[Path] = frozenset(
    {
        Path("templates/ats_classic.docx"),
        Path("templates/ats_modern.docx"),
    }
)

_REPO_ROOT = Path(__file__).resolve().parents[2]


def is_frozen() -> bool:
    """Return True when running inside a PyInstaller frozen executable."""
    return bool(getattr(sys, "frozen", False)) and hasattr(sys, "_MEIPASS")


def bundle_root() -> Path | None:
    """Return the PyInstaller extraction directory when frozen, else None."""
    if not is_frozen():
        return None
    return Path(sys._MEIPASS)  # type: ignore[attr-defined]


def _normalized_relative_key(path: Path) -> Path | None:
    """Return a clean relative POSIX-style Path if `path` is relative, else None."""
    if path.is_absolute():
        return None
    return Path(*path.parts)


def resolve_asset(relative_path: str | Path, *, cwd: Path | None = None) -> Path:
    """Resolve a bundled read-only starter asset with CWD-first precedence.

    Search order:
    1. Current working directory (`cwd / relative_path`)
    2. PyInstaller bundle directory (`sys._MEIPASS / relative_path`) when frozen
    3. Repository root (`<repo> / relative_path`) in editable/source checkouts
    4. Packaged starter resources (`resume_forge.starter/<filename>`)
    """
    rel = Path(relative_path)
    base_dir = cwd if cwd is not None else Path.cwd()
    searched: list[str] = []

    cwd_candidate = rel if rel.is_absolute() else base_dir / rel
    searched.append(str(cwd_candidate))
    if cwd_candidate.is_file():
        return cwd_candidate

    meipass = bundle_root()
    if meipass is not None:
        frozen_candidate = meipass / rel
        searched.append(str(frozen_candidate))
        if frozen_candidate.is_file():
            return frozen_candidate
        # Also support flat starter filename if placed at bundle root.
        flat_candidate = meipass / rel.name
        if flat_candidate != frozen_candidate:
            searched.append(str(flat_candidate))
            if flat_candidate.is_file():
                return flat_candidate
    else:
        repo_candidate = _REPO_ROOT / rel
        searched.append(str(repo_candidate))
        if repo_candidate.is_file():
            return repo_candidate

        try:
            starter_entry = importlib_resources.files("resume_forge.starter").joinpath(rel.name)
            searched.append(f"resume_forge.starter/{rel.name}")
            if starter_entry.is_file():
                return Path(str(starter_entry))
        except (ModuleNotFoundError, FileNotFoundError, TypeError):
            pass

    raise FileNotFoundError(
        f"Bundled asset '{rel}' not found. Searched: {', '.join(searched)}"
    )


def resolve_template_path(template_path: Path, *, cwd: Path | None = None) -> Path:
    """Resolve a template path with CWD-first precedence and bundled default fallback.

    - If `template_path` exists locally (absolute or relative to CWD), return it unchanged.
    - If `template_path` matches a known bundled default template (`templates/ats_classic.docx`
      or `templates/ats_modern.docx`), fall back to `resolve_asset()`.
    - Otherwise return `template_path` unchanged so callers report missing custom paths clearly.
    """
    base_dir = cwd if cwd is not None else Path.cwd()
    local_candidate = template_path if template_path.is_absolute() else base_dir / template_path
    if local_candidate.is_file():
        return template_path if template_path.is_absolute() or cwd is None else local_candidate

    rel_key = _normalized_relative_key(template_path)
    if rel_key in BUNDLED_TEMPLATE_PATHS:
        try:
            return resolve_asset(rel_key, cwd=base_dir)
        except FileNotFoundError:
            return template_path

    return template_path


def read_starter_bytes(
    local_src: Path,
    bundled_name: str,
    *,
    cwd: Path | None = None,
    prefer_local: bool = True,
) -> tuple[bytes, str]:
    """Read starter file bytes for `init` with optional CWD-first precedence.

    When `prefer_local=False`, skips `cwd / local_src` and resolves exclusively from
    bundled sources (PyInstaller `_MEIPASS`, `resume_forge.starter`, or `_REPO_ROOT`
    in non-frozen source checkouts).

    Returns `(content_bytes, origin)` where `origin` is `"local"` or `"bundled"`.
    """
    base_dir = cwd if cwd is not None else Path.cwd()
    if prefer_local:
        local_candidate = local_src if local_src.is_absolute() else base_dir / local_src
        if local_candidate.is_file():
            return local_candidate.read_bytes(), "local"

    meipass = bundle_root()
    if meipass is not None:
        for rel in (local_src, Path(bundled_name)):
            candidate = meipass / rel
            if candidate.is_file():
                return candidate.read_bytes(), "bundled"

    try:
        bundled = importlib_resources.files("resume_forge.starter").joinpath(bundled_name)
        if bundled.is_file():
            return bundled.read_bytes(), "bundled"
    except (ModuleNotFoundError, FileNotFoundError, TypeError):
        pass

    repo_candidate = _REPO_ROOT / local_src
    if meipass is None and repo_candidate.is_file():
        return repo_candidate.read_bytes(), "bundled"

    raise FileNotFoundError(
        f"Starter file not found locally ({local_src}) or in bundled package ({bundled_name})."
    )
