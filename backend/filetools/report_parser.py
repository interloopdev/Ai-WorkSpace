"""Report Parser: pulls queries, tables, parameters, formulas and fields out of report files
(Crystal / i-net Clear Reports / Oracle Reports, XML exports and plain SQL or text).

How it works (all deterministic, no AI needed):
  * XML / text reports  -> parsed as text (XML read with defusedxml, safe against XML bombs).
  * Binary reports (.rpt, .rdf) -> readable ASCII and UTF-16 strings are extracted and searched.
Honest limit: compressed or encrypted parts of a binary report cannot be read. Always verify against the original."""
import re
from collections import Counter

from defusedxml import ElementTree as SafeET

from backend.llm import provider as llm
from backend.security.injection_checks import UNTRUSTED_RULES, wrap_untrusted

MAX_BYTES = 20 * 1024 * 1024
STOP_FROM = r"(?=\bWHERE\b|\bGROUP\s+BY\b|\bORDER\s+BY\b|\bHAVING\b|\bUNION\b|\bCONNECT\s+BY\b|\)|;|$)"
SQL_RX = re.compile(r"\b(?:SELECT|WITH)\b[\s\S]{1,6000}?\bFROM\b\s+[A-Za-z_\"\[(][\s\S]{0,3000}?(?=;|\x00|\n\s*\n|$)", re.I)
BAD_TABLES = {"select", "where", "set", "values", "dual_", ""}


def extract_strings(data: bytes, min_len: int = 6) -> list[str]:
    found = [m.decode("latin-1") for m in re.findall(rb"[\x20-\x7e\t\r\n]{%d,}" % min_len, data)]
    for m in re.findall(rb"(?:[\x20-\x7e\t\r\n]\x00){%d,}" % min_len, data):
        found.append(m.decode("utf-16le", "ignore"))
    seen, out = set(), []
    for s in found:
        s = s.strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _decode(data: bytes) -> tuple[str, str]:
    """Returns (mode, text). mode = text | binary."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "text", data.decode("utf-16", "ignore")
    sample = data[:20000]
    printable = sum(1 for b in sample if b in (9, 10, 13) or 32 <= b < 127 or b >= 128)
    if sample and printable / len(sample) > 0.95 and b"\x00" not in sample:
        return "text", data.decode("utf-8", "replace")
    return "binary", "\n".join(extract_strings(data))


def _norm(sql: str) -> str:
    return re.sub(r"\s+", " ", sql).strip()


def tables_in_sql(sql: str) -> list[str]:
    tables: list[str] = []
    for m in re.finditer(r"\bFROM\b\s+(.+?)" + STOP_FROM, sql, re.I | re.S):
        for part in m.group(1).split(","):
            tok = re.split(r"\s+(?:INNER|LEFT|RIGHT|FULL|CROSS|JOIN|ON)\b", part.strip(), flags=re.I)[0].strip()
            tok = tok.split()[0] if tok.split() else ""
            if tok and not tok.startswith("("):
                tables.append(tok.strip('"[]`'))
    for m in re.finditer(r"\bJOIN\s+([^\s,()]+)", sql, re.I):
        tables.append(m.group(1).strip('"[]`'))
    seen, out = set(), []
    for t in tables:
        if t.lower() not in BAD_TABLES and re.match(r"^[A-Za-z_][\w$#.]*$", t) and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out


def params_in_sql(sql: str) -> list[dict]:
    out = []
    for m in re.finditer(r"(?<![:\w]):([A-Za-z_]\w*)\b", sql):
        out.append({"name": m.group(1), "kind": "SQL bind variable (:name)"})
    for m in re.finditer(r"&([A-Za-z_]\w*)", sql):
        out.append({"name": m.group(1), "kind": "Oracle lexical parameter (&name)"})
    return out


def lint_sql(sql: str) -> list[str]:
    notes = []
    if re.search(r"\bSELECT\s+(?:DISTINCT\s+)?\*", sql, re.I):
        notes.append("Uses SELECT * (reads every column).")
    if not re.search(r"\bWHERE\b", sql, re.I):
        notes.append("No WHERE clause (may read the whole table).")
    m = re.search(r"\bFROM\b\s+(.+?)" + STOP_FROM, sql, re.I | re.S)
    if m and "," in m.group(1) and not re.search(r"\bWHERE\b", sql, re.I):
        notes.append("Several tables without WHERE or JOIN (possible cartesian product).")
    return notes


def _add_query(queries: list[dict], name: str, sql: str):
    sql = sql.strip()
    key = _norm(sql).lower()
    if len(key) < 15 or any(_norm(q["sql"]).lower() == key for q in queries):
        return
    if not re.search(r"\bselect\b", sql, re.I) or not tables_in_sql(sql):
        return
    queries.append({"name": name, "sql": sql, "tables": tables_in_sql(sql),
                    "parameters": sorted({p["name"] for p in params_in_sql(sql)}), "notes": lint_sql(sql)})


def _xml_scan(root, queries, parameters, formulas, fields):
    parent = {c: p for p in root.iter() for c in p}
    for el in root.iter():
        tag = el.tag.split("}")[-1].lower() if isinstance(el.tag, str) else ""
        attrs = {k.lower(): v for k, v in el.attrib.items()}
        text = (el.text or "").strip()
        label = attrs.get("name") or attrs.get("id")
        if not label:  # e.g. <dataSource name="Q1"><select>..</select></dataSource> -> use the parent's name
            up = parent.get(el)
            label = (up.attrib.get("name") if up is not None else None) or tag
        for src in [text] + [attrs.get(k, "") for k in ("sql", "query", "select", "source")]:
            if src and re.match(r"(?is)^\s*(select|with)\b", src):
                _add_query(queries, label, src)
        if "param" in tag and attrs.get("name"):
            parameters.append({"name": attrs["name"], "kind": f"report parameter ({tag})",
                               "default": attrs.get("initialvalue") or attrs.get("default") or attrs.get("value") or "",
                               "type": attrs.get("datatype") or attrs.get("type") or ""})
        if ("formula" in tag or tag in ("function", "placeholder")) and (attrs.get("name") or text):
            expr = attrs.get("source") or attrs.get("formula") or attrs.get("expression") or text
            formulas.append({"name": attrs.get("name") or label, "expression": expr[:1500]})
        if tag in ("field", "column", "dataitem", "databasecolumn", "summary") and attrs.get("name"):
            fields.append({"name": attrs["name"], "source": attrs.get("source") or attrs.get("sourcefield") or attrs.get("expression") or "",
                           "type": attrs.get("datatype") or attrs.get("type") or tag})


def parse_report(data: bytes, filename: str = "report") -> dict:
    if not data:
        raise ValueError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise ValueError("File is larger than 20 MB.")
    mode, blob = _decode(data)
    queries: list[dict] = []
    parameters: list[dict] = []
    formulas: list[dict] = []
    fields: list[dict] = []
    warnings: list[str] = []
    fmt = mode

    if mode == "text" and blob.lstrip().startswith("<"):
        try:
            _xml_scan(SafeET.fromstring(blob.encode("utf-8", "ignore")), queries, parameters, formulas, fields)
            fmt = "xml"
        except Exception as exc:
            warnings.append(f"XML could not be parsed ({type(exc).__name__}); read as plain text instead.")

    if fmt != "xml" or not queries:  # XML queries come from the parsed tree; avoid regex over raw markup
        for m in SQL_RX.finditer(blob):
            _add_query(queries, f"Query {len(queries) + 1}", m.group(0))

    for m in re.finditer(r"\{\?([^}]+)\}", blob):
        parameters.append({"name": m.group(1).strip(), "kind": "Crystal parameter {?name}"})
    for m in re.finditer(r"\{%([^}]+)\}", blob):
        parameters.append({"name": m.group(1).strip(), "kind": "Crystal SQL expression {%name}"})
    for q in queries:
        for p in params_in_sql(q["sql"]):
            parameters.append(p)

    formula_refs = Counter(m.group(1).strip() for m in re.finditer(r"\{@([^}]+)\}", blob))
    known = {f["name"] for f in formulas}
    for name, n in formula_refs.items():
        if name not in known:
            formulas.append({"name": name, "expression": f"(referenced {n} time(s); body not found in readable text)"})
    for line in blob.splitlines():
        line = line.strip()
        if 8 < len(line) < 500 and not re.match(r"(?i)^\s*(select|with)\b", line) and "{" in line and \
                re.search(r"(?i)\b(if|then|else|select case|whileprintingrecords|iif)\b|:=", line):
            if all(line != f["expression"] for f in formulas):
                formulas.append({"name": "(formula-like text, verify)", "expression": line})

    field_count = Counter(m.group(1) for m in re.finditer(r"\{([A-Za-z_][\w$#]*\.[A-Za-z_][\w$#]*)\}", blob))
    for name, n in field_count.items():
        fields.append({"name": name, "source": name.split(".")[0], "type": f"used {n} time(s) in the report"})

    # unique parameters
    seen, uniq = set(), []
    for p in parameters:
        key = p["name"].lower()
        if key not in seen:
            seen.add(key)
            uniq.append(p)

    table_use: Counter = Counter()
    for q in queries:
        for t in q["tables"]:
            table_use[t] += 1
    for name in field_count:
        t = name.split(".")[0]
        if t.lower() not in {x.lower() for x in table_use}:
            table_use[t] += 0
    tables = [{"name": t, "used_in_queries": n, "found_by": "query" if n else "field reference only"} for t, n in table_use.items()]

    if fmt == "binary":
        warnings.append("Binary report: only readable text was extracted. Compressed or encrypted parts cannot be read. Verify against the original.")
    if not queries:
        warnings.append("No SQL query was found. The report may use a stored procedure, a command object, or compressed data.")
    return {"file": filename, "format": fmt, "queries": queries, "tables": tables, "parameters": uniq,
            "formulas": formulas[:300], "fields": fields[:500], "warnings": warnings,
            "stats": {"queries": len(queries), "tables": len(tables), "parameters": len(uniq),
                      "formulas": len(formulas), "fields": len(fields)}}


def parsed_to_tables(parsed: dict) -> list[dict]:
    """Shape the result as sheets for the Excel writer."""
    s = parsed
    return [
        {"title": "Summary", "rows": [["Item", "Value"], ["File", s["file"]], ["Format", s["format"]]] +
                                      [[k.title(), v] for k, v in s["stats"].items()] + [["Warning", w] for w in s["warnings"]]},
        {"title": "Queries", "rows": [["Name", "SQL", "Tables", "Parameters", "Notes"]] +
                                     [[q["name"], q["sql"], ", ".join(q["tables"]), ", ".join(q["parameters"]), " ".join(q["notes"])] for q in s["queries"]]},
        {"title": "Tables", "rows": [["Table", "Used in queries", "Found by"]] + [[t["name"], t["used_in_queries"], t["found_by"]] for t in s["tables"]]},
        {"title": "Parameters", "rows": [["Name", "Kind", "Default", "Type"]] + [[p["name"], p["kind"], p.get("default", ""), p.get("type", "")] for p in s["parameters"]]},
        {"title": "Formulas", "rows": [["Name", "Expression"]] + [[f["name"], f["expression"]] for f in s["formulas"]]},
        {"title": "Fields", "rows": [["Field", "Source", "Info"]] + [[f["name"], f["source"], f["type"]] for f in s["fields"]]},
    ]


def basic_documentation(p: dict) -> str:
    md = [f"# Report documentation: {p['file']}", "", f"Format read as: **{p['format']}**. "
          f"Found {p['stats']['queries']} queries, {p['stats']['tables']} tables, {p['stats']['parameters']} parameters, "
          f"{p['stats']['formulas']} formulas, {p['stats']['fields']} fields.", ""]
    md.append("## Data sources")
    md += [f"- `{t['name']}` ({t['found_by']})" for t in p["tables"]] or ["- none found"]
    md.append("\n## Queries")
    for q in p["queries"]:
        md += [f"### {q['name']}", "```sql", q["sql"], "```", f"Tables: {', '.join(q['tables']) or 'none'}"]
        md += [f"- Note: {n}" for n in q["notes"]]
    md.append("\n## Parameters")
    md += [f"- `{x['name']}` - {x['kind']}" + (f", default `{x['default']}`" if x.get("default") else "") for x in p["parameters"]] or ["- none found"]
    md.append("\n## Formulas")
    md += [f"- **{f['name']}**: `{f['expression'][:200]}`" for f in p["formulas"][:40]] or ["- none found"]
    if p["warnings"]:
        md.append("\n## Warnings")
        md += [f"- {w}" for w in p["warnings"]]
    return "\n".join(md)


AI_SYSTEM = ("You document reports. You get facts extracted from a report file. Write a short markdown summary with headings: "
             "Purpose (say 'likely' when inferred), How the data is built, Parameters users must provide, Risks or things to check. "
             "Use ONLY the facts given. If something is unknown, say unknown. Do not invent table or field names and do not "
             "calculate numbers. " + UNTRUSTED_RULES)


def document_with_ai(parsed: dict, provider: str | None = None) -> str:
    facts = {k: parsed[k] for k in ("queries", "tables", "parameters", "formulas", "warnings")}
    facts["fields"] = parsed["fields"][:60]
    import json
    prompt = wrap_untrusted(json.dumps(facts, default=str)[:9000], parsed["file"])
    return llm.chat([{"role": "system", "content": AI_SYSTEM}, {"role": "user", "content": prompt}], provider, max_tokens=900).strip()
