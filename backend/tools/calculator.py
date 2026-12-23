"""Deterministic calculation tools. THE LLM NEVER DOES MATH - it only picks an operation and arguments.
C# comparison: a static MathService with Decimal arithmetic and argument validation.
"""
import ast
import operator
import re
from decimal import Decimal, DivisionByZero, InvalidOperation

from backend.security.permissions import ToolError


def _d(x) -> Decimal:
    try:
        return Decimal(str(x))
    except (InvalidOperation, ValueError):
        raise ToolError(f"Not a number: {x!r}")


def _out(x: Decimal) -> float:
    return float(round(x, 6))


def percentage(part, whole) -> float:
    whole = _d(whole)
    if whole == 0:
        raise ToolError("Total cannot be zero")
    return _out(_d(part) / whole * 100)


def percent_of(percent, value) -> float:
    """18% of 4250 -> 765"""
    return _out(_d(percent) * _d(value) / 100)


def percent_change(old, new) -> float:
    old = _d(old)
    if old == 0:
        raise ToolError("Old value cannot be zero")
    return _out((_d(new) - old) / old * 100)


def add(*values) -> float:
    return _out(sum((_d(v) for v in values), Decimal(0)))


def subtract(a, b) -> float:
    return _out(_d(a) - _d(b))


def multiply(a, b) -> float:
    return _out(_d(a) * _d(b))


def divide(a, b) -> float:
    if _d(b) == 0:
        raise ToolError("Cannot divide by zero")
    return _out(_d(a) / _d(b))


def average(values) -> float:
    vals = [_d(v) for v in values]
    if not vals:
        raise ToolError("Cannot average an empty list")
    return _out(sum(vals, Decimal(0)) / len(vals))


def total(values) -> float:
    return _out(sum((_d(v) for v in values), Decimal(0)))


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv, ast.Pow: operator.pow}


def safe_eval(expression: str) -> float:
    """Evaluate +,-,*,/,//,%,** on numbers only. No names, no calls, no attributes (no code execution)."""
    if len(expression) > 200:
        raise ToolError("Expression too long")

    def ev(node) -> Decimal:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return Decimal(str(node.value))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            v = ev(node.operand)
            return v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 100 or right != right.to_integral_value()):
                raise ToolError("Exponent must be an integer with absolute value <= 100")
            try:
                return _OPS[type(node.op)](left, right)
            except (DivisionByZero, ZeroDivisionError, InvalidOperation):
                raise ToolError("Division by zero")
        raise ToolError("Only numbers and + - * / // % ** are allowed")

    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError:
        raise ToolError("Invalid expression")
    return _out(ev(tree))


OPERATIONS = {
    "percentage": (percentage, ["part", "whole"]),
    "percent_of": (percent_of, ["percent", "value"]),
    "percent_change": (percent_change, ["old", "new"]),
    "add": (add, ["values"]),
    "subtract": (subtract, ["a", "b"]),
    "multiply": (multiply, ["a", "b"]),
    "divide": (divide, ["a", "b"]),
    "average": (average, ["values"]),
    "total": (total, ["values"]),
    "expression": (safe_eval, ["expression"]),
}


def run(operation: str, args: dict) -> dict:
    """Single entry point used by agents. Validates operation + args, returns a JSON-friendly dict."""
    if operation not in OPERATIONS:
        raise ToolError(f"Unknown operation '{operation}'. Allowed: {', '.join(OPERATIONS)}")
    fn, names = OPERATIONS[operation]
    missing = [n for n in names if n not in args]
    if missing:
        raise ToolError(f"Missing arguments: {missing}")
    if operation == "add":
        result = fn(*args["values"])
    else:
        result = fn(*[args[n] for n in names])
    return {"operation": operation, "inputs": {n: args[n] for n in names}, "result": result}


def parse_simple_request(text: str) -> dict | None:
    """Deterministic parser for the common cases ('18% of 4,250', 'X out of Y percent', '2+2'). Runs BEFORE the LLM."""
    m = re.search(r"(\d[\d,]*\.?\d*)\s*(?:%|percent\b)\s*of\s*\$?(\d[\d,]*\.?\d*)", text, re.I)
    if m:
        return {"operation": "percent_of", "args": {"percent": m.group(1).replace(",", ""), "value": m.group(2).replace(",", "")}}
    m = re.search(r"(\d[\d,]*\.?\d*)\s*(?:are|is|were)?\s*(?:complete[d]?|done|finished)?\s*(?:out of|of)\s*(\d[\d,]*\.?\d*)", text, re.I)
    if m and "percent" in text.lower():
        return {"operation": "percentage", "args": {"part": m.group(1).replace(",", ""), "whole": m.group(2).replace(",", "")}}
    m = re.search(r"(\d[\d,]*\.?\d*)\s*(?:out of|of)\s*(?:the\s*)?(\d[\d,]*\.?\d*)", text, re.I)
    if m and "percent" in text.lower():
        return {"operation": "percentage", "args": {"part": m.group(1).replace(",", ""), "whole": m.group(2).replace(",", "")}}
    expr = re.search(r"([\d\s.+\-*/()%]{3,})", text)
    if expr and re.search(r"[+\-*/]", expr.group(1)) and re.search(r"\d", expr.group(1)):
        return {"operation": "expression", "args": {"expression": expr.group(1).strip()}}
    return None


_NUM = re.compile(r"(?<![\w.])-?\d[\d,]*\.?\d*")


def _numbers(text: str) -> set[float]:
    text = re.sub(r"(?m)^\s*\d+[.)]\s", "", text)  # ignore list markers like '1.'
    out = set()
    for tok in _NUM.findall(text):
        try:
            out.add(round(float(tok.replace(",", "").rstrip(".")), 4))
        except ValueError:
            pass
    return out


def unsupported_numbers(answer: str, allowed_sources: list[str]) -> list[float]:
    """Numbers in the LLM's answer that do NOT appear in the tool outputs / user request.
    If this list is not empty, the answer is rejected (the model invented or computed a number)."""
    allowed: set[float] = set()
    for s in allowed_sources:
        allowed |= _numbers(s)
    return sorted(n for n in _numbers(answer) if n not in allowed)


def format_result(tool_out: dict) -> str:
    """Clean wording built by CODE from the tool result (used when the model's wording is rejected or unavailable)."""
    if "result" not in tool_out:
        return f"Tool result: {tool_out}"
    i = tool_out.get("inputs", {})
    r = tool_out["result"]
    r = int(r) if isinstance(r, float) and r.is_integer() else r
    r = f"{r:,}"
    op = tool_out.get("operation")
    if op == "percent_of":
        return f"**{i['percent']}% of {float(i['value']):,g} = {r}**"
    if op == "percentage":
        return f"**{float(i['part']):,g} is {r}% of {float(i['whole']):,g}**"
    if op == "percent_change":
        return f"**Change from {i['old']} to {i['new']}: {r}%**"
    if op == "expression":
        return f"**{i['expression']} = {r}**"
    return f"**Result: {r}**"
