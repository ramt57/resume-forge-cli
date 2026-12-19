# Research: Add `import-profile` Command, Multi-Provider Support & README v0.2.0

## Decision 1: Dedicated `profile_importer.py` Module

- **Decision**: Place deterministic resume text extraction, prompt construction, and `MasterProfile` import orchestration in a new module `src/resume_forge/profile_importer.py`, keeping `src/resume_forge/cli.py` thin (argument parsing, overwrite guard, Rich output, exit codes).
- **Rationale**: Mirrors existing separation of concerns (`tailor.py`, `template_importer.py`, `renderer.py`, `verifier.py`), makes unit testing straightforward without invoking Typer for every extraction edge case, and keeps `cli.py` focused on terminal UX.
- **Alternatives considered**:
  - Inline all extraction and prompting logic inside `cli.py` — rejected because `cli.py` is already ~1,350 lines and harder to test in isolation.
  - Reuse `template_importer.py` — rejected because `template_importer.py` is focused on XML/style-preserving Jinja2 template synthesis, not plain-text profile extraction.

## Decision 2: Deterministic `.docx` and `.pdf` Plain-Text Extraction

- **Decision**:
  - For `.docx`: read via `python-docx` (`Document`), extracting non-empty text from headers/footers, body paragraphs, and table cells in deterministic order (deduplicating repeated header/footer text across sections if identical).
  - For `.pdf`: guard `import pypdf` at runtime (even though `pyproject.toml` declares `pypdf>=5.0.0`) and extract page text via `PdfReader(path).pages`; if `ImportError` occurs, raise a dedicated error with a clear hint to pass a `.docx` file instead.
  - Reject missing files, directories, unsupported extensions, and empty/whitespace-only extracted text before calling any LLM.
- **Rationale**: Covers real-world `.docx` resumes that place contact details in headers or layout tables, honors the runtime graceful-fallback requirement if `pypdf` is unavailable, and avoids sending empty or binary payloads to LLM providers.
- **Alternatives considered**:
  - Extract only `doc.paragraphs` — rejected because resumes frequently store contact info or skills inside headers or single-row tables.
  - Remove `pypdf` from `pyproject.toml` — rejected because existing `pdf.py` tests and PDF features already depend on it; a runtime guard preserves compatibility with zero regression risk.

## Decision 3: Relaxed Optional Schema Fields in `MasterProfile` and `TailoredBasics`

- **Decision**:
  - Make `MasterProfile.meta` optional (`ProfileMeta | None = None`).
  - Make fields inside `ProfileMeta` optional (with `None` or empty-collection defaults) while preserving strict type checks when values are present.
  - Make contact fields in both `Basics` and `TailoredBasics` that are commonly omitted from raw resumes optional: `email: EmailStr | None = None`, `phone: NonEmptyStr | None = None`, `linkedin: AnyHttpUrl | None = None`, `github: AnyHttpUrl | None = None`, `location: NonEmptyStr | None = None`, `languages_spoken: list[StrictStr] = Field(default_factory=list)`, `target_titles: list[StrictStr] = Field(default_factory=list)`.
  - Keep `name: NonEmptyStr` required in both `Basics` and `TailoredBasics`, and keep format validators (`EmailStr`, `AnyHttpUrl`, `NonEmptyStr`) active whenever a non-null value is supplied.
  - Update downstream call sites that assume non-null `profile.meta` or `resume.basics.*`:
    - `src/resume_forge/cli.py` (`validate` summary: fall back to `profile.basics.name` when `profile.meta` or `profile.meta.owner` is absent).
    - `src/resume_forge/tailor.py` (`build_tailoring_prompt`: handle `profile.meta is None` or `profile.meta.tailoring_rules is None` cleanly).
    - `src/resume_forge/pdf.py` (skip `None`/empty contact fields when formatting header contact/links lines).
- **Rationale**: Satisfies Clarifications Q1 (Option C) and Q4 (Option A) while honoring Constitution Principle III (Anti-Hallucination & Factual Integrity) — omitted facts stay `null`/empty instead of fabricated placeholders, and `import-profile → validate → tailor → render` remains seamless end-to-end.
- **Alternatives considered**:
  - Keep `MasterProfile` strict and fabricate placeholders — rejected (violates Anti-Hallucination principle and explicitly rejected in Clarification Q1).
  - Relax only `MasterProfile` without `TailoredBasics` — rejected (causes downstream `tailor`/`render` failures; explicitly rejected in Clarification Q4).

## Decision 4: Native `openai` and `anthropic` Providers + Provider-Agnostic Factory

- **Decision**:
  - Add `src/resume_forge/llm/openai_provider.py` (`OpenAIProvider`, reusing the already-installed `openai` SDK, supporting `OPENAI_API_KEY`, `OPENAI_MODEL` defaulting to `gpt-4o-mini`, and optional `OPENAI_BASE_URL` for OpenAI-compatible cloud gateways).
  - Add `src/resume_forge/llm/anthropic_provider.py` (`AnthropicProvider`, using the `anthropic` SDK added to `[project].dependencies` in `pyproject.toml`, supporting `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` defaulting to `claude-sonnet-4-20250514`, sanitized error messages that never leak API keys).
  - Extend `SUPPORTED_PROVIDERS` in `src/resume_forge/llm/factory.py` to `("local", "gemini", "openai", "anthropic")`.
  - Keep existing `LocalOpenAIProvider` and `GeminiProvider` intact and backward-compatible.
  - Ensure all four providers sanitize API keys out of error strings and pass raw model output through `validate_json_response(raw_text, response_model)` so code-fence stripping and Pydantic validation stay unified.
- **Rationale**: Satisfies Clarifications Q2 (Option C) and Q3 (Option B) while minimizing duplicated validation logic and keeping local-first operation intact.
- **Alternatives considered**:
  - Keep only `local` and `gemini` — rejected in Clarification Q2.
  - Add `anthropic` as an optional extra or raw `urllib` — rejected in Clarification Q3.

## Decision 5: Schema Compatibility for Structured Output Across Providers

- **Decision**:
  - `OpenAIProvider`: request `response_format={"type": "json_object"}` (or `json_schema` with fallback to `json_object` on HTTP 400), because `MasterProfile` uses `extra="allow"` and open `dict[str, ...]` fields (`summary_pool`, `skills_pool`) which OpenAI's strict JSON schema mode rejects.
  - `LocalOpenAIProvider`: already falls back from `json_schema` (`strict: True`) to `{"type": "json_object"}` on HTTP 400, so it works seamlessly with `MasterProfile`.
  - `GeminiProvider`: continues to pass `response_mime_type="application/json"` and `response_json_schema=response_model.model_json_schema()`.
  - `AnthropicProvider`: uses `client.messages.create(...)` with JSON-only instructions embedded in the system/user prompt (plus schema JSON) and validates the extracted text blocks through `validate_json_response(...)`.
- **Rationale**: Avoids vendor-specific schema rejection errors (especially OpenAI strict-mode errors on dynamic dict keys like `skills_pool` and `extra="allow"` models) while still validating 100% of responses strictly against `MasterProfile` via Pydantic before writing to disk.
- **Alternatives considered**:
  - Force `strict: true` everywhere — rejected because OpenAI rejects schemas with `additionalProperties: true` and dynamic dictionaries.

## Decision 6: Overwrite Protection, Atomic-Like Save & Rich Summary

- **Decision**: Check `output_path.exists() and not force` immediately after CLI argument validation and *before* reading/extracting or invoking the LLM. Only create parent directories (`output_path.parent.mkdir(parents=True, exist_ok=True)`) and write UTF-8 pretty-printed JSON (`indent=2`, trailing newline) *after* `MasterProfile` validation succeeds. Print a Rich confirmation panel/summary containing the resolved output path, provider/model used, and an explicit reminder to review the extracted fields and run `resume-forge validate`.
- **Rationale**: Prevents accidental overwrites, wasted LLM calls, empty directories on failed runs, and partial/invalid files on disk.
- **Alternatives considered**:
  - Write first and validate after — rejected (violates FR-007 and risks corrupting existing profiles).

## Decision 7: README.md & `.env.example` Updates for v0.2.0

- **Decision**:
  - Keep `README.md` under 140 lines (target ~115–130 lines), keep all 5 collapsible `<details>` install blocks, zero mentions of `--pdf` or `--style`.
  - Insert `import-profile` immediately after `init` in `Quickstart & Commands`, and include a concise subsection/note showing both ways to create `data/master_profile.json`:
    1. `resume-forge import-profile path/to/resume.docx -o data/master_profile.json`
    2. Paste existing resume text + `data/master_profile.example.json` into any LLM of your choice, save to `data/master_profile.json`, and run `resume-forge validate`.
  - Update provider wording across `README.md`, `.env.example`, `src/resume_forge/starter/.env.example`, `src/resume_forge/cli.py`, and `src/resume_forge/template_importer.py` to reference `local` (Ollama/LM Studio) or cloud providers (`gemini`, `openai`, `anthropic`, or OpenAI-compatible API).
  - Update `tests/test_templates.py::test_readme_documents_principles_cli_privacy_and_tests` to check `import-profile` right after `init`, both profile-creation paths, the generalized provider list (`local|gemini|openai|anthropic`), and `< 140` lines (still verifying zero `--pdf`/`--style`).
- **Rationale**: Directly fulfills user requirements 2, 3, and 4 while keeping `README.md` fast to scan and contract-tested.
- **Alternatives considered**:
  - Keep README asserting `--provider local|gemini` — rejected because it contradicts the expanded provider list and provider-agnostic wording requirement.
