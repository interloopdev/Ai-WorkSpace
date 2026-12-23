"""Write tables to .xlsx safely.
C# comparison: like EPPlus/ClosedXML, but strings that start with '=' are forced to TEXT so an untrusted
document can never plant an Excel formula (CSV/Excel injection)."""
import re
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

_BAD = re.compile(r"[\[\]:*?/\\]")
_NUM = re.compile(r"^-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$")


def sheet_name(title: str, used: set[str]) -> str:
    base = (_BAD.sub(" ", str(title or "Sheet")).strip() or "Sheet")[:31]
    name, n = base, 2
    while name.lower() in used:
        suffix = f" {n}"
        name, n = base[: 31 - len(suffix)] + suffix, n + 1
    used.add(name.lower())
    return name


def clean_value(v, numeric: bool = True):
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    s = str(v).strip()
    if numeric and _NUM.match(s):
        raw = s.replace(",", "")
        if not (len(raw) > 1 and raw.startswith("0") and not raw.startswith("0.")):  # keep codes like 00123 as text
            return float(raw) if "." in raw else int(raw)
    return s


def tables_to_xlsx(tables: list[dict], numeric: bool = True) -> bytes:
    if not tables:
        raise ValueError("Nothing to write: no tables")
    wb = Workbook()
    wb.remove(wb.active)
    used: set[str] = set()
    for i, t in enumerate(tables, 1):
        ws = wb.create_sheet(sheet_name(t.get("title") or f"Table {i}", used))
        rows = t.get("rows") or []
        for r_idx, row in enumerate(rows, 1):
            for c_idx, v in enumerate(row, 1):
                cell = ws.cell(row=r_idx, column=c_idx)
                cell.value = clean_value(v, numeric)
                if isinstance(cell.value, str) and cell.value[:1] in ("=", "+", "-", "@"):
                    cell.data_type = "s"  # never let text become a formula
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        if rows and t.get("header", True):
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="5B21B6")
            ws.freeze_panes = "A2"
        for col in range(1, (max((len(r) for r in rows), default=0)) + 1):
            width = max((len(str(r[col - 1])) for r in rows if len(r) >= col and r[col - 1] is not None), default=8)
            ws.column_dimensions[get_column_letter(col)].width = min(max(width + 2, 8), 60)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
