"""Deterministic SHA-256 content-addressed caching for batch resume generation."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from resume_forge.verifier import report_path_for

CACHE_SCHEMA_VERSION = 1
CACHE_FILENAME = ".cache.json"
_HASH_CHUNK_SIZE = 65536


@dataclass(frozen=True)
class CacheFlags:
    """Output-format flags that participate in cache-key derivation."""

    pdf: bool = False
    save_json: bool = False
    report: bool = True
    pdf_style: str = "classic"


@dataclass(frozen=True)
class CacheEntry:
    """Cached metadata for a single completed, passing JD build."""

    jd_filename: str
    cache_key: str
    output_path: str
    expected_outputs: list[str]
    keyword_coverage_pct: float | None = None
    pdf_page_count: int | None = None


@dataclass
class CacheManifest:
    """Top-level cache manifest stored at `<output_dir>/.cache.json`."""

    version: int = CACHE_SCHEMA_VERSION
    entries: dict[str, CacheEntry] = field(default_factory=dict)


def sha256_file(path: Path) -> str:
    """Compute the lowercase hexadecimal SHA-256 digest of a file's raw bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_HASH_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_cache_path(path: Path, output_dir: Path) -> str:
    """Store paths relative to `output_dir` when inside it, else canonical resolved strings."""
    resolved_dir = output_dir.resolve()
    resolved_path = path.resolve()
    try:
        return resolved_path.relative_to(resolved_dir).as_posix()
    except ValueError:
        return str(resolved_path)


def resolve_cached_path(stored_path: str, output_dir: Path) -> Path:
    """Resolve a stored cache path back to a filesystem path relative to `output_dir`."""
    candidate = Path(stored_path)
    if candidate.is_absolute():
        return candidate
    return output_dir / candidate


def compute_cache_key(
    *,
    profile_path: Path,
    jd_path: Path,
    template_path: Path,
    provider: str,
    model: str,
    flags: CacheFlags,
) -> str:
    """Compute a deterministic SHA-256 cache key for a single JD build."""
    flag_payload: dict[str, Any] = {
        "pdf": bool(flags.pdf),
        "save_json": bool(flags.save_json),
        "report": bool(flags.report),
    }
    if flags.pdf:
        flag_payload["pdf_style"] = flags.pdf_style.strip().lower()

    payload: dict[str, Any] = {
        "cache_schema_version": CACHE_SCHEMA_VERSION,
        "profile_sha256": sha256_file(profile_path),
        "jd_sha256": sha256_file(jd_path),
        "template_sha256": sha256_file(template_path),
        "provider": provider.strip().lower(),
        "model": model.strip(),
        "flags": flag_payload,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def expected_output_paths(docx_path: Path, flags: CacheFlags) -> list[Path]:
    """Return every artifact path expected on disk for `docx_path` and `flags`."""
    paths = [docx_path]
    if flags.save_json:
        paths.append(docx_path.with_suffix(".json"))
    if flags.pdf:
        paths.append(docx_path.with_suffix(".pdf"))
    if flags.report:
        paths.append(report_path_for(docx_path))
    return paths


def expected_outputs_for(
    docx_path: Path,
    flags: CacheFlags,
    output_dir: Path | None = None,
) -> list[str]:
    """Return normalized expected output path strings for cache storage."""
    base_dir = output_dir if output_dir is not None else docx_path.parent
    return [
        normalize_cache_path(path, base_dir) for path in expected_output_paths(docx_path, flags)
    ]


def build_cache_entry(
    *,
    jd_filename: str,
    cache_key: str,
    docx_path: Path,
    output_dir: Path,
    flags: CacheFlags,
    keyword_coverage_pct: float | None,
    pdf_page_count: int | None,
) -> CacheEntry:
    """Create a normalized CacheEntry for a passing JD run."""
    return CacheEntry(
        jd_filename=jd_filename,
        cache_key=cache_key,
        output_path=normalize_cache_path(docx_path, output_dir),
        expected_outputs=expected_outputs_for(docx_path, flags, output_dir=output_dir),
        keyword_coverage_pct=keyword_coverage_pct,
        pdf_page_count=pdf_page_count,
    )


def _is_non_bool_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_valid_coverage(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return 0.0 <= float(value) <= 100.0


def _is_valid_page_count(value: Any) -> bool:
    if value is None:
        return True
    return _is_non_bool_int(value) and value >= 1


def _parse_entry(key: str, raw: Any) -> CacheEntry | None:
    if not isinstance(raw, dict):
        return None

    jd_filename = raw.get("jd_filename")
    cache_key = raw.get("cache_key")
    output_path = raw.get("output_path")
    expected_outputs = raw.get("expected_outputs")
    keyword_coverage_pct = raw.get("keyword_coverage_pct")
    pdf_page_count = raw.get("pdf_page_count")

    if not isinstance(jd_filename, str) or not jd_filename or jd_filename != key:
        return None
    if (
        not isinstance(cache_key, str)
        or len(cache_key) != 64
        or not all(ch in "0123456789abcdef" for ch in cache_key)
    ):
        return None
    if not isinstance(output_path, str) or not output_path:
        return None
    if (
        not isinstance(expected_outputs, list)
        or not expected_outputs
        or not all(isinstance(item, str) and item for item in expected_outputs)
    ):
        return None
    if not _is_valid_coverage(keyword_coverage_pct):
        return None
    if not _is_valid_page_count(pdf_page_count):
        return None

    return CacheEntry(
        jd_filename=jd_filename,
        cache_key=cache_key,
        output_path=output_path,
        expected_outputs=list(expected_outputs),
        keyword_coverage_pct=float(keyword_coverage_pct)
        if keyword_coverage_pct is not None
        else None,
        pdf_page_count=pdf_page_count,
    )


def load_cache_manifest(cache_path: Path) -> tuple[CacheManifest, str | None]:
    """Load and validate a cache manifest; recover gracefully on corrupt/invalid files."""
    if not cache_path.exists():
        return CacheManifest(), None

    try:
        raw_text = cache_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return CacheManifest(), f"Could not read cache file {cache_path}: {exc}. Rebuilding cache."

    if not raw_text.strip():
        return CacheManifest(), f"Cache file {cache_path} is empty. Rebuilding cache."

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return (
            CacheManifest(),
            f"Cache file {cache_path} is malformed JSON ({exc.msg}). Rebuilding cache.",
        )

    if not isinstance(payload, dict):
        return CacheManifest(), f"Cache file {cache_path} has unexpected format. Rebuilding cache."

    version = payload.get("version")
    if not _is_non_bool_int(version) or version != CACHE_SCHEMA_VERSION:
        return (
            CacheManifest(),
            f"Cache file {cache_path} has unsupported version {version!r}. Rebuilding cache.",
        )

    raw_entries = payload.get("entries")
    if not isinstance(raw_entries, dict):
        return CacheManifest(), f"Cache file {cache_path} has invalid entries. Rebuilding cache."

    entries: dict[str, CacheEntry] = {}
    for key, raw_entry in raw_entries.items():
        if not isinstance(key, str) or not key:
            return (
                CacheManifest(),
                f"Cache file {cache_path} contains an invalid entry key. Rebuilding cache.",
            )
        parsed = _parse_entry(key, raw_entry)
        if parsed is None:
            return (
                CacheManifest(),
                f"Cache file {cache_path} contains an invalid entry for '{key}'. Rebuilding cache.",
            )
        entries[key] = parsed

    return CacheManifest(version=CACHE_SCHEMA_VERSION, entries=entries), None


def save_cache_manifest(manifest: CacheManifest, cache_path: Path) -> None:
    """Persist `manifest` atomically via a temporary sibling file and `os.replace`."""
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(
        {
            "version": manifest.version,
            "entries": {key: asdict(entry) for key, entry in sorted(manifest.entries.items())},
        },
        indent=2,
    )

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=cache_path.parent,
            prefix=".cache-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, cache_path)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def lookup_cache_hit(
    manifest: CacheManifest,
    *,
    jd_filename: str,
    cache_key: str,
    output_dir: Path,
    force: bool = False,
) -> CacheEntry | None:
    """Return the cached entry only if key matches and every expected output exists."""
    if force:
        return None
    entry = manifest.entries.get(jd_filename)
    if entry is None or entry.cache_key != cache_key:
        return None
    if not all(resolve_cached_path(path, output_dir).is_file() for path in entry.expected_outputs):
        return None
    return entry
