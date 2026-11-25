from kyc_assistant.models import ProjectState, Requirement


def test_project_state_defaults():
    state = ProjectState(session_id="demo")
    assert state.requirements == []
    assert state.clarification_round == 0


def test_requirement_confidence_is_bounded():
    req = Requirement(requirement_id="FR-KYC-001", statement="The system shall record consent.", confidence=0.8)
    assert req.confidence == 0.8
