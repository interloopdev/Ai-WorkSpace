"""Extract text per page. C# comparison: IDocumentReader implementations (PdfReader, DocxReader...)."""
import csv
from dataclasses import dataclass
from pathlib import Path

SUPPORTED = {".pdf", ".docx", ".txt", ".md", ".csv"}


@dataclass
class Page:
    page: int
    text: str


def load_document(path: Path) -> list[Page]:
    ext = path.suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError(f"Unsupported file type '{ext}'. Supported: {sorted(SUPPORTED)}")
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        return [Page(i + 1, (p.extract_text() or "")) for i, p in enumerate(reader.pages)]
    if ext == ".docx":
        from docx import Document
        doc = Document(str(path))
        text = "\n".join(p.text for p in doc.paragraphs)
        for table in doc.tables:
            for row in table.rows:
                text += "\n" + " | ".join(c.text for c in row.cells)
        return [Page(1, text)]  # DOCX has no fixed pages
    if ext == ".csv":
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            rows = list(csv.reader(f))
        if not rows:
            return [Page(1, "")]
        header, body = rows[0], rows[1:]
        lines = [", ".join(f"{h}: {v}" for h, v in zip(header, r)) for r in body]
        # 50 rows per 'page' so citations point to a row range
        return [Page(i // 50 + 1, "\n".join(lines[i:i + 50])) for i in range(0, max(len(lines), 1), 50)]
    return [Page(1, path.read_text(encoding="utf-8", errors="replace"))]
