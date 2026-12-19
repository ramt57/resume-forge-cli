# Data Model: `import-profile`, Relaxed Profile Schema & Multi-Provider Config

## Entities & Schema Changes

### 1. `ProfileMeta` (`src/resume_forge/schema.py`)

`model_config = ConfigDict(extra="allow")` (unchanged). All fields become optional so imported resumes without internal metadata validate without fabricating values:

| Field | Type | Default | Validation |
|-------|------|---------|------------|
| `schema_version` | `NonEmptyStr \| None` | `None` | If provided, non-empty stripped string |
| `owner` | `NonEmptyStr \| None` | `None` | If provided, non-empty stripped string |
| `years_of_experience` | `StrictInt \| StrictFloat \| None` | `None` | If provided, `>= 0` |
| `primary_focus` | `NonEmptyStr \| None` | `None` | If provided, non-empty stripped string |
| `primary_domain` | `NonEmptyStr \| None` | `None` | If provided, non-empty stripped string |
| `career_interests` | `list[StrictStr]` | `[]` | List of strict strings |
| `secondary_strengths` | `list[StrictStr]` | `[]` | List of strict strings |
| `description` | `StrictStr \| None` | `None` | Strict string if provided |
| `tailoring_rules` | `list[StrictStr] \| dict[StrictStr, Any] \| None` | `None` | List or dict if provided |
| `status` | `NonEmptyStr \| None` | `None` | If provided, non-empty stripped string |

### 2. `Basics` (`src/resume_forge/schema.py`)

`model_config = ConfigDict(extra="allow")` (unchanged). `name` stays required; contact fields that may be absent from a source resume become optional:

| Field | Type | Default | Validation |
|-------|------|---------|------------|
| `name` | `NonEmptyStr` | *(required)* | Non-empty stripped string |
| `location` | `NonEmptyStr \| None` | `None` | If provided, non-empty stripped string |
| `email` | `EmailStr \| None` | `None` | If provided, valid email format |
| `phone` | `NonEmptyStr \| None` | `None` | If provided, non-empty stripped string |
| `linkedin` | `AnyHttpUrl \| None` | `None` | If provided, valid HTTP/HTTPS URL |
| `github` | `AnyHttpUrl \| None` | `None` | If provided, valid HTTP/HTTPS URL |
| `languages_spoken` | `list[StrictStr]` | `[]` | List of strict strings |
| `target_titles` | `list[StrictStr]` | `[]` | List of strict strings |
| `google_play_dev` | `AnyHttpUrl \| None` | `None` | If provided, valid HTTP/HTTPS URL |

### 3. `TailoredBasics` (`src/resume_forge/schema.py`)

`model_config = ConfigDict(extra="forbid")` (unchanged). Mirrors `Basics` optionality so imported profiles flow cleanly into `tailor` and `render`:

- Identical field names, types, defaults, and format validators as `Basics` above.

### 4. `MasterProfile` (`src/resume_forge/schema.py`)

`model_config = ConfigDict(extra="allow")` (unchanged).

| Field | Type | Default | Notes |
|-------|------|---------|-------|
| `meta` | `ProfileMeta \| None` | `None` | Relaxed to optional for imported resumes |
| `basics` | `Basics` | *(required)* | Contact fields inside `Basics` are optional except `name` |
| `summary_pool` | `dict[StrictStr, StrictStr]` | `{}` | Default empty dict so resumes without a summary section import cleanly |
| `skills_pool` | `dict[StrictStr, list[StrictStr]]` | `{}` | Mapping of category key to skill strings |
| `experience_pool` | `list[ExperienceEntry]` | `[]` | Work experience entries |
| `projects_pool` | `list[ProjectEntry]` | `[]` | Unchanged |
| `education` | `list[EducationEntry]` | `[]` | Academic credentials |
| `certifications` | `list[StrictStr]` | `[]` | Unchanged |

*(Note: `ExperienceEntry`, `ExperienceBullet`, `ProjectEntry`, `EducationEntry` remain unchanged so existing bullet/entry integrity rules stay enforced.)*

### 5. `ProfileImportError` (`src/resume_forge/profile_importer.py`)

Domain exception raised for:
- Missing input file or directory path
- Unsupported file extension
- Missing `pypdf` when processing `.pdf`
- Corrupt/unreadable input document
- Empty or whitespace-only extracted text
- Output path exists without `force=True`
- Unparseable JSON or `MasterProfile` schema validation error

### 6. Provider Configuration (Environment Variables)

| Provider | Env Variables | Default Model |
|----------|---------------|---------------|
| Selector | `RESUME_FORGE_PROVIDER` | *(none; CLI `--provider` overrides)* |
| `local` | `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL`, `LOCAL_LLM_API_KEY` (optional) | *(configured via env or `--model`)* |
| `gemini` | `GEMINI_API_KEY`, `GEMINI_MODEL` | `gemini-2.5-flash` |
| `openai` | `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_BASE_URL` (optional) | `gpt-4o-mini` |
| `anthropic` | `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | `claude-sonnet-4-20250514` (configurable via env or `--model`) |

## State & Data Flow

```text
Input (.docx / .pdf)
  └─▶ Guard: output exists without --force? ──yes──▶ exit 1 (before LLM call)
  └─▶ Guard: file exists & supported ext?   ──no───▶ exit 1
  └─▶ Extract plain text deterministically
        ├─ .docx → python-docx (headers/footers + paragraphs + tables)
        └─ .pdf  → pypdf (runtime-guarded; ImportError → exit 1 + .docx hint)
  └─▶ Guard: extracted text non-empty?      ──no───▶ exit 1
  └─▶ Resolve LLMProvider (local | gemini | openai | anthropic)
  └─▶ Generate structured JSON against MasterProfile schema
  └─▶ Strip optional markdown fences & validate with MasterProfile
        ├─ invalid JSON / ValidationError ──▶ exit 1 (output untouched)
        └─ valid MasterProfile ──▶ mkdir parent + write UTF-8 JSON (indent=2)
                               ──▶ Rich summary (output path + validate reminder)
                               ──▶ exit 0
```
