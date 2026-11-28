"""Deterministic requirement-quality checks (ISO/IEC/IEEE 29148 style characteristics).

These run in code, not in the LLM, so the same text always gets the same verdict.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

VAGUE = re.compile(
    r"\b(fast|quick(?:ly)?|easy|easily|user[- ]friendly|secure|robust|appropriate(?:ly)?|adequate|"
    r"reasonable|efficient(?:ly)?|flexible|seamless(?:ly)?|as soon as possible|asap|etc\.?|and so on|"
    r"high performance|state[- ]of[- ]the[- ]art)\b",
    re.I,
)
MODAL = re.compile(r"\b(shall|must|should|will)\b", re.I)
MEASURABLE = re.compile(r"\d|\bTBD\b", re.I)
NEEDS_NUMBER = {"performance", "availability"}
PLACEHOLDER = re.compile(r"\b(?:approved for (?:the )?(?:service|system|project|jurisdiction|bank)|to be determined|as per policy|defined by the bank)\b", re.I)


def quality_issues(
    statement: str,
    source: str | None,
    acceptance_criteria: list[str],
    categories: list[str] | None = None,
) -> list[str]:
    """Return a list of human-readable problems. An empty list means the requirement passed."""
    issues: list[str] = []
    statement = (statement or "").strip()
    match = VAGUE.search(statement)
    if match:
        issues.append(f"vague wording ('{match.group(0)}')")
    if PLACEHOLDER.search(statement):
        issues.append("placeholder wording; capture the actual decision as an open issue")
    if not (source or "").strip():
        issues.append("missing source")
    if not [c for c in acceptance_criteria if c and c.strip()]:
        issues.append("missing testable acceptance criteria")
    if len(statement.split()) < 5:
        issues.append("incomplete statement")
    if not MODAL.search(statement):
        issues.append("no binding verb: use 'shall', 'must' or 'should'")
    if len(re.findall(r"\bshall\b", statement, re.I)) > 1:
        issues.append("several obligations in one requirement; split it")
    cats = {c.lower() for c in (categories or [])}
    if cats & NEEDS_NUMBER and not MEASURABLE.search(statement + " " + " ".join(acceptance_criteria)):
        issues.append("performance/availability requirement has no measurable target (add a number or mark TBD)")
    return issues


def find_duplicates(statements: list[str], threshold: float = 0.85) -> list[tuple[int, int, float]]:
    """Return (i, j, similarity) for every pair of near-identical statements, i < j."""
    normalised = [" ".join(re.sub(r"[^a-z0-9 ]", " ", s.lower()).split()) for s in statements]
    pairs = []
    for i in range(len(normalised)):
        for j in range(i + 1, len(normalised)):
            ratio = SequenceMatcher(None, normalised[i], normalised[j]).ratio()
            if ratio >= threshold:
                pairs.append((i, j, round(ratio, 2)))
    return pairs


def normalize_acceptance_criteria(statement: str, criteria: list[str], threshold: float = 0.85) -> list[str]:
    """Replace acceptance criteria that merely repeat their requirement statement."""
    normalized_statement = " ".join(re.sub(r"[^a-z0-9 ]", " ", (statement or "").lower()).split())
    replacement = f"Verified by test: {statement.strip()}"
    output: list[str] = []
    for criterion in criteria or []:
        value = str(criterion).strip()
        normalized_criterion = " ".join(re.sub(r"[^a-z0-9 ]", " ", value.lower()).split())
        if normalized_statement and SequenceMatcher(None, normalized_statement, normalized_criterion).ratio() >= threshold:
            value = replacement
        if value and value not in output:
            output.append(value)
    return output
