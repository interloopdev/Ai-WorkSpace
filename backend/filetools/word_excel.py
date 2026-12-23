"""Word -> Excel. No AI involved: every table becomes a sheet, the remaining text goes to a 'Text' sheet."""
import zipfile
from io import BytesIO

from docx import Document

MAX_ROWS = 100_000


def docx_to_tables(data: bytes) -> list[dict]:
    try:
        doc = Document(BytesIO(data))
    except (zipfile.BadZipFile, KeyError, ValueError):
        raise ValueError("This is not a valid .docx file (old .doc files must be saved as .docx first).")
    tables = []
    for i, t in enumerate(doc.tables, 1):
        rows = [[c.text.strip() for c in r.cells] for r in t.rows][:MAX_ROWS]
        if any(any(cell for cell in r) for r in rows):
            tables.append({"title": f"Table {i}", "rows": rows})
    text_rows = [["Style", "Text"]]
    for p in doc.paragraphs:
        if p.text.strip():
            text_rows.append([p.style.name if p.style is not None else "", p.text.strip()])
    if len(text_rows) > 1:
        tables.append({"title": "Text", "rows": text_rows[:MAX_ROWS]})
    if not tables:
        raise ValueError("No tables or text found in this document.")
    return tables
