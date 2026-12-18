# JSON & Schema Contracts: `master_profile.example.json` and `TailoredResume`

**Feature**: `001-profile-schema-validate`

## 1. `MasterProfile` Top-Level JSON Keys

Required top-level sections in `data/master_profile.json` and `data/master_profile.example.json`:

```json
{
  "meta": {
    "schema_version": "1.0",
    "owner": "Alex Rivera",
    "years_of_experience": 6,
    "primary_focus": "Backend & Distributed Systems",
    "primary_domain": "Cloud Platform Engineering",
    "career_interests": ["Platform Reliability", "Developer Tooling"],
    "secondary_strengths": ["CI/CD Automation", "Observability"],
    "description": "Anonymized starter master profile for resume-forge.",
    "tailoring_rules": [
      "Never invent experience, titles, dates, companies, degrees, links, or numeric metrics.",
      "Prioritize bullets matching target job description keywords."
    ],
    "status": "ready"
  },
  "basics": {
    "name": "Alex Rivera",
    "location": "Austin, TX",
    "email": "alex.rivera@example.com",
    "phone": "+1-555-010-0199",
    "linkedin": "https://www.linkedin.com/in/alex-rivera-example",
    "github": "https://github.com/alex-rivera-example",
    "languages_spoken": ["English"],
    "target_titles": ["Senior Backend Engineer", "Platform Engineer"],
    "google_play_dev": null
  },
  "summary_pool": {
    "general": "...",
    "platform": "..."
  },
  "skills_pool": {
    "languages": ["Python", "Go"],
    "cloud": ["Kubernetes", "Terraform"]
  },
  "experience_pool": [
    {
      "id": "exp-acme-2022",
      "role": "Senior Software Engineer",
      "company": "Acme Cloud Systems",
      "company_context": "B2B observability SaaS platform",
      "location": "Remote",
      "dates": "2022-03 - Present",
      "bullets": [
        {
          "id": "exp-acme-b1",
          "tags": ["python", "performance"],
          "text": "Reduced ingestion pipeline p95 latency by 38% across 12 microservices."
        }
      ]
    }
  ],
  "projects_pool": [
    {
      "id": "proj-log-parser",
      "name": "Structured Log CLI",
      "type": "Open Source",
      "include_by_default": true,
      "link": "https://github.com/alex-rivera-example/log-cli",
      "tech_stack": ["Python", "Typer"],
      "tags": ["cli", "tooling"],
      "summary": "Built a fast local CLI log analyzer for structured JSON logs."
    }
  ],
  "education": [
    {
      "degree": "B.S. in Computer Science",
      "institution": "State University of Technology",
      "location": "Austin, TX",
      "dates": "2015 - 2019",
      "include_by_default": true
    }
  ],
  "certifications": [
    "Certified Kubernetes Administrator (CKA)"
  ]
}
```

## 2. Placeholder & Unknown Key Rules

- **Strict format fields**: `basics.email`, `basics.linkedin`, `basics.github`, optional `basics.google_play_dev`, and non-null `projects_pool[*].link` fail schema validation on invalid email/URL format.
- **Placeholder scanning scope**: `basics`, `summary_pool`, `skills_pool`, `experience_pool`, `projects_pool`, `education`, `certifications` (`meta` is excluded from placeholder warnings).
- **Unknown keys**: Extra keys inside `meta` are silently accepted; extra keys on `MasterProfile` or content models (`basics`, `experience_pool[*]`, `bullets[*]`, `projects_pool[*]`, `education[*]`) emit non-fatal `UnknownKeyWarning` diagnostics with exact paths.

## 3. `TailoredResume` Output Contract

Downstream Phase 2/3 components exchange validated `TailoredResume` objects serialized/deserialized with:
- Core sections: `basics` (`TailoredBasics`), `summary`, `skills`, `experience` (`TailoredExperienceEntry[]`), `projects` (`TailoredProjectEntry[]`), `education` (`EducationEntry[]`), `certifications` (`str[]`).
- Optional metadata: `target_role`, `summary_angle`, `notes`.
