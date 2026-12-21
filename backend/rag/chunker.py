"""Split page text into overlapping word windows so each chunk keeps its page number for citations."""
from dataclasses import dataclass

from backend.config import settings


@dataclass
class Chunk:
    text: str
    page: int
    index: int


def chunk_pages(pages, size: int | None = None, overlap: int | None = None) -> list[Chunk]:
    size = size or settings.chunk_words
    overlap = settings.chunk_overlap_words if overlap is None else overlap
    if overlap >= size:
        raise ValueError("overlap must be smaller than chunk size")
    chunks: list[Chunk] = []
    for page in pages:
        words = page.text.split()
        if not words:
            continue
        step = size - overlap
        for n, start in enumerate(range(0, len(words), step)):
            piece = words[start:start + size]
            if not piece:
                break
            chunks.append(Chunk(" ".join(piece), page.page, n))
            if start + size >= len(words):
                break
    return chunks
