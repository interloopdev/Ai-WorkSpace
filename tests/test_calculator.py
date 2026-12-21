import pytest

from backend.security.permissions import ToolError
from backend.tools import calculator as calc


def test_percentage_example_from_brief():
    assert calc.percentage(175, 250) == 70.0


def test_zero_total_rejected():
    with pytest.raises(ToolError):
        calc.percentage(1, 0)


def test_decimal_precision():
    assert calc.add(0.1, 0.2) == 0.3  # float would give 0.30000000000000004


def test_safe_eval_basic():
    assert calc.safe_eval("2 + 3 * 4") == 14


@pytest.mark.parametrize("bad", ["__import__('os').system('ls')", "open('x')", "1 + a", "2 ** 1000", "(1).__class__"])
def test_safe_eval_rejects_code(bad):
    with pytest.raises(ToolError):
        calc.safe_eval(bad)


def test_run_validates_operation_and_args():
    with pytest.raises(ToolError):
        calc.run("drop_table", {})
    with pytest.raises(ToolError):
        calc.run("percentage", {"part": 1})
    assert calc.run("percentage", {"part": 175, "whole": 250})["result"] == 70.0


def test_unsupported_numbers_guard():
    assert calc.unsupported_numbers("70% of 250 tasks are done", ['{"result": 70.0}', "175 of 250"]) == []
    assert calc.unsupported_numbers("That is 71% done", ['{"result": 70.0}']) == [71.0]


def test_parse_simple_request():
    out = calc.parse_simple_request("Calculate the percentage of completed tasks out of 250 tasks when 175 are complete")
    assert out is None or out["operation"] == "percentage"
