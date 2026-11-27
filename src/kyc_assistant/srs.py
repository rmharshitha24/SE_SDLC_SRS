from pathlib import Path
from collections import defaultdict
from kyc_assistant.models import Requirement

SECTIONS = [
    "1 Introduction", "1.1 Purpose", "1.2 Scope", "1.3 Definitions, Acronyms, and Abbreviations", "1.4 References", "1.5 Document Overview",
    "2 Overall Description", "2.1 Product Perspective", "2.2 Product Functions", "2.3 User Classes and Characteristics", "2.4 Operating Environment", "2.5 Design and Implementation Constraints", "2.6 User Documentation", "2.7 Assumptions and Dependencies",
    "3 External Interface Requirements", "3.1 User Interfaces", "3.2 Software Interfaces", "3.3 Communications Interfaces",
    "4 System Features and Functional Requirements", "5 Nonfunctional Requirements", "5.1 Performance Requirements", "5.2 Safety and Reliability Requirements", "5.3 Security and Privacy Requirements", "5.4 Availability and Recoverability", "5.5 Usability and Accessibility", "5.6 Maintainability and Supportability", "5.7 Data Management Requirements", "6 Business Rules and Regulatory Considerations", "7 Verification and Acceptance", "8 SDLC Recommendation", "9 Requirements Traceability Matrix", "10 Open Issues and Decisions", "Appendix A: Glossary"
]

CATEGORY_HINTS = {
    "functional": "Functional and Business Requirements", "business": "Functional and Business Requirements",
    "security": "Security, Privacy, and Risk Requirements", "privacy": "Security, Privacy, and Risk Requirements", "regulatory": "Security, Privacy, and Risk Requirements",
    "performance": "Performance, Availability, and Recovery Requirements", "availability": "Performance, Availability, and Recovery Requirements", "reliability": "Performance, Availability, and Recovery Requirements",
    "integration": "External Interface and Integration Requirements", "interface": "External Interface and Integration Requirements",
    "data-management": "Data and Records Requirements", "data": "Data and Records Requirements",
    "audit/reporting": "Audit and Reporting Requirements", "audit": "Audit and Reporting Requirements",
    "usability": "Usability and Accessibility Requirements", "operational": "Operations and Support Requirements",
}

def _workflow_text(value):
    if isinstance(value, (list, tuple, set)):
        return "; ".join(str(item) for item in value)
    return str(value or "")

def _add_bullets(doc, values, fallback):
    values = [str(x) for x in values if str(x).strip()]
    if not values:
        values = [fallback]
    for value in values:
        doc.add_paragraph(value, style="List Bullet")

def _add_req_table(doc, requirements):
    table = doc.add_table(rows=1, cols=5)
    table.style = "Table Grid"
    headers = ["ID / Priority", "Requirement shall", "Source / rationale", "Acceptance criteria / dependencies", "Evidence / rules"]
    for cell, label in zip(table.rows[0].cells, headers):
        cell.text = label
    for req in requirements:
        cells = table.add_row().cells
        values = [
            f"{req.requirement_id}\n{req.priority.upper()}", req.statement,
            f"Source: {req.source or 'Stakeholder input (detail not recorded)'}\nRationale: {req.business_justification or 'Confirm with stakeholder.'}",
            "Acceptance:\n" + ("\n".join(f"• {criterion}" for criterion in req.acceptance_criteria) or "To be confirmed.") + "\nDependencies: " + (", ".join(req.dependencies) or "None identified"),
            "; ".join(req.citations + req.applicable_regulations) or "No source reference supplied.",
        ]
        for cell, value in zip(cells, values):
            cell.text = value
    return table

def generate_srs(path: Path, scenario: str, requirements: list[Requirement], ranking: list[dict], rationale: str, workflow: list[dict], answers: dict[str, str] | None = None, domain: str = "General banking project") -> dict:
    from docx import Document
    from docx.shared import Inches, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    answers = answers or {}
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(.65)
    section.bottom_margin = Inches(.65)
    section.left_margin = Inches(.7)
    section.right_margin = Inches(.7)
    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(9)

    title = doc.add_heading("Software Requirements Specification", 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle = doc.add_paragraph("IEEE-style structure · Banking project requirements baseline")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(f"Project area(s): {domain}")
    doc.add_paragraph("Document status: Draft for stakeholder review" if not all(r.approval_status == "accepted" for r in requirements) else "Document status: Approved requirement baseline")
    doc.add_paragraph("Version: 1.0 | Prepared by: Requirements Engineering Assistant | Approval authority: Project stakeholders")
    doc.add_heading("Document Control", level=1)
    control = doc.add_table(rows=1, cols=4); control.style = "Table Grid"
    for cell, text in zip(control.rows[0].cells, ["Version", "Date", "Change", "Approval"]): cell.text = text
    row = control.add_row().cells
    for cell, text in zip(row, ["1.0", "Generated on issue", "Initial reviewed requirements baseline", "Pending stakeholder sign-off"]): cell.text = text

    approved = [r for r in requirements if r.approval_status == "accepted"]
    denied = [r for r in requirements if r.approval_status == "rejected"]
    groups = defaultdict(list)
    for req in approved:
        group = next((CATEGORY_HINTS[c.lower()] for c in req.categories if c.lower() in CATEGORY_HINTS), "Other Project Requirements")
        groups[group].append(req)

    text_sections = {
        "1.1 Purpose": f"This Software Requirements Specification (SRS) defines the reviewed functional and quality requirements for {domain.lower()}. It provides a shared basis for design, implementation, verification, estimation, and change control. It follows a conventional IEEE-style SRS organization; it is a project document and must be reviewed by the responsible stakeholders.",
        "1.2 Scope": f"Project brief: {scenario}\n\nThe product boundary, included channels, organizational entities, geographic scope, and release boundaries must be confirmed where not explicit in the approved requirements.",
        "1.3 Definitions, Acronyms, and Abbreviations": "SRS — Software Requirements Specification; FR — Functional Requirement; NFR — Nonfunctional Requirement; RTM — Requirements Traceability Matrix; TBD — To Be Determined. Add project-specific banking, transaction, role, and system terms before baseline approval.",
        "1.4 References": "Project brief, clarification responses, accepted requirements, and any source references listed with individual requirements.",
        "1.5 Document Overview": "Section 2 describes the product context and constraints. Section 3 describes external interfaces. Sections 4–6 specify functional, quality, data, business, and compliance requirements. Sections 7–9 cover verification, the selected lifecycle, and traceability. Section 10 records unresolved decisions.",
        "2.1 Product Perspective": "The product is a banking solution within an existing organizational and technology environment. Confirm authoritative systems of record, upstream and downstream services, vendor boundaries, manual processes, and migration needs before design approval.",
        "2.2 Product Functions": f"The approved register contains {len(approved)} requirements across {len(groups)} categories. The system is expected to support only the functions represented by accepted requirements in Section 4 and the associated interfaces in Section 3.",
        "2.3 User Classes and Characteristics": "Expected user classes may include customers or applicants, bank operations staff, reviewers/approvers, administrators, auditors, support personnel, and service integrations. Confirm each role’s tasks, access level, training needs, and separation-of-duties rules.",
        "2.4 Operating Environment": "Confirm web/mobile/branch channels, supported browsers and devices, hosting model, network conditions, deployment environments, identity provider, and operational monitoring arrangements. Values not stated in the brief remain TBD.",
        "2.5 Design and Implementation Constraints": "The solution follows the approved architecture, security controls, banking policies, jurisdictional rules, data residency needs, interface contracts, and delivery constraints recorded for the project.",
        "2.6 User Documentation": "Provide role-appropriate help, operating procedures, administrator guidance, support runbooks, and release notes as confirmed by the product owner. Documentation formats and languages are TBD unless specified.",
        "2.7 Assumptions and Dependencies": "Clarification responses are recorded below. Any assumption is provisional until its named owner confirms it. Dependencies may include identity services, core banking, payment/credit networks, document services, notification providers, and data sources where applicable.",
        "3.1 User Interfaces": "The user interface must implement the accepted user-facing requirements and meet the usability and accessibility needs of the intended roles. Screen inventory, supported languages, accessibility target, and design system are TBD if not specified.",
        "3.2 Software Interfaces": "Interfaces must be defined through approved contracts covering purpose, owner, authentication, request/response fields, validation, error handling, versioning, timeouts, retries, and audit needs. Exact systems and API contracts are TBD where absent.",
        "3.3 Communications Interfaces": "Confirm protocols, encryption in transit, network zones, asynchronous messaging needs, payload limits, and failure/retry behavior for every external connection. No protocol or vendor is assumed by this SRS unless an accepted requirement states it.",
        "5.1 Performance Requirements": "Only measurable targets stated in accepted requirements are binding. Define expected transaction volumes, peak load, concurrent users, response-time percentiles, batch windows, and capacity growth before performance testing; unspecified values are TBD.",
        "5.2 Safety and Reliability Requirements": "The solution should prevent incomplete or inconsistent business transactions and provide controlled error handling. Confirm business-critical failure modes, reconciliation controls, data consistency expectations, and operational escalation paths.",
        "5.3 Security and Privacy Requirements": "Apply least privilege, strong authentication, secure session handling, protected secrets, encryption, secure development, monitoring, and privacy controls as required by approved policy and accepted requirements. Confirm data classification, threat model, consent, retention, deletion, and incident-response obligations with owners.",
        "5.4 Availability and Recoverability": "Define service hours, availability objective, planned maintenance, backup frequency, recovery time objective (RTO), recovery point objective (RPO), failover, and degraded-mode behavior with service owners. Values not present in the brief are TBD.",
        "5.5 Usability and Accessibility": "The product should support the tasks of each confirmed user class with understandable feedback, validation, and recovery from common errors. Confirm accessibility standards, supported languages, and usability acceptance measures.",
        "5.6 Maintainability and Supportability": "Define environments, deployment and rollback procedures, logging/monitoring, support ownership, incident severity, patching, configuration management, and maintenance windows with engineering and operations owners.",
        "5.7 Data Management Requirements": "Define data ownership, source of truth, data dictionary, quality checks, classification, consent/legal basis, retention and disposal, audit history, migration, reconciliation, residency, and backup requirements. Unspecified values must be resolved before production approval.",
        "6 Business Rules and Regulatory Considerations": "This section records the business rules and regulatory controls included in the accepted requirements. Each mapping is linked to its requirement and source so the project team can maintain it through delivery.",
        "7 Verification and Acceptance": "Each accepted requirement must be verified against its stated acceptance criteria. Verification methods may include inspection, analysis, demonstration, and test. Test data must be synthetic or appropriately approved. Trace failed tests to requirement IDs, record defects, and obtain stakeholder sign-off for the release baseline.",
        "10 Open Issues and Decisions": "Resolve each TBD, assumption, dependency, and low-confidence item with an owner and target date before the affected design or release gate. Denied requirements are excluded from this baseline and listed for review history.",
        "Appendix A: Glossary": "Add definitions for project-specific products, roles, transaction states, systems, controls, and acronyms before baseline approval.",
    }

    for title_text in SECTIONS:
        level = 1 if title_text.split()[0].rstrip(".").isdigit() and title_text.count(".") == 0 else 2
        doc.add_heading(title_text, level=level)
        if title_text in text_sections:
            for para in text_sections[title_text].split("\n\n"):
                doc.add_paragraph(para)
        if title_text == "2.7 Assumptions and Dependencies":
            _add_bullets(doc, [f"Clarification: {q} — Answer: {a}" for q, a in answers.items()], "No clarification answers recorded.")
        if title_text == "4 System Features and Functional Requirements":
            doc.add_paragraph("Each row is an individually reviewed requirement. The wording, rationale, source, acceptance criteria, dependencies, and evidence are retained for implementation and verification.")
            for group, items in groups.items():
                doc.add_heading(group, level=3)
                for req in items:
                    doc.add_heading(f"{req.requirement_id} · {req.priority.upper()}", level=4)
                    doc.add_paragraph(req.statement)
                    doc.add_paragraph("Rationale: " + (req.business_justification or "Confirm with stakeholder."))
                    doc.add_paragraph("Source: " + (req.source or "Stakeholder input (detail not recorded)"))
                    _add_bullets(doc, req.acceptance_criteria, "Acceptance criteria to be confirmed.")
                    doc.add_paragraph("Dependencies: " + (", ".join(req.dependencies) or "None identified"))
                    doc.add_paragraph("Evidence: " + ("; ".join(req.citations + req.applicable_regulations) or "No citation supplied; reviewer confirmation required."))
            if not approved:
                doc.add_paragraph("No accepted requirements are present.")
        if title_text == "6 Business Rules and Regulatory Considerations":
            rules = [r for r in approved if r.applicable_regulations or r.citations]
            if rules:
                table = doc.add_table(rows=1, cols=4); table.style = "Table Grid"
                for cell, label in zip(table.rows[0].cells, ["Requirement", "Applicable rules stated", "Evidence citations", "Review status"]): cell.text = label
                for req in rules:
                    cells = table.add_row().cells
                    for cell, value in zip(cells, [req.requirement_id, "; ".join(req.applicable_regulations) or "Not specified", "; ".join(req.citations) or "No source reference", "Included in accepted requirement set"]): cell.text = value
            else:
                doc.add_paragraph("No specific regulatory mappings are included because none were identified in the accepted requirements.")
        if title_text == "7 Verification and Acceptance":
            doc.add_paragraph("The acceptance criteria listed in Section 4 form the requirement-level acceptance basis. Any criteria that remain qualitative or TBD must be made measurable before test execution.")
            _add_bullets(doc, [f"{r.requirement_id}: {criterion}" for r in approved for criterion in r.acceptance_criteria], "No requirement-level acceptance criteria are recorded.")
        if title_text == "8 SDLC Recommendation":
            chosen = ranking[0]["model"] if ranking else "Not selected"
            doc.add_paragraph(f"Recommended model: {chosen}.")
            doc.add_paragraph(rationale or "No project-specific rationale was supplied.")
            if ranking:
                table = doc.add_table(rows=1, cols=3); table.style = "Table Grid"
                for cell, label in zip(table.rows[0].cells, ["Rank", "Model", "Relative fit"]): cell.text = label
                for index, item in enumerate(ranking, 1):
                    cells = table.add_row().cells
                    for cell, value in zip(cells, [str(index), str(item.get("model", "")), f"{item.get('score', 0)}%"]): cell.text = value
            for index, phase in enumerate(workflow, 1):
                if isinstance(phase, dict):
                    doc.add_heading(str(phase.get("title") or phase.get("phase") or phase.get("name") or f"Phase {index}"), level=3)
                    entries = phase.get("activities") or phase.get("items") or phase.get("tasks") or []
                    if isinstance(entries, (dict, str)): entries = [entries]
                    for entry in entries:
                        if isinstance(entry, dict):
                            details = []
                            if entry.get("role"): details.append("Owner: " + str(entry["role"]))
                            if entry.get("deliverables"): details.append("Deliverables: " + _workflow_text(entry["deliverables"]))
                            if entry.get("controls"): details.append("Controls: " + _workflow_text(entry["controls"]))
                            doc.add_paragraph(str(entry.get("activity") or entry.get("name") or entry.get("task") or "Activity") + (" (" + "; ".join(details) + ")" if details else ""), style="List Bullet")
                        else: doc.add_paragraph(str(entry), style="List Bullet")
                else: doc.add_paragraph(str(phase), style="List Bullet")
        if title_text == "9 Requirements Traceability Matrix":
            _add_req_table(doc, approved)
        if title_text == "10 Open Issues and Decisions":
            _add_bullets(doc, [f"{r.requirement_id}: {a}" for r in approved for a in r.assumptions], "No requirement assumptions recorded.")
            if denied:
                doc.add_paragraph(f"{len(denied)} requirement(s) were denied and are excluded from this SRS baseline: " + ", ".join(r.requirement_id for r in denied))
            _add_bullets(doc, [f"{r.requirement_id}: no source reference was supplied." for r in approved if not r.citations], "Source references are recorded where available.")

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    traceable = sum(bool(r.source and r.acceptance_criteria and r.citations) for r in approved)
    coverage = traceable / max(len(approved), 1)
    valid = bool(approved) and all(r.requirement_id and r.source and r.acceptance_criteria for r in approved)
    return {"path": str(path), "requirements": len(approved), "traceability_coverage": coverage, "validation_pass": valid}
