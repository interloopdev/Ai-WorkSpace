"""Creates the demo files in this folder (all content is made up). Run: python sample_data/file_tools/make_samples.py"""
from pathlib import Path

from docx import Document
from PIL import Image, ImageDraw, ImageFont

here = Path(__file__).parent

# 1) Word file with two tables and some text
d = Document()
d.add_heading("Quarterly Summary", 1)
d.add_paragraph("This sample document has two tables and some text for the Word to Excel tool.")
t = d.add_table(rows=4, cols=3); t.style = "Table Grid"
for r, row in enumerate([["Region", "Q1", "Q2"], ["North", "1,200", "1,350"], ["South", "980", "1,010"], ["East", "00123", "=1+1"]]):
    for c, v in enumerate(row):
        t.cell(r, c).text = v
d.add_paragraph("Second table: staff list.")
t2 = d.add_table(rows=3, cols=2); t2.style = "Table Grid"
for r, row in enumerate([["Name", "Team"], ["Sara", "Finance"], ["Omar", "IT"]]):
    for c, v in enumerate(row):
        t2.cell(r, c).text = v
d.save(here / "sample_tables.docx")

# 2) PNG image of a table (for Image table -> Excel and Image -> Text)
img = Image.new("RGB", (640, 260), "white"); dr = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("DejaVuSans.ttf", 22)
except OSError:
    font = ImageFont.load_default()
rows = [["Item", "Qty", "Price"], ["Pen", "10", "1.50"], ["Notebook", "4", "3.20"], ["Marker", "6", "2.10"]]
for r, row in enumerate(rows):
    for c, v in enumerate(row):
        x, y = 20 + c * 200, 20 + r * 55
        dr.rectangle([x, y, x + 200, y + 55], outline="black", width=2)
        dr.text((x + 12, y + 14), v, fill="black", font=font)
img.save(here / "sample_table.png")

# 3) Oracle-style XML report (made up)
(here / "sample_oracle_report.xml").write_text("""<?xml version="1.0" encoding="UTF-8"?>
<report name="SalesByCustomer">
  <userParameter name="P_YEAR" datatype="number" initialValue="2026"/>
  <userParameter name="P_REGION" datatype="character" initialValue="NORTH"/>
  <dataSource name="Q_SALES">
    <select>SELECT c.cust_name, o.order_id, SUM(l.qty * l.price) AS total
FROM customers c, orders o, order_lines l
WHERE o.cust_id = c.cust_id AND l.order_id = o.order_id
AND o.order_year = :P_YEAR AND c.region = :P_REGION
GROUP BY c.cust_name, o.order_id</select>
  </dataSource>
  <formula name="CF_Tax" source="total * 0.17" datatype="number"/>
  <field name="cust_name" source="cust_name" datatype="character"/>
  <field name="total" source="total" datatype="number"/>
</report>
""", encoding="utf-8")

# 4) Binary Crystal-like report: made-up file with SQL and formulas stored as UTF-16 text inside binary bytes
sql = ("SELECT e.EMP_ID, e.EMP_NAME, d.DEPT_NAME, e.SALARY FROM HR.EMPLOYEES e INNER JOIN HR.DEPARTMENTS d "
       "ON e.DEPT_ID = d.DEPT_ID WHERE e.HIRE_DATE >= {?FromDate} AND d.DEPT_ID = {?DeptId}").encode("utf-16le")
formula = b"If {EMPLOYEES.SALARY} > 50000 Then {@Bonus} Else 0"
(here / "sample_crystal_like.rpt").write_bytes(b"\xd0\xcf\x11\xe0\x00\x00\x01" + sql + b"\x00\x00\x03\xff" + formula + b"\x00\x04\x05")
print("samples created in", here)
