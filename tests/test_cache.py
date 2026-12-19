"""Unit tests for deterministic SHA-256 caching in `resume_forge.cache`."""

from __future__ import annotations

import json
from pathlib import Path

from resume_forge.cache import (
    CACHE_SCHEMA_VERSION,
    CacheFlags,
    CacheManifest,
    build_cache_entry,
    compute_cache_key,
    expected_outputs_for,
    load_cache_manifest,
    lookup_cache_hit,
    normalize_cache_path,
    resolve_cached_path,
    save_cache_manifest,
)


def _seed_inputs(tmp_path: Path) -> tuple[Path, Path, Path]:
    profile = tmp_path / "profile.json"
    jd = tmp_path / "acme.sr.android.txt"
    template = tmp_path / "ats_classic.docx"
    profile.write_text('{"name": "Alex"}', encoding="utf-8")
    jd.write_text("Seeking Kotlin & Android engineer.", encoding="utf-8")
    template.write_bytes(b"PK\x03\x04template-bytes-v1")
    return profile, jd, template


def test_compute_cache_key_deterministic_and_normalizes_provider_model(tmp_path: Path) -> None:
    profile, jd, template = _seed_inputs(tmp_path)
    flags = CacheFlags(pdf=True, save_json=False, report=True)

    key_a = compute_cache_key(
        profile_path=profile,
        jd_path=jd,
        template_path=template,
        provider="LOCAL",
        model="qwen2.5:14b",
        flags=flags,
    )
    key_b = compute_cache_key(
        profile_path=profile,
        jd_path=jd,
        template_path=template,
        provider="  local  ",
        model="  qwen2.5:14b  ",
        flags=flags,
    )

    assert len(key_a) == 64
    assert key_a == key_b


def test_compute_cache_key_sensitive_to_every_input_and_flag(tmp_path: Path) -> None:
    profile, jd, template = _seed_inputs(tmp_path)
    base_flags = CacheFlags(pdf=False, save_json=False, report=True)
    base_key = compute_cache_key(
        profile_path=profile,
        jd_path=jd,
        template_path=template,
        provider="local",
        model="model-a",
        flags=base_flags,
    )

    # Profile bytes change
    profile.write_text('{"name": "Alex Rivera"}', encoding="utf-8")
    assert (
        compute_cache_key(
            profile_path=profile,
            jd_path=jd,
            template_path=template,
            provider="local",
            model="model-a",
            flags=base_flags,
        )
        != base_key
    )
    profile.write_text('{"name": "Alex"}', encoding="utf-8")

    # JD bytes change
    jd.write_text("Seeking Python engineer.", encoding="utf-8")
    assert (
        compute_cache_key(
            profile_path=profile,
            jd_path=jd,
            template_path=template,
            provider="local",
            model="model-a",
            flags=base_flags,
        )
        != base_key
    )
    jd.write_text("Seeking Kotlin & Android engineer.", encoding="utf-8")

    # Template bytes change
    template.write_bytes(b"PK\x03\x04template-bytes-v2")
    assert (
        compute_cache_key(
            profile_path=profile,
            jd_path=jd,
            template_path=template,
            provider="local",
            model="model-a",
            flags=base_flags,
        )
        != base_key
    )
    template.write_bytes(b"PK\x03\x04template-bytes-v1")

    # Provider change
    assert (
        compute_cache_key(
            profile_path=profile,
            jd_path=jd,
            template_path=template,
            provider="gemini",
            model="model-a",
            flags=base_flags,
        )
        != base_key
    )

    # Model change
    assert (
        compute_cache_key(
            profile_path=profile,
            jd_path=jd,
            template_path=template,
            provider="local",
            model="model-b",
            flags=base_flags,
        )
        != base_key
    )

    # Flag changes
    for alt_flags in (
        CacheFlags(pdf=True, save_json=False, report=True),
        CacheFlags(pdf=False, save_json=True, report=True),
        CacheFlags(pdf=False, save_json=False, report=False),
    ):
        assert (
            compute_cache_key(
                profile_path=profile,
                jd_path=jd,
                template_path=template,
                provider="local",
                model="model-a",
                flags=alt_flags,
            )
            != base_key
        )


def test_expected_outputs_for_handles_multi_dot_stems_and_normalizes(tmp_path: Path) -> None:
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    docx = out_dir / "acme.sr.android.v2_Resume.docx"

    outputs = expected_outputs_for(
        docx,
        CacheFlags(pdf=True, save_json=True, report=True),
        output_dir=out_dir,
    )
    assert outputs == [
        "acme.sr.android.v2_Resume.docx",
        "acme.sr.android.v2_Resume.json",
        "acme.sr.android.v2_Resume.pdf",
        "acme.sr.android.v2_Resume_report.md",
    ]

    # Output path outside output_dir falls back to canonical resolved absolute string
    external = tmp_path / "elsewhere" / "custom.docx"
    assert normalize_cache_path(external, out_dir) == str(external.resolve())
    assert resolve_cached_path("acme.sr.android.v2_Resume.docx", out_dir) == docx


def test_cache_manifest_roundtrip_and_hit_miss_rules(tmp_path: Path) -> None:
    profile, jd, template = _seed_inputs(tmp_path)
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    cache_path = out_dir / ".cache.json"
    docx = out_dir / "acme.sr.android_Resume.docx"
    pdf = out_dir / "acme.sr.android_Resume.pdf"
    report = out_dir / "acme.sr.android_Resume_report.md"
    docx.write_bytes(b"docx")
    pdf.write_bytes(b"pdf")
    report.write_text("# report", encoding="utf-8")

    flags = CacheFlags(pdf=True, save_json=False, report=True)
    key = compute_cache_key(
        profile_path=profile,
        jd_path=jd,
        template_path=template,
        provider="local",
        model="qwen2.5:14b",
        flags=flags,
    )
    entry = build_cache_entry(
        jd_filename=jd.name,
        cache_key=key,
        docx_path=docx,
        output_dir=out_dir,
        flags=flags,
        keyword_coverage_pct=87.5,
        pdf_page_count=1,
    )

    manifest = CacheManifest()
    manifest.entries[jd.name] = entry
    save_cache_manifest(manifest, cache_path)

    loaded, warning = load_cache_manifest(cache_path)
    assert warning is None
    assert loaded.version == CACHE_SCHEMA_VERSION
    assert loaded.entries[jd.name] == entry

    # Hit when key matches and all expected files exist
    assert lookup_cache_hit(loaded, jd_filename=jd.name, cache_key=key, output_dir=out_dir) == entry
    # Force bypasses cache
    assert (
        lookup_cache_hit(loaded, jd_filename=jd.name, cache_key=key, output_dir=out_dir, force=True)
        is None
    )
    # Different key misses
    assert (
        lookup_cache_hit(loaded, jd_filename=jd.name, cache_key="0" * 64, output_dir=out_dir)
        is None
    )
    # Deleting any expected output triggers miss
    pdf.unlink()
    assert lookup_cache_hit(loaded, jd_filename=jd.name, cache_key=key, output_dir=out_dir) is None


def test_load_cache_manifest_recovers_from_missing_and_corrupt_files(tmp_path: Path) -> None:
    missing = tmp_path / ".cache.json"
    manifest, warning = load_cache_manifest(missing)
    assert manifest.entries == {}
    assert warning is None

    bad_payloads = [
        "",
        "{not json",
        "[]",
        json.dumps({"version": 999, "entries": {}}),
        json.dumps({"version": True, "entries": {}}),
        json.dumps({"version": 1, "entries": []}),
        json.dumps(
            {
                "version": 1,
                "entries": {
                    "role.txt": {
                        "jd_filename": "role.txt",
                        "cache_key": "short",
                        "output_path": "role_Resume.docx",
                        "expected_outputs": ["role_Resume.docx"],
                    }
                },
            }
        ),
        json.dumps(
            {
                "version": 1,
                "entries": {
                    "role.txt": {
                        "jd_filename": "role.txt",
                        "cache_key": "a" * 64,
                        "output_path": "role_Resume.docx",
                        "expected_outputs": ["role_Resume.docx"],
                        "pdf_page_count": 0,
                    }
                },
            }
        ),
    ]
    for content in bad_payloads:
        missing.write_text(content, encoding="utf-8")
        recovered, warn = load_cache_manifest(missing)
        assert recovered.version == CACHE_SCHEMA_VERSION
        assert recovered.entries == {}
        assert warn is not None


def test_compute_cache_key_pdf_style_only_applies_when_pdf_enabled(tmp_path: Path) -> None:
    profile, jd, template = _seed_inputs(tmp_path)

    # When pdf=False, pdf_style does not affect cache key.
    no_pdf_classic = compute_cache_key(
        profile_path=profile,
        jd_path=jd,
        template_path=template,
        provider="local",
        model="model-a",
        flags=CacheFlags(pdf=False, save_json=False, report=True, pdf_style="classic"),
    )
    no_pdf_modern = compute_cache_key(
        profile_path=profile,
        jd_path=jd,
        template_path=template,
        provider="local",
        model="model-a",
        flags=CacheFlags(pdf=False, save_json=False, report=True, pdf_style="modern"),
    )
    assert no_pdf_classic == no_pdf_modern

    # When pdf=True, pdf_style differentiates keys and normalizes case/whitespace.
    pdf_classic = compute_cache_key(
        profile_path=profile,
        jd_path=jd,
        template_path=template,
        provider="local",
        model="model-a",
        flags=CacheFlags(pdf=True, save_json=False, report=True, pdf_style="classic"),
    )
    pdf_modern = compute_cache_key(
        profile_path=profile,
        jd_path=jd,
        template_path=template,
        provider="local",
        model="model-a",
        flags=CacheFlags(pdf=True, save_json=False, report=True, pdf_style="modern"),
    )
    pdf_modern_padded = compute_cache_key(
        profile_path=profile,
        jd_path=jd,
        template_path=template,
        provider="local",
        model="model-a",
        flags=CacheFlags(pdf=True, save_json=False, report=True, pdf_style="  MODERN  "),
    )
    assert pdf_classic != pdf_modern
    assert pdf_modern == pdf_modern_padded
