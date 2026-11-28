"""Deterministic SDLC selection: factors -> ranked models -> explainable drivers -> default workflow.

How scoring works
-----------------
Every project is described by nine factors rated 0 (low) to 5 (high). Every SDLC model has an *ideal
profile*: a target level and a weight per factor. A model's fit is

    fit = 100 * (1 - sum(weight * |factor - target|) / (5 * sum(weight)))

so a perfect match scores 100 and the worst possible match scores 0. Unlike the first version, a factor
can push a model's score *down* (high change frequency now lowers Waterfall), scores are not normalised
so the winner is always 100%, and no model gets an advantage from having more weights.
The LLM only supplies the factor ratings and the prose explanation; ranking is plain arithmetic.
"""
from __future__ import annotations

import re
from typing import Any

FACTORS: dict[str, str] = {
    "requirement_stability": "How fixed and well understood the requirements are (5 = frozen)",
    "change_frequency": "How often requirements or scope are expected to change (5 = constantly)",
    "regulatory_criticality": "How strongly regulators, audits or legal duties constrain delivery (5 = heavily regulated)",
    "security_risk": "Sensitivity of data and impact of a security failure (5 = severe)",
    "uncertainty": "Technical or scope uncertainty and unknowns (5 = very uncertain)",
    "stakeholder_availability": "How available stakeholders are for frequent feedback (5 = always available)",
    "delivery_frequency": "Need for frequent or continuous releases (5 = continuous delivery)",
    "verification_rigor": "Need for formal verification, traceability and approval evidence (5 = strict)",
    "system_complexity": "Size, integrations and legacy dependence (5 = very complex)",
}
DEFAULT_LEVEL = 3

ALIASES = {
    "stability": "requirement_stability", "requirements_stability": "requirement_stability",
    "change": "change_frequency", "changes": "change_frequency", "volatility": "change_frequency", "requirement_volatility": "change_frequency",
    "regulation": "regulatory_criticality", "regulatory": "regulatory_criticality", "compliance": "regulatory_criticality", "regulatory_criticality": "regulatory_criticality",
    "security": "security_risk", "risk": "uncertainty", "technical_risk": "uncertainty", "uncertain": "uncertainty",
    "stakeholder": "stakeholder_availability", "stakeholders": "stakeholder_availability",
    "continuous_delivery": "delivery_frequency", "release_frequency": "delivery_frequency",
    "verification": "verification_rigor", "validation": "verification_rigor", "approvals": "verification_rigor", "documentation": "verification_rigor",
    "complexity": "system_complexity", "size": "system_complexity", "legacy": "system_complexity",
}

MODELS = ["Waterfall", "V-Model", "Spiral", "Agile", "DevSecOps", "Agile-V hybrid"]

# factor -> (target level, weight)
PROFILES: dict[str, dict[str, Any]] = {
    "Waterfall": {
        "summary": "Sequential phases with sign-off at each stage; best when requirements are fixed and approvals are heavy.",
        "targets": {"requirement_stability": (5, 3), "change_frequency": (1, 3), "uncertainty": (1, 2), "stakeholder_availability": (2, 1),
                    "delivery_frequency": (1, 2), "verification_rigor": (3, 2), "regulatory_criticality": (2, 2), "security_risk": (3, 1)},
    },
    "V-Model": {
        "summary": "Each development phase is paired with a test phase; best for strict verification, traceability and regulated delivery.",
        "targets": {"requirement_stability": (4, 1), "change_frequency": (2, 1), "regulatory_criticality": (5, 3), "security_risk": (4, 1),
                    "uncertainty": (2, 1), "verification_rigor": (5, 4), "delivery_frequency": (1, 1)},
    },
    "Spiral": {
        "summary": "Repeated cycles of risk analysis, prototyping and review; best for high uncertainty or technical risk.",
        "targets": {"uncertainty": (5, 4), "system_complexity": (5, 2), "security_risk": (4, 1), "requirement_stability": (2, 2),
                    "verification_rigor": (3, 1), "change_frequency": (3, 1), "stakeholder_availability": (3, 1)},
    },
    "Agile": {
        "summary": "Short iterations with continuous stakeholder feedback; best when requirements change often.",
        "targets": {"change_frequency": (5, 3), "requirement_stability": (2, 2), "stakeholder_availability": (5, 3), "delivery_frequency": (5, 3),
                    "uncertainty": (3, 1), "regulatory_criticality": (2, 1), "verification_rigor": (2, 1)},
    },
    "DevSecOps": {
        "summary": "Agile delivery with security automated into a continuous pipeline; best for frequent, secure releases.",
        "targets": {"delivery_frequency": (5, 3), "security_risk": (5, 3), "change_frequency": (4, 2), "regulatory_criticality": (3, 1),
                    "verification_rigor": (3, 1), "stakeholder_availability": (3, 1)},
    },
    "Agile-V hybrid": {
        "summary": "Iterative delivery inside formal verification and compliance gates; best for regulated work whose requirements still evolve.",
        "targets": {"change_frequency": (4, 2), "regulatory_criticality": (4, 3), "verification_rigor": (4, 3), "stakeholder_availability": (4, 1),
                    "delivery_frequency": (3, 1), "requirement_stability": (3, 1), "security_risk": (4, 1), "uncertainty": (3, 1)},
    },
}


# ----- factor handling ------------------------------------------------------------------------

def normalise_factor_key(key: str) -> str | None:
    cleaned = re.sub(r"[^a-z0-9]+", "_", str(key).lower()).strip("_")
    if cleaned in FACTORS:
        return cleaned
    return ALIASES.get(cleaned)


def clamp_level(value: Any) -> int | None:
    try:
        return max(0, min(5, int(round(float(value)))))
    except (TypeError, ValueError):
        return None


def normalise_ratings(raw: dict[str, Any] | None) -> dict[str, int]:
    """Map arbitrary LLM keys/values onto the nine known factors; unknown keys are ignored."""
    out: dict[str, int] = {}
    for key, value in (raw or {}).items():
        factor = normalise_factor_key(key)
        level = clamp_level(value)
        if factor and level is not None:
            out.setdefault(factor, level)
    return out


def _count(text: str, patterns: list[str]) -> int:
    return sum(len(re.findall(p, text, re.I)) for p in patterns)


def heuristic_factors(text: str) -> dict[str, int]:
    """Keyword-based factor estimates; only factors with a real signal are returned."""
    t = text or ""
    out: dict[str, int] = {}
    reg = _count(t, [r"\brbi\b", r"regulat\w+", r"\baudit\w*", r"complian\w+", r"\bpmla\b", r"\bdpdp\b", r"\bsebi\b", r"\birdai\b", r"inspection", r"statutory"])
    if reg:
        out["regulatory_criticality"] = 3 if reg <= 2 else 4 if reg <= 4 else 5
    sec = _count(t, [r"encrypt\w*", r"aadhaar", r"\bpan\b", r"authenticat\w+", r"fraud", r"personal data", r"\bpii\b", r"\bkyc\b", r"payments?", r"\botp\b", r"tamper"])
    if sec:
        out["security_risk"] = 3 if sec <= 2 else 4 if sec <= 5 else 5
    stable = _count(t, [r"\bstable\b", r"\bfixed\b", r"\bfrozen\b", r"well[- ]defined", r"fixed scope", r"fixed (budget|deadline)"])
    volatile = _count(t, [r"chang\w+ often", r"frequent(ly)? chang\w+", r"evolving", r"changing requirements", r"scope (is )?unclear", r"fast[- ]chang\w+", r"add new \w+ often", r"add\w* features? (?:based|from|through|using|by) (?:on )?.{0,25}feedback", r"feedback[- ]driven", r"refin\w*.{0,30}feedback"])
    if stable and not volatile:
        out["requirement_stability"], out["change_frequency"] = 5 if stable > 1 else 4, 1
    elif volatile:
        out["requirement_stability"], out["change_frequency"] = 2, 5 if volatile > 1 else 4
    unc = _count(t, [r"unclear", r"unsure", r"uncertain", r"not sure", r"exploratory", r"unknown", r"experiment\w*", r"proof of concept", r"still being interpreted", r"still being (?:worked out|designed|defined)", r"preferences? still being"])
    if unc:
        out["uncertainty"] = 3 if unc == 1 else 4 if unc == 2 else 5
    elif stable:
        out["uncertainty"] = 1
    delivery = _count(t, [r"ci/?cd", r"weekly", r"every (two|2) weeks", r"bi-?weekly", r"fortnightly", r"sprints?", r"continuous (delivery|deployment|release)", r"devops", r"ship\w* updates", r"each release", r"every release", r"release by release", r"per release"])
    if delivery:
        out["delivery_frequency"] = 4 if delivery == 1 else 5
    elif stable:
        out["delivery_frequency"] = 1
    verify = _count(t, [r"audit\w*", r"inspection", r"traceab\w+", r"sign-?off", r"formal", r"verification", r"validation", r"approval", r"uat\b", r"penetration test", r"review each release", r"release review"])
    if verify:
        out["verification_rigor"] = 3 if verify <= 2 else 4 if verify <= 4 else 5
    cx = _count(t, [r"legacy", r"core banking", r"integrat\w+", r"migrat\w+", r"multiple systems", r"on-?premise", r"three old"])
    if cx:
        out["system_complexity"] = 3 if cx <= 1 else 4 if cx <= 3 else 5
    avail = _count(t, [r"product owner", r"stakeholders? (are )?available", r"on-?site customer", r"daily (stand-?up|feedback)", r"review each release", r"students? review", r"user feedback"])
    if avail:
        out["stakeholder_availability"] = 5
    return out


def factors_from_requirements(requirements: list[Any]) -> dict[str, int]:
    """Signals derived from the accepted requirement mix (the SDLC should follow the analysed requirements)."""
    if len(requirements) < 4:
        return {}
    n = len(requirements)

    def share(*names: str) -> float:
        return sum(any(c.lower() in names for c in r.categories) for r in requirements) / n

    out = {}
    reg = share("regulatory", "privacy")
    sec = share("security", "privacy")
    aud = share("audit/reporting", "audit")
    integ = share("integration", "interface")
    if reg:
        out["regulatory_criticality"] = max(1, min(5, round(1 + reg * 12)))
    if sec:
        out["security_risk"] = max(1, min(5, round(1 + sec * 12)))
    if aud:
        out["verification_rigor"] = max(1, min(5, round(1 + aud * 14)))
    if integ:
        out["system_complexity"] = max(1, min(5, round(1 + integ * 14)))
    return out


def merge_factors(llm: dict[str, int], heuristic: dict[str, int], from_requirements: dict[str, int] | None = None) -> tuple[dict[str, int], dict[str, str]]:
    """Combine sources. Priority: LLM rating > keyword heuristic > default. Requirement-mix signals are averaged in."""
    from_requirements = from_requirements or {}
    values: dict[str, int] = {}
    source: dict[str, str] = {}
    for factor in FACTORS:
        if factor in llm:
            values[factor], source[factor] = llm[factor], "model rating"
        elif factor in heuristic:
            values[factor], source[factor] = heuristic[factor], "brief keywords"
        else:
            values[factor], source[factor] = DEFAULT_LEVEL, "default (not stated)"
        if factor in from_requirements:
            values[factor] = round((values[factor] + from_requirements[factor]) / 2)
            source[factor] += " + requirement mix"
    return values, source


# ----- scoring --------------------------------------------------------------------------------

def rank_sdlc(factors: dict[str, Any]) -> list[dict[str, Any]]:
    """Rank every model. `factors` may use any key spelling the aliases understand; missing ones default to 3."""
    levels = {f: DEFAULT_LEVEL for f in FACTORS}
    levels.update(normalise_ratings(factors))
    ranking = []
    for model in MODELS:
        targets = PROFILES[model]["targets"]
        total_weight = sum(w for _, w in targets.values())
        penalty = 0.0
        drivers = []
        for factor, (target, weight) in targets.items():
            gap = abs(levels[factor] - target)
            penalty += weight * gap
            drivers.append({"factor": factor, "project": levels[factor], "ideal": target, "weight": weight, "gap": gap})
        score = round(100 * (1 - penalty / (5 * total_weight)))
        drivers.sort(key=lambda d: (d["gap"], -d["weight"]))
        ranking.append({"model": model, "score": score, "drivers": drivers})
    ranking.sort(key=lambda r: (-r["score"], MODELS.index(r["model"])))
    for item in ranking:
        item["raw_score"] = item["score"]  # kept for older callers
    return ranking


def is_close_call(ranking: list[dict[str, Any]], margin: int = 5) -> bool:
    return len(ranking) > 1 and ranking[0]["score"] - ranking[1]["score"] <= margin


def fit_label(score: int) -> str:
    return "strong fit" if score >= 80 else "reasonable fit" if score >= 65 else "weak fit"


def describe_drivers(item: dict[str, Any], limit: int = 3) -> str:
    """Plain-language sentence built from real numbers, used as the grounded fallback explanation."""
    good = [d for d in item["drivers"] if d["gap"] <= 1][:limit]
    bad = [d for d in sorted(item["drivers"], key=lambda d: (-d["gap"] * d["weight"]))[:2] if d["gap"] >= 2]
    parts = []
    if good:
        parts.append("it matches the project on " + ", ".join(f"{d['factor'].replace('_', ' ')} (project {d['project']}/5, ideal {d['ideal']}/5)" for d in good))
    if bad:
        parts.append("the weakest matches are " + ", ".join(f"{d['factor'].replace('_', ' ')} (project {d['project']}/5, ideal {d['ideal']}/5)" for d in bad))
    return "; ".join(parts) + "."


# ----- default workflows (used when the LLM is unavailable or returns an unusable workflow) ------

_COMMON_BANKING = {
    "security": "Threat modelling during design; static and dependency scanning during build; penetration test before release",
    "compliance": "Compliance officer reviews the requirement-to-regulation mapping before each release gate",
}


def _phase(name, activities, entry, exit_, gate=None):
    return {"phase": name, "activities": activities, "entry_criteria": entry, "exit_criteria": exit_, "approval_gate": gate or ""}


def _act(name, role, deliverables, controls=""):
    return {"activity": name, "role": role, "deliverables": deliverables, "controls": controls}


def default_workflow(model: str) -> list[dict[str, Any]]:
    req = _phase("Requirements baseline", [
        _act("Confirm and baseline requirements", "Business analyst, product owner", ["Approved requirements register"], "Change control on approved requirements"),
        _act("Map requirements to regulations and policies", "Compliance officer", ["Compliance mapping"], _COMMON_BANKING["compliance"]),
    ], "Clarifications complete", "Requirements approved by stakeholders", "Requirements baseline sign-off")
    design = _phase("Architecture and design", [
        _act("Design architecture and interfaces", "Architect", ["Architecture document", "Interface contracts"], "Least-privilege and data-residency review"),
        _act("Threat modelling", "Security team", ["Threat model", "Risk register"], _COMMON_BANKING["security"]),
    ], "Baseline approved", "Design reviewed", "Design review")
    build = _phase("Implementation", [
        _act("Develop and peer-review code", "Developers", ["Working software increment"], "Static analysis and secret scanning"),
        _act("Unit and integration testing", "Developers, testers", ["Test results traceable to requirement IDs"], "Traceability check"),
    ], "Design approved", "All planned requirements implemented", "")
    verify = _phase("Verification and validation", [
        _act("System, security and acceptance testing", "QA, security team, business users", ["Test report", "UAT sign-off"], "Penetration test; transaction-integrity tests"),
        _act("Audit-readiness review", "Compliance and internal audit", ["Evidence pack"], _COMMON_BANKING["compliance"]),
    ], "Implementation complete", "No open critical defects", "Compliance and production-readiness approval")
    release = _phase("Release and operate", [
        _act("Deploy, monitor and support", "Operations", ["Release notes", "Runbooks"], "Rollback plan; audit logging enabled"),
    ], "Approvals recorded", "Service stable", "Go-live approval")

    if model == "Waterfall":
        return [req, design, build, verify, release]
    if model == "V-Model":
        return [req,
                _phase("Design with paired test plans", design["activities"] + [_act("Write acceptance, system and integration test plans", "QA", ["Test plans linked to requirements"], "Each requirement has a test")], "Baseline approved", "Design and test plans reviewed", "Design review"),
                build, verify, release]
    if model == "Spiral":
        loop = _phase("Spiral cycle (repeat)", [
            _act("Identify objectives and risks", "Project manager, architect", ["Risk register"], "Risk review"),
            _act("Prototype or build the riskiest part", "Developers", ["Prototype or increment"], "Security review of the prototype"),
            _act("Evaluate with stakeholders and plan next cycle", "Stakeholders", ["Cycle review record"], _COMMON_BANKING["compliance"]),
        ], "Cycle plan approved", "Top risks reduced or accepted", "Go / no-go for next cycle")
        return [req, loop, verify, release]
    if model == "Agile":
        sprint = _phase("Sprint (repeat)", [
            _act("Plan sprint from prioritised backlog", "Product owner, team", ["Sprint backlog"], ""),
            _act("Build, test and demo", "Team", ["Demonstrable increment"], "Definition of done includes security and compliance checks"),
            _act("Review and retrospective", "Team, stakeholders", ["Updated backlog"], ""),
        ], "Backlog refined", "Increment accepted by product owner", "Sprint review")
        return [_phase("Backlog creation", req["activities"], "Clarifications complete", "Backlog agreed", "Backlog approval"), sprint, release]
    if model == "DevSecOps":
        pipeline = _phase("Continuous delivery pipeline", [
            _act("Commit, build and test automatically", "Developers", ["Pipeline run with test evidence"], "Static analysis, dependency and secret scanning on every commit"),
            _act("Deploy to staging and run dynamic security tests", "DevOps, security team", ["Scan reports"], "Release blocked on critical findings"),
            _act("Release and monitor", "Operations", ["Release record", "Monitoring dashboards"], "Audit logging and alerting"),
        ], "Pipeline configured", "All gates green", "Automated gate plus compliance approval for regulated changes")
        return [req, design, pipeline]
    # Agile-V hybrid
    sprint = _phase("Iteration with verification gates (repeat)", [
        _act("Plan and build a slice of prioritised requirements", "Product owner, team", ["Increment"], "Definition of done includes tests traced to requirement IDs"),
        _act("Verify the increment against acceptance criteria", "QA", ["Verification record"], "Traceability matrix updated"),
        _act("Security scan and compliance check", "Security team, compliance officer", ["Scan report", "Compliance sign-off"], _COMMON_BANKING["compliance"]),
    ], "Iteration backlog approved", "Increment verified and compliant", "Iteration review")
    return [req, design, sprint, verify, release]


def hybrid_note(model: str) -> str:
    return PROFILES[model]["summary"]
