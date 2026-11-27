import json
from pathlib import Path
from kyc_assistant.agents import gaps
root=Path(__file__).resolve().parents[1]
scenarios=json.loads((root/"data/evaluation/scenarios.json").read_text(encoding="utf-8-sig"))
rows=[]
for case in scenarios:
    missing=gaps(case["scenario"],{},case.get("domain","General banking project"))
    rows.append({"id":case["id"],"scenario":case["name"],"project_area":case.get("domain"),"checklist_topics_present":len(__import__("kyc_assistant.agents",fromlist=["gaps"]).CORE_CHECKLIST)+len(__import__("kyc_assistant.agents",fromlist=["DOMAIN_CHECKLISTS"]).DOMAIN_CHECKLISTS.get(case.get("domain"),[]))-len(missing),"gaps_flagged":len(missing),"mode":"rule-only checklist baseline","note":"Human-labelled gold set still needed for precision/recall and SDLC accuracy"})
print(json.dumps(rows,indent=2))
