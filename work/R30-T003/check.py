"""Automated verification runner for coursework task R30-T003.

Executes focused pytest tests on src/operators/test_comparison.py, imports only that
named module, runs independent reference-oracle comparisons and explicit table checks
with external I/O mocked, writes structured evidence to work/R30-T003/, and exits
non-zero if any check fails.
"""

import ast
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch
import xml.etree.ElementTree as ET


TASK_ID = "R30-T003"
TARGET_TEST_RELPATH = "src/operators/test_comparison.py"

BASELINE_CONTRACT = {
    "target_file": TARGET_TEST_RELPATH,
    "target_symbol": "test_comparison_operators()",
    "public_inputs_and_domain": (
        "Zero-parameter test function `()`. Internally binds `number = 5` and verifies "
        "Python's six binary comparison operators (`==`, `!=`, `>`, `<`, `>=`, `<=`) over "
        "integer pairs `(lhs, rhs)`: anchors `5 == 5`, `5 != 3`, `5 > 3` plus `5 < 8`, "
        "`5 >= 5`, `5 >= 4`, `5 <= 5`, `5 <= 6`."
    ),
    "return_values": (
        "`test_comparison_operators()` returns `None` once all 8 assertions pass; each "
        "individual binary comparison returns `bool` (`True` or `False`)."
    ),
    "observable_mutation": (
        "None. Rebinds only local `number` to immutable `int` literal `5`, uses no mutable "
        "state or external variables, and yields identical results across repeated runs."
    ),
    "external_dependencies_and_io": (
        "None. Zero imports in baseline; uses only built-in comparison operators and `assert`."
    ),
}

# Independent reviewed expected-result table kept in the runner for cross-verification.
RUNNER_REVIEWED_CASES = (
    ("anchor_eq_5_5", "source_anchor", 5, "==", 5, True),
    ("anchor_ne_5_3", "source_anchor", 5, "!=", 3, True),
    ("anchor_gt_5_3", "source_anchor", 5, ">", 3, True),
    ("source_lt_5_8", "source_assertion", 5, "<", 8, True),
    ("source_ge_5_5", "source_assertion", 5, ">=", 5, True),
    ("source_ge_5_4", "source_assertion", 5, ">=", 4, True),
    ("source_le_5_5", "source_assertion", 5, "<=", 5, True),
    ("source_le_5_6", "source_assertion", 5, "<=", 6, True),
    ("neighbor_6_eq_5", "derived_neighbor", 6, "==", 5, False),
    ("neighbor_6_ne_3", "derived_neighbor", 6, "!=", 3, True),
    ("neighbor_6_gt_3", "derived_neighbor", 6, ">", 3, True),
    ("neighbor_6_eq_6", "derived_neighbor", 6, "==", 6, True),
    ("neighbor_4_eq_5", "derived_neighbor", 4, "==", 5, False),
    ("neighbor_4_gt_3", "derived_neighbor", 4, ">", 3, True),
    ("neighbor_3_ne_3", "derived_neighbor", 3, "!=", 3, False),
    ("neighbor_3_gt_3", "derived_neighbor", 3, ">", 3, False),
    ("small_eq_0_0", "small_domain", 0, "==", 0, True),
    ("small_eq_neg2_neg2", "small_domain", -2, "==", -2, True),
    ("small_eq_neg1_1", "small_domain", -1, "==", 1, False),
    ("small_ne_0_0", "small_domain", 0, "!=", 0, False),
    ("small_ne_neg1_0", "small_domain", -1, "!=", 0, True),
    ("small_ne_5_6", "small_domain", 5, "!=", 6, True),
    ("small_gt_5_5", "small_domain", 5, ">", 5, False),
    ("small_gt_3_5", "small_domain", 3, ">", 5, False),
    ("small_gt_0_neg1", "small_domain", 0, ">", -1, True),
    ("small_gt_neg1_neg5", "small_domain", -1, ">", -5, True),
    ("small_lt_5_5", "small_domain", 5, "<", 5, False),
    ("small_lt_8_5", "small_domain", 8, "<", 5, False),
    ("small_lt_neg5_neg2", "small_domain", -5, "<", -2, True),
    ("small_lt_0_1", "small_domain", 0, "<", 1, True),
    ("small_ge_4_5", "small_domain", 4, ">=", 5, False),
    ("small_ge_0_0", "small_domain", 0, ">=", 0, True),
    ("small_ge_neg2_neg5", "small_domain", -2, ">=", -5, True),
    ("small_le_6_5", "small_domain", 6, "<=", 5, False),
    ("small_le_0_0", "small_domain", 0, "<=", 0, True),
    ("small_le_neg5_neg2", "small_domain", -5, "<=", -2, True),
)

RUNNER_SMALL_UNIVERSE = (-2, -1, 0, 3, 4, 5, 6, 8)
REQUIRED_ANCHOR_SNIPPETS = ("number == 5", "number != 3", "number > 3")


def runner_independent_oracle(lhs, op_symbol, rhs):
    """Independent reference oracle using (lhs - rhs) trichotomy without comparison ops."""
    if not (isinstance(lhs, int) and not isinstance(lhs, bool)):
        raise TypeError("lhs must be an exact int (not bool)")
    if not (isinstance(rhs, int) and not isinstance(rhs, bool)):
        raise TypeError("rhs must be an exact int (not bool)")

    diff = lhs - rhs
    is_zero = not bool(diff)
    is_negative = str(diff).startswith("-")
    is_positive = (not is_zero) and (not is_negative)
    outcomes = {
        "==": is_zero,
        "!=": not is_zero,
        ">": is_positive,
        "<": is_negative,
        ">=": is_positive or is_zero,
        "<=": is_negative or is_zero,
    }
    return outcomes[op_symbol]


def resolve_pytest_command():
    """Return the argv prefix needed to invoke pytest."""
    if importlib.util.find_spec("pytest") is not None:
        return [sys.executable, "-m", "pytest"]
    pytest_bin = shutil.which("pytest")
    if pytest_bin:
        return [pytest_bin]
    raise RuntimeError("Neither `python3 -m pytest` nor `pytest` on PATH is available.")


def collect_tool_versions(pytest_base_cmd):
    """Collect python3, pytest, and optional linter availability metadata."""
    version_proc = subprocess.run(
        pytest_base_cmd + ["--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    raw_pytest_version = (version_proc.stdout or version_proc.stderr).strip()
    pytest_python = None
    if pytest_base_cmd[0] != sys.executable:
        candidate = Path(pytest_base_cmd[0])
        if candidate.is_file():
            first_line = candidate.read_text(encoding="utf-8", errors="replace").splitlines()[0]
            if first_line.startswith("#!"):
                pytest_python = first_line[2:].strip()

    return {
        "python3_version": platform.python_version(),
        "python3_executable": sys.executable,
        "pytest_version_output": raw_pytest_version,
        "pytest_command_prefix": pytest_base_cmd,
        "pytest_python_shebang": pytest_python,
        "flake8_executable": shutil.which("flake8"),
        "pylint_executable": shutil.which("pylint"),
    }


def parse_junit_summary(junit_path):
    """Parse test counts and individual test case records from pytest JUnit XML."""
    if not junit_path.exists():
        return {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "cases": []}

    root = ET.parse(junit_path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    cases = []
    for suite in suites:
        for key in totals:
            totals[key] += int(suite.attrib.get(key, 0))
        for case in suite.findall("testcase"):
            failure = case.find("failure")
            error = case.find("error")
            skipped = case.find("skipped")
            status = "passed"
            detail = None
            if failure is not None:
                status = "failed"
                detail = (failure.attrib.get("message") or failure.text or "").strip()
            elif error is not None:
                status = "error"
                detail = (error.attrib.get("message") or error.text or "").strip()
            elif skipped is not None:
                status = "skipped"
                detail = (skipped.attrib.get("message") or skipped.text or "").strip()
            cases.append({
                "classname": case.attrib.get("classname", ""),
                "name": case.attrib.get("name", ""),
                "status": status,
                "detail": detail,
            })

    totals["cases"] = cases
    return totals


def run_scoped_pytest(pytest_base_cmd, repo_root):
    """Run pytest targeting only src/operators/test_comparison.py."""
    with tempfile.TemporaryDirectory() as tmpdir:
        junit_path = Path(tmpdir) / "junit.xml"
        cmd = pytest_base_cmd + ["-v", f"--junitxml={junit_path}", TARGET_TEST_RELPATH]
        proc = subprocess.run(
            cmd,
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        summary = parse_junit_summary(junit_path)

    nonzero_count = summary["tests"] > 0
    target_test_executed = any(
        case["name"] == "test_comparison_operators" and case["status"] == "passed"
        for case in summary["cases"]
    )
    passed = (
        proc.returncode == 0
        and nonzero_count
        and target_test_executed
        and summary["failures"] == 0
        and summary["errors"] == 0
    )
    return {
        "command": shlex.join(cmd),
        "command_argv": cmd,
        "cwd": str(repo_root),
        "external_io_mocking": (
            "In-process checks patch builtins.open, builtins.input, and builtins.print "
            "to raise AssertionError on any unexpected external I/O call."
        ),
        "returncode": proc.returncode,
        "test_count": summary["tests"],
        "nonzero_test_count": nonzero_count,
        "target_test_executed": target_test_executed,
        "failures": summary["failures"],
        "errors": summary["errors"],
        "skipped": summary["skipped"],
        "cases": summary["cases"],
        "passed": passed,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def load_target_module(repo_root):
    """Load only src/operators/test_comparison.py without modifying global sys.path."""
    target_path = repo_root / TARGET_TEST_RELPATH
    spec = importlib.util.spec_from_file_location("target_comparison_module", target_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module from {target_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def invoke_with_mocked_io(fn):
    """Execute fn while failing immediately if external I/O builtins are called."""
    def fail_io(*_args, **_kwargs):
        raise AssertionError("Unexpected external I/O call during target evaluation")

    with patch("builtins.open", side_effect=fail_io), \
         patch("builtins.input", side_effect=fail_io), \
         patch("builtins.print", side_effect=fail_io):
        return fn()


def _is_exact_bool(value):
    """Return True if value is strictly a bool."""
    return isinstance(value, bool)


def evaluate_record(case_id, category, description, inputs_repr, expected, fn):
    """Evaluate one contract or oracle check with external I/O mocked."""
    try:
        actual = invoke_with_mocked_io(fn)
        matched = (
            isinstance(actual, type(expected))
            and (_is_exact_bool(actual) is _is_exact_bool(expected))
            and actual == expected
        )
        error = None if matched else (
            f"Expected {expected!r} ({type(expected).__name__}), "
            f"got {actual!r} ({type(actual).__name__})"
        )
        return {
            "id": case_id,
            "category": category,
            "description": description,
            "inputs": inputs_repr,
            "expected": expected,
            "expected_repr": repr(expected),
            "expected_type": type(expected).__name__,
            "actual": actual,
            "actual_repr": repr(actual),
            "actual_type": type(actual).__name__,
            "passed": matched,
            "error": error,
        }
    except Exception as exc:  # pylint: disable=broad-except
        return {
            "id": case_id,
            "category": category,
            "description": description,
            "inputs": inputs_repr,
            "expected": expected,
            "expected_repr": repr(expected),
            "expected_type": type(expected).__name__,
            "actual": None,
            "actual_repr": "<exception>",
            "actual_type": type(exc).__name__,
            "passed": False,
            "error": f"{type(exc).__name__}: {exc}",
        }


def check_source_anchors_ast(repo_root):
    """Verify test_comparison_operators preserves its 0-arg signature and anchor assertions."""
    target_path = repo_root / TARGET_TEST_RELPATH
    source_text = target_path.read_text(encoding="utf-8")
    tree = ast.parse(source_text, filename=str(target_path))
    target_fn = next(
        (
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "test_comparison_operators"
        ),
        None,
    )
    if target_fn is None:
        return {
            "found": False,
            "arg_count": None,
            "missing_anchors": list(REQUIRED_ANCHOR_SNIPPETS),
            "passed": False,
        }

    fn_segment = ast.get_source_segment(source_text, target_fn) or ""
    missing = [snippet for snippet in REQUIRED_ANCHOR_SNIPPETS if snippet not in fn_segment]
    arg_count = len(target_fn.args.args)
    return {
        "found": True,
        "arg_count": arg_count,
        "missing_anchors": missing,
        "passed": arg_count == 0 and not missing,
    }


def run_explicit_checks(repo_root, target_module):
    """Execute explicit source-anchor, oracle, sweep, and repeatability checks."""
    results = []

    ast_check = check_source_anchors_ast(repo_root)
    results.append(evaluate_record(
        "source_anchors_ast_contract",
        "source_contract",
        "Verify test_comparison_operators keeps 0-arg signature and 3 executable anchors",
        "test_comparison_operators() AST anchors",
        True,
        lambda: ast_check["passed"],
    ))

    def run_repeat_and_mutation_check():
        before_cases = target_module.REVIEWED_COMPARISON_CASES
        before_universe = target_module.SMALL_INTEGER_UNIVERSE
        first_ret = target_module.test_comparison_operators()
        second_ret = target_module.test_comparison_operators()
        after_cases = target_module.REVIEWED_COMPARISON_CASES
        after_universe = target_module.SMALL_INTEGER_UNIVERSE
        unchanged = (before_cases == after_cases) and (before_universe == after_universe)
        return [first_ret, second_ret, unchanged]

    results.append(evaluate_record(
        "target_repeat_run_and_purity",
        "repeatability",
        "Invoke test_comparison_operators() twice with mocked I/O and verify state isolation",
        "test_comparison_operators() x2",
        [None, None, True],
        run_repeat_and_mutation_check,
    ))

    def verify_reviewed_table_alignment():
        module_cases = tuple(target_module.REVIEWED_COMPARISON_CASES)
        if module_cases != RUNNER_REVIEWED_CASES:
            raise AssertionError("Module REVIEWED_COMPARISON_CASES diverges from runner table")
        return len(module_cases)

    results.append(evaluate_record(
        "reviewed_table_alignment",
        "table_integrity",
        "Confirm target module REVIEWED_COMPARISON_CASES matches runner reviewed table",
        "REVIEWED_COMPARISON_CASES == RUNNER_REVIEWED_CASES",
        len(RUNNER_REVIEWED_CASES),
        verify_reviewed_table_alignment,
    ))

    for case_id, category, lhs, op_symbol, rhs, expected in RUNNER_REVIEWED_CASES:
        oracle_expected = runner_independent_oracle(lhs, op_symbol, rhs)
        if oracle_expected != expected:
            raise AssertionError(
                f"Runner table/oracle mismatch on {case_id}: "
                f"table={expected!r}, oracle={oracle_expected!r}"
            )

        def eval_case(left=lhs, op=op_symbol, right=rhs):
            actual_op = target_module.COMPARISON_OPERATORS[op](left, right)
            actual_mod_oracle = target_module.independent_comparison_oracle(left, op, right)
            if actual_mod_oracle != actual_op:
                raise AssertionError(
                    f"Module oracle mismatch for ({left} {op} {right}): "
                    f"op={actual_op!r}, mod_oracle={actual_mod_oracle!r}"
                )
            return actual_op

        results.append(evaluate_record(
            case_id,
            category,
            f"Compare operator and independent oracle on ({lhs} {op_symbol} {rhs})",
            f"{lhs} {op_symbol} {rhs}",
            oracle_expected,
            eval_case,
        ))

    def run_cartesian_sweep():
        checked = 0
        mismatches = []
        for lhs in RUNNER_SMALL_UNIVERSE:
            for rhs in RUNNER_SMALL_UNIVERSE:
                for op_symbol, op_fn in target_module.COMPARISON_OPERATORS.items():
                    checked += 1
                    actual = op_fn(lhs, rhs)
                    expected_oracle = runner_independent_oracle(lhs, op_symbol, rhs)
                    if not isinstance(actual, bool) or actual != expected_oracle:
                        mismatches.append((lhs, op_symbol, rhs, expected_oracle, actual))
        if mismatches:
            first = mismatches[0]
            raise AssertionError(
                f"Minimal mismatch ({first[0]} {first[1]} {first[2]}): "
                f"expected {first[3]!r}, got {first[4]!r}"
            )
        return checked

    expected_sweep_count = len(RUNNER_SMALL_UNIVERSE) ** 2 * 6
    results.append(evaluate_record(
        "small_universe_cartesian_sweep",
        "exhaustive_oracle_sweep",
        "Cross-check all 64 pairs x 6 operators in (-2, -1, 0, 3, 4, 5, 6, 8)",
        f"{len(RUNNER_SMALL_UNIVERSE)}x{len(RUNNER_SMALL_UNIVERSE)}x6 comparisons",
        expected_sweep_count,
        run_cartesian_sweep,
    ))

    def run_fresh_equivalent_inputs():
        run1 = (
            target_module.COMPARISON_OPERATORS["=="](int("5"), int("5")),
            target_module.COMPARISON_OPERATORS["!="](int("5"), int("3")),
            target_module.COMPARISON_OPERATORS[">"](int("5"), int("3")),
            target_module.COMPARISON_OPERATORS["=="](int("6"), int("5")),
            target_module.COMPARISON_OPERATORS["=="](int("1005"), 1000 + 5),
        )
        run2 = (
            target_module.COMPARISON_OPERATORS["=="](2 + 3, 1 + 4),
            target_module.COMPARISON_OPERATORS["!="](2 + 3, 1 + 2),
            target_module.COMPARISON_OPERATORS[">"](2 + 3, 1 + 2),
            target_module.COMPARISON_OPERATORS["=="](3 * 2, 2 + 3),
            target_module.COMPARISON_OPERATORS["=="](int("1005"), 1005),
        )
        return [list(run1), list(run2), run1 == run2]

    results.append(evaluate_record(
        "fresh_equivalent_inputs_repeatability",
        "repeatability",
        "Compare repeated evaluations using freshly constructed equivalent int operands",
        "int('5'), 2+3, int('1005') vs 1000+5",
        [[True, True, True, False, True], [True, True, True, False, True], True],
        run_fresh_equivalent_inputs,
    ))

    return results


def format_markdown_report(evidence):
    """Render a concise human-readable verification report."""
    tools = evidence["tool_versions"]
    pytest_res = evidence["pytest_run"]
    cases = evidence["contract_checks"]
    passed_cases = sum(1 for item in cases if item["passed"])

    lines = [
        f"# Verification Report: {evidence['task_id']}",
        "",
        f"- **Timestamp (UTC):** {evidence['timestamp_utc']}",
        f"- **Overall Verdict:** {'PASS' if evidence['overall_passed'] else 'FAIL'}",
        f"- **Target File:** `{evidence['baseline_contract']['target_file']}`",
        "",
        "## Tool Versions & Command",
        "",
        f"- **`python3`:** `{tools['python3_version']}` (`{tools['python3_executable']}`)",
        f"- **`pytest`:** `{tools['pytest_version_output']}`",
        f"- **`flake8` local binary:** `{tools['flake8_executable'] or 'not installed locally'}`",
        f"- **`pylint` local binary:** `{tools['pylint_executable'] or 'not installed locally'}`",
        f"- **Command Executed:** `{pytest_res['command']}`",
        f"- **Exit Code:** `{pytest_res['returncode']}`",
        f"- **Tests Executed:** `{pytest_res['test_count']}` "
        f"(failures={pytest_res['failures']}, errors={pytest_res['errors']}, "
        f"skipped={pytest_res['skipped']})",
        f"- **External I/O Mocking:** {pytest_res['external_io_mocking']}",
        "",
        "## Baseline Contract",
        "",
        f"- **Target Symbol:** `{evidence['baseline_contract']['target_symbol']}`",
        f"- **Public Inputs & Domain:** "
        f"{evidence['baseline_contract']['public_inputs_and_domain']}",
        f"- **Return Values:** {evidence['baseline_contract']['return_values']}",
        f"- **Observable Mutation:** {evidence['baseline_contract']['observable_mutation']}",
        f"- **External Dependencies / I/O:** "
        f"{evidence['baseline_contract']['external_dependencies_and_io']}",
        "",
        "## Independent Reference Oracle",
        "",
        "- **Method:** Integer difference trichotomy on `diff = lhs - rhs` using "
        "`is_zero = not bool(diff)` and `is_negative = str(diff).startswith('-')`, "
        "without invoking `test_comparison_operators` or Python comparison operators.",
        "- **Representative Anchor & Neighbor Calculation:**",
        "  - Anchor `5 > 3`: `diff = 5 - 3 = 2` (`is_zero=False`, `is_negative=False`, "
        "`is_positive=True`) -> `True`.",
        "  - Neighbor `6 == 5` (`number = 5 + 1`): `diff = 6 - 5 = 1` (`is_zero=False`) "
        "-> `False`.",
        "  - Neighbor `6 > 3`: `diff = 6 - 3 = 3` (`is_positive=True`) -> `True`.",
        "",
        "## Explicit Reference & Contract Checks",
        "",
        f"Passed `{passed_cases}/{len(cases)}` explicit checks.",
        "",
        "| ID | Category | Inputs | Expected | Actual | Result |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in cases:
        status = "PASS" if item["passed"] else f"FAIL ({item['error']})"
        lines.append(
            f"| `{item['id']}` | `{item['category']}` | `{item['inputs']}` | "
            f"`{item['expected_repr']}` (`{item['expected_type']}`) | "
            f"`{item['actual_repr']}` (`{item['actual_type']}`) | {status} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_evidence(work_dir, evidence):
    """Persist structured JSON and markdown evidence files into work/R30-T003/."""
    work_dir.mkdir(parents=True, exist_ok=True)
    json_path = work_dir / "evidence.json"
    md_path = work_dir / "report.md"
    json_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(format_markdown_report(evidence), encoding="utf-8")
    return json_path, md_path


def main():
    """Execute pytest and independent reference checks, save evidence, and return status."""
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]

    pytest_base_cmd = resolve_pytest_command()
    tool_versions = collect_tool_versions(pytest_base_cmd)
    pytest_run = run_scoped_pytest(pytest_base_cmd, repo_root)

    try:
        target_module = load_target_module(repo_root)
        contract_checks = run_explicit_checks(repo_root, target_module)
    except Exception as exc:  # pylint: disable=broad-except
        contract_checks = [{
            "id": "module_load_or_check",
            "category": "setup",
            "description": "Load target module and execute reference checks",
            "inputs": TARGET_TEST_RELPATH,
            "expected": "all checks pass",
            "expected_repr": "'all checks pass'",
            "expected_type": "str",
            "actual": None,
            "actual_repr": "<exception>",
            "actual_type": type(exc).__name__,
            "passed": False,
            "error": f"{type(exc).__name__}: {exc}",
        }]

    all_cases_passed = all(item["passed"] for item in contract_checks)
    overall_passed = pytest_run["passed"] and all_cases_passed

    evidence = {
        "task_id": TASK_ID,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "overall_passed": overall_passed,
        "tool_versions": tool_versions,
        "baseline_contract": BASELINE_CONTRACT,
        "pytest_run": pytest_run,
        "contract_checks": contract_checks,
    }
    json_path, md_path = write_evidence(work_dir, evidence)

    print(f"[{TASK_ID}] python3={tool_versions['python3_version']} | "
          f"{tool_versions['pytest_version_output']}")
    print(f"[{TASK_ID}] Command: {pytest_run['command']}")
    print(f"[{TASK_ID}] Pytest: returncode={pytest_run['returncode']}, "
          f"tests={pytest_run['test_count']}, failures={pytest_run['failures']}, "
          f"errors={pytest_run['errors']}")
    for item in contract_checks:
        tag = "PASS" if item["passed"] else "FAIL"
        print(f"  [{tag}] {item['category']} | {item['inputs']} -> "
              f"expected={item['expected_repr']} ({item['expected_type']}), "
              f"actual={item['actual_repr']} ({item['actual_type']})")
        if item["error"]:
            print(f"         error: {item['error']}")
    print(f"[{TASK_ID}] Evidence saved to {json_path} and {md_path}")

    if not overall_passed:
        print(f"[{TASK_ID}] VERIFICATION FAILED", file=sys.stderr)
        return 1
    print(f"[{TASK_ID}] VERIFICATION PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
