from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from kyc_assistant.checklist import classify_answer
from kyc_assistant.models import OpenIssue, Requirement
from kyc_assistant.quality import normalize_acceptance_criteria

SECTION_CATEGORIES = {
    "3.1.2 Software interfaces": {"integration"},
    "3.2 Functional requirements": {"functional", "business"},
    "3.3 Performance requirements": {"performance"},
    "3.6.1 Reliability and availability": {"availability", "reliability"},
    "3.6.2 Security and privacy": {"security", "privacy"},
    "3.6.3 Usability": {"usability"},
    "3.6.4 Maintainability and operations": {"operational"},
    "3.6.5 Audit and reporting": {"audit/reporting", "audit"},
    "3.4 Data and logical database requirements": {"data-management", "data"},
    "3.5 Design constraints and regulatory requirements": {"regulatory"},
}
CATEGORY_ORDER = ["regulatory", "security", "privacy", "performance", "availability", "integration", "data-management", "audit/reporting", "usability", "operational", "functional", "business"]
PLACEHOLDER_TEXT = ("to be confirmed.", "to be confirmed", "add definitions", "no source reference supplied", "approved for the service", "as per policy", "defined by the bank")
GLOSSARY = {
    "SRS": "Software Requirements Specification", "FR": "Functional Requirement", "RTM": "Requirements Traceability Matrix",
    "KYC": "Know Your Customer", "CKYC": "Central Know Your Customer", "PAN": "Permanent Account Number",
    "OTP": "One-Time Password", "RBI": "Reserve Bank of India", "RTO": "Recovery Time Objective", "RPO": "Recovery Point Objective",
}


def _text(value: Any) -> str:
    if value is None: return ""
    if isinstance(value, (list, tuple, set)): return "; ".join(_text(v) for v in value if v is not None)
    return str(value)


def _issue_dict(issue: Any) -> dict[str, str]:
    if isinstance(issue, dict): return {k: _text(v) for k, v in issue.items()}
    if hasattr(issue, "model_dump"): return {k: _text(v) for k, v in issue.model_dump().items()}
    return {"issue_id": "", "topic": str(issue), "description": str(issue), "suggested_owner": "Product owner", "target_gate": "Before pilot"}


def _primary_category(requirement: Requirement) -> str:
    cats = {c.lower() for c in requirement.categories}
    return next((c for c in CATEGORY_ORDER if c in cats), next(iter(cats), "functional"))


def _requirements_for(requirements: list[Requirement], categories: set[str]) -> list[Requirement]:
    return [r for r in requirements if _primary_category(r) in categories]


def _add_requirement_table(doc, requirements: list[Requirement], issue_ref: str = "") -> None:
    if not requirements:
        doc.add_paragraph("No requirements in this category." + (f" See {issue_ref} for unresolved decisions." if issue_ref else ""))
        return
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for cell, label in zip(table.rows[0].cells, ["ID", "Requirement", "Priority", "Acceptance criteria"]): cell.text = label
    for req in requirements:
        cells = table.add_row().cells
        for cell, value in zip(cells, [req.requirement_id, req.statement, req.priority.upper(), "\n".join(req.acceptance_criteria)]): cell.text = value


def _verification_method(requirement: Requirement) -> str:
    category = _primary_category(requirement)
    if category in {"security", "privacy", "regulatory", "audit/reporting"}: return "Inspection and test"
    if category in {"performance", "availability"}: return "Measurement and test"
    if category == "usability": return "Demonstration with representative users"
    return "Test against acceptance criteria"


def _derive_open_issues(answers: dict[str, str], open_issues: list[Any] | None, denied: list[Requirement], requirements: list[Requirement] | None = None) -> list[dict[str, str]]:
    issues = [_issue_dict(item) for item in (open_issues or [])]
    next_id = len(issues) + 1
    existing = {item.get("topic", "").casefold() for item in issues}
    for topic, answer in answers.items():
        status = classify_answer(answer)
        if status == "vague" and topic.casefold() not in existing:
            owner = "Bank compliance owner" if any(w in topic.lower() for w in ("country", "regulat", "compliance", "retention")) else "Service owner" if any(w in topic.lower() for w in ("performance", "availability", "uptime")) else "Product owner"
            issues.append({"issue_id": f"OI-{next_id:02d}", "topic": topic, "description": f"The project decision for {topic} is not yet known.", "suggested_owner": owner, "target_gate": "Before pilot"})
            existing.add(topic.casefold()); next_id += 1
    for req in denied:
        issues.append({"issue_id": f"OI-{next_id:02d}", "topic": f"Denied requirement {req.requirement_id}", "description": f"Requirement denied: {req.statement}. Reason: {req.review_note or 'No reason recorded'}", "suggested_owner": "Product owner", "target_gate": "Before scope baseline"})
        next_id += 1
    for req in [r for r in denied if r.quality_flags]:
        issues.append({"issue_id": f"OI-{next_id:02d}", "topic": f"Quality review {req.requirement_id}", "description": "; ".join(req.quality_flags), "suggested_owner": "Requirements owner", "target_gate": "Before requirement approval"})
        next_id += 1
    for req in (requirements or []):
        if req.quality_flags or req.confidence < .4:
            description = "; ".join(req.quality_flags) or f"Confidence is {req.confidence:.2f}; confirm the requirement with its source."
            issues.append({"issue_id": f"OI-{next_id:02d}", "topic": f"Review {req.requirement_id}", "description": description, "suggested_owner": "Requirements owner", "target_gate": "Before requirements baseline"})
            next_id += 1
    return issues


def validate_srs(requirements: list[Requirement], answers: dict[str, str] | None = None, open_issues: list[Any] | None = None) -> dict[str, Any]:
    answers, open_issues = answers or {}, [_issue_dict(item) for item in (open_issues or [])]
    issues: list[str] = []
    ids = [req.requirement_id for req in requirements]
    if len(ids) != len(set(ids)): issues.append("Requirement IDs must be unique.")
    for req in requirements:
        if not req.source: issues.append(f"{req.requirement_id} has no source.")
        if not req.acceptance_criteria: issues.append(f"{req.requirement_id} has no acceptance criteria.")
        if any(phrase in req.statement.lower() for phrase in PLACEHOLDER_TEXT): issues.append(f"{req.requirement_id} contains placeholder wording.")
        if "tbd" in req.statement.lower(): issues.append(f"{req.requirement_id} contains TBD in its requirement text.")
    issue_topics = " ".join(f"{i.get('topic', '')} {i.get('description', '')}" for i in open_issues).lower()
    for topic, answer in answers.items():
        if classify_answer(answer) == "vague" and topic.lower() not in issue_topics:
            issues.append(f"Unresolved answer '{topic}' has no open issue.")
    return {"ok": not issues, "issues": issues}


def generate_srs(path: Path, scenario: str, requirements: list[Requirement], ranking: list[dict], rationale: str, workflow: list[dict], answers: dict[str, str] | None = None, domain: str = "General banking project", *, answers_by_topic: dict[str, str] | None = None, open_issues: list[Any] | None = None, exclusions: list[str] | None = None, denied: list[Requirement] | None = None, factors: dict[str, Any] | None = None, baseline_approved: bool = False) -> dict[str, Any]:
    from docx import Document
    from docx.shared import Inches, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    answers = answers_by_topic or answers or {}
    exclusions = exclusions or []
    denied = denied or []
    approved = [r for r in requirements if r.approval_status == "accepted"]
    for req in approved:
        req.acceptance_criteria = normalize_acceptance_criteria(req.statement, req.acceptance_criteria)
    issues = _derive_open_issues(answers, open_issues, denied, approved)
    validation = validate_srs(approved, answers, issues)
    today = date.today().isoformat()
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(.65); section.bottom_margin = Inches(.65); section.left_margin = Inches(.7); section.right_margin = Inches(.7)
    doc.styles["Normal"].font.name = "Arial"; doc.styles["Normal"].font.size = Pt(9)
    title = doc.add_heading("Software Requirements Specification", 0); title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle = doc.add_paragraph(f"{domain} · Version 1.0 · {today}"); subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    status = "Approved baseline" if baseline_approved else "Draft for review"
    doc.add_paragraph(f"Document status: {status}" + (f" · Approved on {today}" if baseline_approved else ""))
    header = section.header.paragraphs[0]; header.text = f"{domain} | SRS v1.0"
    footer = section.footer.paragraphs[0]; footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run("Page ")
    field = OxmlElement("w:fldSimple"); field.set(qn("w:instr"), "PAGE"); footer._p.append(field)

    doc.add_heading("1 Introduction", level=1)
    doc.add_heading("1.1 Purpose", level=2)
    doc.add_paragraph(f"This specification records the reviewed requirements and acceptance basis for {domain.lower()}. It gives product, engineering, testing and operations stakeholders a shared reference for design, delivery and validation.")
    doc.add_heading("1.2 Scope", level=2); doc.add_paragraph(scenario.strip() or "Project scope is recorded through the accepted requirements.")
    doc.add_paragraph("Exclusions: " + ("; ".join(exclusions) if exclusions else "No exclusions were recorded."))
    doc.add_heading("1.3 Definitions", level=2); doc.add_paragraph("SRS: Software Requirements Specification. Requirement IDs identify reviewed statements and are used in verification and traceability.")
    used_text = " ".join([scenario] + [r.statement for r in approved] + list(answers.values())).upper()
    doc.add_heading("1.4 References", level=2)
    references = sorted({str(ev.get("title")) for r in approved for ev in r.evidence if ev.get("title")})
    doc.add_paragraph("Project brief and clarification answers." + (" Knowledge-base sources: " + "; ".join(references) + "." if references else ""))
    doc.add_heading("1.5 Overview", level=2); doc.add_paragraph("Section 2 describes the product and constraints. Section 3 specifies system requirements. Sections 4 and 5 record delivery and verification. Sections 6 and 7 provide traceability and unresolved decisions.")

    doc.add_heading("2 Overall Description", level=1)
    doc.add_heading("2.1 Product perspective", level=2); doc.add_paragraph(f"The product is defined by the project brief for {domain.lower()}. Interfaces and dependencies are stated only where supplied by project stakeholders.")
    doc.add_heading("2.2 Product functions", level=2)
    table = doc.add_table(rows=1, cols=3); table.style = "Table Grid"
    for cell, val in zip(table.rows[0].cells, ["Requirement group", "Count", "IDs"]): cell.text = val
    for category in sorted({c for r in approved for c in r.categories}):
        selected = [r for r in approved if category in r.categories]
        row = table.add_row().cells
        for cell, val in zip(row, [category, str(len(selected)), ", ".join(r.requirement_id for r in selected)]): cell.text = val
    if not approved: doc.add_paragraph("No requirements have been accepted yet.")
    doc.add_heading("2.3 User classes", level=2)
    role_answer = next((a for q, a in answers.items() if any(term in q.lower() for term in ("role", "who will use", "user"))), None)
    doc.add_paragraph(role_answer or "Not yet decided (see open issue for user roles)." if issues and any("role" in i.get("topic", "").lower() for i in issues) else (role_answer or "User classes are described in the accepted requirements and project brief."))
    doc.add_heading("2.4 Operating environment", level=2)
    channel_answer = next((a for q, a in answers.items() if any(term in q.lower() for term in ("channel", "device", "platform", "environment"))), None)
    doc.add_paragraph(channel_answer or "The operating environment is limited to channels and platforms explicitly stated in the project brief and accepted requirements.")
    doc.add_heading("2.5 Constraints", level=2); doc.add_paragraph("Constraints are limited to the accepted requirements and confirmed stakeholder answers. No external provider, target or regulation is assumed.")
    doc.add_heading("2.6 Assumptions, dependencies and exclusions", level=2)
    doc.add_paragraph("Exclusions: " + ("; ".join(exclusions) if exclusions else "No exclusions were recorded."))
    deps = [f"{q}: {a}" for q, a in answers.items() if classify_answer(a) == "answered" and any(term in q.lower() for term in ("integrat", "system", "connect", "consent", "retention", "rule"))]
    for item in deps: doc.add_paragraph(item, style="List Bullet")
    if not deps: doc.add_paragraph("No additional assumptions or dependencies were confirmed.")

    doc.add_heading("3 Specific Requirements", level=1)
    issue_pointer = "See Section 7"
    doc.add_heading("3.1 External interfaces", level=2)
    doc.add_paragraph("External interfaces are specified in the subsections below. Exact interface details remain open where not stated by the project owner.")
    doc.add_heading("3.1.1 User interfaces", level=3)
    doc.add_paragraph("User-facing functional behavior is specified under 3.2; usability requirements are specified under 3.6.3.")
    doc.add_heading("3.1.2 Software interfaces", level=3)
    _add_requirement_table(doc, _requirements_for(approved, SECTION_CATEGORIES["3.1.2 Software interfaces"]), issue_pointer)
    doc.add_heading("3.1.3 Communications interfaces", level=3)
    doc.add_paragraph("Communication protocols, payload formats and service targets are not specified unless included in accepted integration requirements.")
    for section_name, categories in SECTION_CATEGORIES.items():
        if section_name == "3.1.2 Software interfaces":
            continue
        if section_name.startswith("3.6.") and not any(p.text == "3.6 Software system attributes" for p in doc.paragraphs):
            doc.add_heading("3.6 Software system attributes", level=2)
        doc.add_heading(section_name, level=2)
        section_reqs = _requirements_for(approved, categories)
        # Only primary-category placement is allowed; avoid repeating a multi-category requirement.
        section_reqs = [r for r in section_reqs if _primary_category(r) in categories]
        _add_requirement_table(doc, section_reqs, issue_pointer)
    doc.add_heading("4 SDLC recommendation and rationale", level=1)
    if ranking:
        table = doc.add_table(rows=1, cols=3); table.style = "Table Grid"
        for c, v in zip(table.rows[0].cells, ["Rank", "Model", "Fit score"]): c.text = v
        for idx, item in enumerate(ranking, 1):
            row = table.add_row().cells
            for c, v in zip(row, [str(idx), item["model"], f"{item['score']}%"]): c.text = v
        doc.add_paragraph(rationale or "No rationale was recorded.")
    else: doc.add_paragraph("No delivery model has been recommended.")
    doc.add_heading("Project factors", level=2)
    for factor, value in (factors or {}).items(): doc.add_paragraph(f"{factor.replace('_', ' ').title()}: {value}.", style="List Bullet")
    for phase in workflow:
        if not isinstance(phase, dict): continue
        doc.add_heading(str(phase.get("phase") or phase.get("title") or "Delivery phase"), level=2)
        for key, label in (("entry_criteria", "Entry"), ("exit_criteria", "Exit"), ("approval_gate", "Approval gate")):
            if phase.get(key): doc.add_paragraph(f"{label}: {_text(phase[key])}")
        activities = phase.get("activities", [])
        for activity in activities:
            doc.add_paragraph(_text(activity.get("activity")) + (f" (Owner: {_text(activity.get('role'))}; deliverables: {_text(activity.get('deliverables'))}; controls: {_text(activity.get('controls'))})" if isinstance(activity, dict) else _text(activity)), style="List Bullet")

    doc.add_heading("5 Verification and acceptance", level=1)
    verification = doc.add_table(rows=1, cols=4); verification.style = "Table Grid"
    for c, v in zip(verification.rows[0].cells, ["Requirement ID", "Acceptance criteria", "Method", "Status"]): c.text = v
    for req in approved:
        row = verification.add_row().cells
        for c, v in zip(row, [req.requirement_id, "\n".join(req.acceptance_criteria), _verification_method(req), "Accepted for baseline"]): c.text = v
    if not approved: doc.add_paragraph("No accepted requirements are ready for verification.")

    doc.add_heading("6 Requirements traceability matrix", level=1)
    matrix = doc.add_table(rows=1, cols=7); matrix.style = "Table Grid"
    for c, v in zip(matrix.rows[0].cells, ["Req ID", "Source", "KB evidence", "Regulations", "Criteria count", "Verification method", "Status"]): c.text = v
    for req in approved:
        row = matrix.add_row().cells
        for c, v in zip(row, [req.requirement_id, req.source or "Not recorded", ", ".join(req.citations) or "No KB evidence (project-specific requirement)", ", ".join(req.applicable_regulations) or "None identified", str(len(req.acceptance_criteria)), _verification_method(req), "Accepted"]): c.text = v
    if not approved: doc.add_paragraph("No accepted requirements are available for traceability.")

    doc.add_heading("7 Open issues, assumptions and exclusions", level=1)
    issue_table = doc.add_table(rows=1, cols=5); issue_table.style = "Table Grid"
    for c, v in zip(issue_table.rows[0].cells, ["ID", "Topic", "What is missing", "Suggested owner", "Needed before"]): c.text = v
    for item in issues:
        row = issue_table.add_row().cells
        for c, v in zip(row, [item.get("issue_id") or f"OI-{issues.index(item)+1:02d}", item.get("topic", "Open decision"), item.get("description", "Decision needed"), item.get("suggested_owner", "Product owner"), item.get("target_gate", "Before pilot")]): c.text = v
    if not issues: doc.add_paragraph("No open issues were recorded.")
    doc.add_paragraph("Exclusions: " + ("; ".join(exclusions) if exclusions else "No exclusions were recorded."))
    doc.add_heading("Appendix A Glossary", level=1)
    glossary = [(term, meaning) for term, meaning in GLOSSARY.items() if term in used_text]
    for term, meaning in glossary: doc.add_paragraph(f"{term}: {meaning}", style="List Bullet")
    if not glossary: doc.add_paragraph("No project-specific acronyms were identified.")
    doc.add_heading("Appendix B Revision history and approvals", level=1)
    history = doc.add_table(rows=1, cols=4); history.style = "Table Grid"
    for c, v in zip(history.rows[0].cells, ["Version", "Date", "Change", "Approval"]): c.text = v
    row = history.add_row().cells
    for c, v in zip(row, ["1.0", today, "Initial generated draft", "Approved by project owner" if baseline_approved else "Pending project owner review"]): c.text = v

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    validation = validate_srs(approved, answers, issues)
    return {"path": str(path), "requirements": len(approved), "traceability_coverage": sum(bool(r.source and r.acceptance_criteria and r.citations) for r in approved) / max(len(approved), 1), "validation_pass": validation["ok"], "validation": validation, "open_issues": len(issues)}
