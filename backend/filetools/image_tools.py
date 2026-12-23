"""Image -> Text and Image table -> Excel (the model only TRANSCRIBES; it never calculates or 'fixes' numbers)."""
import re

from backend.filetools import vision
from backend.llm.provider import extract_json

OCR_PROMPT = ("Read all the text in this image exactly as written. Keep the line breaks and the reading order. "
              "Output only the text, with no comments.")
DESCRIBE_PROMPT = ("Describe this image clearly in a short paragraph, then list any text you can read in it. "
                   "Only describe what is visible.")
TABLE_PROMPT = ('Extract every table in this image. Return ONLY JSON in this form: '
                '{"tables":[{"title":"short name","rows":[["header 1","header 2"],["cell","cell"]]}]}. '
                'Copy each cell exactly as written. Use "" for an empty cell. Do not calculate, fix or reformat numbers.')


def image_to_text(data: bytes, mode: str = "ocr", provider: str | None = None) -> str:
    if mode not in ("ocr", "describe"):
        raise ValueError("mode must be 'ocr' or 'describe'")
    text = vision.chat_image(data, OCR_PROMPT if mode == "ocr" else DESCRIBE_PROMPT, provider).strip()
    if not text:
        raise ValueError("The model returned no text. Try a clearer or larger image.")
    return text


def parse_markdown_table(text: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        if line.count("|") >= 2 and not re.match(r"^\s*\|?[\s:\-|]+\|?\s*$", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            rows.append(cells)
    return rows


def _clean_rows(rows) -> list[list[str]]:
    out = []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, list):
            cells = ["" if c is None else str(c).strip() for c in r]
            if any(cells):
                out.append(cells)
    width = max((len(r) for r in out), default=0)
    return [r + [""] * (width - len(r)) for r in out]


def image_to_tables(data: bytes, provider: str | None = None) -> dict:
    raw = vision.chat_image(data, TABLE_PROMPT, provider, max_tokens=3000)
    warnings, tables = [], []
    try:
        parsed = extract_json(raw)
        items = parsed.get("tables", []) if isinstance(parsed, dict) else parsed
        for i, t in enumerate(items if isinstance(items, list) else [], 1):
            rows = _clean_rows(t.get("rows") if isinstance(t, dict) else t)
            if rows:
                tables.append({"title": (t.get("title") if isinstance(t, dict) else None) or f"Table {i}", "rows": rows})
    except ValueError:
        rows = _clean_rows(parse_markdown_table(raw))
        if rows:
            tables.append({"title": "Table 1", "rows": rows})
            warnings.append("The model did not return JSON, so the table was read from text. Check it carefully.")
    if not tables:
        raise ValueError("No table was found in the image. Try a sharper, closer photo of the table.")
    warnings.append("AI transcription can make mistakes. Check the numbers against the image before using them.")
    return {"tables": tables, "warnings": warnings}
