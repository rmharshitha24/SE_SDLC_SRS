from pathlib import Path
import streamlit as st

from kyc_assistant.agents import FACTOR_LABELS, clarification_agent, gaps, infer_banking_domains, initial_clarification_questions, requirements_agent, sdlc_agent
from kyc_assistant.audit import append_event
from kyc_assistant.config import get_settings
from kyc_assistant.llm import create_llm
from kyc_assistant.models import AuditEvent, ProjectState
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
.stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] button { background:#075c78 !important; color:#fff !important; border-color:#075c78 !important; font-weight:650 !important; }
.stButton > button:not([kind="primary"]) { background:#fff !important; color:#17364d !important; border-color:#9eafbd !important; }
hr { border-color:var(--line); }
</style>
""", unsafe_allow_html=True)

settings = get_settings()
if "state" not in st.session_state:
    st.session_state.state = ProjectState(session_id="streamlit-session")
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
    append_event(settings.audit_log_path, AuditEvent(event_type=event_type, session_id=state.session_id, payload=payload))


def llm_client():
    return create_llm(settings.llm_provider, settings.llm_model, settings.openai_api_key, settings.ollama_base_url)


def show_model_error(exc: Exception) -> None:
    st.error("We couldn't complete this step. Your project details are still here; please try again.")


def reset_project() -> None:
    st.session_state.state = ProjectState(session_id=state.session_id)
    for key in list(st.session_state.keys()):
        if key.startswith(("clarification_", "req_", "sdlc_")):
            st.session_state.pop(key, None)
    st.rerun()


def start_project(scenario: str) -> bool:
    try:
        # A new brief invalidates all downstream drafts and approvals.
        state.scenario = scenario.strip()
        state.domain = "; ".join(infer_banking_domains(scenario))
        state.clarification_round = 0
        state.clarification_history = []
        state.clarification_topics_asked = []
        state.answers = {}
        state.questions = []
        state.requirements = []
        state.sdlc_ranking = []
        state.sdlc_approved = False
        state.srs_path = None
        state.srs_approved = False
        state.stage = "brief"
        state.missing_items = gaps(state.scenario, {}, state.domain)
        state.questions = initial_clarification_questions(state.scenario, state.domain)
        if not state.questions:
            state.requirements = requirements_agent(llm_client(), state.scenario, {}, KnowledgeRetriever(settings.chroma_path), state.domain, ask_questions=False)[1]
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
        show_model_error(exc)
        return False


def submit_clarifications(round_number: int, question_keys: list[tuple[str, str]]) -> bool:
    unanswered = [question for question, key in question_keys if not st.session_state.get(key, "").strip()]
    if unanswered:
        st.warning(f"Please answer the {len(unanswered)} remaining question(s), or write ‘Out of scope’ with a short reason.")
        return False
    for question, key in question_keys:
        state.answers[question] = st.session_state[key].strip()
    try:
        current_answers = {q: st.session_state[k].strip() for q, k in question_keys}
        with st.spinner("Checking your answers for any important gaps…"):
            retriever = KnowledgeRetriever(settings.chroma_path)
            next_questions = clarification_agent(llm_client(), state.scenario, [], retriever, state.domain, limit=8,
                previous_questions=[q for item in state.clarification_history for q in item["questions"]] + [q for q, _ in question_keys], answers=state.answers)
            drafts = []
            if not next_questions:
                _, drafts = requirements_agent(llm_client(), state.scenario, state.answers, retriever, state.domain, ask_questions=False)
        state.clarification_history.append({"round": round_number, "questions": [q for q, _ in question_keys], "answers": current_answers})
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
        show_model_error(exc)
        return False


def select_sdlc() -> None:
    try:
        with st.spinner("Comparing SDLC models against the project factors…"):
            ranking, explanation = sdlc_agent(llm_client(), state.scenario, [r for r in state.requirements if r.approval_status == "accepted"], KnowledgeRetriever(settings.chroma_path), state.domain, state.answers)
        state.sdlc_ranking = ranking
        state.sdlc_approved = False
        state.srs_path = None
        state.srs_approved = False
        st.session_state.explanation = explanation
        st.session_state.state = state
        audit("sdlc_recommendation_created", {"ranking": ranking})
    except Exception as exc:
        show_model_error(exc)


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

st.progress(1.0 if state.srs_path else 0.75 if state.sdlc_approved else 0.5 if state.requirements else 0.25 if state.scenario else 0.0,
            text="Project plan · Brief → Questions → Requirements → Delivery plan → Specification")
if not llm_ready:
    st.warning("The assistant is not ready to analyze this project yet. Check that it is available, then refresh this page.")

# 1. Project brief
st.markdown("## 1 · Project brief")
st.caption("Describe the product, who it serves, and what it should help them do. The project area is identified from your description.")
with st.form("project_brief_form"):
    scenario_input = st.text_area(
        "What are you building?",
        value=state.scenario,
        height=140,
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
    st.caption(f"{len(state.requirements)} requirements · {accepted} accepted · {denied} denied · {undecided} undecided")
    st.write("Review each proposed requirement. Choose **Accept** to include it in the specification, or **Deny** to leave it out and explain why. Save your decisions when you are ready.")
    with st.form("all_requirement_decisions"):
        for index, req in enumerate(state.requirements):
            with st.container(border=True):
                category_labels={"functional":"Customer and staff actions","business":"Business rules","data-management":"Information and records","integration":"Connected services","security":"Access and protection","privacy":"Privacy","audit/reporting":"Audit history and reports","performance":"Performance","availability":"Service availability","usability":"Ease of use","operational":"Operations","regulatory":"Banking rules"}
                shown_categories=[category_labels.get(category.lower(),category.replace("-"," ").title()) for category in req.categories]
                priority_label="Priority to confirm" if req.priority == "unset" else f"{req.priority.title()} priority"
                st.markdown(f"**{req.requirement_id}** · {priority_label} · {', '.join(shown_categories) or 'General'}")
                st.write(req.statement)
                if req.acceptance_criteria:
                    st.caption("Acceptance: " + " · ".join(req.acceptance_criteria))
                with st.expander("Why this is included"):
                    st.write(req.business_justification or "This item was proposed from the project details you provided.")
                    if req.assumptions:
                        st.caption("Before accepting: " + " · ".join(req.assumptions))
                old_choice = {"accepted": "Accept", "rejected": "Deny"}.get(req.approval_status, "Choose")
                options = ["Choose", "Accept", "Deny"]
                st.radio("Decision", options, index=options.index(old_choice), horizontal=True, key=f"req_decision_{index}")
                st.text_input("Reason (required only when denied)", value=req.review_note or "", key=f"req_review_note_{index}", placeholder="Briefly explain why this is outside the project.")
        decisions_submitted = st.form_submit_button("Save all requirement decisions", type="primary", use_container_width=True)
    if decisions_submitted:
        decisions = []
        missing_reasons = []
        for index, req in enumerate(state.requirements):
            decision = st.session_state.get(f"req_decision_{index}", "Choose")
            note = st.session_state.get(f"req_review_note_{index}", "").strip()
            if decision == "Choose":
                decisions.append((req, "pending", ""))
            elif decision == "Deny" and not note:
                missing_reasons.append(req.requirement_id)
            else:
                status = "accepted" if decision == "Accept" else "rejected"
                decisions.append((req, status, note if status == "rejected" else ""))
        if missing_reasons:
            st.error("Add a denial reason for: " + ", ".join(missing_reasons))
        else:
            for req, status, note in decisions:
                req.approval_status = status
                req.review_note = note or None
            audit("requirements_review_saved", {"accepted": sum(s == "accepted" for _, s, _ in decisions), "denied": sum(s == "rejected" for _, s, _ in decisions), "pending": sum(s == "pending" for _, s, _ in decisions)})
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
    st.caption("The recommendation compares seven established delivery approaches against the needs in your brief and accepted requirements.")
    can_select_sdlc = all_decided and bool(accepted_requirements)
    if not state.sdlc_ranking:
        if st.button("Recommend a delivery approach", type="primary", disabled=not (can_select_sdlc and llm_ready)):
            select_sdlc()
    if state.sdlc_ranking:
        best = state.sdlc_ranking[0]
        explanation = st.session_state.get("explanation")
        with st.container(border=True):
            st.caption("RECOMMENDED DELIVERY APPROACH")
            result_cols = st.columns([3, 1])
            result_cols[0].markdown(f"### {best['model']}")
            result_cols[1].metric("Evidence fit", f"{best['score']}%")
            if explanation:
                if explanation.model_overview:
                    st.write(explanation.model_overview)
                st.markdown("#### Why it fits this project")
                st.write(explanation.why_selected or explanation.rationale)
                if explanation.factor_ratings:
                    assessment=[]
                    for factor, rating in explanation.factor_ratings.items():
                        level="High" if rating >= 4 else "Moderate" if rating >= 2.5 else "Low"
                        assessment.append({"Project consideration": FACTOR_LABELS.get(factor, factor.replace("_", " ")).title(), "Assessment": f"{level} · {rating:g}/5"})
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
        with st.expander("Compare all seven approaches"):
            st.dataframe([{"Rank": i + 1, "Model": row["model"], "Relative fit": f"{row['score']}%"} for i, row in enumerate(state.sdlc_ranking)], hide_index=True, use_container_width=True)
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
    ready_for_srs = all_decided and bool(accepted_requirements) and state.sdlc_approved and "explanation" in st.session_state
    if not state.srs_path:
        st.caption("Your approved requirements and delivery approach will be organized into a complete, IEEE-style specification below.")
        if st.button("Create the project specification", type="primary", disabled=not ready_for_srs, use_container_width=True):
            try:
                explanation = st.session_state.explanation
                sdlc_explanation = explanation.why_selected or explanation.rationale
                if explanation.model_overview:
                    sdlc_explanation = explanation.model_overview + "\n\n" + sdlc_explanation
                if explanation.selection_method:
                    sdlc_explanation += "\n\nHow the comparison was calculated: " + explanation.selection_method
                if explanation.factor_ratings:
                    ratings = "; ".join(f"{FACTOR_LABELS.get(key, key.replace('_', ' ')).title()}: {value:g}/5" for key, value in explanation.factor_ratings.items())
                    sdlc_explanation += "\n\nProject-factor ratings: " + ratings
                if explanation.tradeoffs:
                    sdlc_explanation += "\n\nTrade-offs: " + "; ".join(explanation.tradeoffs)
                if explanation.alternatives:
                    sdlc_explanation += "\n\nWhy alternatives fit less well: " + "; ".join(explanation.alternatives)
                result = generate_srs(Path("outputs/generated/Banking_SRS.docx"), state.scenario, accepted_requirements, state.sdlc_ranking, sdlc_explanation, explanation.workflow, state.answers, state.domain)
                state.srs_path = result["path"]
                state.srs_approved = False
                state.stage = "srs"
                audit("srs_draft_generated", result)
            except Exception as exc:
                st.error("We couldn't create the specification. Your reviewed requirements are still here; please try again.")
    if state.srs_path and Path(state.srs_path).exists():
        with st.container(border=True):
            try:
                render_srs_document(state.srs_path)
            except Exception as exc:
                st.warning("The specification preview could not be displayed right now. Please try refreshing this page.")
        if not state.srs_approved:
            if st.button("Approve this specification", type="primary", key="approve_srs"):
                state.srs_approved = True
                audit("srs_baseline_approved", {"path": state.srs_path, "requirement_count": len(accepted_requirements)})
        else:
            st.success("Specification approved.")

st.divider()
st.caption("Your project decisions and specification are together in this workspace.")
