import streamlit as st
from kyc_assistant.agents import gaps, requirements_agent, sdlc_agent
from kyc_assistant.audit import append_event
from kyc_assistant.config import get_settings
from kyc_assistant.llm import create_llm
from kyc_assistant.models import AuditEvent, ProjectState
from kyc_assistant.retrieval import KnowledgeRetriever
from kyc_assistant.srs import generate_srs
from kyc_assistant.providers.ollama_provider import OllamaConnectionError, ollama_model_available

st.set_page_config(page_title="KYC Requirements Assistant",layout="wide")
st.title("KYC Requirements Engineering Assistant")
st.caption("Indian customer onboarding and KYC · Human review required for generated requirements and regulatory mappings")
settings=get_settings()
def _show_model_error(exc: OllamaConnectionError) -> None:
    message=str(exc)
    if "allocate" in message.lower() or "terminated" in message.lower():
        st.error("Ollama ran out of available memory while loading the model. Use a smaller local model and restart Ollama.")
    else:
        st.error("Ollama could not complete the request: "+message[:500])

def _analyze_scenario(scenario: str, state: ProjectState) -> None:
    try:
        with st.spinner("Retrieving KYC evidence and analyzing the scenario..."):
            llm=create_llm(settings.llm_provider,settings.llm_model,settings.openai_api_key,settings.ollama_base_url)
            retriever=KnowledgeRetriever(settings.chroma_path)
            questions,requirements=requirements_agent(llm,scenario,state.answers,retriever)
            state.scenario=scenario; state.questions=questions; state.requirements=requirements
            append_event(settings.audit_log_path,AuditEvent(event_type="requirements_draft",session_id=state.session_id,payload={"count":len(requirements)}))
            st.session_state.state=state
    except OllamaConnectionError as exc:
        _show_model_error(exc)

def _select_sdlc(scenario: str, state: ProjectState) -> None:
    try:
        llm=create_llm(settings.llm_provider,settings.llm_model,settings.openai_api_key,settings.ollama_base_url)
        ranking,explanation=sdlc_agent(llm,scenario,state.requirements,KnowledgeRetriever(settings.chroma_path))
        state.sdlc_ranking=ranking; st.session_state.explanation=explanation; st.session_state.state=state
    except OllamaConnectionError as exc:
        _show_model_error(exc)

llm_ready, llm_message = (ollama_model_available(settings.llm_model, settings.ollama_base_url) if settings.llm_provider == "ollama" else (bool(settings.openai_api_key.strip()), "OpenAI API key is missing."))
if not llm_ready:
    st.warning(llm_message)
if "state" not in st.session_state: st.session_state.state=ProjectState(session_id="streamlit-session")
state=st.session_state.state
scenario=st.text_area("Describe the project",value=state.scenario,height=160,placeholder="For example: mobile account onboarding for a small Indian bank...")
if scenario:
    absent=gaps(scenario,state.answers); st.info("Potentially missing topics: "+", ".join(absent[:10]))
    if st.button("Analyze and ask clarifying questions",type="primary",disabled=not llm_ready):
        _analyze_scenario(scenario,state)
    for i,q in enumerate(state.questions): state.answers[q]=st.text_input(q,key=f"answer_{i}")
    if state.questions and st.button("Update requirements from answers",disabled=not llm_ready):
        _analyze_scenario(scenario,state)
    if state.requirements:
        st.subheader("Requirements · review each before approval")
        for i,r in enumerate(state.requirements):
            with st.expander(f"{r.requirement_id} · {r.approval_status}"):
                r.statement=st.text_area("Statement",r.statement,key=f"statement_{i}"); st.write("Categories:",", ".join(r.categories)); st.write("Evidence:",", ".join(r.citations)); st.write("Acceptance:",r.acceptance_criteria)
                c1,c2,c3=st.columns(3)
                if c1.button("Accept",key=f"accept_{i}"):
                    r.approval_status="accepted"
                    append_event(settings.audit_log_path,AuditEvent(event_type="requirement_approved",session_id=state.session_id,payload={"requirement_id":r.requirement_id,"statement":r.statement}))
                if c2.button("Reject",key=f"reject_{i}"):
                    r.approval_status="rejected"
                    append_event(settings.audit_log_path,AuditEvent(event_type="requirement_rejected",session_id=state.session_id,payload={"requirement_id":r.requirement_id}))
                if c3.button("Regenerate",key=f"regen_{i}"): r.approval_status="pending"
        if st.button("Select SDLC",disabled=not llm_ready):
            _select_sdlc(scenario,state)
    if state.sdlc_ranking:
        st.subheader("SDLC recommendation · review before approval")
        st.bar_chart({x["model"]:x["score"] for x in state.sdlc_ranking}); st.write(st.session_state.explanation.rationale)
        st.dataframe(state.sdlc_ranking,use_container_width=True)
        state.sdlc_approved=st.checkbox("I approve this SDLC recommendation",key="sdlc_approved")
        if st.button("Generate SRS draft"):
            if not state.sdlc_approved:
                st.error("Approve the SDLC recommendation before generating the SRS baseline.")
            elif any(r.approval_status == "pending" for r in state.requirements):
                st.error("Accept or reject every requirement before generating the SRS baseline.")
            else:
                exp=st.session_state.explanation; approved=[r for r in state.requirements if r.approval_status=="accepted"]; result=generate_srs(__import__('pathlib').Path("outputs/generated/KYC_SRS.docx"),scenario,approved,state.sdlc_ranking,exp.rationale,exp.workflow,state.answers); state.srs_path=result["path"]; st.session_state.state=state; append_event(settings.audit_log_path,AuditEvent(event_type="srs_generated",session_id=state.session_id,payload=result))
    if state.srs_path:
        with open(state.srs_path,"rb") as f: st.download_button("Download IEEE-structured SRS",f,file_name="KYC_SRS.docx")
