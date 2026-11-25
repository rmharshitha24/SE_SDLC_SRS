from pathlib import Path
from typing import Any

class KnowledgeRetriever:
    def __init__(self, persist_dir: Path, embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        import chromadb
        from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
        self.client = chromadb.PersistentClient(path=str(persist_dir))
        self.embedding = SentenceTransformerEmbeddingFunction(model_name=embedding_model)
        self.collection = self.client.get_or_create_collection("kyc_knowledge", embedding_function=self.embedding)

    def ingest(self, kb_dir: Path) -> int:
        ids, texts, metas = [], [], []
        for path in sorted(kb_dir.rglob("*.md")):
            raw = path.read_text(encoding="utf-8")
            meta, body = _frontmatter(raw)
            for index, chunk in enumerate(_chunks(body)):
                if not chunk.strip():
                    continue
                ids.append(f"{path.stem}-{index}")
                texts.append(chunk)
                metas.append({**meta, "source": str(path), "chunk": index})
        if ids:
            self.collection.upsert(ids=ids, documents=texts, metadatas=metas)
        return len(ids)

    def search(self, query: str, k: int = 4) -> list[dict[str, Any]]:
        result = self.collection.query(query_texts=[query], n_results=min(max(k, 1), 5))
        rows = []
        for i, text in enumerate(result["documents"][0]):
            rows.append({"text": text, "metadata": result["metadatas"][0][i], "distance": result["distances"][0][i]})
        return rows

def _frontmatter(raw: str) -> tuple[dict[str,str], str]:
    if not raw.startswith("---\n"):
        return {}, raw
    _, head, *rest = raw.split("---", 2)
    meta = {}
    for line in head.strip().splitlines():
        if ":" in line:
            key, value = line.split(":", 1); meta[key.strip()] = value.strip().strip("\"'")
    return meta, rest[0].lstrip() if rest else ""

def _chunks(text: str, size: int = 900) -> list[str]:
    paras = text.split("\n\n"); out=[]; current=""
    for para in paras:
        if current and len(current)+len(para)>size:
            out.append(current); current=para
        else:
            current=(current+"\n\n"+para).strip()
    if current: out.append(current)
    return out
