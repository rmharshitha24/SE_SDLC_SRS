# Banking Requirements Studio

A local-first requirements engineering course prototype. Describe a banking project in plain language; the assistant identifies relevant knowledge, asks for missing decisions, drafts reviewable requirements, recommends a delivery model, and prepares an IEEE-style SRS for review.

## Run locally

1. Install [Ollama for Windows](https://ollama.com/download/windows) and open the Ollama app.
2. In PowerShell, download the default model: `ollama pull qwen2.5:3b`.
3. In the project folder, create and activate a Python environment:

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -e ".[dev]"
   ```

4. Copy `.env.example` to `.env` if needed. The default provider is Ollama; no API key is required.
5. Ingest the bundled knowledge base: `python scripts/ingest_kb.py`. The first ingestion downloads the text embedding model and needs internet access.
6. Start the app: `streamlit run app.py`.

The recommended local model is `qwen2.5:3b`: the 3B parameter size is a more practical starting point for structured requirement drafts than a 0.6B model, while Ollama runs it on the user's computer. Hardware affects speed and whether the model fits in memory. You can change `LLM_MODEL` in `.env` to an installed Ollama model.

## Workflow and review

The single-page workflow is: project brief → grouped clarification questions → requirement review → delivery recommendation → SRS preview. Answer what is known and mark unknown decisions as TBD; TBDs should appear as open issues. Each requirement starts undecided and needs an explicit accept or deny decision. Review the generated wording and acceptance criteria before approving the SRS baseline.

The six delivery models are **Waterfall, V-Model, Spiral, Agile, DevSecOps, and Agile-V hybrid**. The system rates project factors from 0 to 5 and compares each model with its target profile. Fit is `100 × (1 − weighted absolute distance ÷ (5 × total factor weight))`. Scores are per-model fit values, not probabilities and not normalized so the top model always receives 100%. The recommendation explains its leading factors, trade-offs, alternatives and a model-specific workflow.

## What is deterministic and what uses an LLM

Code handles domain/topic matching, question limits, answer classification, IDs, requirement status, citations, quality checks, SDLC scoring, SRS structure, traceability and validation. The configured LLM drafts requirement wording from supplied facts and may help write prose or factor assessments. Retrieval-augmented generation (RAG) finds passages in the local Markdown knowledge base and attaches source metadata; the project does not fine-tune the model.

## Tests and evaluation

Run the offline test suite with `python -m pytest -q`. The tests use fake providers and do not call a real model or network.

There are **seven** labelled scenarios in `data/evaluation/scenarios.json`. Run deterministic evaluation with `python scripts/evaluate.py`. It reports inferred banking areas, open checklist topics and SDLC agreement against each scenario's expected model labels, and writes `outputs/eval/results.json`.

To run requirements and SDLC generation with the configured provider, start Ollama and run `python scripts/evaluate.py --llm`. This mode uses the local model by default and may take time. It reports requirement count, evidence coverage, quality pass rate, retained invalid-citation rate, open-issue count and elapsed time. It does not modify project files or approve requirements.

## Limits

This is a course prototype, not a production banking platform or legal advice. Knowledge-base notes are prompts for discovery, not statements of legal obligations. A qualified bank reviewer must confirm laws, controls, targets, integrations and retention decisions against current official sources. The prototype does not provide institution-grade access management, multi-user isolation, encryption/key management or an expert-validated benchmark. Avoid entering real customer or account data.
