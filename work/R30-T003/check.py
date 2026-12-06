"""Automated verification runner for coursework task R30-T003.

Executes focused pytest tests on src/operators/test_comparison.py, imports only that
named module, runs independent reference-oracle comparisons and explicit table checks
with external I/O mocked, writes structured evidence to work/R30-T003/, and exits
non-zero if any check fails.

Handles environments where requirements.txt (py==1.5.4) plus `pip install -U pytest`
leaves legacy `py` shadowing pytest's bundled `py.py` shim under Python 3.12+.
"""

import ast
from datetime import datetime, timezone
import importlib.metadata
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

REQUIRED_ANCHOR_SNIPPETS = ("number == 5", "number != 3", "number > 3")

# Inline loader that activates pytest's bundled py.py shim when legacy py==1.5.4 shadows it.
PY_SHIM_RUNNER = (
    "import importlib.util, pathlib, sys, sysconfig; "
    "shim = pathlib.Path(sysconfig.get_paths()['purelib']) / 'py.py'; "
    "spec = importlib.util.spec_from_file_location('py', shim); "
    "mod = importlib.util.module_from_spec(spec); "
    "sys.modules['py'] = mod; "
    "spec.loader.exec_module(mod); "
    "import pytest; "
    "sys.exit(pytest.main(sys.argv[1:]))"
)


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


def resolve_target_python():
    """Return (target_python, pytest_bin, shebang_python) for invoking pytest."""
    if importlib.util.find_spec("pytest") is not None:
        return sys.executable, shutil.which("pytest"), None

    pytest_bin = shutil.which("pytest")
    if pytest_bin:
        candidate = Path(pytest_bin)
        shebang_python = None
        if candidate.is_file():
            first_line = candidate.read_text(encoding="utf-8", errors="replace").splitlines()[0]
            if first_line.startswith("#!"):
                shebang_python = first_line[2:].strip().split()[0]
        if shebang_python and Path(shebang_python).exists():
            return shebang_python, pytest_bin, shebang_python
        return pytest_bin, pytest_bin, None

    raise RuntimeError("Neither `python3 -m pytest` nor `pytest` on PATH is available.")


def extract_error_summary(text):
    """Extract the final concise non-empty error line from command output."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def probe_python_environment(target_python):
    """Inspect target Python version, pytest/py versions, and purelib/py.py shim presence."""
    if Path(target_python).resolve() == Path(sys.executable).resolve():
        import sysconfig
        purelib = Path(sysconfig.get_paths()["purelib"])
        versions = {}
        for pkg in ("pytest", "py"):
            try:
                versions[pkg] = importlib.metadata.version(pkg)
            except importlib.metadata.PackageNotFoundError:
                versions[pkg] = None
        return {
            "python_version": platform.python_version(),
            "pytest_pkg_version": versions["pytest"],
            "py_pkg_version": versions["py"],
            "bundled_py_shim_exists": (purelib / "py.py").is_file(),
        }

    probe_script = (
        "import importlib.metadata as m, json, pathlib, platform, sysconfig\n"
        "purelib = pathlib.Path(sysconfig.get_paths()['purelib'])\n"
        "info = {'python_version': platform.python_version(), "
        "'bundled_py_shim_exists': (purelib / 'py.py').is_file()}\n"
        "for k, pkg in (('pytest_pkg_version', 'pytest'), ('py_pkg_version', 'py')):\n"
        "    try:\n"
        "        info[k] = m.version(pkg)\n"
        "    except m.PackageNotFoundError:\n"
        "        info[k] = None\n"
        "print(json.dumps(info))\n"
    )
    proc = subprocess.run(
        [target_python, "-c", probe_script],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        try:
            return json.loads(proc.stdout.strip())
        except json.JSONDecodeError:
            pass
    return {
        "python_version": None,
        "pytest_pkg_version": None,
        "py_pkg_version": None,
        "bundled_py_shim_exists": False,
    }


def is_legacy_py_import_crash(output_text):
    """Return True if output indicates legacy py (apipkg) crashed pytest import."""
    return (
        "AttributeError: __spec__" in output_text
        and ("apipkg" in output_text or "py/_vendored_packages" in output_text)
    )


def select_pytest_invocation(target_python, env_probe):
    """Choose a direct or shim-assisted pytest argv prefix and record startup diagnostics."""
    direct_cmd = [target_python, "-m", "pytest"]
    direct_ver = subprocess.run(
        direct_cmd + ["--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    direct_output = (direct_ver.stdout or direct_ver.stderr).strip()
    if direct_ver.returncode == 0:
        return {
            "cmd_prefix": direct_cmd,
            "mode": "direct",
            "version_output": direct_output,
            "startup_error": None,
            "environment_note": (
                "pytest imported cleanly without legacy py package conflicts."
            ),
        }

    legacy_crash = is_legacy_py_import_crash(direct_ver.stdout + "\n" + direct_ver.stderr)
    if legacy_crash and env_probe["bundled_py_shim_exists"]:
        shim_cmd = [target_python, "-c", PY_SHIM_RUNNER]
        shim_ver = subprocess.run(
            shim_cmd + ["--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        shim_output = (shim_ver.stdout or shim_ver.stderr).strip()
        if shim_ver.returncode == 0:
            return {
                "cmd_prefix": shim_cmd,
                "mode": "bundled_py_shim_fallback",
                "version_output": shim_output or f"pytest {env_probe['pytest_pkg_version']}",
                "startup_error": None,
                "environment_note": (
                    f"Direct `python -m pytest` crashed with "
                    f"`{extract_error_summary(direct_output)}` "
                    f"because legacy `py=={env_probe['py_pkg_version']}` (from requirements.txt) "
                    "shadowed pytest's `py.py` shim. Reproducibly bypassed by pre-loading "
                    "pytest's bundled `purelib/py.py` shim; `pip uninstall -y py` also restores "
                    "direct CLI `pytest`."
                ),
            }

    remediation = (
        "requirements.txt pins pytest==3.7.2 and py==1.5.4 for Python 3.6. On Python 3.12+, "
        "run `pip install -U pytest` (and optionally `pip uninstall -y py` for direct CLI runs)."
    )
    summary = extract_error_summary(direct_output) or f"exit code {direct_ver.returncode}"
    return {
        "cmd_prefix": direct_cmd,
        "mode": "failed",
        "version_output": f"<import/startup failed: {summary}>",
        "startup_error": f"{direct_output}\n\nRemediation: {remediation}".strip(),
        "environment_note": remediation,
    }


def collect_tool_versions(target_python, pytest_bin, env_probe, invocation):
    """Collect runner Python, target pytest Python, and dependency metadata."""
    runner_resolved = Path(sys.executable).resolve()
    target_resolved = Path(target_python).resolve() if Path(target_python).exists() else None
    same_python = target_resolved is not None and runner_resolved == target_resolved
    return {
        "python3_version": platform.python_version(),
        "python3_executable": sys.executable,
        "pytest_python_version": env_probe["python_version"],
        "pytest_python_executable": target_python,
        "same_python_interpreter": same_python,
        "pytest_bin_on_path": pytest_bin,
        "pytest_pkg_version": env_probe["pytest_pkg_version"],
        "py_pkg_version": env_probe["py_pkg_version"],
        "bundled_py_shim_exists": env_probe["bundled_py_shim_exists"],
        "pytest_execution_mode": invocation["mode"],
        "pytest_version_output": invocation["version_output"],
        "environment_note": invocation["environment_note"],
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


def run_scoped_pytest(invocation, repo_root):
    """Run pytest targeting only src/operators/test_comparison.py."""
    if invocation["mode"] == "failed":
        return {
            "command": shlex.join(
                invocation["cmd_prefix"] + ["-v", "-p", "no:cacheprovider", TARGET_TEST_RELPATH]
            ),
            "command_argv": invocation["cmd_prefix"] + [
                "-v", "-p", "no:cacheprovider", TARGET_TEST_RELPATH
            ],
            "cwd": str(repo_root),
            "execution_mode": invocation["mode"],
            "external_io_mocking": (
                "In-process checks patch builtins.open, builtins.input, and builtins.print "
                "to raise AssertionError on any unexpected external I/O call."
            ),
            "returncode": 1,
            "test_count": 0,
            "nonzero_test_count": False,
            "target_test_executed": False,
            "failures": 0,
            "errors": 1,
            "skipped": 0,
            "cases": [],
            "passed": False,
            "stdout": "",
            "stderr": invocation["startup_error"],
        }

    with tempfile.TemporaryDirectory() as tmpdir:
        junit_path = Path(tmpdir) / "junit.xml"
        pytest_args = [
            "-v",
            "-p",
            "no:cacheprovider",
            f"--junitxml={junit_path}",
            TARGET_TEST_RELPATH,
        ]
        cmd = invocation["cmd_prefix"] + pytest_args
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
    if invocation["mode"] == "bundled_py_shim_fallback":
        display_cmd = shlex.join(
            [invocation["cmd_prefix"][0], "-c", "<bundled purelib/py.py shim>"] + pytest_args
        )
    else:
        display_cmd = shlex.join(cmd)
    return {
        "command": display_cmd,
        "command_argv": cmd,
        "cwd": str(repo_root),
        "execution_mode": invocation["mode"],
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
    """Execute explicit source-anchor, reviewed-table, oracle, and repeatability checks."""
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
        before_ops = tuple(target_module.COMPARISON_OPERATORS.keys())
        first_ret = target_module.test_comparison_operators()
        second_ret = target_module.test_comparison_operators()
        after_cases = target_module.REVIEWED_COMPARISON_CASES
        after_ops = tuple(target_module.COMPARISON_OPERATORS.keys())
        unchanged = (before_cases == after_cases) and (before_ops == after_ops)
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

        def eval_case(left=lhs, op=op_symbol, right=rhs, exp=expected):
            actual_op = target_module.COMPARISON_OPERATORS[op](left, right)
            actual_mod_oracle = target_module.independent_comparison_oracle(left, op, right)
            if actual_mod_oracle != exp:
                raise AssertionError(
                    f"Module oracle mismatch for ({left} {op} {right}): "
                    f"expected={exp!r}, mod_oracle={actual_mod_oracle!r}"
                )
            return actual_op

        results.append(evaluate_record(
            case_id,
            category,
            f"Compare operator and independent oracle on ({lhs} {op_symbol} {rhs})",
            f"{lhs} {op_symbol} {rhs}",
            expected,
            eval_case,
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
        f"- **Runner `python3`:** `{tools['python3_version']}` (`{tools['python3_executable']}`)",
        f"- **Pytest Python:** `{tools['pytest_python_version']}` "
        f"(`{tools['pytest_python_executable']}`, "
        f"same_interpreter={tools['same_python_interpreter']})",
        f"- **`pytest`:** `{tools['pytest_version_output']}` "
        f"(pkg={tools['pytest_pkg_version']}, py_pkg={tools['py_pkg_version']}, "
        f"mode=`{tools['pytest_execution_mode']}`)",
        f"- **`flake8` local binary:** `{tools['flake8_executable'] or 'not installed locally'}`",
        f"- **`pylint` local binary:** `{tools['pylint_executable'] or 'not installed locally'}`",
        f"- **Command Executed:** `{pytest_res['command']}`",
        f"- **Exit Code:** `{pytest_res['returncode']}`",
        f"- **Tests Executed:** `{pytest_res['test_count']}` "
        f"(failures={pytest_res['failures']}, errors={pytest_res['errors']}, "
        f"skipped={pytest_res['skipped']})",
        f"- **External I/O Mocking:** {pytest_res['external_io_mocking']}",
        "",
        "## Environment Reproducibility",
        "",
        f"- **Status:** {tools['environment_note']}",
        "- **Clean Python 3.14 Venv Setup:** `requirements.txt` pins `pytest==3.7.2` and "
        "`py==1.5.4` (for Python 3.6). Running `pip install -r requirements.txt` followed by "
        "`pip install -U pytest` leaves `py==1.5.4` installed, which shadows `pytest`'s "
        "`py.py` shim and causes `AttributeError: __spec__` in `apipkg` (even with "
        "`-p no:cacheprovider`). `check.py` automatically detects this and falls back to "
        "`pytest`'s bundled `purelib/py.py` shim; `pip uninstall -y py` also restores direct "
        "CLI `pytest`.",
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
        "cross-checked against the 36-case reviewed explicit expected-result table.",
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

    target_python, pytest_bin, _ = resolve_target_python()
    env_probe = probe_python_environment(target_python)
    invocation = select_pytest_invocation(target_python, env_probe)
    tool_versions = collect_tool_versions(target_python, pytest_bin, env_probe, invocation)
    pytest_run = run_scoped_pytest(invocation, repo_root)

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

    print(
        f"[{TASK_ID}] runner_python={tool_versions['python3_version']} | "
        f"pytest_python={tool_versions['pytest_python_version']} | "
        f"{tool_versions['pytest_version_output']} (mode={tool_versions['pytest_execution_mode']})"
    )
    print(f"[{TASK_ID}] Command: {pytest_run['command']}")
    print(f"[{TASK_ID}] Pytest: returncode={pytest_run['returncode']}, "
          f"tests={pytest_run['test_count']}, failures={pytest_run['failures']}, "
          f"errors={pytest_run['errors']}")
    if invocation["startup_error"]:
        print(f"[{TASK_ID}] Pytest startup error:\n{invocation['startup_error']}", file=sys.stderr)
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
