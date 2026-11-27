from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict
from kyc_assistant.agents import requirements_agent, sdlc_agent
from kyc_assistant.audit import append_event
from kyc_assistant.config import get_settings
from kyc_assistant.llm import create_llm
from kyc_assistant.models import AuditEvent, ProjectState
from kyc_assistant.retrieval import KnowledgeRetriever
from kyc_assistant.srs import generate_srs

class FlowState(TypedDict, total=False):
    scenario: str
    domain: str
    answers: dict[str, str]
    questions: list[str]
    requirements: list[Any]
    ranking: list[dict[str, Any]]
    rationale: str
    workflow: list[dict[str, Any]]
    srs_result: dict[str, Any]

def run_project(scenario: str, answers: dict[str, str] | None = None, state: ProjectState | None = None, domain: str = "General banking project") -> tuple[ProjectState, list[str]]:
    settings=get_settings(); llm=create_llm(settings.llm_provider,settings.llm_model,settings.openai_api_key,settings.ollama_base_url)
    retriever=KnowledgeRetriever(settings.chroma_path)
    state=state or ProjectState(session_id="demo"); state.domain=domain; initial: FlowState={"scenario":scenario,"domain":domain,"answers":answers or {}}
    def requirements_node(data: FlowState) -> FlowState:
        q,r=requirements_agent(llm,data["scenario"],data.get("answers",{}),retriever,data.get("domain",domain))
        return {"questions":q,"requirements":r}
    def sdlc_node(data: FlowState) -> FlowState:
        ranking,exp=sdlc_agent(llm,data["scenario"],data.get("requirements",[]),retriever,data.get("domain",domain),data.get("answers",{}))
        return {"ranking":ranking,"rationale":exp.rationale,"workflow":exp.workflow}
    def srs_node(data: FlowState) -> FlowState:
        result=generate_srs(Path("outputs/generated/Banking_SRS.docx"),data["scenario"],data.get("requirements",[]),data.get("ranking",[]),data.get("rationale",""),data.get("workflow",[]),data.get("answers",{}),data.get("domain",domain))
        return {"srs_result":result}
    graph=StateGraph(FlowState); graph.add_node("requirements",requirements_node); graph.add_node("sdlc",sdlc_node); graph.add_node("srs",srs_node)
    graph.add_edge(START,"requirements"); graph.add_edge("requirements","sdlc"); graph.add_edge("sdlc","srs"); graph.add_edge("srs",END)
    result=graph.compile().invoke(initial)
    state.scenario=scenario; state.answers.update(answers or {}); state.questions=result["questions"]; state.requirements=result["requirements"]; state.sdlc_ranking=result["ranking"]; state.srs_path=result["srs_result"]["path"]
    append_event(settings.audit_log_path,AuditEvent(event_type="project_generated",session_id=state.session_id,payload={"requirement_count":len(state.requirements),"sdlc":state.sdlc_ranking[:3],"srs_validation":result["srs_result"]}))
    return state,state.questions
