import json
from pathlib import Path
from kyc_assistant.agents import gaps
root=Path(__file__).resolve().parents[1]
scenarios=json.loads((root/"data/evaluation/scenarios.json").read_text(encoding="utf-8"))
rows=[]
for case in scenarios:
    missing=gaps(case["scenario"],{})
    rows.append({"id":case["id"],"scenario":case["name"],"checklist_topics_present":len(__import__("kyc_assistant.agents",fromlist=["CHECKLIST"]).CHECKLIST)-len(missing),"total_topics":len(__import__("kyc_assistant.agents",fromlist=["CHECKLIST"]).CHECKLIST),"gaps_flagged":len(missing),"mode":"rule-only baseline (no LLM/RAG)","note":"Human-labelled gold set still needed for precision/recall and SDLC accuracy"})
print(json.dumps(rows,indent=2))
