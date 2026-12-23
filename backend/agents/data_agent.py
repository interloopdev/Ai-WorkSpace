"""Data agent: numbers come from SQL or Python tools ONLY. The LLM picks a tool and explains the result."""
import json

from backend.database import repository
from backend.llm import provider as llm
from backend.security.permissions import ToolError
from backend.tools import calculator, sql_tool

CHOOSE_SYSTEM = (
    "Choose ONE tool for the user's request and reply with JSON only.\n"
    '1) Calculator: {"tool":"calculator","operation":"<percent_of|percentage|percent_change|add|subtract|multiply|divide|average|total|expression>",'
    '"args":{...}} with args: percent_of{percent,value} (X% of Y), percentage{part,whole} (what % is part of whole) percent_change{old,new} add{values[]} subtract{a,b} multiply{a,b} '
    "divide{a,b} average{values[]} total{values[]} expression{expression}.\n"
    f'2) SQL (read-only, SQLite): {{"tool":"sql","query":"SELECT ..."}} on: {sql_tool.SCHEMA_HINT}.\n'
    "NEVER compute the answer yourself."
)
EXPLAIN_SYSTEM = ("Explain the tool result in 1-3 short sentences. Use ONLY numbers that appear in the tool result "
                  "or the question. Do not calculate anything.")


def _task_status_summary() -> dict:
    res = sql_tool.run_select("SELECT status, COUNT(*) AS n FROM tasks GROUP BY status ORDER BY status")
    counts = {r["status"]: r["n"] for r in res["rows"]}
    total = calculator.run("total", {"values": list(counts.values())})["result"] if counts else 0
    pct = {s: calculator.percentage(n, total) for s, n in counts.items()} if total else {}
    return {"tool": "sql+calculator", "sql": res["sql"], "counts": counts, "total": total, "percent_by_status": pct}


def _choose(request: str, provider: str | None) -> dict:
    simple = calculator.parse_simple_request(request)  # deterministic first: no model needed for easy maths
    if simple and simple["operation"] in ("percent_of", "percentage", "expression"):
        return {"tool": "calculator", **simple}
    try:
        choice = llm.chat_json([{"role": "system", "content": CHOOSE_SYSTEM}, {"role": "user", "content": request}], provider)
        if isinstance(choice, dict) and choice.get("tool") in ("calculator", "sql"):
            return choice
    except Exception:
        pass
    if simple:
        return {"tool": "calculator", **simple}
    return {"tool": "task_summary"}


def run(request: str, provider: str | None = None, thread_id: str | None = None) -> dict:
    repository.seed_demo_tasks()
    choice = _choose(request, provider)
    try:
        if choice["tool"] == "calculator":
            tool_out = calculator.run(choice.get("operation", ""), choice.get("args", {}))
        elif choice["tool"] == "sql":
            tool_out = sql_tool.run_select(str(choice.get("query", "")))
        else:
            tool_out = _task_status_summary()
    except ToolError as exc:
        return {"agent": "data", "answer": f"The tool refused this request: {exc}", "tool_output": None}

    tool_json = json.dumps(tool_out, default=str)
    if choice["tool"] == "calculator":  # one number: no need for the model, code writes the answer
        return {"agent": "data", "answer": calculator.format_result(tool_out), "tool_output": tool_out}
    try:
        text = llm.chat([{"role": "system", "content": EXPLAIN_SYSTEM},
                         {"role": "user", "content": f"Question: {request}\nTool result: {tool_json}"}], provider, max_tokens=300)
        bad = calculator.unsupported_numbers(text, [tool_json, request])
        if bad:  # the model invented/computed a number -> reject its wording, show raw tool result
            text = f"Model wording rejected (it used numbers not in the tool result: {bad}). Tool result: {tool_json}"
    except Exception:
        text = f"Tool result: {tool_json}"
    return {"agent": "data", "answer": text.strip(), "tool_output": tool_out}
