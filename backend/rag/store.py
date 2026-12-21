"""Vector store wrapper around ChromaDB.
C# comparison: a repository over a specialised table where the 'index' is a vector index and the
query is 'ORDER BY cosine_distance(embedding, @q) LIMIT k' instead of WHERE col = @value.
"""
import hashlib
from dataclasses import dataclass
from pathlib import Path

import chromadb

from backend.config import settings
from backend.database import repository
from backend.llm.embeddings import embed
from backend.rag.chunker import chunk_pages
from backend.rag.loader import load_document
from backend.security.injection_checks import scan_text

COLLECTION = "nexus_docs"


@dataclass
class Hit:
    text: str
    filename: str
    page: int
    chunk_id: str
    score: float
    doc_id: str


def _collection():
    settings.chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(settings.chroma_dir))
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def ingest(path: Path, filename: str | None = None) -> dict:
    filename = filename or path.name
    pages = load_document(path)
    chunks = chunk_pages(pages)
    if not chunks:
        raise ValueError("No readable text found in this document (scanned PDF? OCR is not included).")
    full = "".join(p.text for p in pages)
    doc_id = hashlib.sha1((filename + full).encode("utf-8", "ignore")).hexdigest()[:10]
    texts = [c.text for c in chunks]
    ids = [f"{doc_id}-p{c.page}-c{c.index}" for c in chunks]
    flagged = [bool(scan_text(t)) for t in texts]
    metas = [{"doc_id": doc_id, "filename": filename, "page": c.page, "chunk": c.index, "flagged": f}
             for c, f in zip(chunks, flagged)]
    _collection().upsert(ids=ids, documents=texts, embeddings=embed(texts), metadatas=metas)
    repository.upsert_document(doc_id, filename, len(pages), len(chunks), sum(flagged))
    return {"doc_id": doc_id, "filename": filename, "pages": len(pages), "chunks": len(chunks),
            "flagged_chunks": sum(flagged)}


def search(query: str, k: int | None = None) -> list[Hit]:
    col = _collection()
    count = col.count()
    if count == 0:
        return []
    k = min(k or settings.rag_top_k, count)
    res = col.query(query_embeddings=embed([query]), n_results=k, include=["documents", "metadatas", "distances"])
    hits = []
    for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]):
        hits.append(Hit(doc, meta["filename"], meta["page"], cid, round(1 - dist, 4), meta["doc_id"]))
    return hits


def delete_document(doc_id: str) -> None:
    _collection().delete(where={"doc_id": doc_id})
    repository.delete_document_row(doc_id)
