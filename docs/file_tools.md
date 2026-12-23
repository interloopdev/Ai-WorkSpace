# File Tools

Five tools under **File Tools** in the UI, also available as REST endpoints (`/api/tools/...`, see `/docs`).

| Tool | Endpoint | AI needed? | Notes |
|---|---|---|---|
| Word -> Excel | `POST /api/tools/word-to-excel` | No | Each table = a sheet, remaining text = `Text` sheet. Numbers become real numbers, codes like `00123` stay text. |
| Image -> Text | `POST /api/tools/image-to-text` | Vision model | `mode=ocr` or `describe`. Default model `qwen2.5vl:3b` (`VISION_MODEL` in `.env`). |
| Image table -> Excel | `POST /api/tools/image-table-to-excel` then `/tables-to-excel` | Vision model | The model only transcribes. You can edit the cells in the UI before download. |
| Report Parser | `POST /api/tools/report-parser` | Optional (summary only) | Queries, tables, parameters, formulas, fields. Deterministic extraction; AI only writes the optional summary. |
| PPT Maker | `POST /api/tools/ppt` | Chat model | Topic or file -> validated outline -> editable `.pptx` with 5 themes. |

## Safety choices
- Uploaded files are untrusted: size limit 25 MB, extension allow-list, images re-encoded with Pillow, XML read with `defusedxml`.
- Text that would become an Excel formula (`=`, `+`, `-`, `@`) is written as plain text (no formula injection).
- Anything sent to the LLM (source files, report contents) goes through the same prompt-injection filter as the rest of the app.
- The vision model transcribes only; it never calculates. Check numbers against the original image.

## Report Parser: what it can and cannot read
- Reads: XML exports, plain text / SQL files, and binary `.rpt` / `.rdf` files **when queries and formulas are stored as readable text** (ASCII or UTF-16).
- Cannot read: compressed or encrypted parts of a binary report. The tool then warns you.
- The bundled `sample_crystal_like.rpt` is a made-up demo file, not a real Crystal report. Test with a real (non-confidential) report and compare with the original.

## Demo files
`sample_data/file_tools/`: `sample_tables.docx`, `sample_table.png`, `sample_oracle_report.xml`, `sample_crystal_like.rpt` (all made up; regenerate with `make_samples.py`).
