```text
 _ __ ___  ___ _   _ _ __ ___   ___       / _| ___  _ __ __ _  ___
| '__/ _ \/ __| | | | '_ ` _ \ / _ \_____| |_ / _ \| '__/ _` |/ _ \
| | |  __/\__ \ |_| | | | | | |  __/_____|  _| (_) | | | (_| |  __/
|_|  \___||___/\__,_|_| |_| |_|\___|     |_|  \___/|_|  \__, |\___|
                                                        |___/
```

Local-first, offline-capable CLI that tailors ATS-safe `.docx` resumes from a single `master_profile.json` using deterministic Jinja2 / `docxtpl` rendering.

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/ramt57/resume-forge-cli/blob/main/resume_forge_colab.ipynb)

> **No local setup?** Non-technical users can run `resume-forge` directly in the browser via Google Colab (`resume_forge_colab.ipynb`) using Colab Secrets for API keys, optional Google Drive persistence, single/batch tailoring, and `.zip` output downloads.

## Install

<details>
<summary><b>uv (Recommended)</b></summary>

```bash
uv tool install git+https://github.com/ramt57/resume-forge-cli.git
```

</details>

<details>
<summary><b>Linux</b></summary>

Download `resume-forge-linux` from [GitHub Releases](https://github.com/ramt57/resume-forge-cli/releases):

```bash
chmod +x resume-forge-linux
./resume-forge-linux init
```

</details>

<details>
<summary><b>macOS</b></summary>

Download `resume-forge-macos` from [GitHub Releases](https://github.com/ramt57/resume-forge-cli/releases):

```bash
chmod +x resume-forge-macos
./resume-forge-macos init
```

> On older Intel Macs, install via `uv` above instead of the portable binary.

</details>

<details>
<summary><b>Windows</b></summary>

Download `resume-forge-windows.exe` from [GitHub Releases](https://github.com/ramt57/resume-forge-cli/releases):

```powershell
.\resume-forge-windows.exe init
```

</details>

<details>
<summary><b>Android (Termux)</b></summary>

```bash
pkg install python libxml2 libxslt libjpeg-turbo zlib rust binutils clang
pip install git+https://github.com/ramt57/resume-forge-cli.git
```

</details>

## Quickstart & Commands

```bash
# 1. init — create workspace (data/, jds/, output/, templates/, .env)
resume-forge init

# 2. import-profile — parse an existing .docx (or .pdf) into data/master_profile.json
#    using a local model (Ollama/LM Studio) or cloud provider (Gemini, OpenAI, Anthropic, or OpenAI-compatible API)
resume-forge import-profile path/to/resume.docx -o data/master_profile.json

# 3. validate — verify data/master_profile.json
resume-forge validate

# 4. import-template — convert a sample .docx into a reusable template
#    (offline by default; optional --provider local|gemini|openai|anthropic for LLM mapping)
resume-forge import-template sample.docx --output templates/custom.docx

# 5. render — deterministic, zero-LLM template rendering
resume-forge render --input data/master_profile.json --template templates/ats_modern.docx --output output/resume.docx

# 6. tailor — tailor a single JD with your configured local or cloud LLM provider
resume-forge tailor jds/role.txt --template templates/ats_modern.docx

# 7. batch — tailor an entire folder of JDs with SHA-256 caching
resume-forge batch jds --template templates/ats_modern.docx

# 8. verify — check generated .docx for broken or leftover Jinja tags
resume-forge verify output/role.docx --profile data/master_profile.json

# Check installed version
resume-forge --version
```

### Creating `data/master_profile.json`

- **CLI import:** Run `resume-forge import-profile path/to/resume.docx -o data/master_profile.json`, review the output, and run `resume-forge validate`.
- **Manual / any LLM:** Paste your existing resume text + `data/master_profile.example.json` into any LLM of your choice, save the JSON to `data/master_profile.json`, and run `resume-forge validate`.

## Important Notes

- **Content vs. Layout:** The LLM only tailors resume *content*; your `.docx` template controls the *layout* deterministically.
- **Getting a PDF:** Open the generated `.docx` in Word, Google Docs, or LibreOffice and export as PDF (or run `soffice --headless --convert-to pdf output/resume.docx`).
- **Custom templates:** Use safe `.get()` lookups for optional fields and `{%p ... %}` paragraph tags to avoid blank lines.
- **Privacy:** `data/master_profile.json`, `jds/`, `output/`, and `.env` are gitignored so personal data stays local.

## Contributing

Contributions, issues, and forks are welcome!
Before opening a PR, run `uv run ruff check .` and `uv run pytest`.
