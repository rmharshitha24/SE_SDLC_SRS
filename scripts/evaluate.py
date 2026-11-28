"""Offline-first evaluation for the Banking Requirements Studio.

Default mode uses deterministic checklist and SDLC rules. --llm opts into local provider
calls; no network or paid API is required in the default mode.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kyc_assistant.checklist import infer_banking_domains, open_topics, topics_for, unresolved_topics
from kyc_assistant.sdlc import heuristic_factors, rank_sdlc


def load_cases() -> list[dict[str, Any]]:
    cases = json.loads((ROOT / "data/evaluation/scenarios.json").read_text(encoding="utf-8"))
    for case in cases:
        if not isinstance(case.get("expected_sdlc"), list) or not case["expected_sdlc"]:
            raise ValueError(f"Scenario {case.get('id')} is missing expected_sdlc.")
    return cases


def deterministic_rows(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for case in cases:
        domain = case.get("domain", "General banking project")
        scenario = case["scenario"]
        inferred = infer_banking_domains(scenario)
        factors = heuristic_factors(scenario)
        ranking = rank_sdlc(factors)
        winner = ranking[0]["model"]
        rows.append({
            "id": case["id"], "scenario": case["name"], "inferred_domains": inferred,
            "expected_domain": domain, "open_topic_count": len(open_topics(scenario, domain)),
            "heuristic_factors": factors, "recommended_sdlc": winner,
            "expected_sdlc": case["expected_sdlc"], "sdlc_correct": winner in case["expected_sdlc"],
            "close_call": len(ranking) > 1 and ranking[0]["score"] - ranking[1]["score"] <= 5,
            "ranking": ranking,
        })
    return rows


def llm_rows(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from kyc_assistant.agents import requirements_agent, sdlc_agent
    from kyc_assistant.config import get_settings
    from kyc_assistant.providers.ollama_provider import OllamaLLM
    from kyc_assistant.providers.openai_provider import OpenAILLM
    from kyc_assistant.retrieval import KnowledgeRetriever
    from kyc_assistant.quality import quality_issues

    settings = get_settings()
    llm = OpenAILLM(settings.llm_model, settings.openai_api_key) if settings.llm_provider == "openai" else OllamaLLM(settings.llm_model, settings.ollama_base_url)
    retriever = KnowledgeRetriever(settings.chroma_path)
    retriever.ensure_ready(ROOT / "knowledge_base")
    result_rows = []
    for case in cases:
        started = time.perf_counter()
        domain, scenario = case.get("domain", "General banking project"), case["scenario"]
        # Unanswered topics are explicitly left undecided so evaluation never invents business facts.
        answers = {topic.label: "TBD" for topic in topics_for(domain)}
        _, requirements = requirements_agent(llm, scenario, answers, retriever, domain, ask_questions=False)
        ranking, explanation = sdlc_agent(llm, scenario, requirements, retriever, domain, answers)
        open_items = unresolved_topics(scenario, domain, {topic.id: "TBD" for topic in topics_for(domain)})
        open_issue_count = len(open_items)
        evidence_ratio = sum(bool(r.evidence and all(float(e.get("distance", 1)) < .75 for e in r.evidence)) for r in requirements) / max(len(requirements), 1)
        quality_ratio = sum(not quality_issues(r.statement, r.source, r.acceptance_criteria, r.categories) for r in requirements) / max(len(requirements), 1)
        citation_total = sum(len(r.citations) for r in requirements)
        invalid = sum(1 for r in requirements for citation in r.citations if not any(e.get("label") == citation for e in r.evidence))
        result_rows.append({
            "id": case["id"], "scenario": case["name"], "requirement_count": len(requirements),
            "requirements_with_valid_kb_evidence_pct": round(evidence_ratio * 100, 1),
            "requirements_passing_quality_pct": round(quality_ratio * 100, 1),
            "invalid_citation_rate_pct": round(invalid / max(citation_total, 1) * 100, 1),
            "open_issue_count": open_issue_count,
            "sdlc_recommendation": ranking[0]["model"] if ranking else None,
            "seconds": round(time.perf_counter() - started, 2),
            "warnings": explanation.warnings,
        })
    return result_rows


def write_results(rows: list[dict[str, Any]], mode: str) -> Path:
    output = ROOT / "outputs/eval/results.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"mode": mode, "scenario_count": len(rows), "results": rows}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return output


def print_table(rows: list[dict[str, Any]], llm_mode: bool) -> None:
    if llm_mode:
        headers = ("Scenario", "Reqs", "KB %", "Quality %", "Invalid cite %", "Open issues", "Seconds")
        values = [(r["id"], str(r["requirement_count"]), str(r["requirements_with_valid_kb_evidence_pct"]), str(r["requirements_passing_quality_pct"]), str(r["invalid_citation_rate_pct"]), str(r["open_issue_count"]), str(r["seconds"])) for r in rows]
    else:
        headers = ("Scenario", "Inferred domain", "Open topics", "SDLC", "Expected", "Correct")
        values = [(r["id"], "; ".join(r["inferred_domains"]), str(r["open_topic_count"]), r["recommended_sdlc"], ", ".join(r["expected_sdlc"]), "yes" if r["sdlc_correct"] else "no") for r in rows]
    widths = [max(len(headers[i]), *(len(row[i]) for row in values)) for i in range(len(headers))]
    print(" | ".join(value.ljust(widths[i]) for i, value in enumerate(headers)))
    print("-+-".join("-" * width for width in widths))
    for row in values:
        print(" | ".join(value.ljust(widths[i]) for i, value in enumerate(row)))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llm", action="store_true", help="Run requirements and SDLC agents using the configured provider (Ollama by default).")
    args = parser.parse_args()
    cases = load_cases()
    rows = llm_rows(cases) if args.llm else deterministic_rows(cases)
    output = write_results(rows, "local LLM" if args.llm else "deterministic")
    print_table(rows, args.llm)
    print(f"\nSaved results to {output}")
    if not args.llm:
        accuracy = sum(bool(row["sdlc_correct"]) for row in rows) / max(len(rows), 1) * 100
        print(f"Heuristic SDLC accuracy against scenario labels: {accuracy:.1f}% (not a statistical benchmark)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
