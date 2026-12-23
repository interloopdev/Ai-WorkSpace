"""File Tools endpoints (/api/tools/...). C# comparison: a second controller, registered in Program.cs."""
import re
import time
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from backend.api.chats_routes import router as chats_router
from backend.config import settings
from backend.database import repository
from backend.filetools import excel_writer, image_tools, ppt_maker, report_parser, vision, word_excel
from backend.llm.provider import LLMUnavailable
from backend.security.permissions import ToolError

_tools = APIRouter(prefix="/tools")
MAX_MB = 25
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _read(file: UploadFile, allowed: set[str]) -> tuple[str, bytes]:
    name = Path(file.filename or "upload").name
    if Path(name).suffix.lower() not in allowed:
        raise HTTPException(400, f"Unsupported file type. Allowed: {sorted(allowed)}")
    data = file.file.read(MAX_MB * 1024 * 1024 + 1)
    if len(data) > MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"File larger than {MAX_MB} MB")
    return name, data


def _safe(name: str, ext: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).stem)[:60] + ext


def _file(content: bytes, media: str, filename: str) -> Response:
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _run(tool: str, fn, *a, **kw):
    start = time.perf_counter()
    try:
        out = fn(*a, **kw)
    except LLMUnavailable as exc:
        raise HTTPException(503, str(exc))
    except (ValueError, ToolError) as exc:
        raise HTTPException(400, str(exc))
    repository.log_trace(None, "filetools", tool, "", "ok", None, int((time.perf_counter() - start) * 1000))
    return out


@_tools.get("/status")
def status():
    online = False
    try:
        online = httpx.get(settings.local_base_url.rstrip("/") + "/models", timeout=1.5).status_code == 200
    except Exception:
        pass
    return {"local_online": online, "chat_model": settings.local_model, "vision_model": vision.vision_model_name("local"),
            "openai_configured": bool(settings.openai_api_key), "default_provider": settings.default_provider}


@_tools.get("/ppt-themes")
def themes():
    return [{"name": k, "dark": v["dark1"], "mid": v["dark2"], "accent": v["accent"]} for k, v in ppt_maker.THEMES.items()]


@_tools.post("/word-to-excel")
def word_to_excel(file: UploadFile = File(...)):
    name, data = _read(file, {".docx"})
    tables = _run("word_to_excel", word_excel.docx_to_tables, data)
    return _file(excel_writer.tables_to_xlsx(tables), XLSX, _safe(name, ".xlsx"))


@_tools.post("/image-to-text")
def image_to_text(file: UploadFile = File(...), mode: Literal["ocr", "describe"] = Form("ocr"),
                  provider: Literal["local", "openai"] | None = Form(None)):
    _, data = _read(file, IMAGE_EXT)
    return {"text": _run("image_to_text", image_tools.image_to_text, data, mode, provider)}


@_tools.post("/image-table-to-excel")
def image_table(file: UploadFile = File(...), provider: Literal["local", "openai"] | None = Form(None)):
    _, data = _read(file, IMAGE_EXT)
    return _run("image_table", image_tools.image_to_tables, data, provider)


class TablesIn(BaseModel):
    tables: list[dict] = Field(min_length=1, max_length=50)
    filename: str = "tables"


@_tools.post("/tables-to-excel")
def tables_to_excel(body: TablesIn):
    return _file(_run("tables_to_excel", excel_writer.tables_to_xlsx, body.tables), XLSX, _safe(body.filename, ".xlsx"))


@_tools.post("/report-parser")
def report_parser_endpoint(file: UploadFile = File(...), document: bool = Form(False),
                           provider: Literal["local", "openai"] | None = Form(None)):
    name, data = _read(file, {".rpt", ".xml", ".report", ".rdf", ".jsp", ".sql", ".txt", ".json", ".rptr", ".rptdesign"})
    parsed = _run("report_parser", report_parser.parse_report, data, name)
    parsed["documentation"] = report_parser.basic_documentation(parsed)
    parsed["ai_summary"] = ""
    if document:
        try:
            parsed["ai_summary"] = report_parser.document_with_ai(parsed, provider)
        except LLMUnavailable as exc:
            parsed["warnings"].append(f"AI summary skipped: {exc}")
    parsed["excel_tables"] = report_parser.parsed_to_tables(parsed)
    return parsed


@_tools.post("/ppt")
def ppt(topic: str = Form(""), slides: int = Form(6), theme: str = Form("Violet Night"), audience: str = Form("general audience"),
        provider: Literal["local", "openai"] | None = Form(None), file: UploadFile | None = File(None)):
    src_name = src_data = None
    if file is not None and file.filename:
        src_name, src_data = _read(file, {".pdf", ".docx", ".txt", ".md", ".csv"})
    deck, outline = _run("ppt_maker", ppt_maker.make_presentation, topic, src_name, src_data, slides, theme, audience[:80], provider)
    resp = _file(deck, PPTX, _safe(outline["title"], ".pptx"))
    resp.headers["X-Slide-Titles"] = " | ".join(s["title"] for s in outline["slides"])[:900].encode("ascii", "ignore").decode()
    return resp


# One router for main.py: /api/tools/... and /api/chats/... (so main.py needs no change)
router = APIRouter()
router.include_router(_tools)
router.include_router(chats_router)
