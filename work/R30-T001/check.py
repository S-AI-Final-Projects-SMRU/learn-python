"""Automated verification runner for coursework task R30-T001.

Executes the scoped pytest suite for src/functions/test_function_default_arguments.py,
verifies explicit expected-vs-actual contract cases, writes structured evidence to
work/R30-T001/, and exits non-zero if any check or pytest assertion fails.
"""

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
import xml.etree.ElementTree as ET


TASK_ID = "R30-T001"
TARGET_TEST_RELPATH = "src/functions/test_function_default_arguments.py"

BASELINE_CONTRACT = {
    "target_file": TARGET_TEST_RELPATH,
    "target_symbol": "power_of(number, power=2)",
    "test_symbol": "test_default_function_arguments",
    "public_inputs_and_defaults": (
        "Required positional-or-keyword `number`; optional positional-or-keyword `power` "
        "with immutable integer default `2`."
    ),
    "return_values": (
        "Returns `number ** power` (`int` for integer base and non-negative integer exponent; "
        "`float` for float operands or negative integer exponent; `0 ** 0 == 1`)."
    ),
    "observable_mutation": (
        "None. `power_of` is pure, uses an immutable default `(2,)`, performs no in-place "
        "argument mutation, and maintains no module or call-to-call state."
    ),
    "external_dependencies_and_io": (
        "None. Uses only Python's built-in `**` exponentiation operator and `assert` statements; "
        "no external libraries, file I/O, network access, or environment reads."
    ),
}


def resolve_pytest_command():
    """Return the argv prefix needed to invoke pytest."""
    if importlib.util.find_spec("pytest") is not None:
        return [sys.executable, "-m", "pytest"]
    pytest_bin = shutil.which("pytest")
    if pytest_bin:
        return [pytest_bin]
    raise RuntimeError("Neither `python3 -m pytest` nor `pytest` on PATH is available.")


def collect_tool_versions(pytest_base_cmd):
    """Collect python3 and pytest version metadata."""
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
    }


def parse_junit_summary(junit_path):
    """Parse test counts and individual test case records from pytest JUnit XML."""
    if not junit_path.exists():
        return {
            "tests": 0,
            "failures": 0,
            "errors": 0,
            "skipped": 0,
            "cases": [],
        }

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
    """Run pytest targeting only src/functions/test_function_default_arguments.py."""
    with tempfile.TemporaryDirectory() as tmpdir:
        junit_path = Path(tmpdir) / "junit.xml"
        cmd = pytest_base_cmd + [
            "-v",
            f"--junitxml={junit_path}",
            TARGET_TEST_RELPATH,
        ]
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
        case["name"] == "test_default_function_arguments" and case["status"] == "passed"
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
        "external_io_mocking": "Not applicable (target module performs no external I/O).",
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
    """Load the target test module without modifying global sys.path."""
    target_path = repo_root / TARGET_TEST_RELPATH
    spec = importlib.util.spec_from_file_location("target_default_args_module", target_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module from {target_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def exact_value_and_type_match(actual, expected):
    """Compare values and exact types (preventing bool/int or float/int conflation)."""
    return (
        actual == expected
        and isinstance(actual, type(expected))
        and (isinstance(actual, bool) is isinstance(expected, bool))
    )


def evaluate_case(case_id, category, description, inputs_repr, expected, fn):
    """Evaluate one contract check and capture expected vs. actual metadata."""
    try:
        actual = fn()
        matched = exact_value_and_type_match(actual, expected)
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


def run_explicit_contract_checks(power_of):
    """Execute explicit input/expected/actual checks across all required categories."""
    value_specs = [
        ("anchor_default", "source_anchor", "Omitted default power=2", "power_of(3)",
         9, lambda: power_of(3)),
        ("anchor_explicit_default", "source_anchor", "Explicit default power=2", "power_of(3, 2)",
         9, lambda: power_of(3, 2)),
        ("anchor_explicit_override", "source_anchor", "Explicit override power=3", "power_of(3, 3)",
         27, lambda: power_of(3, 3)),
        ("neighbor_base", "derived_neighbor", "Derived neighbor base=4 default", "power_of(4)",
         16, lambda: power_of(4)),
        ("neighbor_exponent", "derived_neighbor", "Derived neighbor power=4", "power_of(3, 4)",
         81, lambda: power_of(3, 4)),
        ("ordinary_default", "ordinary", "Ordinary base with default", "power_of(5)",
         25, lambda: power_of(5)),
        ("ordinary_positional", "ordinary", "Ordinary positional override", "power_of(2, 5)",
         32, lambda: power_of(2, 5)),
        ("ordinary_keyword", "ordinary", "Ordinary keyword arguments",
         "power_of(number=5, power=3)", 125, lambda: power_of(number=5, power=3)),
        ("smallest_zero_default", "smallest_supported", "Zero base with default", "power_of(0)",
         0, lambda: power_of(0)),
        ("smallest_zero_zero", "smallest_supported", "Zero base and zero power", "power_of(0, 0)",
         1, lambda: power_of(0, 0)),
        ("smallest_one_zero", "smallest_supported", "Unit base and zero power", "power_of(1, 0)",
         1, lambda: power_of(1, 0)),
        ("smallest_zero_one", "smallest_supported", "Zero base and unit power", "power_of(0, 1)",
         0, lambda: power_of(0, 1)),
        ("boundary_repeated_2_2", "repeated_value_boundary", "Repeated operands (2, 2)",
         "power_of(2, 2)", 4, lambda: power_of(2, 2)),
        ("boundary_default_2", "repeated_value_boundary", "Default equivalence for base=2",
         "power_of(2)", 4, lambda: power_of(2)),
        ("boundary_repeated_1_1", "repeated_value_boundary", "Repeated identity operands (1, 1)",
         "power_of(1, 1)", 1, lambda: power_of(1, 1)),
        ("boundary_negative_even", "repeated_value_boundary", "Negative base with even default",
         "power_of(-2)", 4, lambda: power_of(-2)),
        ("boundary_negative_odd", "repeated_value_boundary", "Negative base with odd exponent",
         "power_of(-2, 3)", -8, lambda: power_of(-2, 3)),
    ]

    results = [evaluate_case(*spec) for spec in value_specs]

    def mutation_probe():
        initial_defaults = power_of.__defaults__
        base = 3
        exponent = 4
        first_default = power_of(base)
        overridden = power_of(base, exponent)
        second_default = power_of(base)
        final_defaults = power_of.__defaults__
        return [
            list(initial_defaults) if initial_defaults is not None else None,
            first_default,
            overridden,
            second_default,
            base,
            exponent,
            list(final_defaults) if final_defaults is not None else None,
        ]

    results.append(
        evaluate_case(
            "mutation_isolation",
            "mutation_check",
            "Verify immutable default, caller bindings, and interleaved repeated calls",
            "defaults -> power_of(3), power_of(3,4), power_of(3) -> bindings & defaults",
            [[2], 9, 81, 9, 3, 4, [2]],
            mutation_probe,
        )
    )
    return results


def format_markdown_report(evidence):
    """Build a concise markdown report from structured evidence."""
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
        f"- **Command Executed:** `{pytest_res['command']}`",
        f"- **Exit Code:** `{pytest_res['returncode']}`",
        f"- **Tests Executed:** `{pytest_res['test_count']}` "
        f"(failures={pytest_res['failures']}, errors={pytest_res['errors']}, "
        f"skipped={pytest_res['skipped']})",
        f"- **External I/O Mocking:** {pytest_res['external_io_mocking']}",
        "",
        "## Baseline Contract",
        "",
        f"- **Public Inputs & Defaults:** "
        f"{evidence['baseline_contract']['public_inputs_and_defaults']}",
        f"- **Return Values:** {evidence['baseline_contract']['return_values']}",
        f"- **Observable Mutation:** {evidence['baseline_contract']['observable_mutation']}",
        f"- **External Dependencies / I/O:** "
        f"{evidence['baseline_contract']['external_dependencies_and_io']}",
        "",
        "## Explicit Contract Checks",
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
    """Persist structured JSON and markdown evidence files into work/R30-T001/."""
    work_dir.mkdir(parents=True, exist_ok=True)
    json_path = work_dir / "evidence.json"
    md_path = work_dir / "report.md"
    json_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(format_markdown_report(evidence), encoding="utf-8")
    return json_path, md_path


def main():
    """Execute pytest and explicit contract checks, save evidence, and return status code."""
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]

    pytest_base_cmd = resolve_pytest_command()
    tool_versions = collect_tool_versions(pytest_base_cmd)
    pytest_run = run_scoped_pytest(pytest_base_cmd, repo_root)

    try:
        target_module = load_target_module(repo_root)
        contract_checks = run_explicit_contract_checks(target_module.power_of)
    except Exception as exc:  # pylint: disable=broad-except
        contract_checks = [{
            "id": "module_load",
            "category": "setup",
            "description": "Load target module and power_of symbol",
            "inputs": TARGET_TEST_RELPATH,
            "expected": "loadable power_of callable",
            "expected_repr": "'loadable power_of callable'",
            "expected_type": "callable",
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
