from pathlib import Path
from kyc_assistant.models import Requirement

SECTIONS=["1 Introduction","1.1 Purpose","1.2 Scope","1.3 Definitions and Acronyms","1.4 References","1.5 Overview","2 Overall Description","2.1 Product Perspective","2.2 Product Functions","2.3 User Classes","2.4 Operating Environment","2.5 Constraints","2.6 Assumptions and Dependencies","3 Specific Requirements","3.1 Functional Requirements","3.2 External Interface Requirements","3.3 Performance Requirements","3.4 Security and Privacy Requirements","3.5 Regulatory Requirements","3.6 Availability and Reliability","3.7 Data Management","4 SDLC Recommendation","5 Requirements Traceability Matrix","6 Compliance Control Mapping","7 Open Issues","Appendix A: Glossary"]
def generate_srs(path: Path, scenario: str, requirements: list[Requirement], ranking: list[dict], rationale: str, workflow: list[dict], answers: dict[str,str] | None=None) -> dict:
    from docx import Document
    from docx.shared import Inches, Pt
    doc=Document(); sec=doc.sections[0]; sec.top_margin=Inches(.7); sec.bottom_margin=Inches(.7)
    doc.add_heading("Software Requirements Specification",0); doc.add_paragraph("Customer Onboarding and KYC Requirements Engineering Assistant")
    data={"1 Introduction":scenario,"1.1 Purpose":"Define validated requirements for the proposed customer onboarding and KYC system.","1.2 Scope":scenario,"1.3 Definitions and Acronyms":"KYC: Know Your Customer; VCIP: Video-based Customer Identification Process; CKYC: Central KYC Records Registry.","1.4 References":"Knowledge-base evidence is cited per requirement. Regulatory clauses must be verified against current official sources.","1.5 Overview":"This SRS contains the project context, specific requirements, SDLC recommendation, traceability and open issues.","2 Overall Description":"Indian financial customer onboarding and KYC workflow.","2.1 Product Perspective":"Digital onboarding workflow integrated with approved identity, CKYC and banking systems as applicable.","2.2 Product Functions":"Capture application, verify identity, classify risk, record consent, create audit trail, and route exceptions.","2.3 User Classes":"Applicant, onboarding operator, compliance officer, administrator, auditor.","2.4 Operating Environment":"To be confirmed during stakeholder review.","2.5 Constraints":"Indian KYC, privacy, security, organisational policy and integration constraints apply; confirm current applicability.","2.6 Assumptions and Dependencies":str(answers or {}),"3 Specific Requirements":"Requirements are listed below by their assigned categories.","3.1 Functional Requirements":"See requirement register.","3.2 External Interface Requirements":"Open issue: confirm external systems, APIs and interface contracts.","3.3 Performance Requirements":"Open issue: obtain workload, latency and throughput targets.","3.4 Security and Privacy Requirements":"See mapped requirements; confirm threat model, access controls, masking and retention.","3.5 Regulatory Requirements":"See evidence-backed requirement citations; compliance officer review is required.","3.6 Availability and Reliability":"Open issue: confirm service levels, recovery objectives and business continuity needs.","3.7 Data Management":"Confirm data classification, consent, retention, deletion and data residency.","4 SDLC Recommendation":rationale,"5 Requirements Traceability Matrix":"Requirement IDs link back to source and acceptance criteria.","6 Compliance Control Mapping":"Compliance mappings must be validated by qualified reviewers.","7 Open Issues":"Confirm unresolved performance, integration, availability and regulatory applicability details.","Appendix A: Glossary":"KYC, VCIP, CKYC"}
    for title in SECTIONS:
        doc.add_heading(title,level=1 if title.split()[0].rstrip('.').isdigit() and title.count('.')==0 else 2)
        if title in data: doc.add_paragraph(str(data[title]))
        if title=="3.1 Functional Requirements":
            for r in requirements:
                doc.add_heading(r.requirement_id+" - "+", ".join(r.categories),level=3); doc.add_paragraph(r.statement)
                doc.add_paragraph("Source: "+str(r.source)+" | Acceptance: "+"; ".join(r.acceptance_criteria)+" | Citations: "+", ".join(r.citations))
        if title=="4 SDLC Recommendation":
            for item in ranking: doc.add_paragraph(f"{item['model']}: {item['score']}%")
            for phase in workflow: doc.add_paragraph(str(phase))
        if title=="5 Requirements Traceability Matrix":
            table=doc.add_table(rows=1,cols=4); table.style="Table Grid"
            for cell,label in zip(table.rows[0].cells,["ID","Source","Acceptance Criteria","Citation"]): cell.text=label
            for r in requirements:
                cells=table.add_row().cells
                for cell,value in zip(cells,[r.requirement_id,str(r.source),"; ".join(r.acceptance_criteria),"; ".join(r.citations)]): cell.text=value
        if title=="6 Compliance Control Mapping":
            for r in requirements:
                if r.citations: doc.add_paragraph(r.requirement_id+": "+"; ".join(r.citations))
    path.parent.mkdir(parents=True,exist_ok=True); doc.save(path)
    valid=all(r.requirement_id and r.source and r.acceptance_criteria and r.citations for r in requirements)
    return {"path":str(path),"requirements":len(requirements),"traceability_coverage":sum(bool(r.source and r.acceptance_criteria and r.citations) for r in requirements)/max(len(requirements),1),"validation_pass":valid}
