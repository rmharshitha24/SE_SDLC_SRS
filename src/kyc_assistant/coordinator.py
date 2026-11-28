"""Small, approval-aware coordinator for the Streamlit workflow."""
from pathlib import Path
from typing import Any

from kyc_assistant.agents import requirements_agent, sdlc_agent
from kyc_assistant.models import ProjectState, Requirement
from kyc_assistant.srs import generate_srs


def can_select_sdlc(requirements: list[Requirement]) -> bool:
    return bool(requirements) and any(r.approval_status == "accepted" for r in requirements) and all(r.approval_status in {"accepted", "rejected"} for r in requirements)


def can_generate_srs(requirements: list[Requirement], sdlc_approved: bool) -> bool:
    return can_select_sdlc(requirements) and sdlc_approved


def start_project(state: ProjectState, scenario: str, domain: str, questions: list[str] | None = None) -> ProjectState:
    state.scenario, state.domain = scenario, domain
    state.clarification_round = 0
    state.clarification_history = []
    state.clarification_topics_asked = []
    state.stage = "brief"
    state.missing_items = []
    state.questions = list(questions or [])
    state.answers = {}
    state.answers_by_topic = {}
    state.question_topics = {}
    state.topic_attempts = {}
    state.requirements = []
    state.open_issues = []
    state.exclusions = []
    state.warnings = []
    state.input_notices = []
    state.sdlc_factors = {}
    state.sdlc_factor_sources = {}
    state.sdlc_ranking = []
    state.sdlc_explanation = {}
    state.sdlc_approved = False
    state.srs_path = None
    state.srs_validation = {}
    state.srs_approved = False
    state.generation_error = None
    state.retry_action = None
    return state


def submit_answers(state: ProjectState, answers: dict[str, str]) -> ProjectState:
    changed = any(state.answers.get(question) != answer for question, answer in answers.items())
    state.answers.update(answers)
    if changed:
        state.sdlc_ranking = []
        state.sdlc_factors = {}
        state.sdlc_factor_sources = {}
        state.sdlc_explanation = {}
        state.sdlc_approved = False
        state.srs_path = None
        state.srs_validation = {}
        state.srs_approved = False
    return state


def skip_to_requirements(state: ProjectState, llm, retriever) -> ProjectState:
    _, state.requirements = draft_requirements(llm, state.scenario, state.answers, retriever, state.domain, state.open_issues)
    state.questions = []
    state.question_topics = {}
    state.stage = "requirements"
    return state


def draft_requirements(llm, scenario: str, answers: dict[str, str], retriever, domain: str, open_issues=None):
    return requirements_agent(llm, scenario, answers, retriever, domain, ask_questions=False, open_issues=open_issues)


def recommend_sdlc(llm, scenario: str, requirements: list[Requirement], retriever, domain: str, answers: dict[str, str]):
    return sdlc_agent(llm, scenario, requirements, retriever, domain, answers)


def build_srs(path: Path, scenario: str, requirements: list[Requirement], ranking: list[dict[str, Any]], rationale: str, workflow: list[dict[str, Any]], answers: dict[str, str], domain: str, **kwargs):
    return generate_srs(path, scenario, requirements, ranking, rationale, workflow, answers, domain, **kwargs)
