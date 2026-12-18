# Data Model: Pluggable LLM Resume Tailoring Engine

**Feature**: `003-llm-tailoring-engine` | **Date**: 2026-12-18

## Existing Contracts Reused

### 1. `MasterProfile` (`src/resume_forge/schema.py`)
Validated input source-of-truth containing:
- `meta: ProfileMeta` (includes `tailoring_rules`, `years_of_experience`, `primary_focus`, `primary_domain`, etc.)
- `basics: Basics` (name, location, email, phone, linkedin, github, languages_spoken, target_titles, optional google_play_dev)
- `summary_pool: dict[str, str]` (keyed by summary angle name)
- `skills_pool: dict[str, list[str]]` (keyed by `snake_case` category keys)
- `experience_pool: list[ExperienceEntry]` (roles with tagged bullets `ExperienceBullet(id, tags, text)`)
- `projects_pool: list[ProjectEntry]` (tagged project entries with `include_by_default`, `tech_stack`, `summary`)
- `education: list[EducationEntry]`
- `certifications: list[str]`

### 2. `TailoredResume` (`src/resume_forge/schema.py`, `extra="forbid"`)
Strict output contract enforced on LLM responses and passed directly to `render_resume`:
- `basics: TailoredBasics` (`extra="forbid"`, copied verbatim from `MasterProfile.basics`)
- `summary: NonEmptyStr`
- `skills: dict[StrictStr, list[StrictStr]]` (4–6 JD-relevant categories preserving original `snake_case` keys)
- `experience: list[TailoredExperienceEntry]` (`extra="forbid"`, 3–5 bullets for recent roles, 1–2 for older roles, targeting <= 22 words each)
- `projects: list[TailoredProjectEntry]` (`extra="forbid"`, JD-relevant subset)
- `education: list[EducationEntry]` (JD-relevant subset)
- `certifications: list[StrictStr]` (JD-relevant subset)
- `target_role: StrictStr | None = None`
- `summary_angle: StrictStr | None = None`
- `notes: list[StrictStr] = []`

## New Runtime Models & Configurations

### 3. `JobDescriptionInput`
- **Source**: `.txt` or `.md` UTF-8 file at `jd_path`
- **Validation Rules**:
  - Path must exist and be a regular file (not a directory).
  - File suffix (case-insensitive) must be `.txt` or `.md`.
  - Trimmed text content must be non-empty.

### 4. `ProviderConfig` / Factory Resolution (`src/resume_forge/llm/factory.py`)
Environment and CLI configuration resolved with precedence: `CLI flag > OS env > .env > default`.

| Variable | Provider | Required | Default | Notes |
|----------|----------|----------|---------|-------|
| `RESUME_FORGE_PROVIDER` | both | Yes (unless `--provider` passed) | `None` | Valid values: `local`, `gemini` |
| `LOCAL_LLM_BASE_URL` | `local` | Yes | `None` | e.g., `http://localhost:11434/v1` or `http://localhost:1234/v1` |
| `LOCAL_LLM_MODEL` | `local` | Yes (unless `--model` passed) | `None` | e.g., `qwen2.5:14b` |
| `LOCAL_LLM_API_KEY` | `local` | No | `"local-no-key"` | Optional for unauthenticated local servers |
| `GEMINI_API_KEY` | `gemini` | Yes | `None` | Must be non-empty; never logged in diagnostics |
| `GEMINI_MODEL` | `gemini` | No | `"gemini-2.5-flash"` | Overridden by `--model` if provided |

### 5. Error Hierarchy (`src/resume_forge/llm/base.py` & `src/resume_forge/tailor.py`)
- `LLMProviderError(Exception)`: Base error for provider failures.
  - `LLMConfigError`: Missing/invalid provider name or required env vars (non-retryable).
  - `LLMConnectionError`: Endpoint unreachable, timeout, auth, or API error (non-retryable).
  - `SchemaValidationError`: Empty output, malformed JSON, or Pydantic `ValidationError` including `extra="forbid"` violations (retryable up to `max_attempts=2`).
- `TailoringError(Exception)`: Invalid JD path/extension/content, invalid profile, or exhausted tailoring validation retries.

## State Flow

1. **Validate Input Profile** (`validate_profile_file`) → `MasterProfile`
2. **Load Job Description** (`load_job_description`) → non-empty `jd_text`
3. **Resolve Provider** (`create_provider`) → `LocalOpenAIProvider` or `GeminiProvider`
4. **Tailor with Bounded Retry** (`tailor_resume`, `max_attempts=2`):
   - Attempt 1: `build_tailoring_prompt` → `provider.generate_structured(prompt, TailoredResume)`
   - On `SchemaValidationError` / `ValidationError`: Attempt 2 with corrective validation error feedback
   - On `LLMConnectionError` / `LLMConfigError` or exhausted attempts: raise immediately without writing files
5. **Render DOCX** (`render_resume`) → writes `.docx` safely after in-memory Jinja marker check
6. **Optional JSON Sidecar** (`--save-json`) → writes `<output_stem>.json` only after `.docx` rendering succeeds
