from pathlib import Path
from kyc_assistant.retrieval import KnowledgeRetriever
from kyc_assistant.config import get_settings
root=Path(__file__).resolve().parents[1]
retriever=KnowledgeRetriever(get_settings().chroma_path)
print(f"Ingested {retriever.ingest(root / 'knowledge_base')} chunks")
