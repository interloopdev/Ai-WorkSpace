"""PPT Maker: topic or source file -> outline (LLM, validated) -> designed, fully EDITABLE .pptx (python-pptx).
Real text boxes and real slide backgrounds are used (no pictures of text), so every slide can be edited in PowerPoint."""
import json
import re
import tempfile
from io import BytesIO
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from backend.llm import provider as llm
from backend.rag.loader import SUPPORTED, load_document
from backend.security.injection_checks import UNTRUSTED_RULES, wrap_untrusted

THEMES = {
    "Violet Night": dict(dark1="1E1B4B", dark2="5B21B6", accent="F59E0B", light="F5F3FF", ink="1E1B4B", body="3B3566"),
    "Ocean Breeze": dict(dark1="0C4A6E", dark2="0891B2", accent="FB7185", light="F0F9FF", ink="0C4A6E", body="334E68"),
    "Sunset": dict(dark1="7C2D12", dark2="E11D48", accent="FBBF24", light="FFF7ED", ink="7C2D12", body="57403A"),
    "Forest": dict(dark1="14532D", dark2="15803D", accent="F59E0B", light="F0FDF4", ink="14532D", body="2F4F3E"),
    "Slate Pro": dict(dark1="0F172A", dark2="475569", accent="38BDF8", light="F8FAFC", ink="0F172A", body="334155"),
}
EXTRACT_MAX_CHARS = 7000
OUTLINE_SYSTEM = (
    'Create a presentation outline. Return ONLY JSON: {"title": str, "subtitle": str, "slides": [{"title": str, '
    '"bullets": [str, ...], "notes": str}]}. Each slide has 3 to 5 short bullets (max 14 words each) and one sentence of '
    "speaker notes. Use ONLY facts from the topic or source text; do not invent numbers or statistics. " + UNTRUSTED_RULES)


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h)


def extract_text(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(f"Unsupported source file '{suffix}'. Use PDF, DOCX, TXT, MD or CSV.")
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / f"source{suffix}"
        p.write_bytes(data)
        pages = load_document(p)
    text = "\n".join(pg.text for pg in pages).strip()
    if not text:
        raise ValueError("No readable text in the source file.")
    return text


def _words(s: str, n: int) -> str:
    w = str(s).strip().split()
    return " ".join(w[:n]) + ("..." if len(w) > n else "")


def clean_outline(raw, max_slides: int) -> dict:
    if not isinstance(raw, dict) or not isinstance(raw.get("slides"), list):
        raise ValueError("The model did not return a usable outline.")
    slides = []
    for s in raw["slides"]:
        if not isinstance(s, dict):
            continue
        title = _words(s.get("title", ""), 12)
        bullets = [_words(b, 18) for b in (s.get("bullets") or []) if isinstance(b, (str, int, float)) and str(b).strip()][:6]
        if title and bullets:
            slides.append({"title": title, "bullets": bullets, "notes": str(s.get("notes") or "")[:600]})
    if not slides:
        raise ValueError("The model outline had no slides with content.")
    return {"title": _words(raw.get("title") or slides[0]["title"], 12), "subtitle": _words(raw.get("subtitle") or "", 20),
            "slides": slides[:max_slides]}


def heuristic_outline(text: str, title: str, max_slides: int) -> dict:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip().split()) >= 4]
    if not sentences:
        raise ValueError("Could not build slides from the source text.")
    per = max(3, -(-len(sentences) // max_slides))
    slides = []
    for i in range(0, len(sentences), per):
        group = sentences[i:i + per][:5]
        slides.append({"title": _words(group[0], 8), "bullets": [_words(g, 18) for g in group], "notes": ""})
    return {"title": title, "subtitle": "Generated from the uploaded file", "slides": slides[:max_slides]}


def make_outline(topic: str, source_text: str | None, n_slides: int, audience: str, provider: str | None) -> dict:
    parts = [f"Topic: {topic or '(use the source text)'}", f"Audience: {audience}", f"Number of content slides: {n_slides}"]
    if source_text:
        parts.append("Source text:\n" + wrap_untrusted(source_text[:EXTRACT_MAX_CHARS], "source file"))
    try:
        raw = llm.chat_json([{"role": "system", "content": OUTLINE_SYSTEM}, {"role": "user", "content": "\n".join(parts)}], provider)
        return clean_outline(raw, n_slides)
    except (ValueError, KeyError, AttributeError):
        if source_text:  # small local models sometimes fail JSON: fall back to a plain split of the file
            return heuristic_outline(source_text, topic or "Presentation", n_slides)
        raise ValueError("The model could not produce a valid outline. Try again, a shorter topic, or a larger model.")


# ---------------- drawing helpers ----------------
def _background(slide, c1: str, c2: str | None = None, angle: float = 45):
    fill = slide.background.fill
    if c2:
        fill.gradient()
        fill.gradient_angle = angle
        fill.gradient_stops[0].color.rgb = rgb(c1)
        fill.gradient_stops[1].color.rgb = rgb(c2)
    else:
        fill.solid()
        fill.fore_color.rgb = rgb(c1)


def _rect(slide, x, y, w, h, color, shape=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(shape, x, y, w, h)
    s.fill.solid(); s.fill.fore_color.rgb = rgb(color); s.line.fill.background()
    s.shadow.inherit = False
    return s


def _text(slide, x, y, w, h, text, size, color, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    p = tf.paragraphs[0]; p.alignment = align
    r = p.add_run(); r.text = text
    r.font.size = Pt(size); r.font.bold = bold; r.font.color.rgb = rgb(color); r.font.name = "Calibri"
    return tb


def _bullets(slide, x, y, w, h, items, size, color, accent):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame; tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(14)
        r = p.add_run(); r.text = item
        r.font.size = Pt(size); r.font.color.rgb = rgb(color); r.font.name = "Calibri"
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", "342900"); pPr.set("indent", "-342900")
        ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
        clr = etree.SubElement(pPr, f"{{{ns}}}buClr"); etree.SubElement(clr, f"{{{ns}}}srgbClr").set("val", accent)
        etree.SubElement(pPr, f"{{{ns}}}buFont").set("typeface", "Arial")
        etree.SubElement(pPr, f"{{{ns}}}buChar").set("char", "•")
    return tb


def build_deck(outline: dict, theme_name: str = "Violet Night") -> bytes:
    t = THEMES.get(theme_name) or THEMES["Violet Night"]
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    W, H = prs.slide_width, prs.slide_height
    blank = prs.slide_layouts[6]

    s = prs.slides.add_slide(blank)  # title slide
    _background(s, t["dark1"], t["dark2"], 35)
    _rect(s, Inches(0.9), Inches(2.55), Inches(0.12), Inches(2.1), t["accent"])
    _text(s, Inches(1.25), Inches(2.4), Inches(10.8), Inches(1.8), outline["title"], 44, "FFFFFF", True, anchor=MSO_ANCHOR.BOTTOM)
    if outline.get("subtitle"):
        _text(s, Inches(1.25), Inches(4.3), Inches(10.5), Inches(1.0), outline["subtitle"], 22, "E5E7EB")
    _rect(s, Emu(0), H - Inches(0.35), W, Inches(0.35), t["accent"])

    total = len(outline["slides"])
    for i, sl in enumerate(outline["slides"], 1):
        s = prs.slides.add_slide(blank)
        _background(s, t["light"])
        _rect(s, Emu(0), Emu(0), Inches(0.35), H, t["dark2"])
        _rect(s, Inches(0.35), Emu(0), Inches(0.12), H, t["accent"])
        _text(s, Inches(0.95), Inches(0.55), Inches(11.4), Inches(1.2), sl["title"], 34, t["ink"], True, anchor=MSO_ANCHOR.MIDDLE)
        _rect(s, Inches(1.0), Inches(1.8), Inches(1.4), Inches(0.07), t["accent"])
        _bullets(s, Inches(1.0), Inches(2.2), Inches(11.3), Inches(4.5), sl["bullets"], 22 if len(sl["bullets"]) <= 4 else 20, t["body"], t["accent"])
        _text(s, Inches(0.95), H - Inches(0.6), Inches(8), Inches(0.4), outline["title"], 11, "6B7280")
        _text(s, W - Inches(1.6), H - Inches(0.6), Inches(1.1), Inches(0.4), f"{i} / {total}", 11, "6B7280", align=PP_ALIGN.RIGHT)
        if sl.get("notes"):
            s.notes_slide.notes_text_frame.text = sl["notes"]

    s = prs.slides.add_slide(blank)  # closing slide
    _background(s, t["dark2"], t["dark1"], 315)
    _text(s, Inches(1), Inches(2.8), W - Inches(2), Inches(1.5), "Thank you", 54, "FFFFFF", True, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
    _text(s, Inches(1), Inches(4.3), W - Inches(2), Inches(0.8), "Questions?", 24, t["accent"], False, PP_ALIGN.CENTER)
    out = BytesIO()
    prs.save(out)
    return out.getvalue()


def make_presentation(topic: str, source_name: str | None, source_data: bytes | None, n_slides: int = 6,
                      theme: str = "Violet Night", audience: str = "general audience", provider: str | None = None) -> tuple[bytes, dict]:
    topic = (topic or "").strip()
    n_slides = max(3, min(12, int(n_slides)))
    source_text = extract_text(source_name, source_data) if source_data else None
    if not topic and not source_text:
        raise ValueError("Give a topic or upload a file.")
    outline = make_outline(topic, source_text, n_slides, audience, provider)
    return build_deck(outline, theme), outline
