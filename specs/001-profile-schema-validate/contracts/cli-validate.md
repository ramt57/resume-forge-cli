# CLI Contract: `resume-forge validate`

**Feature**: `001-profile-schema-validate` | **Entry Point**: `resume-forge`

## Synopsis

```text
resume-forge validate [PATH]
```

## Arguments

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `PATH` | No | `data/master_profile.json` | Path to the master profile JSON file to validate. |

## Behavior & Exit Codes

| Condition | Exit Code | Output Behavior |
|-----------|-----------|-----------------|
| Valid JSON conforming to `MasterProfile`, zero warnings | `0` | Success summary printed with Rich formatting (profile owner, experience/project/education counts). |
| Valid JSON conforming to `MasterProfile`, with `[bracket]` placeholders and/or unknown keys | `0` | Clear warning block(s) listing exact field paths (e.g., `basics.name`, `experience_pool[0].bullets[1].text`, or unknown key `basics.extra_key`), followed by schema-valid summary. |
| Target file does not exist or is a directory | `1` | Clear file-not-found error (with hint to copy `data/master_profile.example.json` when using the default path). |
| File is empty, invalid UTF-8, or malformed JSON | `1` | Readable JSON/encoding error message with line/column if available; no raw Python traceback. |
| Pydantic `ValidationError` (missing required fields, wrong types, invalid email/URL format, malformed bullets) | `1` | Formatted list of failing field paths and validation error messages. |
