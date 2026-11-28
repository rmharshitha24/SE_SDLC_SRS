"""Elicitation checklist, banking-domain inference and gap detection.

Design rules (these fix the repeated / irrelevant questions of the first version):
* A topic is *covered* only if the brief mentions it (word-boundary keyword match) or the user gave a
  real answer to a question about that topic. A question merely being asked never counts as coverage.
* "Out of scope" answers close a topic and are recorded as exclusions, not as requirements.
* Vague answers ("it should be secure", "TBD", "don't know") keep the topic open, but each topic is
  asked at most MAX_ATTEMPTS times so the interview always terminates.
* Questions are written as requirement questions ("what must the system ...") and are domain-specific.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

MAX_ATTEMPTS = 2


@dataclass(frozen=True)
class Topic:
    id: str
    label: str
    keywords: tuple[str, ...]  # regular-expression fragments, matched with word boundaries
    question: str
    scope: str = "core"  # "core" or a domain name


def _t(id_, label, keywords, question, scope="core"):
    return Topic(id_, label, tuple(keywords), question, scope)


CORE_TOPICS: list[Topic] = [
    _t("objective", "business objective", [r"objective", r"goal", r"aim", r"purpose", r"reduce [\w ]{0,30}(time|cost|effort)", r"so that", r"in order to"],
       "What business outcome must this project achieve, and how will success be measured (for example turnaround time or cost reduction)?"),
    _t("roles", "user roles", [r"roles?", r"officers?", r"staff", r"administrators?", r"auditors?", r"operators?", r"relationship managers?", r"stakeholders?", r"actors?", r"user (classes|types|groups)"],
       "Which user roles and external systems will use the product, and what must each be allowed to do?"),
    _t("scope", "products and scope", [r"savings account", r"current account", r"loans?", r"cards?", r"payments?", r"transfers?", r"onboarding", r"accounts?", r"out of scope", r"release 1"],
       "Which products, customer segments and channels are in scope for the first release, and what is explicitly out of scope?"),
    _t("workflow", "key workflows", [r"workflows?", r"journey", r"steps?", r"flow", r"end[- ]to[- ]end", r"stages?"],
       "What are the main workflows from start to finish, including the steps taken by customers and by bank staff?"),
    _t("rules", "business rules", [r"limits?", r"thresholds?", r"eligib\w+", r"rules?", r"above \d", r"below \d", r"more than \d", r"risk categor\w+"],
       "Which business rules, limits and thresholds must the system enforce? List known values or mark them TBD."),
    _t("data", "data and records", [r"data (model|dictionary|fields?|elements?)", r"records?", r"documents?", r"fields?", r"upload\w*"],
       "What data and documents must the system collect, store and display, and what is the system of record for each?"),
    _t("integration", "integrations", [r"integrat\w+", r"api", r"core banking", r"cbs", r"ckyc", r"cersai", r"uidai", r"bureau", r"gateway", r"third[- ]party", r"interface"],
       "Which internal or external systems must the product connect to, and what must each connection do?"),
    _t("security", "security and access", [r"encrypt\w*", r"authenticat\w+", r"authoris\w+", r"authoriz\w+", r"access control", r"mfa", r"otp", r"role[- ]based", r"security"],
       "How must users sign in, and which data and actions must each role be allowed to access? What encryption is required?"),
    _t("privacy", "privacy, consent and retention", [r"consent", r"privacy", r"retention", r"retain\w*", r"dpdp", r"delet\w+", r"data protection"],
       "What consent, privacy, retention and deletion rules must apply to personal data?"),
    _t("audit", "audit and reporting", [r"audit\w*", r"logs?", r"logging", r"reports?", r"reporting", r"trail", r"inspection"],
       "Which actions must be written to the audit trail, and what reports do staff, auditors or regulators need?"),
    _t("nfr", "performance and availability", [r"availability", r"uptime", r"99(\.\d+)?\s?%", r"response time", r"per (day|second|minute|hour)", r"concurrent", r"latency", r"throughput", r"sla", r"rto", r"rpo"],
       "What performance and availability targets apply (volumes, response times, uptime, recovery objectives)? Mark unknown values TBD."),
    _t("exceptions", "exception handling", [r"exception", r"fail\w*", r"fallback", r"retry", r"reject\w*", r"error", r"timeout", r"resubmi\w+", r"reschedul\w+"],
       "How must the system behave when things go wrong (failed verification, unavailable services, rejected applications)?"),
    _t("regulatory", "regulatory constraints", [r"rbi", r"regulat\w+", r"compliance", r"pmla", r"dpdp", r"sebi", r"irdai", r"fatf", r"rbi directions?", r"statutory"],
       "Which regulator, regulations and internal bank policies apply? Mark unknown items TBD for compliance review."),
    _t("schedule", "budget and schedule", [r"budget", r"lakh", r"crore", r"months?", r"weeks?", r"deadline", r"go[- ]live", r"timeline", r"milestones?", r"quarter"],
       "What are the budget, target go-live date and key milestones?"),
]

DOMAIN_TOPICS: dict[str, list[Topic]] = {
    "Customer onboarding and KYC": [
        _t("kyc_customers", "customer types", [r"individuals?", r"resident", r"nri", r"minors?", r"legal entit\w+", r"customer types?", r"sole proprietor\w*"],
           "Which customer types must be onboarded (for example resident individuals), and which are out of scope?", "Customer onboarding and KYC"),
        _t("kyc_identity", "identity proof", [r"pan", r"aadhaar", r"passport", r"voter id", r"driving licen[cs]e", r"identity (proof|verification)", r"officially valid documents?", r"ovd"],
           "Which identity documents and verification methods must the system accept, and what is the fallback when one fails?", "Customer onboarding and KYC"),
        _t("kyc_address", "address proof", [r"address proof", r"proof of address", r"current address", r"address verification", r"utility bill"],
           "How must address be captured and verified, and which documents are accepted when the current address differs?", "Customer onboarding and KYC"),
        _t("kyc_ekyc", "e-KYC / offline verification", [r"e-?kyc", r"offline (e-?kyc|verification)", r"paperless", r"digilocker", r"otp[- ]based"],
           "Which electronic KYC route(s) must be supported (online authentication, offline XML, DigiLocker), and what happens if the customer declines?", "Customer onboarding and KYC"),
        _t("kyc_vcip", "video KYC (V-CIP)", [r"v-?cip", r"video kyc", r"video[- ]based", r"video call", r"liveness"],
           "Is video-based identification required? If so, what must a session capture and who may conduct and approve it?", "Customer onboarding and KYC"),
        _t("kyc_ckyc", "CKYC", [r"ckyc", r"cersai", r"central kyc"],
           "Must the system search or upload records to the central KYC registry, and how are failures handled?", "Customer onboarding and KYC"),
        _t("kyc_risk", "risk categorisation", [r"risk categor\w+", r"risk (rating|level|profile)", r"low[, ]+medium[, ]+(and )?high", r"high[- ]risk", r"pep", r"sanctions?"],
           "How must customers be risk-categorised, and what extra checks or approvals apply to higher-risk customers?", "Customer onboarding and KYC"),
        _t("kyc_rekyc", "periodic re-KYC", [r"re-?kyc", r"periodic (update|updation|review|refresh)", r"kyc refresh", r"kyc updation"],
           "Must the system trigger periodic KYC refresh? If so, on what schedule and with what customer notifications?", "Customer onboarding and KYC"),
    ],
    "Digital banking": [
        _t("dig_channels", "web and mobile channels", [r"mobile app", r"web portal", r"internet banking", r"android", r"ios", r"browser"],
           "Which channels and platforms must be supported (mobile apps, web, branch assisted)?", "Digital banking"),
        _t("dig_auth", "customer authentication", [r"login", r"sign[- ]in", r"biometric", r"2fa", r"mfa", r"otp", r"pin"],
           "Which authentication methods and step-up rules must apply to sign-in and sensitive actions?", "Digital banking"),
        _t("dig_servicing", "account servicing", [r"statements?", r"payees?", r"beneficiar\w+", r"alerts?", r"profile (update|change)"],
           "Which self-service account functions must customers be able to perform?", "Digital banking"),
        _t("dig_access", "accessibility and languages", [r"accessib\w+", r"wcag", r"languages?", r"hindi", r"screen reader"],
           "What accessibility standard and which languages must be supported?", "Digital banking"),
    ],
    "Payments and transfers": [
        _t("pay_rails", "payment rails", [r"upi", r"neft", r"rtgs", r"imps", r"swift", r"card network", r"payment rails?"],
           "Which payment rails and transaction types must be supported?", "Payments and transfers"),
        _t("pay_limits", "transaction limits", [r"limits?", r"daily limit", r"per[- ]transaction", r"velocity"],
           "What transaction limits and velocity checks must the system enforce, and who can change them?", "Payments and transfers"),
        _t("pay_status", "status, reversals and duplicates", [r"reversals?", r"refunds?", r"duplicate", r"idempoten\w+", r"status"],
           "How must payment statuses, reversals and duplicate prevention work?", "Payments and transfers"),
        _t("pay_recon", "settlement and reconciliation", [r"settlement", r"reconcil\w+", r"ledger posting", r"end[- ]of[- ]day"],
           "How must settlement, ledger posting and reconciliation be handled?", "Payments and transfers"),
    ],
    "Lending and credit": [
        _t("loan_products", "loan products", [r"personal loans?", r"home loans?", r"msme", r"working capital", r"loan products?", r"tenure", r"interest rate"],
           "Which loan products must be supported at launch, and what are their basic terms?", "Lending and credit"),
        _t("loan_decision", "eligibility and decisioning", [r"eligib\w+", r"underwrit\w+", r"scorecard", r"credit (score|decision)", r"auto[- ]?(approve|decision)\w*"],
           "Which eligibility checks and approval rules apply, and is any automated decisioning in scope?", "Lending and credit"),
        _t("loan_bureau", "credit bureau integration", [r"bureau", r"cibil", r"experian", r"equifax", r"crif"],
           "Which credit bureaus or income-verification services must be integrated?", "Lending and credit"),
        _t("loan_repay", "repayment and collections", [r"repayment", r"emi", r"collections?", r"arrears", r"disburs\w+"],
           "Are disbursement, repayment and collections in scope, or does the project end at the credit decision?", "Lending and credit"),
    ],
    "Cards": [
        _t("card_lifecycle", "card lifecycle", [r"activation", r"pin (set|reset)", r"block", r"replacement", r"card lifecycle"],
           "Which card lifecycle actions (issue, activate, block, replace, PIN) must be supported?", "Cards"),
        _t("card_limits", "limits and controls", [r"spend\w* (limit|control)s?", r"international usage", r"limits?"],
           "Which customer-controlled limits and usage controls must exist?", "Cards"),
        _t("card_disputes", "disputes and chargebacks", [r"disputes?", r"chargebacks?"],
           "How must card disputes and chargebacks be handled?", "Cards"),
        _t("card_processor", "card processor integration", [r"processor", r"card network", r"visa", r"mastercard", r"rupay", r"tokeni[sz]ation"],
           "Which card processor or network must the system integrate with, and what data may it store?", "Cards"),
    ],
    "Fraud and AML": [
        _t("fr_signals", "risk signals and alerts", [r"alerts?", r"rules? engine", r"scenarios?", r"risk scor\w+", r"transaction monitoring"],
           "Which alert sources and detection scenarios must feed the system?", "Fraud and AML"),
        _t("fr_cases", "case management", [r"cases?", r"investigat\w+", r"triage", r"escalat\w+", r"sla"],
           "How must cases be triaged, assigned, investigated and escalated?", "Fraud and AML"),
        _t("fr_report", "regulatory reporting", [r"str\b", r"suspicious transaction", r"fiu", r"regulatory report\w*"],
           "Which regulatory reports must be produced, and what are their deadlines?", "Fraud and AML"),
    ],
    "Core banking and operations": [
        _t("core_ledger", "ledger and posting", [r"ledger", r"posting", r"gl\b", r"general ledger"],
           "Which accounting and ledger-posting rules must the system follow?", "Core banking and operations"),
        _t("core_eod", "end-of-day processing", [r"end[- ]of[- ]day", r"eod", r"batch", r"cut[- ]off"],
           "What end-of-day or batch processing and cut-off times apply?", "Core banking and operations"),
        _t("core_legacy", "legacy migration", [r"legacy", r"migrat\w+", r"cutover", r"parallel run"],
           "What legacy systems or data must be migrated or kept, and how will cutover work?", "Core banking and operations"),
    ],
}

DOMAIN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Customer onboarding and KYC": (r"kyc", r"onboarding", r"identity verification", r"customer due diligence", r"customer verification", r"account opening", r"v-?cip"),
    "Lending and credit": (r"loans?", r"lending", r"mortgage", r"repayments?", r"collections", r"underwriting", r"credit (assessment|decision|bureau|appraisal|line)"),
    "Payments and transfers": (r"payments?", r"fund transfers?", r"money transfers?", r"bank transfers?", r"account[- ]to[- ]account", r"upi", r"neft", r"rtgs", r"imps", r"settlement", r"remittances?"),
    "Digital banking": (r"mobile banking", r"internet banking", r"digital bank\w*", r"online banking", r"banking app", r"neobank"),
    "Cards": (r"debit cards?", r"credit cards?", r"prepaid cards?", r"chargebacks?", r"card (issuing|servicing|processor)"),
    "Fraud and AML": (r"fraud", r"aml", r"anti-money laundering", r"sanctions screening", r"suspicious transactions?", r"transaction monitoring"),
    "Core banking and operations": (r"core banking (modernis\w+|moderniz\w+|migration|replacement|operations)", r"general ledger", r"ledger posting", r"branch operations", r"reconciliation", r"end[- ]of[- ]day"),
}
GENERAL = "General banking project"
DOMAIN_CODES = {
    "Customer onboarding and KYC": "KYC", "Lending and credit": "LND", "Payments and transfers": "PAY",
    "Digital banking": "DIG", "Cards": "CRD", "Fraud and AML": "FRD", "Core banking and operations": "COR", GENERAL: "GEN",
}


def _compile(fragments: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile(r"(?<![\w-])(?:" + "|".join(fragments) + r")(?![\w-])", re.I)


_DOMAIN_RES = {name: _compile(words) for name, words in DOMAIN_KEYWORDS.items()}
_TOPIC_RES: dict[str, re.Pattern[str]] = {}


def infer_banking_domains(text: str) -> list[str]:
    """Infer banking areas from free text using whole-word matches (no 'knowledge transfer' -> payments)."""
    found = [name for name, rx in _DOMAIN_RES.items() if rx.search(text or "")]
    return found or [GENERAL]


def parse_domains(domain: str | list[str]) -> list[str]:
    if isinstance(domain, list):
        return domain
    return [part.strip() for part in (domain or "").split(";") if part.strip()] or [GENERAL]


def topics_for(domain: str | list[str]) -> list[Topic]:
    topics = list(CORE_TOPICS)
    for name in parse_domains(domain):
        topics.extend(DOMAIN_TOPICS.get(name, []))
    return topics


def topic_by_id(topic_id: str, domain: str | list[str]) -> Topic | None:
    return next((t for t in topics_for(domain) if t.id == topic_id), None)


# ----- answer classification -------------------------------------------------------------------

_OUT_OF_SCOPE = re.compile(
    r"(?:^\W*(?:out of scope|not in scope|n/?a\b|not applicable|excluded|not required|no need))"
    r"|\b(?:out of scope|not in scope|not applicable|excluded|not required)\b"
    r"|\b(?:do|does|did) not apply\b",
    re.I,
)
_UNKNOWN = re.compile(r"^\W*(tbd|to be decided|to be determined|don'?t know|do not know|not sure|unknown|skip|none yet|later)\W*$", re.I)
_VAGUE_ANSWERS = re.compile(r"^\W*(it should be (secure|fast|good|easy)|yes|no|ok|okay|fine|standard|normal|as usual|as per (rbi|rules|policy))\W*$", re.I)


def classify_answer(answer: str | None) -> str:
    """Return 'out_of_scope', 'vague' or 'answered'."""
    text = (answer or "").strip()
    if not text:
        return "vague"
    if _OUT_OF_SCOPE.search(text):
        return "out_of_scope"
    if _UNKNOWN.match(text) or _VAGUE_ANSWERS.match(text) or len(text.split()) < 4:
        return "vague"
    return "answered"


def topic_status(topic: Topic, brief: str, answers_by_topic: dict[str, str], attempts: dict[str, int] | None = None) -> str:
    """'answered' | 'out_of_scope' | 'covered' | 'vague' | 'gave_up' | 'missing'."""
    attempts = attempts or {}
    if topic.id in answers_by_topic:
        verdict = classify_answer(answers_by_topic[topic.id])
        if verdict != "vague":
            return verdict
        return "gave_up" if attempts.get(topic.id, 0) >= MAX_ATTEMPTS else "vague"
    rx = _TOPIC_RES.setdefault(topic.id, _compile(topic.keywords))
    return "covered" if rx.search(brief or "") else "missing"


def open_topics(brief: str, domain: str | list[str], answers_by_topic: dict[str, str] | None = None,
                attempts: dict[str, int] | None = None) -> list[Topic]:
    """Topics that still need a question: missing or vague (and not yet asked MAX_ATTEMPTS times)."""
    answers_by_topic = answers_by_topic or {}
    out = []
    for topic in topics_for(domain):
        if topic_status(topic, brief, answers_by_topic, attempts) in ("missing", "vague"):
            out.append(topic)
    return out


def unresolved_topics(brief: str, domain: str | list[str], answers_by_topic: dict[str, str] | None = None,
                      attempts: dict[str, int] | None = None) -> list[tuple[Topic, str]]:
    """Topics that end up as open issues in the SRS: still missing, or answered only vaguely/TBD."""
    answers_by_topic = answers_by_topic or {}
    result = []
    for topic in topics_for(domain):
        status = topic_status(topic, brief, answers_by_topic, attempts)
        if status in ("missing", "vague", "gave_up"):
            result.append((topic, status))
    return result


def out_of_scope_topics(brief: str, domain: str | list[str], answers_by_topic: dict[str, str]) -> list[tuple[Topic, str]]:
    return [(t, answers_by_topic[t.id]) for t in topics_for(domain)
            if t.id in answers_by_topic and classify_answer(answers_by_topic[t.id]) == "out_of_scope"]


def gaps(scenario: str, answers_by_topic: dict[str, str] | None, domain: str | list[str] = GENERAL) -> list[str]:
    """Labels of topics that are still open (kept for compatibility with the first version's API)."""
    return [t.label for t in open_topics(scenario, domain, answers_by_topic)]
