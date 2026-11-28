from pathlib import Path
from typing import Any


class KnowledgeRetriever:
    """Chroma-backed retrieval with traceable source metadata and cosine distance."""

    def __init__(self, persist_dir: Path, embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        import chromadb
        from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
        self.client = chromadb.PersistentClient(path=str(persist_dir))
        self.embedding = SentenceTransformerEmbeddingFunction(model_name=embedding_model)
        self.collection_name = "kyc_knowledge"
        self.collection = self.client.get_or_create_collection(
            self.collection_name, embedding_function=self.embedding, metadata={"hnsw:space": "cosine"}
        )

    def ensure_ready(self, kb_dir: Path) -> int:
        if self.collection.count() == 0:
            return self.ingest(kb_dir)
        return self.collection.count()

    def ingest(self, kb_dir: Path) -> int:
        if self.collection_name in {c.name for c in self.client.list_collections()}:
            self.client.delete_collection(self.collection_name)
        self.collection = self.client.create_collection(
            self.collection_name, embedding_function=self.embedding, metadata={"hnsw:space": "cosine"}
        )
        ids: list[str] = []
        texts: list[str] = []
        metas: list[dict[str, Any]] = []
        base = kb_dir.resolve()
        for path in sorted(kb_dir.rglob("*.md")):
            raw = path.read_text(encoding="utf-8")
            meta, body = _frontmatter(raw)
            relative = path.resolve().relative_to(base).as_posix()
            title = meta.pop("source", None) or path.stem.replace("_", " ").title()
            for index, chunk in enumerate(_chunks(body)):
                if not chunk.strip():
                    continue
                ids.append(f"{relative}#{index}")
                texts.append(chunk)
                metas.append({**meta, "title": str(title), "path": relative, "chunk_index": index})
        if ids:
            self.collection.add(ids=ids, documents=texts, metadatas=metas)
        return len(ids)

    def search(self, query: str, k: int = 4) -> list[dict[str, Any]]:
        if self.collection.count() == 0:
            return []
        result = self.collection.query(query_texts=[query], n_results=min(max(k, 1), 5), include=["documents", "metadatas", "distances"])
        rows = []
        for index, text in enumerate(result["documents"][0]):
            rows.append({"text": text, "metadata": result["metadatas"][0][index] or {}, "distance": result["distances"][0][index]})
        return rows


def _frontmatter(raw: str) -> tuple[dict[str, str], str]:
    if not raw.startswith("---\n"):
        return {}, raw
    _, head, *rest = raw.split("---", 2)
    meta: dict[str, str] = {}
    for line in head.strip().splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip().strip("\"'")
    return meta, rest[0].lstrip() if rest else ""


def _chunks(text: str, size: int = 900) -> list[str]:
    """Keep headings with their paragraphs, splitting long sections near paragraph boundaries."""
    sections: list[tuple[str, list[str]]] = []
    heading = ""
    paragraphs: list[str] = []
    for line in (text or "").splitlines():
        if line.lstrip().startswith("#"):
            if paragraphs:
                sections.append((heading, paragraphs))
            heading, paragraphs = line.strip(), []
        elif line.strip():
            paragraphs.append(line.strip())
        elif paragraphs and paragraphs[-1] != "":
            paragraphs.append("")
    if paragraphs:
        sections.append((heading, paragraphs))
    if not sections and text.strip():
        sections = [("", [p.strip() for p in text.split("\n\n") if p.strip()])]
    output: list[str] = []
    for title, paras in sections:
        body_parts: list[str] = []
        for paragraph in paras:
            if not paragraph:
                continue
            prefix_len = len(title) + (1 if title else 0)
            current_text = "\n\n".join(body_parts)
            candidate = "\n\n".join(part for part in (title, current_text, paragraph) if part)
            if body_parts and len(candidate) > size:
                output.append("\n\n".join(part for part in (title, current_text) if part))
                body_parts = []
                candidate = "\n\n".join(part for part in (title, paragraph) if part)
            if len(candidate) > size and len(paragraph) + prefix_len > size:
                words = paragraph.split()
                part = title
                for word in words:
                    if len(part) + len(word) + 1 > size:
                        if part.strip(): output.append(part.strip())
                        part = title
                    part = f"{part} {word}".strip()
                if part.strip():
                    output.append(part.strip())
            else:
                body_parts.append(paragraph)
        final = "\n\n".join(part for part in (title, "\n\n".join(body_parts)) if part)
        if final.strip():
            output.append(final.strip())
    return output
