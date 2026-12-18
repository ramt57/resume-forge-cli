# CLI Contract: `resume-forge tailor`

**Feature**: `003-llm-tailoring-engine` | **Date**: 2026-12-18

## Command Signature

```text
resume-forge tailor <jd_path> [OPTIONS]
```

### Arguments & Options

| Parameter | Flag | Type | Default | Description |
|-----------|------|------|---------|-------------|
| `jd_path` | positional | `Path` | required | Path to target job description (`.txt` or `.md`) |
| `input_path` | `--input`, `-i` | `Path` | `data/master_profile.json` | Path to validated `MasterProfile` JSON |
| `provider` | `--provider`, `-p` | `str \| None` | `None` (`RESUME_FORGE_PROVIDER`) | Inference backend (`local` or `gemini`) |
| `model` | `--model`, `-m` | `str \| None` | `None` (provider env/default) | Model identifier override |
| `template_path` | `--template`, `-t` | `Path` | `templates/ats_classic.docx` | Path to `.docx` template |
| `output_path` | `--output`, `-o` | `Path \| None` | `output/<jd_stem>_Resume.docx` | Destination `.docx` resume path |
| `save_json` | `--save-json` | `bool` | `False` | Write validated `TailoredResume` JSON to `<output_stem>.json` |

## Exit Codes & Side Effects

- **Exit Code `0`**:
  - `MasterProfile` validated, `jd_path` loaded, provider resolved, `TailoredResume` generated & validated (<= 2 attempts), `.docx` rendered cleanly (zero unrendered Jinja tags).
  - Writes `.docx` to resolved output path (creating parent directories if needed).
  - If `--save-json` is set, writes `<output_stem>.json` in the same directory using `tailored.model_dump_json(indent=2)`.
- **Exit Code `1`**:
  - Any profile validation error, invalid/missing/unsupported JD file, missing/invalid provider config, unreachable endpoint, exhausted schema validation retries, or template rendering error.
  - Prints Rich diagnostic error and writes **no** `.docx` or `.json` files.

## Unchanged Existing Commands
- `resume-forge validate [PATH]` — unchanged, offline, no LLM configuration required.
- `resume-forge render [--input] [--template] [--output]` — unchanged, offline, no LLM configuration required.
