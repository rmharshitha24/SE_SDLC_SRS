from pathlib import Path
import hashlib
import re
import uuid
import streamlit as st

from kyc_assistant.agents import Explanation, FACTOR_LABELS, clarification_agent, gaps, infer_banking_domains, initial_clarification_questions
from kyc_assistant.audit import append_event
from kyc_assistant.config import get_settings
from kyc_assistant.llm import create_llm
from kyc_assistant.models import AuditEvent, OpenIssue, ProjectState
from kyc_assistant.checklist import classify_answer
from kyc_assistant import checklist as checklist_rules
from kyc_assistant import coordinator
from kyc_assistant.security import mask_sensitive, sanitize_user_text
from kyc_assistant.retrieval import KnowledgeRetriever
from kyc_assistant.srs import generate_srs
from kyc_assistant.providers.ollama_provider import ollama_model_available

st.set_page_config(page_title="Banking Requirements Studio", page_icon="◎", layout="wide")
st.markdown("""
<style>
:root { color-scheme:light; --ink:#17283f; --muted:#52657b; --line:#d6e0e9; --accent:#075c78; }
.stApp { background:#f5f8fb !important; color:var(--ink) !important; }
.block-container { max-width:1280px; padding-top:2.1rem; padding-bottom:4rem; }
[data-testid="stHeader"] { background:#f5f8fb !important; }
[data-testid="stMetric"] { background:#fff !important; color:#17283f !important; border:1px solid var(--line); border-radius:14px; padding:14px 18px; }
[data-testid="stMetric"] label, [data-testid="stMetric"] [data-testid="stMetricValue"] { color:#17283f !important; }
[data-testid="stExpander"] { background:#fff !important; border:1px solid var(--line); border-radius:12px; }
[data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea { background:#fff !important; color:#17283f !important; border-color:#aebdcb !important; }
[data-testid="stTextInput"] input::placeholder, [data-testid="stTextArea"] textarea::placeholder { color:#63758a !important; opacity:1 !important; }
[data-baseweb="select"] > div { background:#fff !important; color:#17283f !important; border-color:#aebdcb !important; }
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li { color:#24384d; }
.stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] button { background:#075c78 !important; color:#fff !important; -webkit-text-fill-color:#fff !important; border-color:#075c78 !important; font-weight:650 !important; }
.stButton > button[kind="primary"] *, [data-testid="stFormSubmitButton"] button * { color:#fff !important; -webkit-text-fill-color:#fff !important; }
.stButton > button:not([kind="primary"]) { background:#fff !important; color:#17364d !important; border-color:#9eafbd !important; }
hr { border-color:var(--line); }
</style>
""", unsafe_allow_html=True)

settings = get_settings()
@st.cache_resource(show_spinner="Preparing the banking knowledge base…")
def get_retriever(persist_path: str):
    instance = KnowledgeRetriever(Path(persist_path))
    instance.ensure_ready(Path("knowledge_base"))
    return instance

if "state" not in st.session_state:
    st.session_state.state = ProjectState(session_id=str(uuid.uuid4()))
state: ProjectState = st.session_state.state
@st.cache_data(ttl=15, show_spinner=False)
def check_local_model(model: str, base_url: str) -> tuple[bool, str]:
    return ollama_model_available(model, base_url)

if settings.llm_provider == "ollama":
    llm_ready, llm_message = check_local_model(settings.llm_model, settings.ollama_base_url)
else:
    llm_ready = bool(settings.openai_api_key.strip())
    llm_message = "Analysis is unavailable right now. Please check the assistant connection."


def audit(event_type: str, payload: dict) -> None:
    def clean(value):
        if isinstance(value, str): return mask_sensitive(value)
        if isinstance(value, dict): return {str(k): clean(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)): return [clean(v) for v in value]
        return value
    safe_payload = clean(payload)
    safe_payload.setdefault("model_name", settings.llm_model)
    active_state = st.session_state.get("state", state)
    append_event(settings.audit_log_path, AuditEvent(event_type=event_type, session_id=active_state.session_id, payload=safe_payload))


def record_answer_disposition(topic_id: str, question: str, answer: str) -> None:
    result = classify_answer(answer)
    if result == "answered":
        state.answers_by_topic[topic_id] = answer
        state.open_issues = [issue for issue in state.open_issues if issue.topic != question]
        return
    state.answers_by_topic[topic_id] = answer
    if result == "out_of_scope":
        entry = f"{question}: {answer}"
        if entry not in state.exclusions:
            state.exclusions.append(entry)
        return
    if not any(issue.topic == question for issue in state.open_issues):
        owner = "Bank compliance owner" if any(word in question.lower() for word in ("regulat", "country", "compliance", "retention")) else "Service owner" if any(word in question.lower() for word in ("performance", "availability", "uptime")) else "Product owner"
        state.open_issues.append(OpenIssue(issue_id=f"OI-{len(state.open_issues)+1:02d}", topic=question, description=f"A decision is still needed for: {question}.", suggested_owner=owner, target_gate="Before pilot"))


def add_unresolved_checklist_issues() -> None:
    for topic, status in checklist_rules.unresolved_topics(state.scenario, state.domain, state.answers_by_topic, state.topic_attempts):
        if any(issue.topic == topic.label for issue in state.open_issues):
            continue
        state.open_issues.append(OpenIssue(issue_id=f"OI-{len(state.open_issues)+1:02d}", topic=topic.label, description=f"The {topic.label} decision remains {status} after clarification rounds.", suggested_owner="Product owner", target_gate="Before project baseline"))


@st.cache_resource(show_spinner=False)
def _cached_llm(provider: str, model: str, api_key: str, base_url: str):
    class AuditedLLM:
        def __init__(self):
            self.client = create_llm(provider, model, api_key, base_url)
        def generate(self, prompt, schema):
            prompt_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]
            evidence_ids = sorted(set(re.findall(r"\[E\d+\]", prompt)))
            try:
                return self.client.generate(prompt, schema)
            finally:
                audit("llm_call", {"prompt_sha256_prefix": prompt_hash, "schema": schema.__name__, "evidence_ids": evidence_ids})
    return AuditedLLM()


def llm_client():
    return _cached_llm(settings.llm_provider, settings.llm_model, settings.openai_api_key, settings.ollama_base_url)


try:
    knowledge_retriever = get_retriever(str(settings.chroma_path))
    knowledge_base_empty = knowledge_retriever.collection.count() == 0
except Exception as exc:
    knowledge_retriever = None
    knowledge_base_empty = True
    knowledge_base_error = str(exc)


def show_model_error(exc: Exception) -> None:
    state.generation_error = str(exc)
    state.retry_action = "clarifications" if state.questions else "requirements"
    st.session_state.state = state
    st.rerun()


def reset_project() -> None:
    st.session_state.state = ProjectState(session_id=state.session_id)
    clear_project_widgets()
    st.rerun()


def clear_project_widgets() -> None:
    for key in list(st.session_state.keys()):
        if key.startswith(("clarification_", "req_", "sdlc_", "srs_")):
            st.session_state.pop(key, None)


def start_project(scenario: str) -> bool:
    try:
        safe_scenario, input_flags = sanitize_user_text(scenario)
        domain = "; ".join(infer_banking_domains(safe_scenario))
        coordinator.start_project(state, safe_scenario, domain)
        state.input_notices = list(dict.fromkeys(input_flags))
        clear_project_widgets()
        state.missing_items = gaps(state.scenario, {}, state.domain)
        state.questions = initial_clarification_questions(state.scenario, state.domain)
        available_topics = checklist_rules.open_topics(state.scenario, state.domain, state.answers_by_topic, state.topic_attempts)
        state.question_topics = {topic.question: topic.id for topic in available_topics[:len(state.questions)]}
        for topic in available_topics[:len(state.questions)]:
            state.topic_attempts[topic.id] = state.topic_attempts.get(topic.id, 0) + 1
        if not state.questions:
            state.requirements = coordinator.draft_requirements(llm_client(), state.scenario, {}, get_retriever(str(settings.chroma_path)), state.domain, state.open_issues)[1]
            state.stage = "requirements"
        else:
            state.stage = "clarifications"
        if state.questions:
            state.clarification_round = 1
        if state.stage == "requirements":
            state.missing_items = gaps(state.scenario, state.answers, state.domain)
        st.session_state.state = state
        return True
    except Exception as exc:
        state.generation_error = str(exc)
        state.retry_action = "requirements"
        st.session_state.state = state
        st.rerun()
        return False


def submit_clarifications(round_number: int, question_keys: list[tuple[str, str]]) -> bool:
    unanswered = [question for question, key in question_keys if not st.session_state.get(key, "").strip()]
    if unanswered:
        st.warning(f"Please answer the {len(unanswered)} remaining question(s), or write ‘Out of scope’ with a short reason.")
        return False
    current_answers = {}
    for question, key in question_keys:
        safe_answer, input_flags = sanitize_user_text(st.session_state[key].strip())
        current_answers[question] = safe_answer
        state.input_notices.extend(flag for flag in input_flags if flag not in state.input_notices)
        record_answer_disposition(state.question_topics.get(question, question), question, safe_answer)
    coordinator.submit_answers(state, current_answers)
    try:
        with st.spinner("Checking your answers for any important gaps…"):
            retriever = get_retriever(str(settings.chroma_path))
            next_topics = checklist_rules.open_topics(state.scenario, state.domain, state.answers_by_topic, state.topic_attempts) if round_number < 3 else []
            next_topics = next_topics[:5]
            next_questions = [topic.question for topic in next_topics]
            if not next_questions and round_number < 3:
                next_questions = clarification_agent(llm_client(), state.scenario, [], retriever, state.domain, limit=2,
                    previous_questions=[q for item in state.clarification_history for q in item["questions"]] + [q for q, _ in question_keys], answers=state.answers)
            state.question_topics = {topic.question: topic.id for topic in next_topics}
            for topic in next_topics:
                state.topic_attempts[topic.id] = state.topic_attempts.get(topic.id, 0) + 1
            drafts = []
            if not next_questions:
                add_unresolved_checklist_issues()
                _, drafts = coordinator.draft_requirements(llm_client(), state.scenario, state.answers, retriever, state.domain, state.open_issues)
        state.clarification_history.append({"round": round_number, "questions": [q for q, _ in question_keys], "answers": current_answers})
        state.generation_error = None
        state.retry_action = None
        state.requirements = drafts or state.requirements
        audit("clarification_answers_submitted", {"round": round_number, "answered": len(question_keys), "draft_requirement_count": len(state.requirements)})
        if next_questions:
            state.questions = next_questions
            state.clarification_round = round_number + 1
            state.stage = "clarifications"
            audit("clarification_questions_created", {"round": state.clarification_round, "question_count": len(next_questions)})
        else:
            state.questions = []
            state.stage = "requirements"
        state.missing_items = gaps(state.scenario, state.answers, state.domain)
        st.session_state.state = state
        return True
    except Exception as exc:
        state.generation_error = str(exc)
        state.retry_action = "clarifications"
        st.session_state.state = state
        st.rerun()
        return False


def skip_remaining_questions() -> bool:
    try:
        add_unresolved_checklist_issues()
        with st.spinner("Drafting requirements from the confirmed project facts…"):
            coordinator.skip_to_requirements(state, llm_client(), get_retriever(str(settings.chroma_path)))
        state.questions = []
        state.question_topics = {}
        state.stage = "requirements"
        st.session_state.state = state
        return True
    except Exception as exc:
        state.generation_error = str(exc)
        state.retry_action = "requirements"
        st.session_state.state = state
        return False


def select_sdlc() -> None:
    try:
        with st.spinner("Comparing SDLC models against the project factors…"):
            ranking, explanation = coordinator.recommend_sdlc(llm_client(), state.scenario, [r for r in state.requirements if r.approval_status == "accepted"], get_retriever(str(settings.chroma_path)), state.domain, state.answers)
        state.sdlc_ranking = ranking
        state.sdlc_factors = explanation.factor_ratings
        state.sdlc_factor_sources = explanation.factor_sources
        state.sdlc_explanation = explanation.model_dump()
        state.warnings.extend(warning for warning in explanation.warnings if warning not in state.warnings)
        state.sdlc_approved = False
        state.srs_path = None
        state.srs_validation = {}
        state.srs_approved = False
        st.session_state.state = state
        audit("sdlc_recommendation_created", {"ranking": ranking})
    except Exception as exc:
        state.generation_error = str(exc)
        state.retry_action = "sdlc"
        st.session_state.state = state
        st.rerun()


def build_srs() -> None:
    try:
        explanation = Explanation(**state.sdlc_explanation)
        details = explanation.why_selected or explanation.rationale
        path = Path("outputs/generated") / state.session_id / "SRS.docx"
        result = coordinator.build_srs(
            path, state.scenario, [r for r in state.requirements if r.approval_status == "accepted"],
            state.sdlc_ranking, details, explanation.workflow, state.answers, state.domain,
            open_issues=state.open_issues, exclusions=state.exclusions,
            denied=[r for r in state.requirements if r.approval_status == "rejected"],
            factors={name: {"rating": value, "source": state.sdlc_factor_sources.get(name, "not stated")} for name, value in state.sdlc_factors.items()},
            baseline_approved=state.srs_approved,
        )
        state.srs_path = result["path"]
        state.srs_validation = result["validation"]
        state.stage = "srs"
        state.generation_error = None
        state.retry_action = None
        st.session_state.state = state
        audit("srs_draft_generated", result)
    except Exception as exc:
        state.generation_error = str(exc)
        state.retry_action = "srs"
        st.session_state.state = state
        st.error(f"The specification could not be created: {exc}")


def _display_items(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        return " · ".join(str(item) for item in value if item)
    return str(value)


def render_workflow(workflow: list) -> None:
    for index, phase in enumerate(workflow, start=1):
        if not isinstance(phase, dict):
            with st.container(border=True):
                st.markdown(f"**Step {index}**")
                st.write(str(phase))
            continue
        title = phase.get("title") or phase.get("phase") or phase.get("name") or f"Phase {index}"
        activities = phase.get("activities") or phase.get("items") or phase.get("tasks") or []
        with st.container(border=True):
            st.markdown(f"#### {title}")
            if phase.get("description"):
                st.write(phase["description"])
            if phase.get("entry_criteria"):
                st.caption("Entry: " + _display_items(phase["entry_criteria"]))
            if phase.get("exit_criteria"):
                st.caption("Exit: " + _display_items(phase["exit_criteria"]))
            if phase.get("approval_gate"):
                st.caption("Approval gate: " + _display_items(phase["approval_gate"]))
            if isinstance(activities, (str, dict)):
                activities = [activities]
            for item in activities:
                if isinstance(item, dict):
                    activity = item.get("activity") or item.get("name") or item.get("task") or item.get("title") or "Activity"
                    st.markdown(f"**{activity}**")
                    meta = []
                    if item.get("role"):
                        meta.append("Owner: " + str(item["role"]))
                    if item.get("deliverables"):
                        meta.append("Deliverables: " + _display_items(item["deliverables"]))
                    if item.get("controls"):
                        meta.append("Controls: " + _display_items(item["controls"]))
                    if item.get("entry_criteria"):
                        meta.append("Entry: " + _display_items(item["entry_criteria"]))
                    if item.get("exit_criteria"):
                        meta.append("Exit: " + _display_items(item["exit_criteria"]))
                    if meta:
                        st.caption("\n\n".join(meta))
                else:
                    st.markdown(f"- {item}")


def render_srs_document(path: str) -> None:
    """Render the complete generated specification in the app, including its tables."""
    from docx import Document
    from docx.text.paragraph import Paragraph
    from docx.table import Table

    document = Document(path)
    st.markdown(f"# {document.paragraphs[0].text if document.paragraphs else 'Software Requirements Specification'}")
    st.caption(f"{state.domain} · Version 1.0")
    table_index = 0
    for element in document.element.body.iterchildren():
        if element.tag.endswith("}p"):
            paragraph = Paragraph(element, document)
            content = paragraph.text.strip()
            if not content:
                continue
            style = paragraph.style.name
            if style == "Title":
                continue
            if style.startswith("Heading 1"):
                st.markdown(f"## {content}")
            elif style.startswith("Heading 2"):
                st.markdown(f"### {content}")
            elif style.startswith("Heading 3"):
                st.markdown(f"#### {content}")
            elif style.startswith("Heading 4"):
                st.markdown(f"**{content}**")
            elif style.startswith("List"):
                st.markdown(f"- {content}")
            else:
                st.write(content)
        elif element.tag.endswith("}tbl"):
            table = Table(element, document)
            rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
            if rows:
                records=[dict(zip(rows[0],row)) for row in rows[1:]]
                if records:
                    st.dataframe(records, hide_index=True, use_container_width=True, key=f"srs_table_{table_index}")
                table_index += 1


# Single-page project workspace: no sidebar page switching or tabs.
head_left, head_right = st.columns([5, 1])
with head_left:
    st.markdown("## Banking Requirements Studio")
    st.caption("Shape your banking product idea into approved requirements, a delivery approach, and a complete specification.")
with head_right:
    if st.button("Start over", use_container_width=True):
        reset_project()

if state.generation_error:
    st.error(f"This step could not finish: {state.generation_error}")
    if st.button("Retry this step", type="primary", key="retry_generation"):
        action = state.retry_action
        state.generation_error = None
        if action == "clarifications":
            keys = [(question, f"clarification_{state.clarification_round}_{i}") for i, question in enumerate(state.questions)]
            submit_clarifications(state.clarification_round, keys)
        elif action == "sdlc":
            select_sdlc()
        elif action == "srs":
            build_srs()
        elif action == "start":
            start_project(state.scenario)
        else:
            try:
                with st.spinner("Drafting requirements from your project details…"):
                    _, state.requirements = coordinator.draft_requirements(
                        llm_client(), state.scenario, state.answers,
                        get_retriever(str(settings.chroma_path)), state.domain, state.open_issues,
                    )
                state.questions = []
                state.stage = "requirements"
                state.generation_error = None
                state.retry_action = None
            except Exception as exc:
                state.generation_error = str(exc)
        st.session_state.state = state
        st.rerun()

st.progress(1.0 if state.srs_path else 0.75 if state.sdlc_approved else 0.5 if state.requirements else 0.25 if state.scenario else 0.0,
            text="Project plan · Brief → Questions → Requirements → Delivery plan → Specification")
if not llm_ready:
    st.warning("The assistant is not ready to analyze this project yet. Check that it is available, then refresh this page.")
if knowledge_base_empty:
    st.warning("The project knowledge base is empty, so requirement drafts will rely on your project details until knowledge files are added.")
if state.warnings:
    for warning in state.warnings:
        st.warning(warning)
if state.input_notices:
    for notice in state.input_notices:
        st.info(notice)

# 1. Project brief
st.markdown("## 1 · Project brief")
st.caption("Describe the product, who it serves, and what it should help them do. The project area is identified from your description.")
with st.form("project_brief_form"):
    scenario_input = st.text_area(
        "What are you building?",
        value=state.scenario,
        height=140,
        max_chars=6000,
        placeholder="Example: Small-business owners apply for a loan online, upload documents, and track progress. Bank staff review applications and make lending decisions.",
    )
    start_clicked = st.form_submit_button("Save brief and prepare all questions", type="primary", disabled=not llm_ready, use_container_width=True)
if start_clicked:
    if len(scenario_input.strip()) < 25:
        st.error("Please describe the project in at least a few sentences.")
    else:
        start_project(scenario_input)
if state.scenario:
    with st.container(border=True):
        st.markdown(f"**Project area:** {state.domain}")
        st.write(state.scenario)

# 2. One complete clarification form, followed only by ambiguity questions if needed.
if state.scenario:
    st.divider()
    st.markdown("## 2 · Project questions")
    st.caption("Answer these together. Short answers are fine. Write **Not decided yet** if something still needs a decision, or **Not applicable** if it is outside the project.")
    if state.questions:
        if state.clarification_history:
            with st.expander("Earlier answers", expanded=False):
                for item in state.clarification_history:
                    for question, answer in item.get("answers", {}).items():
                        st.markdown(f"**{question}**")
                        st.write(answer)
        st.info(f"{len(state.questions)} question(s) to answer")
        with st.form(f"clarification_form_{state.clarification_round}"):
            question_keys = []
            for i, question in enumerate(state.questions):
                key = f"clarification_{state.clarification_round}_{i}"
                question_keys.append((question, key))
                st.text_area(question, key=key, value=state.answers.get(question, ""), height=65,
                             placeholder="A short answer, Not decided yet, or Not applicable")
            clarification_submitted = st.form_submit_button("Save answers and continue", type="primary", disabled=not llm_ready, use_container_width=True)
        if clarification_submitted:
            if submit_clarifications(state.clarification_round, question_keys):
                st.rerun()
        if st.button("Skip remaining questions and draft requirements", key="skip_questions"):
            if skip_remaining_questions():
                st.rerun()
    elif state.stage in ("requirements", "sdlc", "srs"):
        st.success("Clarification is complete.")
        if state.clarification_history:
            with st.expander("Review all answers", expanded=False):
                for item in state.clarification_history:
                    for question, answer in item.get("answers", {}).items():
                        st.markdown(f"**{question}**")
                        st.write(answer)
    else:
        st.info("Save the brief to get the full question list.")

# 3. Requirement review. Decisions are submitted together to avoid rerunning once per item.
if state.scenario and not state.questions and state.requirements:
    st.divider()
    st.markdown("## 3 · Confirm the requirements")
    accepted = sum(req.approval_status == "accepted" for req in state.requirements)
    denied = sum(req.approval_status == "rejected" for req in state.requirements)
    undecided = len(state.requirements) - accepted - denied
    st.caption(f"{accepted + denied} of {len(state.requirements)} decided · {accepted} accepted · {denied} denied · {undecided} undecided")
    st.write("Review each proposed requirement. Choose **Accept** to include it in the specification, or **Deny** to leave it out and explain why. Save your decisions when you are ready.")
    with st.form("all_requirement_decisions"):
        for index, req in enumerate(state.requirements):
            with st.container(border=True):
                category_labels={"functional":"Customer and staff actions","business":"Business rules","data-management":"Information and records","integration":"Connected services","security":"Access and protection","privacy":"Privacy","audit/reporting":"Audit history and reports","performance":"Performance","availability":"Service availability","usability":"Ease of use","operational":"Operations","regulatory":"Banking rules"}
                shown_categories=[category_labels.get(category.lower(),category.replace("-"," ").title()) for category in req.categories]
                priority_label="Priority to confirm" if req.priority == "unset" else f"{req.priority.title()} priority"
                st.markdown(f"**{req.requirement_id}** · {priority_label} · {', '.join(shown_categories) or 'General'}")
                st.text_area("Requirement wording", value=req.statement, key=f"req_edit_{index}", height=75)
                if req.acceptance_criteria:
                    st.caption("Acceptance: " + " · ".join(req.acceptance_criteria))
                with st.expander("Why this is included"):
                    st.write(req.business_justification or "This item was proposed from the project details you provided.")
                    if req.evidence:
                        for item in req.evidence:
                            st.markdown(f"**{item.get('label')}: {item.get('title')}**")
                            st.caption(f"{item.get('path')} · v{item.get('version')} · distance {item.get('distance', 0):.3f}")
                            st.write(item.get("text", ""))
                    else:
                        st.caption("No KB evidence (project-specific requirement).")
                    if req.assumptions:
                        st.caption("Before accepting: " + " · ".join(req.assumptions))
                old_choice = {"accepted": "Accept", "rejected": "Deny"}.get(req.approval_status, "Choose")
                options = ["Choose", "Accept", "Deny"]
                st.radio("Decision", options, index=options.index(old_choice), horizontal=True, key=f"req_decision_{index}")
                priority_options = ["Must", "Should", "Could", "Won't", "Unset"]
                priority_value = "Unset" if req.priority == "unset" else req.priority.title()
                st.selectbox("Proposed priority", priority_options, index=priority_options.index(priority_value), key=f"req_priority_{index}")
                st.text_input("Reason (required only when denied)", value=req.review_note or "", key=f"req_review_note_{index}", placeholder="Briefly explain why this is outside the project.")
        confirm_accept_remaining = st.checkbox("I confirm: accept every remaining undecided requirement", key="req_confirm_accept_remaining")
        decisions_submitted = st.form_submit_button("Save all requirement decisions", type="primary", use_container_width=True)
    if decisions_submitted:
        previous_review = [(r.requirement_id, r.statement, r.approval_status, r.priority, r.review_note) for r in state.requirements]
        decisions = []
        missing_reasons = []
        for index, req in enumerate(state.requirements):
            decision = st.session_state.get(f"req_decision_{index}", "Choose")
            note = st.session_state.get(f"req_review_note_{index}", "").strip()
            statement = st.session_state.get(f"req_edit_{index}", req.statement).strip()
            priority = st.session_state.get(f"req_priority_{index}", "Unset").lower().replace("won't", "wont")
            if decision == "Choose":
                status = "accepted" if confirm_accept_remaining and req.approval_status == "pending" else req.approval_status
                decisions.append((req, status, "", statement, priority))
            elif decision == "Deny" and not note:
                missing_reasons.append(req.requirement_id)
            else:
                status = "accepted" if decision == "Accept" else "rejected"
                decisions.append((req, status, note if status == "rejected" else "", statement, priority))
        if missing_reasons:
            st.error("Add a denial reason for: " + ", ".join(missing_reasons))
        else:
            for req, status, note, statement, priority in decisions:
                if statement != req.statement and status == "accepted":
                    status = "pending"
                req.statement = statement
                req.approval_status = status
                req.review_note = note or None
                req.priority = priority
            audit("requirements_review_saved", {"accepted": sum(req.approval_status == "accepted" for req in state.requirements), "denied": sum(req.approval_status == "rejected" for req in state.requirements), "pending": sum(req.approval_status == "pending" for req in state.requirements), "accept_all_confirmed": confirm_accept_remaining})
            current_review = [(r.requirement_id, r.statement, r.approval_status, r.priority, r.review_note) for r in state.requirements]
            if current_review != previous_review:
                state.sdlc_ranking = []
                state.sdlc_factors = {}
                state.sdlc_factor_sources = {}
                state.sdlc_explanation = {}
                state.sdlc_approved = False
                state.srs_path = None
                state.srs_validation = {}
            st.success("Requirement decisions saved.")

    accepted_requirements = [req for req in state.requirements if req.approval_status == "accepted"]
    all_decided = bool(state.requirements) and all(req.approval_status in ("accepted", "rejected") for req in state.requirements)
    if not all_decided:
        st.info("Choose Accept or Deny for every requirement before moving on.")
    elif not accepted_requirements:
        st.warning("Accept at least one requirement before generating the SRS.")

    # 4. Delivery recommendation stays directly below the requirements.
    st.divider()
    st.markdown("## 4 · Delivery approach")
    st.caption("The recommendation compares six course delivery models against your brief, answers, and accepted requirements.")
    can_select_sdlc = coordinator.can_select_sdlc(state.requirements)
    if not state.sdlc_ranking:
        if st.button("Recommend a delivery approach", type="primary", disabled=not (can_select_sdlc and llm_ready)):
            select_sdlc()
    if state.sdlc_ranking:
        best = state.sdlc_ranking[0]
        explanation = Explanation(**state.sdlc_explanation) if state.sdlc_explanation else None
        with st.container(border=True):
            st.caption("RECOMMENDED DELIVERY APPROACH")
            result_cols = st.columns([3, 1])
            result_cols[0].markdown(f"### {best['model']}")
            result_cols[1].metric("Fit score", f"{best['score']}%")
            if explanation:
                if explanation.close_call:
                    st.info(f"Close call: {state.sdlc_ranking[0]['model']} and {state.sdlc_ranking[1]['model']} are within five points. The factor most likely to change the order is {explanation.flip_factor.replace('_', ' ')}.")
                if explanation.model_overview:
                    st.write(explanation.model_overview)
                st.markdown("#### Why it fits this project")
                st.write(explanation.why_selected or explanation.rationale)
                if explanation.factor_ratings:
                    assessment=[]
                    for factor, rating in explanation.factor_ratings.items():
                        level="High" if rating >= 4 else "Moderate" if rating >= 2.5 else "Low"
                        assessment.append({"Factor": FACTOR_LABELS.get(factor, factor.replace("_", " ")), "Level": f"{level} · {rating:g}/5", "Source": explanation.factor_sources.get(factor, "default (not stated)")})
                    with st.expander("Project factors behind the recommendation"):
                        st.dataframe(assessment, hide_index=True, use_container_width=True)
                        st.caption(explanation.selection_method)
                if explanation.tradeoffs:
                    with st.expander("Trade-offs and how to manage them"):
                        for item in explanation.tradeoffs:
                            st.markdown(f"- {item}")
                if explanation.alternatives:
                    with st.expander("How it compares with other approaches"):
                        for item in explanation.alternatives:
                            st.markdown(f"- {item}")
        with st.expander("Compare all six approaches"):
            st.dataframe([{"Rank": i + 1, "Model": row["model"], "Fit score": f"{row['score']}%"} for i, row in enumerate(state.sdlc_ranking)], hide_index=True, use_container_width=True)
        if explanation and explanation.workflow:
            st.markdown("### What delivery looks like")
            render_workflow(explanation.workflow)
        if state.sdlc_approved:
            st.success("Delivery approach selected.")
        elif st.button("Use this delivery approach", type="primary", key="approve_sdlc"):
            state.sdlc_approved = True
            audit("sdlc_approved", {"selected": best["model"]})

    # 5. Create and present the specification directly in the workspace.
    st.divider()
    st.markdown("## 5 · Project specification")
    ready_for_srs = coordinator.can_generate_srs(state.requirements, state.sdlc_approved) and bool(state.sdlc_explanation)
    if not state.srs_path:
        st.caption("Your approved requirements and delivery approach will be organized into a complete, IEEE-style specification below.")
        if st.button("Create the project specification", type="primary", disabled=not ready_for_srs, use_container_width=True):
            with st.spinner("Preparing your project specification…"):
                build_srs()
    if state.srs_path and Path(state.srs_path).exists():
        if not state.srs_validation.get("ok", True):
            st.error("The specification needs fixes before it is ready for approval: " + " ".join(state.srs_validation.get("issues", [])))
        with st.container(border=True):
            try:
                render_srs_document(state.srs_path)
            except Exception as exc:
                st.warning("The specification preview could not be displayed right now. Please try refreshing this page.")
        if not state.srs_approved:
            if st.button("Approve this specification", type="primary", key="approve_srs"):
                state.srs_approved = True
                build_srs()
                audit("srs_baseline_approved", {"path": state.srs_path, "requirement_count": len(accepted_requirements)})
        else:
            st.success("Specification approved.")

st.divider()
st.caption("Your project decisions and specification are together in this workspace.")
