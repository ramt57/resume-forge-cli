"""Offline quality gate: grounding checks, DOCX tag integrity, JD coverage, and reports."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from resume_forge.renderer import RenderError, find_unrendered_marker_locations
from resume_forge.schema import (
    EducationEntry,
    ExperienceEntry,
    MasterProfile,
    TailoredBasics,
    TailoredResume,
)

CheckStatus = Literal["PASS", "WARN", "FAIL", "SKIP"]

_PART_LOCATION_PREFIXES: tuple[tuple[str, str], ...] = (
    ("word/document", "body"),
    ("word/header", "header"),
    ("word/footer", "footer"),
    ("word/footnotes", "footnotes"),
    ("word/endnotes", "endnotes"),
)

# Curated offline dictionary of common software, mobile, backend, cloud, and AI/ML keywords.
_CURATED_TECH_KEYWORDS: tuple[str, ...] = (
    # Languages
    "Python",
    "Kotlin",
    "Java",
    "Go",
    "Golang",
    "Rust",
    "TypeScript",
    "JavaScript",
    "Swift",
    "Objective-C",
    "Dart",
    "Ruby",
    "PHP",
    "Scala",
    "C++",
    "C#",
    "F#",
    "SQL",
    "PL/SQL",
    "Bash",
    "Shell",
    "HTML",
    "CSS",
    "GraphQL",
    "Protobuf",
    "YAML",
    "JSON",
    "XML",
    # Mobile & Client
    "Android",
    "Android Automotive",
    "AAOS",
    "AOSP",
    "Jetpack Compose",
    "Compose Multiplatform",
    "KMP",
    "Kotlin Multiplatform",
    "Coroutines",
    "Kotlin Flow",
    "StateFlow",
    "SharedFlow",
    "Hilt",
    "Dagger",
    "Koin",
    "Room",
    "Retrofit",
    "OkHttp",
    "WorkManager",
    "ViewModel",
    "Navigation Compose",
    "iOS",
    "SwiftUI",
    "UIKit",
    "Flutter",
    "React Native",
    "BLE",
    "NFC",
    "JNI",
    "NDK",
    "IPC",
    "Binder",
    "HAL",
    "OTA",
    "Espresso",
    "JUnit",
    "Mockito",
    "MockK",
    "Robolectric",
    "Gradle",
    "Android Studio",
    # Backend & Web
    "Node.js",
    "Next.js",
    "React",
    "Vue.js",
    "Angular",
    "Express.js",
    "FastAPI",
    "Django",
    "Flask",
    "Spring Boot",
    "Spring",
    ".NET",
    "ASP.NET",
    "REST",
    "REST API",
    "REST APIs",
    "gRPC",
    "WebSockets",
    "SSE",
    "OAuth",
    "OAuth2",
    "JWT",
    "OIDC",
    "SAML",
    "SSO",
    "RBAC",
    "Microservices",
    "Distributed Systems",
    "Event-Driven Architecture",
    "System Design",
    # Data & Storage
    "PostgreSQL",
    "MySQL",
    "SQLite",
    "MongoDB",
    "Redis",
    "Elasticsearch",
    "DynamoDB",
    "Cassandra",
    "Kafka",
    "RabbitMQ",
    "BigQuery",
    "Snowflake",
    "Airflow",
    "Spark",
    "Pandas",
    "NumPy",
    "ORM",
    # Cloud & DevOps
    "AWS",
    "GCP",
    "Azure",
    "Docker",
    "Kubernetes",
    "Helm",
    "Terraform",
    "Ansible",
    "Jenkins",
    "GitHub Actions",
    "GitLab CI",
    "CircleCI",
    "CI/CD",
    "Linux",
    "Git",
    "Prometheus",
    "Grafana",
    "OpenTelemetry",
    "Datadog",
    "Sentry",
    "Firebase",
    "Crashlytics",
    # AI / LLM / ML
    "Machine Learning",
    "Deep Learning",
    "NLP",
    "LLM",
    "LLMs",
    "RAG",
    "Prompt Engineering",
    "PyTorch",
    "TensorFlow",
    "scikit-learn",
    "LangChain",
    "OpenAI",
    "Gemini",
    "Ollama",
    "MCP",
    "Pydantic",
    "Vector Database",
    # Architecture & Practices
    "Clean Architecture",
    "MVVM",
    "MVI",
    "MVC",
    "MVP",
    "SOLID",
    "TDD",
    "BDD",
    "Unit Testing",
    "Integration Testing",
    "E2E Testing",
    "Performance Optimization",
    "Observability",
    "Agile",
    "Scrum",
    "CLI",
    "SDK",
    "SDKs",
    "API",
    "APIs",
    "UI",
    "UX",
)

# Short English words in the curated dict that must match case-sensitively to avoid prose noise.
_CASE_SENSITIVE_TERMS = frozenset({"go", "spring", "flow", "room"})

# Non-technical uppercase acronyms/tokens frequently found in job descriptions.
_ACRONYM_STOPWORDS = frozenset(
    {
        "AM",
        "AN",
        "AND",
        "ARE",
        "AS",
        "AT",
        "BA",
        "BE",
        "BS",
        "BUT",
        "BY",
        "CA",
        "CAN",
        "CEO",
        "CFO",
        "COO",
        "CS",
        "CST",
        "CTO",
        "DAY",
        "DEG",
        "DO",
        "EE",
        "EM",
        "EOE",
        "EQ",
        "EST",
        "EU",
        "EVP",
        "EXP",
        "FAQ",
        "FOR",
        "FTE",
        "GET",
        "GMT",
        "GPA",
        "HAS",
        "HOW",
        "HR",
        "IC",
        "ID",
        "IE",
        "IF",
        "IN",
        "INC",
        "IS",
        "IT",
        "ITS",
        "JOB",
        "KEY",
        "LLC",
        "LTD",
        "MA",
        "MAX",
        "MIN",
        "MS",
        "MST",
        "MUST",
        "NA",
        "NEW",
        "NO",
        "NOT",
        "NOW",
        "NY",
        "OF",
        "OFF",
        "OK",
        "ON",
        "ONE",
        "OR",
        "OUR",
        "OUT",
        "OWN",
        "PAY",
        "PER",
        "PHD",
        "PM",
        "PST",
        "PTO",
        "REF",
        "REQ",
        "SF",
        "SO",
        "SVP",
        "THE",
        "TO",
        "TWO",
        "TX",
        "UK",
        "UP",
        "US",
        "USA",
        "UTC",
        "VIA",
        "VP",
        "WA",
        "WE",
        "WHO",
        "WILL",
        "WITH",
        "YOE",
        "YOU",
        "YOUR",
    }
)

_SPECIAL_TOKEN_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_+#])"
    r"(?:C\+\+|C#|F#|\.NET|ASP\.NET|PL/SQL|CI/CD|[A-Za-z][A-Za-z0-9]*\.(?:js|ts)|[A-Z]{2,5}/[A-Z]{2,5})"
    r"(?![A-Za-z0-9_+#])"
)
_ACRONYM_PATTERN = re.compile(r"(?<![A-Za-z0-9_+#])[A-Z][A-Z0-9]{1,5}(?![A-Za-z0-9_+#])")


class VerificationError(Exception):
    """Raised when a verification input artifact cannot be read or parsed."""


@dataclass(frozen=True)
class GroundingIssue:
    """Single factual discrepancy between a TailoredResume and MasterProfile."""

    field_path: str
    expected: str
    actual: str


@dataclass(frozen=True)
class TemplateMarkerIssue:
    """Single unrendered Jinja2 marker detected in a rendered DOCX archive."""

    part: str
    location: str
    marker: str


@dataclass(frozen=True)
class KeywordCoverageResult:
    """Outcome of offline hybrid JD keyword coverage analysis."""

    jd_keywords: list[str]
    matched_keywords: list[str]
    missing_keywords: list[str]
    coverage_percent: float | None


@dataclass(frozen=True)
class VerificationReport:
    """Aggregate quality gate outcome consumed by CLI summary output and Markdown reports."""

    target_path: Path
    resume_name: str | None = None
    docx_path: Path | None = None
    pdf_path: Path | None = None
    jd_path: Path | None = None
    strict: bool = False
    grounding_status: CheckStatus = "SKIP"
    grounding_issues: list[GroundingIssue] = field(default_factory=list)
    template_status: CheckStatus = "SKIP"
    template_issues: list[TemplateMarkerIssue] = field(default_factory=list)
    keyword_status: CheckStatus = "SKIP"
    keyword_coverage: KeywordCoverageResult | None = None
    pdf_status: CheckStatus = "SKIP"
    pdf_page_count: int | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def has_failures(self) -> bool:
        """Return True if any blocking check failed."""
        return "FAIL" in {self.grounding_status, self.template_status, self.pdf_status}

    @property
    def overall_status(self) -> CheckStatus:
        """Return overall report status rolled up from individual checks."""
        if self.has_failures:
            return "FAIL"
        if "WARN" in {self.grounding_status, self.template_status, self.pdf_status}:
            return "WARN"
        return "PASS"

    @property
    def exit_code(self) -> int:
        """Return process exit code implied by the quality gate."""
        return 1 if self.has_failures else 0


def _part_to_location(part_name: str) -> str:
    for prefix, label in _PART_LOCATION_PREFIXES:
        if part_name.startswith(prefix):
            return label
    return part_name


def _format_value(value: object) -> str:
    if value is None:
        return "None"
    if isinstance(value, list):
        return "[" + ", ".join(str(item) for item in value) + "]"
    return str(value)


def check_grounding(tailored: TailoredResume, profile: MasterProfile) -> list[GroundingIssue]:
    """Assert that core factual fields in TailoredResume match MasterProfile."""
    issues: list[GroundingIssue] = []

    # 1. Canonical basics fields must match verbatim (extra keys on MasterProfile.basics ignored).
    for field_name in TailoredBasics.model_fields:
        expected_val = getattr(profile.basics, field_name)
        actual_val = getattr(tailored.basics, field_name)
        if actual_val != expected_val:
            issues.append(
                GroundingIssue(
                    field_path=f"basics.{field_name}",
                    expected=_format_value(expected_val),
                    actual=_format_value(actual_val),
                )
            )

    # 2. Experience entries must match a single (company, role, dates) tuple in experience_pool.
    exp_tuples: set[tuple[str, str, str]] = set()
    exp_by_company: dict[str, list[ExperienceEntry]] = {}
    known_companies: list[str] = []
    seen_companies: set[str] = set()
    for src in profile.experience_pool:
        company = src.company.strip()
        role = src.role.strip()
        dates = src.dates.strip()
        exp_tuples.add((company, role, dates))
        exp_by_company.setdefault(company, []).append(src)
        if company not in seen_companies:
            seen_companies.add(company)
            known_companies.append(company)

    for idx, entry in enumerate(tailored.experience):
        company = entry.company.strip()
        role = entry.role.strip()
        dates = entry.dates.strip()
        if (company, role, dates) in exp_tuples:
            continue

        same_company = exp_by_company.get(company)
        if not same_company:
            expected_desc = (
                "one of: " + ", ".join(known_companies) if known_companies else "(empty pool)"
            )
            issues.append(
                GroundingIssue(
                    field_path=f"experience[{idx}].company",
                    expected=expected_desc,
                    actual=company,
                )
            )
            continue

        # Compare against ALL source entries sharing this company before attributing drift.
        matching_role = [src for src in same_company if src.role.strip() == role]
        matching_dates = [src for src in same_company if src.dates.strip() == dates]
        if matching_role:
            valid_dates = ", ".join(dict.fromkeys(src.dates.strip() for src in matching_role))
            issues.append(
                GroundingIssue(
                    field_path=f"experience[{idx}].dates",
                    expected=f"{valid_dates} (for {company} / {role})",
                    actual=dates,
                )
            )
        elif matching_dates:
            valid_roles = ", ".join(dict.fromkeys(src.role.strip() for src in matching_dates))
            issues.append(
                GroundingIssue(
                    field_path=f"experience[{idx}].role",
                    expected=f"{valid_roles} (for {company} / {dates})",
                    actual=role,
                )
            )
        else:
            valid_roles = ", ".join(dict.fromkeys(src.role.strip() for src in same_company))
            valid_dates = ", ".join(dict.fromkeys(src.dates.strip() for src in same_company))
            issues.append(
                GroundingIssue(
                    field_path=f"experience[{idx}].role",
                    expected=f"{valid_roles} (for {company})",
                    actual=role,
                )
            )
            issues.append(
                GroundingIssue(
                    field_path=f"experience[{idx}].dates",
                    expected=f"{valid_dates} (for {company})",
                    actual=dates,
                )
            )

    # 3. Education entries must match a single (degree, institution) tuple in MasterProfile.
    edu_tuples: set[tuple[str, str]] = set()
    edu_by_institution: dict[str, list[EducationEntry]] = {}
    edu_by_degree: dict[str, list[EducationEntry]] = {}
    known_institutions: list[str] = []
    seen_institutions: set[str] = set()
    for src in profile.education:
        degree = src.degree.strip()
        institution = src.institution.strip()
        edu_tuples.add((degree, institution))
        edu_by_institution.setdefault(institution, []).append(src)
        edu_by_degree.setdefault(degree, []).append(src)
        if institution not in seen_institutions:
            seen_institutions.add(institution)
            known_institutions.append(institution)

    for idx, edu in enumerate(tailored.education):
        degree = edu.degree.strip()
        institution = edu.institution.strip()
        if (degree, institution) in edu_tuples:
            continue

        same_institution = edu_by_institution.get(institution)
        same_degree = edu_by_degree.get(degree)
        if same_institution:
            valid_degrees = ", ".join(dict.fromkeys(s.degree.strip() for s in same_institution))
            issues.append(
                GroundingIssue(
                    field_path=f"education[{idx}].degree",
                    expected=f"{valid_degrees} (at {institution})",
                    actual=degree,
                )
            )
        elif same_degree:
            valid_insts = ", ".join(dict.fromkeys(s.institution.strip() for s in same_degree))
            issues.append(
                GroundingIssue(
                    field_path=f"education[{idx}].institution",
                    expected=f"{valid_insts} (for {degree})",
                    actual=institution,
                )
            )
        else:
            expected_inst = (
                "one of: " + ", ".join(known_institutions)
                if known_institutions
                else "(empty education)"
            )
            issues.append(
                GroundingIssue(
                    field_path=f"education[{idx}].institution",
                    expected=expected_inst,
                    actual=institution,
                )
            )

    # 4. Certifications must match MasterProfile.certifications exactly (trimmed).
    allowed_certs = {cert.strip() for cert in profile.certifications if cert.strip()}
    for idx, cert in enumerate(tailored.certifications):
        cleaned = cert.strip()
        if cleaned not in allowed_certs:
            expected_desc = (
                "one of: " + ", ".join(sorted(allowed_certs))
                if allowed_certs
                else "(none in MasterProfile.certifications)"
            )
            issues.append(
                GroundingIssue(
                    field_path=f"certifications[{idx}]",
                    expected=expected_desc,
                    actual=cleaned,
                )
            )

    return issues


def check_template_tags(docx_path: Path) -> list[TemplateMarkerIssue]:
    """Inspect a DOCX file for unrendered Jinja2 markers across body, headers, and footers."""
    if not docx_path.exists():
        raise VerificationError(f"DOCX file not found: {docx_path}")
    if docx_path.is_dir():
        raise VerificationError(f"DOCX path is a directory, expected a .docx file: {docx_path}")

    try:
        doc_bytes = docx_path.read_bytes()
    except OSError as exc:
        raise VerificationError(f"Could not read DOCX file {docx_path}: {exc}") from exc

    try:
        raw_hits = find_unrendered_marker_locations(doc_bytes)
    except RenderError as exc:
        raise VerificationError(str(exc)) from exc

    return [
        TemplateMarkerIssue(part=part, location=_part_to_location(part), marker=marker)
        for part, marker in raw_hits
    ]


def _compile_term_pattern(term: str) -> re.Pattern[str]:
    """Build a punctuation- and boundary-aware regex matching a skill/tech keyword."""
    parts = [re.escape(part) for part in re.split(r"[\s\-]+", term.strip()) if part]
    body = r"[\s\-]+".join(parts)
    pattern = rf"(?<![A-Za-z0-9_+#]){body}(?![A-Za-z0-9_+#])"
    flags = 0 if term.strip().lower() in _CASE_SENSITIVE_TERMS else re.IGNORECASE
    return re.compile(pattern, flags)


def _term_present(term: str, text: str) -> bool:
    if not term.strip() or not text:
        return False
    return _compile_term_pattern(term).search(text) is not None


def _build_candidate_dictionary(profile: MasterProfile | None) -> dict[str, str]:
    """Merge curated keywords and profile skill/project terms keyed by lowercase name."""
    catalog: dict[str, str] = {}
    for term in _CURATED_TECH_KEYWORDS:
        catalog.setdefault(term.lower(), term)
    if profile is not None:
        for items in profile.skills_pool.values():
            for item in items:
                cleaned = item.strip()
                if len(cleaned) >= 2:
                    catalog.setdefault(cleaned.lower(), cleaned)
        for project in profile.projects_pool:
            for item in project.tech_stack:
                cleaned = item.strip()
                if len(cleaned) >= 2:
                    catalog.setdefault(cleaned.lower(), cleaned)
    return catalog


def _mask_span(chars: list[str], start: int, end: int) -> None:
    """Replace matched span with spaces in place so downstream scans ignore sub-tokens."""
    for idx in range(start, end):
        chars[idx] = " "


def _has_stopword_slash_part(token: str) -> bool:
    """Return True if a slash-delimited token contains any English/JD stopword half."""
    if "/" not in token:
        return False
    parts = [part.strip().upper() for part in token.split("/") if part.strip()]
    return any(part in _ACRONYM_STOPWORDS for part in parts)


def extract_jd_keywords(jd_text: str, profile: MasterProfile | None = None) -> list[str]:
    """Extract normalized skill and technology keywords from a JD using hybrid offline rules."""
    if not jd_text or not jd_text.strip():
        return []

    found: dict[str, str] = {}
    catalog = _build_candidate_dictionary(profile)
    masked_chars = list(jd_text)

    # 1. Compound/special tokens first (C++, C#, .NET, ASP.NET, Node.js, CI/CD, UI/UX, etc.)
    #    so masking prevents sub-token inflation in dictionary and acronym scans.
    special_spans: list[tuple[int, int, str]] = []
    for match in _SPECIAL_TOKEN_PATTERN.finditer(jd_text):
        token = match.group(0).strip()
        if len(token) < 2:
            continue
        if _has_stopword_slash_part(token):
            special_spans.append((match.start(), match.end(), ""))
            continue
        display = catalog.get(token.lower(), token)
        found.setdefault(token.lower(), display)
        special_spans.append((match.start(), match.end(), display))
    for start, end, _ in special_spans:
        _mask_span(masked_chars, start, end)

    # 2. Curated tech/skill dictionary + MasterProfile terms, longest-first with span masking.
    for key, display in sorted(catalog.items(), key=lambda item: len(item[1]), reverse=True):
        pattern = _compile_term_pattern(display)
        current_text = "".join(masked_chars)
        matches = list(pattern.finditer(current_text))
        if not matches:
            continue
        found.setdefault(key, display)
        for match in matches:
            _mask_span(masked_chars, match.start(), match.end())

    # 3. Filtered uppercase acronyms (2-6 chars) on remaining unmasked text only.
    remaining_text = "".join(masked_chars)
    for match in _ACRONYM_PATTERN.finditer(remaining_text):
        token = match.group(0)
        if token in _ACRONYM_STOPWORDS:
            continue
        if token.isdigit():
            continue
        found.setdefault(token.lower(), token)

    return sorted(found.values(), key=lambda item: item.lower())


def _build_resume_haystack(tailored: TailoredResume) -> str:
    """Build searchable resume text from summary, skills, experience, and projects."""
    segments: list[str] = [tailored.summary]
    for category, items in tailored.skills.items():
        segments.append(category)
        segments.extend(items)
    for exp in tailored.experience:
        segments.append(exp.role)
        segments.extend(exp.bullets)
    for proj in tailored.projects:
        segments.append(proj.name)
        segments.append(proj.summary)
        segments.extend(proj.tech_stack)
    return "\n".join(segments)


def compute_keyword_coverage(
    tailored: TailoredResume,
    jd_text: str,
    profile: MasterProfile | None = None,
) -> KeywordCoverageResult:
    """Compare extracted JD keywords against rendered TailoredResume content."""
    jd_keywords = extract_jd_keywords(jd_text, profile=profile)
    if not jd_keywords:
        return KeywordCoverageResult(
            jd_keywords=[],
            matched_keywords=[],
            missing_keywords=[],
            coverage_percent=None,
        )

    haystack = _build_resume_haystack(tailored)
    matched: list[str] = []
    missing: list[str] = []
    for kw in jd_keywords:
        if _term_present(kw, haystack):
            matched.append(kw)
        else:
            missing.append(kw)

    coverage_percent = round((len(matched) / len(jd_keywords)) * 100.0, 1)
    return KeywordCoverageResult(
        jd_keywords=jd_keywords,
        matched_keywords=matched,
        missing_keywords=missing,
        coverage_percent=coverage_percent,
    )


def verify_artifacts(
    *,
    target_path: Path,
    tailored: TailoredResume | None = None,
    profile: MasterProfile | None = None,
    docx_path: Path | None = None,
    jd_text: str | None = None,
    jd_path: Path | None = None,
    pdf_path: Path | None = None,
    pdf_page_count: int | None = None,
    strict: bool = False,
) -> VerificationReport:
    """Run all applicable offline quality gate checks and return a VerificationReport."""
    warnings: list[str] = []

    grounding_status: CheckStatus = "SKIP"
    grounding_issues: list[GroundingIssue] = []
    if tailored is not None and profile is not None:
        grounding_issues = check_grounding(tailored, profile)
        grounding_status = "FAIL" if grounding_issues else "PASS"

    template_status: CheckStatus = "SKIP"
    template_issues: list[TemplateMarkerIssue] = []
    if docx_path is not None:
        template_issues = check_template_tags(docx_path)
        template_status = "FAIL" if template_issues else "PASS"

    keyword_status: CheckStatus = "SKIP"
    keyword_coverage: KeywordCoverageResult | None = None
    if jd_text is not None and tailored is not None:
        keyword_coverage = compute_keyword_coverage(tailored, jd_text, profile=profile)
        keyword_status = "PASS"

    pdf_status: CheckStatus = "SKIP"
    if pdf_page_count is not None:
        if pdf_page_count <= 1:
            pdf_status = "PASS"
        elif strict:
            pdf_status = "FAIL"
            warnings.append(
                f"PDF is {pdf_page_count} pages (exceeds 1-page limit; failed due to --strict)."
            )
        else:
            pdf_status = "WARN"
            warnings.append(f"PDF is {pdf_page_count} pages (recommended: 1 page).")

    return VerificationReport(
        target_path=target_path,
        resume_name=tailored.basics.name if tailored is not None else None,
        docx_path=docx_path,
        pdf_path=pdf_path,
        jd_path=jd_path,
        strict=strict,
        grounding_status=grounding_status,
        grounding_issues=grounding_issues,
        template_status=template_status,
        template_issues=template_issues,
        keyword_status=keyword_status,
        keyword_coverage=keyword_coverage,
        pdf_status=pdf_status,
        pdf_page_count=pdf_page_count,
        warnings=warnings,
    )


def report_path_for(output_path: Path) -> Path:
    """Derive `<stem>_report.md` next to output_path without truncating multi-dot names."""
    return output_path.with_name(f"{output_path.stem}_report.md")


def format_grounding_detail(report: VerificationReport) -> str:
    """Summarize grounding check outcome for tables and reports."""
    if report.grounding_status == "SKIP":
        return "Skipped (no TailoredResume / MasterProfile)"
    if report.grounding_status == "PASS":
        return "All checked fields match MasterProfile"
    count = len(report.grounding_issues)
    paths = ", ".join(issue.field_path for issue in report.grounding_issues[:3])
    suffix = " ..." if count > 3 else ""
    return f"{count} mismatch(es): {paths}{suffix}"


def format_template_detail(report: VerificationReport) -> str:
    """Summarize template-tag integrity check outcome for tables and reports."""
    if report.template_status == "SKIP":
        return "Skipped (no .docx inspected)"
    if report.template_status == "PASS":
        return "0 unrendered markers"
    count = len(report.template_issues)
    locs = ", ".join(dict.fromkeys(issue.location for issue in report.template_issues))
    return f"{count} unrendered marker(s) in {locs}"


def format_pdf_detail(report: VerificationReport) -> str:
    """Summarize PDF page count outcome for tables and reports."""
    if report.pdf_status == "SKIP" or report.pdf_page_count is None:
        return "N/A"
    label = "page" if report.pdf_page_count == 1 else "pages"
    if report.pdf_page_count <= 1:
        return f"{report.pdf_page_count} {label}"
    return f"{report.pdf_page_count} {label} (exceeds 1-page target)"


def format_keyword_detail(report: VerificationReport) -> str:
    """Summarize JD keyword coverage outcome for tables and reports."""
    if report.keyword_status == "SKIP" or report.keyword_coverage is None:
        return "N/A"
    cov = report.keyword_coverage
    if cov.coverage_percent is None:
        return "N/A (0 keywords)"
    return (
        f"{cov.coverage_percent:.1f}% "
        f"({len(cov.matched_keywords)}/{len(cov.jd_keywords)} matched)"
    )


def render_markdown_report(report: VerificationReport) -> str:
    """Render a concise Markdown quality gate report."""
    lines: list[str] = [
        "# Resume Quality Gate Report",
        "",
        f"- **Overall Status**: **{report.overall_status}**",
        f"- **Target**: `{report.target_path}`",
    ]
    if report.resume_name:
        lines.append(f"- **Candidate**: {report.resume_name}")
    if report.docx_path:
        lines.append(f"- **DOCX**: `{report.docx_path}`")
    if report.pdf_path:
        lines.append(f"- **PDF**: `{report.pdf_path}`")
    if report.jd_path:
        lines.append(f"- **Job Description**: `{report.jd_path}`")

    lines.extend(
        [
            "",
            "## Summary",
            "",
            "| Check | Status | Details |",
            "|-------|--------|---------|",
            f"| Grounding | {report.grounding_status} | {format_grounding_detail(report)} |",
            f"| Template Tags | {report.template_status} | {format_template_detail(report)} |",
            f"| PDF Pages | {report.pdf_status} | {format_pdf_detail(report)} |",
            f"| JD Keywords | {report.keyword_status} | {format_keyword_detail(report)} |",
        ]
    )

    if report.grounding_issues:
        lines.extend(["", "## Grounding Findings", ""])
        for issue in report.grounding_issues:
            lines.append(
                f"- `{issue.field_path}`: got `{issue.actual}` (expected {issue.expected})"
            )

    if report.template_issues:
        lines.extend(["", "## Template Tag Findings", ""])
        for issue in report.template_issues:
            lines.append(f"- `{issue.location}` (`{issue.part}`): `{issue.marker}`")

    if report.pdf_page_count is not None:
        label = "page" if report.pdf_page_count == 1 else "pages"
        lines.extend(
            ["", "## PDF Page Count", "", f"- Generated/checked: {report.pdf_page_count} {label}"]
        )
        if report.pdf_page_count > 1:
            qualifier = "FAIL (`--strict`)" if report.strict else "WARN"
            lines.append(f"- {qualifier}: exceeds recommended 1-page length.")

    if report.keyword_coverage is not None:
        cov = report.keyword_coverage
        lines.extend(["", "## JD Keyword Coverage", ""])
        if cov.coverage_percent is None:
            lines.append("- Coverage: **N/A** (0 extractable keywords)")
        else:
            lines.append(
                f"- Coverage: **{cov.coverage_percent:.1f}%** "
                f"({len(cov.matched_keywords)}/{len(cov.jd_keywords)} matched)"
            )
            matched_str = ", ".join(cov.matched_keywords) if cov.matched_keywords else "_None_"
            missing_str = ", ".join(cov.missing_keywords) if cov.missing_keywords else "_None_"
            lines.append(f"- **Matched ({len(cov.matched_keywords)})**: {matched_str}")
            lines.append(f"- **Missing ({len(cov.missing_keywords)})**: {missing_str}")

    lines.append("")
    return "\n".join(lines)


def write_markdown_report(report: VerificationReport, report_path: Path) -> Path:
    """Write the Markdown quality gate report to disk and return its path."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_markdown_report(report), encoding="utf-8")
    return report_path
