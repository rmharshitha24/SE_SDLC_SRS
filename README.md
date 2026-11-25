# KYC Requirements Engineering Assistant

A local-first prototype for Indian customer onboarding and KYC. It asks for missing project details, produces structured requirements, ranks SDLC approaches, and generates an IEEE-structured SRS. It uses retrieval-augmented generation; it does not fine-tune a model.

## Run with a free local LLM

The default provider is Ollama running on your PC, using `qwen3:0.6b`. No OpenAI API key is required. Model inference is local; initial downloads require internet, and speed depends on your computer's memory/CPU/GPU.

1. Install Ollama for Windows from https://ollama.com/download/windows and open the Ollama app.
2. In PowerShell, download the model: `ollama pull qwen3:0.6b`.
3. From this project folder, set up Python 3.11 and the project: `py -3.11 -m venv .venv`, `.\.venv\Scripts\Activate.ps1`, `pip install -e ".[dev]"`.
4. Load the RAG files: `python scripts/ingest_kb.py`. First ingestion downloads the sentence-transformers embedding model.
5. Start the app: `streamlit run app.py`.

The project `.env` is configured for local Ollama. To use a different local model, set `LLM_MODEL` to the model's exact Ollama name. The provider interface can still be configured for OpenAI if desired, but this is optional and may incur API charges.

## Test

Run `python -m pytest -q`. Three fictional evaluation scenarios are in `data/evaluation/scenarios.json`. `python scripts/evaluate.py` runs a simple checklist baseline; a proper benchmark still needs expert-labelled expected outputs.

## What the prototype does

- Checklist-based gap detection and clarification questions
- Sensitive identifier masking and prompt-injection guardrails
- ChromaDB retrieval over versioned KYC, requirements and SDLC markdown
- Requirements extraction, quality checks and one rewrite pass
- Deterministic SDLC factor scoring with a grounded explanation/workflow
- Streamlit review/approval flow and IEEE-structured DOCX SRS generation
- JSONL audit logging

## Regulatory and privacy limits

The knowledge base provides discovery prompts and official-source links, not legal advice. RBI directions are institution-specific; verify current official requirements with qualified reviewers. Never enter real customer PAN, Aadhaar, phone, email, account or other personal data in this demo.

This is a course prototype, not a production compliance platform. It does not include institution-grade access management, encryption/key management, multi-user isolation, authoritative automated regulatory updates, or a validated expert benchmark.
