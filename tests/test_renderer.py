"""Unit tests for deterministic profile conversion and DOCX rendering."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from resume_forge.renderer import (
    RenderError,
    add_hyperlinks_to_docx_bytes,
    build_render_context,
    find_unrendered_markers,
    format_skill_category,
    load_resume_input,
    master_profile_to_tailored,
    render_resume,
)
from resume_forge.schema import MasterProfile, TailoredResume


def _sample_master_payload() -> dict[str, Any]:
    return {
        "meta": {
            "schema_version": "1.0",
            "owner": "Alex Rivera",
            "years_of_experience": 6,
            "primary_focus": "Backend Engineering",
            "primary_domain": "Cloud Platforms",
            "career_interests": ["Distributed Systems"],
            "secondary_strengths": ["CI/CD & Observability"],
            "description": "Synthetic profile for renderer tests.",
            "tailoring_rules": ["Keep facts grounded."],
            "status": "ready",
        },
        "basics": {
            "name": "Alex Rivera",
            "location": "Austin, TX",
            "email": "alex.rivera@example.com",
            "phone": "+1-555-010-0199",
            "linkedin": "https://www.linkedin.com/in/alex-rivera-example",
            "github": "https://github.com/alex-rivera-example",
            "languages_spoken": ["English", "Spanish"],
            "target_titles": ["Senior Backend Engineer", "Platform Engineer"],
            "google_play_dev": None,
        },
        "summary_pool": {
            "general": "Backend engineer building reliable Python & Go platforms.",
            "platform": "Platform engineer focused on Kubernetes.",
        },
        "skills_pool": {
            "languages": ["Python", "Go"],
            "frameworks_and_libraries": ["FastAPI", "Pydantic"],
        },
        "experience_pool": [
            {
                "id": "exp-1",
                "role": "Senior Engineer",
                "company": "Acme Cloud & Co",
                "company_context": "B2B observability SaaS",
                "location": "Remote",
                "dates": "2022 - Present",
                "bullets": [
                    {
                        "id": "b-1",
                        "tags": ["python"],
                        "text": "Cut latency by 38% via async workers.",
                    }
                ],
            }
        ],
        "projects_pool": [
            {
                "id": "proj-1",
                "name": "Structured Log CLI",
                "type": "Open Source",
                "include_by_default": True,
                "link": "https://github.com/alex-rivera-example/log-cli",
                "tech_stack": ["Python", "Typer"],
                "tags": ["cli"],
                "summary": "Filters NDJSON logs locally.",
            },
            {
                "id": "proj-2",
                "name": "Excluded Side Project",
                "type": "Internal",
                "include_by_default": False,
                "link": None,
                "tech_stack": ["Go"],
                "tags": ["infra"],
                "summary": "Should be omitted when include_by_default is false.",
            },
        ],
        "education": [
            {
                "degree": "B.S. in Computer Science",
                "institution": "State University",
                "location": "Austin, TX",
                "dates": "2015 - 2019",
                "include_by_default": True,
            },
            {
                "degree": "Certificate in Robotics",
                "institution": "Online Institute",
                "location": "Remote",
                "dates": "2014",
                "include_by_default": False,
            },
        ],
        "certifications": ["CKA"],
    }


def _sample_tailored_payload() -> dict[str, Any]:
    return {
        "basics": {
            "name": "Jordan Lee",
            "location": "Seattle, WA",
            "email": "jordan.lee@example.com",
            "phone": "+1-555-019-9999",
            "linkedin": "https://www.linkedin.com/in/jordan-lee-example",
            "github": "https://github.com/jordan-lee-example",
            "languages_spoken": [],
            "target_titles": ["Staff Engineer"],
            "google_play_dev": "https://play.google.com/store/apps/dev?id=12345",
        },
        "target_role": "Staff Platform Engineer",
        "summary_angle": "platform",
        "summary": "Staff engineer specializing in distributed infrastructure.",
        "skills": {
            "Core Languages": ["Python", "Rust"],
        },
        "experience": [
            {
                "id": "exp-1",
                "role": "Staff Engineer",
                "company": "Northstar Systems",
                "company_context": None,
                "location": "Seattle, WA",
                "dates": "2021 - Present",
                "bullets": ["Scaled ingestion to 50k events/sec."],
            }
        ],
        "projects": [],
        "education": [
            {
                "degree": "M.S. Computer Science",
                "institution": "Pacific Tech",
                "location": "Seattle, WA",
                "dates": "2014 - 2016",
                "include_by_default": True,
            }
        ],
        "certifications": [],
        "notes": ["Tailored for platform role."],
    }


def _build_minimal_template(path: Path) -> Path:
    doc = Document()
    doc.add_paragraph("{{ basics.name }}")
    doc.add_paragraph("{%p if target_role %}")
    doc.add_paragraph("{{ target_role }}")
    doc.add_paragraph("{%p endif %}")
    doc.add_paragraph("{{ basics.email }} | {{ basics.linkedin }}")
    doc.add_paragraph("{%p if basics.languages_spoken %}")
    doc.add_paragraph("Languages: {{ basics.languages_spoken | join(', ') }}")
    doc.add_paragraph("{%p endif %}")
    doc.add_paragraph("{{ summary }}")
    doc.add_paragraph("{%p for category, items in skills.items() %}")
    doc.add_paragraph("{{ category }}: {{ items | join(', ') }}")
    doc.add_paragraph("{%p endfor %}")
    doc.add_paragraph("{%p for exp in experience %}")
    doc.add_paragraph("{{ exp.role }} - {{ exp.company }}")
    doc.add_paragraph("{%p for bullet in exp.bullets %}")
    doc.add_paragraph("{{ bullet }}", style="List Bullet")
    doc.add_paragraph("{%p endfor %}")
    doc.add_paragraph("{%p endfor %}")
    doc.add_paragraph("{%p if projects %}")
    doc.add_paragraph("PROJECTS")
    doc.add_paragraph("{%p for proj in projects %}")
    doc.add_paragraph("{{ proj.name }}: {{ proj.summary }}")
    doc.add_paragraph("{%p endfor %}")
    doc.add_paragraph("{%p endif %}")
    doc.add_paragraph("{%p for edu in education %}")
    doc.add_paragraph("{{ edu.degree }} - {{ edu.institution }}")
    doc.add_paragraph("{%p endfor %}")
    doc.add_paragraph("{%p if certifications %}")
    doc.add_paragraph("CERTIFICATIONS: {{ certifications | join(', ') }}")
    doc.add_paragraph("{%p endif %}")
    doc.save(str(path))
    return path


def _extract_body_xml_and_text(docx_path: Path) -> tuple[str, str]:
    doc = Document(str(docx_path))
    text = "\n".join(p.text for p in doc.paragraphs if p.text)
    with zipfile.ZipFile(docx_path) as archive:
        xml_bytes = archive.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    canonical_xml = ET.tostring(root, encoding="unicode")
    return text, canonical_xml


def test_format_skill_category_is_domain_agnostic_and_preserves_precased_labels() -> None:
    # Universal snake_case -> Title Case (and -> &)
    assert format_skill_category("frameworks_and_libraries") == "Frameworks & Libraries"
    assert format_skill_category("patient_care_and_triage") == "Patient Care & Triage"
    assert format_skill_category("electrical_systems") == "Electrical Systems"
    assert format_skill_category("sql_and_apis") == "Sql & Apis"
    assert format_skill_category("core__competencies_") == "Core Competencies"
    assert format_skill_category("and_safety") == "Safety"
    assert format_skill_category("languages") == "Languages"
    assert format_skill_category("ci/cd") == "Ci/Cd"
    assert format_skill_category("ci_cd_and_devops") == "Ci Cd & Devops"
    assert format_skill_category("") == ""
    assert format_skill_category("   ") == ""

    # Pre-cased labels pass through verbatim
    assert format_skill_category("Core Languages") == "Core Languages"
    assert format_skill_category("HVAC") == "HVAC"
    assert format_skill_category("iOS") == "iOS"
    assert format_skill_category("OSHA Compliance") == "OSHA Compliance"
    assert format_skill_category("CI/CD") == "CI/CD"
    assert format_skill_category("AC/DC") == "AC/DC"
    assert format_skill_category("SQL & APIs") == "SQL & APIs"


def test_master_profile_to_tailored_deterministic_selection() -> None:
    profile = MasterProfile.model_validate(_sample_master_payload())
    tailored = master_profile_to_tailored(profile)

    assert tailored.target_role == "Senior Backend Engineer"
    assert tailored.summary_angle == "general"
    assert tailored.summary == "Backend engineer building reliable Python & Go platforms."
    assert list(tailored.skills.keys()) == ["Languages", "Frameworks & Libraries"]
    assert len(tailored.experience) == 1
    assert tailored.experience[0].bullets == ["Cut latency by 38% via async workers."]
    assert [p.name for p in tailored.projects] == ["Structured Log CLI"]
    assert [e.degree for e in tailored.education] == ["B.S. in Computer Science"]
    assert tailored.certifications == ["CKA"]


def test_load_resume_input_supports_master_and_tailored_json(tmp_path: Path) -> None:
    master_file = tmp_path / "master.json"
    master_file.write_text(json.dumps(_sample_master_payload()), encoding="utf-8")
    tailored_file = tmp_path / "tailored.json"
    tailored_file.write_text(json.dumps(_sample_tailored_payload()), encoding="utf-8")

    master_resume, master_kind = load_resume_input(master_file)
    tailored_resume, tailored_kind = load_resume_input(tailored_file)

    assert master_kind == "master_profile"
    assert master_resume.basics.name == "Alex Rivera"
    assert tailored_kind == "tailored_resume"
    assert tailored_resume.basics.name == "Jordan Lee"
    assert tailored_resume.target_role == "Staff Platform Engineer"


def test_build_render_context_serializes_urls_and_verbatim_skills() -> None:
    resume = TailoredResume.model_validate(_sample_tailored_payload())
    context = build_render_context(resume)

    assert isinstance(context["basics"]["linkedin"], str)
    assert isinstance(context["basics"]["google_play_dev"], str)
    assert context["basics"]["languages_display"] == ""
    assert list(context["skills"].keys()) == ["Core Languages"]


def test_render_resume_from_master_and_tailored_and_deterministic(tmp_path: Path) -> None:
    template = _build_minimal_template(tmp_path / "tpl.docx")
    profile = MasterProfile.model_validate(_sample_master_payload())
    tailored_from_master = master_profile_to_tailored(profile)

    out_1 = tmp_path / "nested" / "resume1.docx"
    out_2 = tmp_path / "nested" / "resume2.docx"
    render_resume(tailored_from_master, template, out_1)
    render_resume(tailored_from_master, template, out_2)

    assert out_1.exists()
    text_1, xml_1 = _extract_body_xml_and_text(out_1)
    text_2, xml_2 = _extract_body_xml_and_text(out_2)

    assert text_1 == text_2
    assert xml_1 == xml_2
    assert "Alex Rivera" in text_1
    assert "Senior Backend Engineer" in text_1
    assert "Languages: English, Spanish" in text_1
    assert "Frameworks & Libraries: FastAPI, Pydantic" in text_1
    assert "Acme Cloud & Co" in text_1
    assert "Structured Log CLI" in text_1
    assert "Excluded Side Project" not in text_1
    assert "Certificate in Robotics" not in text_1

    # TailoredResume with empty optional projects/certifications/languages omits them cleanly
    tailored_direct = TailoredResume.model_validate(_sample_tailored_payload())
    out_3 = tmp_path / "tailored.docx"
    render_resume(tailored_direct, template, out_3)
    text_3, _ = _extract_body_xml_and_text(out_3)

    assert "Jordan Lee" in text_3
    assert "Staff Platform Engineer" in text_3
    assert "Core Languages: Python, Rust" in text_3
    assert not any(line.startswith("Languages:") for line in text_3.splitlines())
    assert "PROJECTS" not in text_3
    assert "CERTIFICATIONS:" not in text_3


def test_find_unrendered_markers_detects_body_table_header_footer() -> None:
    doc = Document()
    doc.add_paragraph("Clean paragraph")
    table = doc.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "Leftover {{ table_var }}"
    doc.sections[0].header.paragraphs[0].text = "Header {% if x %}"
    doc.sections[0].footer.paragraphs[0].text = "Footer {{ footer_var }}"

    buf = BytesIO()
    doc.save(buf)

    markers = find_unrendered_markers(buf.getvalue())
    assert any("{{ table_var }}" in m for m in markers)
    assert any("{% if x %}" in m for m in markers)
    assert any("{{ footer_var }}" in m for m in markers)


def test_render_resume_rejects_unrendered_markers_without_overwriting_output(
    tmp_path: Path,
) -> None:
    # A literal Jinja-like marker emitted from a string value (or malformed split tag)
    # must fail pre-write verification without overwriting existing output.
    template = tmp_path / "broken_tpl.docx"
    doc = Document()
    doc.add_paragraph("{{ basics.name }}")
    # Put literal '{{' via Jinja raw block so docxtpl emits '{{ unrendered }}' in output text
    doc.add_paragraph("{% raw %}{{ unrendered_tag }}{% endraw %}")
    doc.save(str(template))

    existing_output = tmp_path / "existing.docx"
    existing_output.write_bytes(b"ORIGINAL_VALID_DOCX")

    resume = TailoredResume.model_validate(_sample_tailored_payload())
    with pytest.raises(RenderError, match="unrendered"):
        render_resume(resume, template, existing_output)

    assert existing_output.read_bytes() == b"ORIGINAL_VALID_DOCX"


def test_render_resume_missing_and_corrupt_template_errors(tmp_path: Path) -> None:
    resume = TailoredResume.model_validate(_sample_tailored_payload())
    out = tmp_path / "out.docx"

    with pytest.raises(RenderError, match="not found"):
        render_resume(resume, tmp_path / "missing.docx", out)

    corrupt = tmp_path / "not_a_docx.docx"
    corrupt.write_text("not a zip archive", encoding="utf-8")
    with pytest.raises(RenderError, match="valid .docx"):
        render_resume(resume, corrupt, out)

    assert not out.exists()


def test_load_resume_input_errors_on_empty_summary_pool_and_bad_json(tmp_path: Path) -> None:
    empty_summary_payload = _sample_master_payload()
    empty_summary_payload["summary_pool"] = {}
    empty_summary_file = tmp_path / "empty_summary.json"
    empty_summary_file.write_text(json.dumps(empty_summary_payload), encoding="utf-8")

    with pytest.raises(RenderError, match="summary_pool"):
        load_resume_input(empty_summary_file)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{invalid", encoding="utf-8")
    with pytest.raises(RenderError, match="Invalid JSON"):
        load_resume_input(bad_json)

    with pytest.raises(RenderError, match="not found"):
        load_resume_input(tmp_path / "does_not_exist.json")


def _extract_hyperlinks(doc_bytes: bytes) -> dict[str, list[tuple[str, str]]]:
    """Return {xml_part_name: [(display_text, target_url), ...]} for external hyperlinks."""
    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    r_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    found: dict[str, list[tuple[str, str]]] = {}

    with zipfile.ZipFile(BytesIO(doc_bytes)) as zf:
        names = set(zf.namelist())
        for name in sorted(names):
            if not name.startswith("word/") or not name.endswith(".xml") or "_rels/" in name:
                continue
            rels_name = f"word/_rels/{Path(name).name}.rels"
            rels_map: dict[str, str] = {}
            if rels_name in names:
                rels_root = ET.fromstring(zf.read(rels_name))
                for rel in rels_root:
                    if rel.attrib.get("Type") == RT.HYPERLINK:
                        rels_map[rel.attrib["Id"]] = rel.attrib["Target"]
            root = ET.fromstring(zf.read(name))
            links: list[tuple[str, str]] = []
            for hl in root.iter(f"{w_ns}hyperlink"):
                rid = hl.attrib.get(f"{r_ns}id")
                target = rels_map.get(rid, "") if rid else ""
                text = "".join(t.text or "" for t in hl.iter(f"{w_ns}t"))
                links.append((text, target))
            if links:
                found[name] = links
    return found


def _doc_to_bytes(doc: Document) -> bytes:
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_add_hyperlinks_body_emails_schemes_punctuation_and_duplicates() -> None:
    doc = Document()
    doc.add_paragraph(
        "Email alex@example.com or mailto:alex@example.com | "
        "https://github.com/alex-dev and http://example.org/docs."
    )
    doc.add_paragraph(
        "See (https://en.wikipedia.org/wiki/Python_(programming_language)), "
        "ftp://files.example.com, javascript:alert(1), github.com/bare, "
        "and repeat https://github.com/alex-dev; done!"
    )
    doc.add_paragraph("")

    out_bytes = add_hyperlinks_to_docx_bytes(_doc_to_bytes(doc))
    links_by_part = _extract_hyperlinks(out_bytes)
    body_links = links_by_part["word/document.xml"]

    assert body_links == [
        ("https://github.com/alex-dev", "https://github.com/alex-dev"),
        ("http://example.org/docs", "http://example.org/docs"),
        (
            "https://en.wikipedia.org/wiki/Python_(programming_language)",
            "https://en.wikipedia.org/wiki/Python_(programming_language)",
        ),
        ("https://github.com/alex-dev", "https://github.com/alex-dev"),
    ]
    all_targets = [target for _, target in body_links]
    assert all("mailto:" not in t and "@" not in t for t in all_targets)

    # Confirm surrounding punctuation stayed as plain text outside hyperlinks.
    parsed = Document(BytesIO(out_bytes))
    assert parsed.paragraphs[0].text.endswith("http://example.org/docs.")
    assert "alex@example.com" in parsed.paragraphs[0].text
    assert "(https://en.wikipedia.org/wiki/Python_(programming_language))," in (
        parsed.paragraphs[1].text
    )
    assert "https://github.com/alex-dev; done!" in parsed.paragraphs[1].text


def test_add_hyperlinks_tables_nested_tables_and_merged_cells() -> None:
    doc = Document()
    table = doc.add_table(rows=2, cols=2)
    merged = table.cell(0, 0).merge(table.cell(0, 1))
    merged.text = "Merged https://merged.example.com and contact@example.com"

    nested_cell = table.cell(1, 0)
    nested_cell.text = "Outer https://outer.example.com"
    inner = nested_cell.add_table(rows=1, cols=1)
    inner.cell(0, 0).text = "Inner http://inner.example.com"
    table.cell(1, 1).text = "Plain text only"

    out_bytes = add_hyperlinks_to_docx_bytes(_doc_to_bytes(doc))
    body_links = _extract_hyperlinks(out_bytes)["word/document.xml"]

    assert body_links == [
        ("https://merged.example.com", "https://merged.example.com"),
        ("https://outer.example.com", "https://outer.example.com"),
        ("http://inner.example.com", "http://inner.example.com"),
    ]


def test_add_hyperlinks_headers_footers_and_no_phantom_parts() -> None:
    # Document without custom headers/footers must not gain header/footer XML parts.
    plain_doc = Document()
    plain_doc.add_paragraph("Visit https://plain.example.com")
    plain_out = add_hyperlinks_to_docx_bytes(_doc_to_bytes(plain_doc))
    with zipfile.ZipFile(BytesIO(plain_out)) as zf:
        header_footer_parts = [
            n
            for n in zf.namelist()
            if n.startswith(("word/header", "word/footer")) and n.endswith(".xml")
        ]
    assert header_footer_parts == []

    # Document with explicit header and footer links gets hyperlinks in each owning part.
    hf_doc = Document()
    hf_doc.add_paragraph("Body https://body.example.com")
    section = hf_doc.sections[0]
    section.header.is_linked_to_previous = False
    section.header.paragraphs[0].text = "Header https://header.example.com | h@example.com"
    section.footer.is_linked_to_previous = False
    section.footer.paragraphs[0].text = "Footer http://footer.example.com"

    hf_out = add_hyperlinks_to_docx_bytes(_doc_to_bytes(hf_doc))
    links_by_part = _extract_hyperlinks(hf_out)

    assert links_by_part["word/document.xml"] == [
        ("https://body.example.com", "https://body.example.com")
    ]
    header_links = [
        item for name, items in links_by_part.items() if "header" in name for item in items
    ]
    footer_links = [
        item for name, items in links_by_part.items() if "footer" in name for item in items
    ]
    assert header_links == [("https://header.example.com", "https://header.example.com")]
    assert footer_links == [("http://footer.example.com", "http://footer.example.com")]


def test_add_hyperlinks_preserves_exact_styling_split_runs_and_existing_links() -> None:
    doc = Document()
    p = doc.add_paragraph()

    # Styled URL split across two runs with distinct colors/bold/italic/underline=False.
    r1 = p.add_run("https://split.")
    r1.font.name = "Georgia"
    r1.font.size = Pt(10.5)
    r1.font.bold = True
    r1.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
    r1.font.underline = False

    r2 = p.add_run("example.com/path")
    r2.font.name = "Georgia"
    r2.font.size = Pt(10.5)
    r2.font.italic = True
    r2.font.color.rgb = RGBColor(0x33, 0x33, 0x33)

    p.add_run(" and existing: ")

    # Pre-existing OOXML hyperlink must NOT be double-wrapped.
    existing_rid = doc.part.relate_to(
        "https://existing.example.com", RT.HYPERLINK, is_external=True
    )
    hl = OxmlElement("w:hyperlink")
    hl.set(qn("r:id"), existing_rid)
    hl_run = OxmlElement("w:r")
    hl_t = OxmlElement("w:t")
    hl_t.text = "https://existing.example.com"
    hl_run.append(hl_t)
    hl.append(hl_run)
    p._p.append(hl)

    p.add_run(" plus https://after.example.com")

    out_bytes = add_hyperlinks_to_docx_bytes(_doc_to_bytes(doc))
    body_links = _extract_hyperlinks(out_bytes)["word/document.xml"]
    assert body_links == [
        ("https://split.example.com/path", "https://split.example.com/path"),
        ("https://existing.example.com", "https://existing.example.com"),
        ("https://after.example.com", "https://after.example.com"),
    ]

    # Verify zero nested <w:hyperlink> elements and exact <w:rPr> preservation on split runs.
    parsed = Document(BytesIO(out_bytes))
    p_elm = parsed.paragraphs[0]._p
    hyperlinks = p_elm.findall(qn("w:hyperlink"))
    assert len(hyperlinks) == 3
    for h_elm in hyperlinks:
        assert h_elm.findall(f".//{qn('w:hyperlink')}") == []

    first_hl_runs = hyperlinks[0].findall(qn("w:r"))
    assert len(first_hl_runs) == 2

    def _rpr_info(r_elm: Any) -> dict[str, Any]:
        rpr = r_elm.find(qn("w:rPr"))
        assert rpr is not None
        fonts = rpr.find(qn("w:rFonts"))
        sz = rpr.find(qn("w:sz"))
        color = rpr.find(qn("w:color"))
        return {
            "font": fonts.get(qn("w:ascii")) if fonts is not None else None,
            "sz": sz.get(qn("w:val")) if sz is not None else None,
            "color": color.get(qn("w:val")) if color is not None else None,
            "bold": rpr.find(qn("w:b")) is not None,
            "italic": rpr.find(qn("w:i")) is not None,
            "u": rpr.find(qn("w:u")).get(qn("w:val")) if rpr.find(qn("w:u")) is not None else None,
        }

    assert _rpr_info(first_hl_runs[0]) == {
        "font": "Georgia",
        "sz": "21",
        "color": "1E3A5F",
        "bold": True,
        "italic": False,
        "u": "none",
    }
    assert _rpr_info(first_hl_runs[1]) == {
        "font": "Georgia",
        "sz": "21",
        "color": "333333",
        "bold": False,
        "italic": True,
        "u": None,
    }


def test_render_resume_creates_clickable_urls_and_leaves_email_plain_text(tmp_path: Path) -> None:
    resume = TailoredResume.model_validate(_sample_tailored_payload())
    template_path = Path("templates/ats_classic.docx")
    output_path = tmp_path / "rendered_links.docx"

    render_resume(resume, template_path, output_path)
    doc_bytes = output_path.read_bytes()
    links = _extract_hyperlinks(doc_bytes).get("word/document.xml", [])
    targets = [target for _, target in links]

    assert str(resume.basics.linkedin) in targets
    assert str(resume.basics.github) in targets
    for project in resume.projects:
        if project.link:
            assert str(project.link) in targets
    assert all("mailto:" not in target for target in targets)
    assert all(str(resume.basics.email) not in target for target in targets)

