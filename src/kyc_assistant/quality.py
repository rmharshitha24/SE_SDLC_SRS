import re

VAGUE = re.compile(r"\b(fast|quick|easy|user-friendly|secure|robust|appropriate|etc\.?|as soon as possible)\b", re.I)
def quality_issues(statement: str, source: str | None, acceptance_criteria: list[str]) -> list[str]:
    issues=[]
    if VAGUE.search(statement): issues.append("vague wording")
    if not source: issues.append("missing source")
    if not acceptance_criteria: issues.append("missing testable acceptance criteria")
    if len(statement.split()) < 5: issues.append("incomplete statement")
    if not statement.lower().startswith(("the system shall", "the system must", "the system should")):
        issues.append("use a requirement pattern such as 'The system shall ...'")
    return issues
