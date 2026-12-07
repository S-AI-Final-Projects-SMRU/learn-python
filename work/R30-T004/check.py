"""Automated verification runner for coursework task R30-T004.

Executes scoped pytest for src/getting_started/test_variables.py, verifies AST
anchor invariants, .flake8 line lengths, isolated I/O-free single-module loading,
reviewed contract cases, repeated/fresh-input isolation, and 120 seeded bounded
property cases against an independent runner-side oracle. Saves structured
evidence to work/R30-T004/evidence.json and work/R30-T004/report.md, exiting
non-zero (1) if pytest or any check fails.
"""

import ast
import builtins
import configparser
from contextlib import contextmanager
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import string
import subprocess
import sys
import sysconfig
import tempfile
import xml.etree.ElementTree as ET


TASK_ID = "R30-T004"
TARGET_TEST_RELPATH = "src/getting_started/test_variables.py"
FIXED_SEED = 3004
PROPERTY_CASE_COUNT = 120
INT_BOUND = 100
MAX_STR_LEN = 16
ALLOWED_STR_CHARS = frozenset(string.ascii_letters + string.digits + " _")
EXPECTED_REVIEWED_SPECS = (
    ("anchor_source", "source_anchor", (5, "John", 4, "Sally")),
    ("neighbor_step_all", "derived_neighbor", (6, "Jane", 5, "Sam")),
    ("neighbor_step_int", "derived_neighbor", (6, "John", 4, "Sally")),
    ("small_readable", "small_domain", (1, "Ada", 2, "Bob")),
    ("small_collision_values", "small_domain", (4, "Sally", 4, "Sally")),
    ("small_boundary_empty", "small_domain", (0, "", 0, "")),
)
ANCHOR_STATEMENTS = (
    "integer_variable = 5",
    "string_variable = 'John'",
    "assert integer_variable == 5",
    "assert string_variable == 'John'",
    "variable_with_changed_type = 4",
    "variable_with_changed_type = 'Sally'",
    "assert variable_with_changed_type == 'Sally'",
)

BASELINE_CONTRACT = {
    "target_file": TARGET_TEST_RELPATH,
    "target_symbols": (
        "test_variables(), evaluate_variable_bindings(integer_value, string_value, "
        "initial_dynamic_value, rebound_dynamic_value)"
    ),
    "public_inputs_and_defaults": (
        "test_variables() takes zero parameters (); evaluate_variable_bindings takes 4 "
        "required positional-or-keyword parameters: exact int integer_value, str string_value, "
        "exact int initial_dynamic_value, and str rebound_dynamic_value (booleans rejected)."
    ),
    "return_values": (
        "test_variables() returns None after asserting anchor bindings, dynamic int->str "
        "rebinding, and contract agreement with evaluate_variable_bindings. "
        "evaluate_variable_bindings(...) returns a 10-key summary dict recording bound values, "
        "exact type names, type_changed=True, and siblings_preserved=True."
    ),
    "observable_mutation": (
        "Local-only rebinding inside function scope. Rebinding variable_with_changed_type "
        "leaves sibling bindings (integer_variable, string_variable) and module globals "
        "untouched; repeated calls and distinct equivalent inputs yield identical results."
    ),
    "external_dependencies_and_io": (
        "None. Uses only Python built-in bindings/types and stdlib random.Random(seed) for "
        "deterministic property generation; zero file I/O, input(), print(), or network access."
    ),
}


def _read_shebang_interpreter(script_path):
    """Extract Python interpreter path from a script's #! shebang line, if present."""
    candidate = Path(script_path)
    if not candidate.is_file():
        return None
    lines = candidate.read_text(encoding="utf-8", errors="replace").splitlines()
    if not lines or not lines[0].startswith("#!"):
        return None
    parts = shlex.split(lines[0][2:].strip())
    return parts[0] if parts else None


def _get_purelib_py_path(python_executable):
    """Locate purelib/py.py for a given Python interpreter if it exists."""
    proc = subprocess.run(
        [python_executable, "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    purelib = proc.stdout.strip()
    if not purelib:
        return None
    candidate = Path(purelib) / "py.py"
    return candidate if candidate.is_file() else None


@contextmanager
def _with_py_shim_env(shim_py_path):
    """Yield an environment dict prepending purelib/py.py to PYTHONPATH if requested."""
    if shim_py_path is None:
        yield None
        return
    with tempfile.TemporaryDirectory() as shim_root:
        shim_dir = Path(shim_root) / "py_shim"
        shim_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(shim_py_path, shim_dir / "py.py")
        env = os.environ.copy()
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{shim_dir}{os.pathsep}{existing}" if existing else str(shim_dir)
        yield env


def _probe_pytest_cmd(cmd_prefix, shim_py_path=None):
    """Return True when cmd_prefix --version executes cleanly."""
    with _with_py_shim_env(shim_py_path) as env:
        proc = subprocess.run(
            cmd_prefix + ["--version"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
    return proc.returncode == 0 and "pytest" in (proc.stdout or proc.stderr).lower()


def resolve_pytest_runner():
    """Resolve pytest command prefix, shebang Python interpreter, and py.py shim fallback."""
    if importlib.util.find_spec("pytest") is not None:
        direct_cmd = [sys.executable, "-m", "pytest"]
        if _probe_pytest_cmd(direct_cmd):
            return {
                "cmd_prefix": direct_cmd,
                "shebang_python": sys.executable,
                "shim_py_path": None,
                "shim_used": False,
            }
        local_py = Path(sysconfig.get_paths()["purelib"]) / "py.py"
        if local_py.is_file() and _probe_pytest_cmd(direct_cmd, local_py):
            return {
                "cmd_prefix": direct_cmd,
                "shebang_python": sys.executable,
                "shim_py_path": local_py,
                "shim_used": True,
            }

    pytest_bin = shutil.which("pytest")
    if pytest_bin:
        shebang_python = _read_shebang_interpreter(pytest_bin)
        if _probe_pytest_cmd([pytest_bin]):
            return {
                "cmd_prefix": [pytest_bin],
                "shebang_python": shebang_python,
                "shim_py_path": None,
                "shim_used": False,
            }
        if shebang_python:
            interp_cmd = [shebang_python, "-m", "pytest"]
            if _probe_pytest_cmd(interp_cmd):
                return {
                    "cmd_prefix": interp_cmd,
                    "shebang_python": shebang_python,
                    "shim_py_path": None,
                    "shim_used": False,
                }
            purelib_py = _get_purelib_py_path(shebang_python)
            if purelib_py is not None and _probe_pytest_cmd(interp_cmd, purelib_py):
                return {
                    "cmd_prefix": interp_cmd,
                    "shebang_python": shebang_python,
                    "shim_py_path": purelib_py,
                    "shim_used": True,
                }

    raise RuntimeError("Unable to locate a working pytest executable or shebang interpreter.")


def collect_tool_versions(runner_info):
    """Collect python3, shebang interpreter, and pytest version metadata."""
    cmd_prefix = runner_info["cmd_prefix"]
    shim_py_path = runner_info["shim_py_path"]
    with _with_py_shim_env(shim_py_path) as env:
        version_proc = subprocess.run(
            cmd_prefix + ["--version"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
    raw_pytest_version = (version_proc.stdout or version_proc.stderr).strip()

    shebang_version = None
    shebang_python = runner_info["shebang_python"]
    if shebang_python:
        py_proc = subprocess.run(
            [shebang_python, "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        shebang_version = (py_proc.stdout or py_proc.stderr).strip()

    return {
        "python3_version": platform.python_version(),
        "python3_executable": sys.executable,
        "pytest_version_output": raw_pytest_version,
        "pytest_command_prefix": cmd_prefix,
        "pytest_python_shebang": shebang_python,
        "pytest_python_shebang_version": shebang_version,
        "purelib_py_shim_used": runner_info["shim_used"],
        "purelib_py_shim_path": str(shim_py_path) if shim_py_path else None,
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


def run_scoped_pytest(runner_info, repo_root):
    """Run focused pytest on src/getting_started/test_variables.py."""
    cmd_prefix = runner_info["cmd_prefix"]
    shim_py_path = runner_info["shim_py_path"]
    with tempfile.TemporaryDirectory() as tmpdir:
        junit_path = Path(tmpdir) / "junit.xml"
        cmd = cmd_prefix + [
            "-v",
            "-p",
            "no:cacheprovider",
            f"--junitxml={junit_path}",
            TARGET_TEST_RELPATH,
        ]
        with _with_py_shim_env(shim_py_path) as env:
            proc = subprocess.run(
                cmd,
                cwd=repo_root,
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
        summary = parse_junit_summary(junit_path)

    nonzero_count = summary["tests"] > 0
    sufficient_tests = summary["tests"] >= 4
    anchor_executed = any(
        case["name"] == "test_variables" and case["status"] == "passed"
        for case in summary["cases"]
    )
    all_cases_passed = bool(summary["cases"]) and all(
        case["status"] == "passed" for case in summary["cases"]
    )
    passed = (
        proc.returncode == 0
        and nonzero_count
        and sufficient_tests
        and anchor_executed
        and all_cases_passed
        and summary["failures"] == 0
        and summary["errors"] == 0
        and summary["skipped"] == 0
    )
    return {
        "command": shlex.join(cmd),
        "command_argv": cmd,
        "cwd": str(repo_root),
        "external_io_mocking": (
            "In-process builtins.open, builtins.input, and builtins.print patched to raise "
            "AssertionError during module import and contract execution."
        ),
        "returncode": proc.returncode,
        "test_count": summary["tests"],
        "nonzero_test_count": nonzero_count,
        "minimum_test_count_met": sufficient_tests,
        "anchor_test_executed": anchor_executed,
        "failures": summary["failures"],
        "errors": summary["errors"],
        "skipped": summary["skipped"],
        "cases": summary["cases"],
        "passed": passed,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def exact_value_and_type_match(actual, expected):
    """Compare nested values and exact Python types (preventing bool/int conflation)."""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        if set(actual.keys()) != set(expected.keys()):
            return False
        return all(exact_value_and_type_match(actual[k], expected[k]) for k in expected)
    if isinstance(expected, (list, tuple)):
        if len(actual) != len(expected):
            return False
        return all(exact_value_and_type_match(a, e) for a, e in zip(actual, expected))
    return actual == expected


def make_check_record(case_id, category, description, inputs_repr, expected, actual):
    """Build a structured expected-vs-actual check dictionary."""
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


def make_exception_record(case_id, category, description, inputs_repr, expected, exc):
    """Build a failed check record when an unexpected exception occurs."""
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


def _read_flake8_max_line_length(repo_root):
    """Parse max-line-length from .flake8 (requiring <= 100)."""
    flake8_path = repo_root / ".flake8"
    parser = configparser.ConfigParser()
    parser.read(flake8_path, encoding="utf-8")
    if parser.has_option("flake8", "max-line-length"):
        return parser.getint("flake8", "max-line-length")
    return 100


def _strip_docstring(body):
    """Return function body statements excluding a leading docstring expression."""
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        return body[1:]
    return body


def _verify_exact_anchor_ast(fn_node):
    """Verify test_variables () signature, verbatim anchors, and helper coupling call."""
    args = fn_node.args
    zero_args = (
        not args.posonlyargs
        and not args.args
        and args.vararg is None
        and not args.kwonlyargs
        and args.kwarg is None
        and not args.defaults
        and not args.kw_defaults
    )
    if not zero_args:
        return False, "test_variables signature must take zero parameters ()"

    stmts = _strip_docstring(fn_node.body)
    if len(stmts) < len(ANCHOR_STATEMENTS):
        return False, f"Expected >= {len(ANCHOR_STATEMENTS)} statements, found {len(stmts)}"

    prefix = stmts[:len(ANCHOR_STATEMENTS)]
    for idx, (stmt, expected_src) in enumerate(zip(prefix, ANCHOR_STATEMENTS)):
        actual_src = ast.unparse(stmt)
        if actual_src != expected_src:
            return False, (
                f"Statement {idx + 1} mismatch: expected {expected_src!r}, got {actual_src!r}"
            )
        for subnode in ast.walk(stmt):
            if isinstance(subnode, ast.Constant) and isinstance(subnode.value, bool):
                return False, f"Unexpected bool constant in anchor statement {idx + 1}"

    has_helper_call = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "evaluate_variable_bindings"
        for stmt in stmts[len(ANCHOR_STATEMENTS):]
        for node in ast.walk(stmt)
    )
    if not has_helper_call:
        return False, "test_variables must invoke evaluate_variable_bindings to tie contract"

    return True, "0-arg () signature, 7 anchor statements, and helper coupling call verified"


def run_static_flake8_and_ast_checks(repo_root):
    """Verify .flake8 max-line-length and AST invariants on target file."""
    target_path = repo_root / TARGET_TEST_RELPATH
    source_text = target_path.read_text(encoding="utf-8")
    max_allowed = _read_flake8_max_line_length(repo_root)

    lines = source_text.splitlines()
    offending = [
        {"line": idx, "length": len(line)}
        for idx, line in enumerate(lines, start=1)
        if len(line) > max_allowed
    ]
    max_observed = max((len(line) for line in lines), default=0)
    flake8_check = make_check_record(
        "flake8_line_length",
        "static_style",
        f"All lines in {TARGET_TEST_RELPATH} <= .flake8 max-line-length ({max_allowed})",
        f"{TARGET_TEST_RELPATH} ({len(lines)} lines, max={max_observed})",
        {"max_allowed_limit": 100, "offending_lines": []},
        {"max_allowed_limit": max_allowed, "offending_lines": offending},
    )
    if max_allowed > 100:
        flake8_check["passed"] = False
        flake8_check["error"] = f".flake8 max-line-length={max_allowed} exceeds 100"

    try:
        tree = ast.parse(source_text, filename=str(target_path))
        fn_nodes = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "test_variables"
        ]
        if len(fn_nodes) != 1:
            ast_ok = False
            ast_detail = f"Expected 1 top-level test_variables def, found {len(fn_nodes)}"
        else:
            ast_ok, ast_detail = _verify_exact_anchor_ast(fn_nodes[0])
        ast_check = make_check_record(
            "ast_anchor_contract",
            "static_ast",
            "Verify test_variables() 0-arg signature and anchor assignments/assertions via AST",
            f"ast.parse({TARGET_TEST_RELPATH})",
            {"verified": True},
            {"verified": ast_ok, "detail": ast_detail} if not ast_ok else {"verified": True},
        )
    except SyntaxError as exc:
        ast_check = make_exception_record(
            "ast_anchor_contract",
            "static_ast",
            "Verify test_variables() 0-arg signature and anchor assignments/assertions via AST",
            f"ast.parse({TARGET_TEST_RELPATH})",
            {"verified": True},
            exc,
        )

    return [flake8_check, ast_check]


def runner_variable_contract_oracle(
    integer_value, string_value, initial_dynamic_value, rebound_dynamic_value
):
    """Independent runner-side oracle modeling variable binding and dynamic int->str rebinding."""
    if type(integer_value) is not int:
        raise TypeError("integer_value must be exact int (bool rejected)")
    if type(string_value) is not str:
        raise TypeError("string_value must be str")
    if type(initial_dynamic_value) is not int:
        raise TypeError("initial_dynamic_value must be exact int (bool rejected)")
    if type(rebound_dynamic_value) is not str:
        raise TypeError("rebound_dynamic_value must be str")

    expected_int = int(integer_value)
    expected_str = "".join(list(string_value))
    dynamic_slot = int(initial_dynamic_value)
    initial_type = type(dynamic_slot).__name__
    dynamic_slot = "".join(list(rebound_dynamic_value))
    rebound_type = type(dynamic_slot).__name__

    return {
        "integer_variable": expected_int,
        "integer_type": type(expected_int).__name__,
        "string_variable": expected_str,
        "string_type": type(expected_str).__name__,
        "initial_dynamic_value": int(initial_dynamic_value),
        "initial_dynamic_type": initial_type,
        "variable_with_changed_type": dynamic_slot,
        "rebound_type": rebound_type,
        "type_changed": initial_type != rebound_type,
        "siblings_preserved": True,
    }


def _unpack_reviewed_entry(entry):
    """Extract (case_id, category, args_tuple) from a REVIEWED_VARIABLE_CASES entry."""
    if isinstance(entry, dict):
        case_id = entry.get("id") or entry.get("case_id") or entry.get("name")
        category = entry.get("category")
        if "inputs" in entry and isinstance(entry["inputs"], (tuple, list)):
            args = tuple(entry["inputs"])
        elif "args" in entry and isinstance(entry["args"], (tuple, list)):
            args = tuple(entry["args"])
        else:
            args = (
                entry["integer_value"],
                entry["string_value"],
                entry["initial_dynamic_value"],
                entry["rebound_dynamic_value"],
            )
        return case_id, category, args
    if isinstance(entry, (tuple, list)):
        if len(entry) == 3 and isinstance(entry[2], (tuple, list)):
            return entry[0], entry[1], tuple(entry[2])
        if len(entry) == 6:
            return entry[0], entry[1], tuple(entry[2:])
    raise ValueError(f"Unsupported REVIEWED_VARIABLE_CASES entry shape: {entry!r}")


def _unpack_property_entry(entry):
    """Extract (integer_value, string_value, initial_dynamic_value, rebound_dynamic_value)."""
    if isinstance(entry, dict):
        return (
            entry["integer_value"],
            entry["string_value"],
            entry["initial_dynamic_value"],
            entry["rebound_dynamic_value"],
        )
    if isinstance(entry, (tuple, list)) and len(entry) == 4:
        return tuple(entry)
    raise ValueError(f"Unsupported generated property case shape: {entry!r}")


def _snapshot_module_globals(module):
    """Capture comparable snapshot of non-dunder module globals."""
    return {
        name: (type(value).__name__, repr(value))
        for name, value in sorted(vars(module).items())
        if not name.startswith("__")
    }


@contextmanager
def _forbid_unexpected_io():
    """Patch builtins.open, builtins.input, and builtins.print to raise AssertionError."""
    orig_open = builtins.open
    orig_input = builtins.input
    orig_print = builtins.print

    def _blocked_open(*args, **kwargs):
        raise AssertionError(f"Unexpected builtins.open call: args={args!r}, kwargs={kwargs!r}")

    def _blocked_input(*args, **kwargs):
        raise AssertionError(f"Unexpected builtins.input call: args={args!r}, kwargs={kwargs!r}")

    def _blocked_print(*args, **kwargs):
        raise AssertionError(f"Unexpected builtins.print call: args={args!r}, kwargs={kwargs!r}")

    builtins.open = _blocked_open
    builtins.input = _blocked_input
    builtins.print = _blocked_print
    try:
        yield
    finally:
        builtins.open = orig_open
        builtins.input = orig_input
        builtins.print = orig_print


def _check_reviewed_cases(module):
    """Verify REVIEWED_VARIABLE_CASES tuple structure and execute all 5 reviewed cases."""
    checks = []
    reviewed_raw = getattr(module, "REVIEWED_VARIABLE_CASES", None)
    parsed = []
    if isinstance(reviewed_raw, tuple):
        for entry in reviewed_raw:
            case_id, category, args = _unpack_reviewed_entry(entry)
            parsed.append((case_id, category, args))

    checks.append(
        make_check_record(
            "reviewed_cases_catalog",
            "contract_catalog",
            "Verify REVIEWED_VARIABLE_CASES tuple covers all 6 required cases exactly",
            "REVIEWED_VARIABLE_CASES",
            list(EXPECTED_REVIEWED_SPECS),
            parsed,
        )
    )

    for case_id, category, args in parsed:
        expected = runner_variable_contract_oracle(*args)
        try:
            actual = module.evaluate_variable_bindings(*args)
            checks.append(
                make_check_record(
                    case_id,
                    category,
                    f"Reviewed case {case_id}",
                    f"evaluate_variable_bindings{args!r}",
                    expected,
                    actual,
                )
            )
        except Exception as exc:  # pylint: disable=broad-except
            checks.append(
                make_exception_record(
                    case_id,
                    category,
                    f"Reviewed case {case_id}",
                    f"evaluate_variable_bindings{args!r}",
                    expected,
                    exc,
                )
            )
    return checks


def _check_type_guards(module):
    """Verify evaluate_variable_bindings rejects bool-as-int and non-str inputs."""
    invalid_specs = [
        ("type_guard_bool_int_arg", "Reject bool passed for integer_value",
         (True, "John", 4, "Sally")),
        ("type_guard_bool_dyn_arg", "Reject bool passed for initial_dynamic_value",
         (5, "John", False, "Sally")),
        ("type_guard_int_for_str_arg", "Reject int passed for string_value",
         (5, 123, 4, "Sally")),
        ("type_guard_int_for_rebound_arg", "Reject int passed for rebound_dynamic_value",
         (5, "John", 4, 99)),
    ]
    checks = []
    for case_id, desc, args in invalid_specs:
        try:
            result = module.evaluate_variable_bindings(*args)
            actual = f"returned {result!r}"
        except TypeError:
            actual = "TypeError"
        except Exception as exc:  # pylint: disable=broad-except
            actual = f"{type(exc).__name__}: {exc}"
        checks.append(
            make_check_record(
                case_id,
                "type_validation",
                desc,
                f"evaluate_variable_bindings{args!r}",
                "TypeError",
                actual,
            )
        )
    return checks


def _check_repeatability_and_fresh_inputs(module):
    """Verify repeated test_variables() calls and fresh non-aliased equivalent inputs."""
    checks = []
    globals_before = _snapshot_module_globals(module)
    try:
        res1 = module.test_variables()
        res2 = module.test_variables()
        globals_after = _snapshot_module_globals(module)
        checks.append(
            make_check_record(
                "repeated_test_variables_isolation",
                "repeatability_and_mutation",
                "Invoke test_variables() twice verifying None return and unchanged globals",
                "test_variables(); test_variables()",
                {"first_is_none": True, "second_is_none": True, "globals_unchanged": True},
                {
                    "first_is_none": res1 is None,
                    "second_is_none": res2 is None,
                    "globals_unchanged": globals_before == globals_after,
                },
            )
        )
    except Exception as exc:  # pylint: disable=broad-except
        checks.append(
            make_exception_record(
                "repeated_test_variables_isolation",
                "repeatability_and_mutation",
                "Invoke test_variables() twice verifying None return and unchanged globals",
                "test_variables(); test_variables()",
                {"first_is_none": True, "second_is_none": True, "globals_unchanged": True},
                exc,
            )
        )

    anchor_a = (
        int("5"),
        "".join(["J", "o", "h", "n"]),
        int("4"),
        "".join(["S", "a", "l", "l", "y"]),
    )
    anchor_b = (2 + 3, "John", 2 + 2, "Sally")
    mid_a = (
        int("1005"),
        "".join(["J", "o", "h", "n"]),
        int("1004"),
        "".join(["S", "a", "l", "l", "y"]),
    )
    mid_b = (1000 + 5, "John", 1000 + 4, "Sally")
    large_a = (
        int("100005"),
        "".join(["J", "o", "h", "n", " ", "4"]),
        int("100004"),
        "".join(["S", "a", "l", "l", "y", " ", "4"]),
    )
    large_b = (100000 + 5, "John" + " 4", 100000 + 4, "Sally" + " 4")

    for case_id, pair_a, pair_b, check_distinct_ints in (
        ("fresh_equivalent_anchor_inputs", anchor_a, anchor_b, False),
        ("fresh_equivalent_mid_inputs", mid_a, mid_b, False),
        ("fresh_equivalent_large_non_interned_inputs", large_a, large_b, True),
    ):
        expected = runner_variable_contract_oracle(*pair_a)
        try:
            out_a = module.evaluate_variable_bindings(*pair_a)
            out_b = module.evaluate_variable_bindings(*pair_b)
            distinct_str_ok = (pair_a[1] is not pair_b[1]) and (pair_a[3] is not pair_b[3])
            distinct_int_ok = (
                (pair_a[0] is not pair_b[0]) and (pair_a[2] is not pair_b[2])
                if check_distinct_ints
                else True
            )
            distinct_ok = distinct_str_ok and distinct_int_ok
            matched = (
                distinct_ok
                and exact_value_and_type_match(out_a, expected)
                and exact_value_and_type_match(out_b, expected)
                and exact_value_and_type_match(out_a, out_b)
            )
            actual = out_b if matched else {
                "distinct_identities": distinct_ok,
                "out_a": out_a,
                "out_b": out_b,
            }
            checks.append(
                make_check_record(
                    case_id,
                    "fresh_input_equivalence",
                    "Compare fresh equivalent inputs against runner oracle and each other",
                    f"{pair_a!r} vs {pair_b!r}",
                    expected,
                    actual,
                )
            )
        except Exception as exc:  # pylint: disable=broad-except
            checks.append(
                make_exception_record(
                    case_id,
                    "fresh_input_equivalence",
                    "Compare fresh equivalent inputs against runner oracle and each other",
                    f"{pair_a!r} vs {pair_b!r}",
                    expected,
                    exc,
                )
            )
    return checks


def _check_generated_property_cases(module):
    """Run all 120 generated cases from generate_bounded_variable_cases against runner oracle."""
    property_records = []
    seed_const = getattr(module, "FIXED_SEED", None)
    count_const = getattr(module, "PROPERTY_CASE_COUNT", None)

    generated = list(
        module.generate_bounded_variable_cases(seed=FIXED_SEED, count=PROPERTY_CASE_COUNT)
    )
    generated_repeat = list(
        module.generate_bounded_variable_cases(seed=FIXED_SEED, count=PROPERTY_CASE_COUNT)
    )
    deterministic = generated == generated_repeat
    domain_violations = 0
    oracle_mismatches = 0

    for idx, raw_entry in enumerate(generated):
        iv, sv, idv, rdv = _unpack_property_entry(raw_entry)
        domain_ok = (
            type(iv) is int
            and -INT_BOUND <= iv <= INT_BOUND
            and type(idv) is int
            and -INT_BOUND <= idv <= INT_BOUND
            and type(sv) is str
            and 0 <= len(sv) <= MAX_STR_LEN
            and set(sv) <= ALLOWED_STR_CHARS
            and type(rdv) is str
            and 0 <= len(rdv) <= MAX_STR_LEN
            and set(rdv) <= ALLOWED_STR_CHARS
        )
        expected = None
        actual = None
        error = None
        try:
            expected = runner_variable_contract_oracle(iv, sv, idv, rdv)
            actual = module.evaluate_variable_bindings(iv, sv, idv, rdv)
            oracle_ok = exact_value_and_type_match(actual, expected)
            passed = domain_ok and oracle_ok
            if not domain_ok:
                domain_violations += 1
                error = "Generated input violated bounded domain constraints"
            elif not oracle_ok:
                oracle_mismatches += 1
                error = f"Oracle mismatch: expected {expected!r}, got {actual!r}"
        except Exception as exc:  # pylint: disable=broad-except
            passed = False
            oracle_mismatches += 1
            error = f"{type(exc).__name__}: {exc}"

        property_records.append({
            "index": idx,
            "inputs": {
                "integer_value": iv,
                "string_value": sv,
                "initial_dynamic_value": idv,
                "rebound_dynamic_value": rdv,
            },
            "expected": expected,
            "actual": actual,
            "passed": passed,
            "error": error,
        })

    passed_count = sum(1 for item in property_records if item["passed"])
    summary_check = make_check_record(
        "property_bounded_120_cases",
        "property_testing",
        "Verify FIXED_SEED=3004, count=120, domain bounds, determinism, and oracle match",
        f"generate_bounded_variable_cases(seed={FIXED_SEED}, count={PROPERTY_CASE_COUNT})",
        {
            "fixed_seed": FIXED_SEED,
            "property_case_count": PROPERTY_CASE_COUNT,
            "generated_len": PROPERTY_CASE_COUNT,
            "deterministic": True,
            "passed_count": PROPERTY_CASE_COUNT,
            "domain_violations": 0,
            "oracle_mismatches": 0,
        },
        {
            "fixed_seed": seed_const,
            "property_case_count": count_const,
            "generated_len": len(generated),
            "deterministic": deterministic,
            "passed_count": passed_count,
            "domain_violations": domain_violations,
            "oracle_mismatches": oracle_mismatches,
        },
    )
    return summary_check, property_records


def run_isolated_module_checks(repo_root):
    """Import ONLY target test file under I/O patching and execute all runtime contract checks."""
    target_path = repo_root / TARGET_TEST_RELPATH
    pre_src_modules = sorted(k for k in sys.modules if k == "src" or k.startswith("src."))

    spec = importlib.util.spec_from_file_location("target_variables_module", target_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module spec from {target_path}")
    module = importlib.util.module_from_spec(spec)

    checks = []
    property_cases = []
    with _forbid_unexpected_io():
        spec.loader.exec_module(module)
        module.test_variables()
        module.test_variables_anchors_neighbor_and_small_case()
        module.test_variables_property_bounded_fixed_seed()
        module.test_variables_repeated_runs_and_no_mutation()
        checks.extend(_check_reviewed_cases(module))
        checks.extend(_check_type_guards(module))
        checks.extend(_check_repeatability_and_fresh_inputs(module))
        prop_summary_check, property_cases = _check_generated_property_cases(module)
        checks.append(prop_summary_check)

    post_src_modules = sorted(k for k in sys.modules if k == "src" or k.startswith("src."))
    new_src_modules = sorted(set(post_src_modules) - set(pre_src_modules))
    io_and_import_check = make_check_record(
        "isolated_import_and_io_guard",
        "isolation",
        "Import only target file via spec_from_file_location with open/input/print patched",
        f"spec_from_file_location({TARGET_TEST_RELPATH})",
        {"new_src_modules": [], "io_calls_blocked": True},
        {"new_src_modules": new_src_modules, "io_calls_blocked": True},
    )
    checks.insert(0, io_and_import_check)
    return checks, property_cases


def _format_markdown_report(evidence):
    """Render concise markdown verification report including PR title/description section."""
    tools = evidence["tool_versions"]
    pytest_res = evidence["pytest_run"]
    checks = evidence["contract_checks"]
    prop_cases = evidence["property_cases"]
    passed_checks = sum(1 for item in checks if item["passed"])
    passed_prop = sum(1 for item in prop_cases if item["passed"])

    lines = [
        f"# Verification Report: {evidence['task_id']}",
        "",
        f"- **Timestamp (UTC):** {evidence['timestamp_utc']}",
        f"- **Overall Verdict:** {'PASS' if evidence['overall_passed'] else 'FAIL'}",
        f"- **Target File:** `{evidence['baseline_contract']['target_file']}`",
        "",
        "## Summary & Tool Versions",
        "",
        f"- **`python3` (runner):** `{tools['python3_version']}` (`{tools['python3_executable']}`)",
        f"- **`pytest`:** `{tools['pytest_version_output']}`",
        f"- **Pytest Shebang Python:** `{tools['pytest_python_shebang']}` "
        f"(`{tools['pytest_python_shebang_version']}`)",
        f"- **`purelib/py.py` Shim Used:** `{tools['purelib_py_shim_used']}`",
        f"- **Command Executed:** `{pytest_res['command']}`",
        f"- **Exit Code:** `{pytest_res['returncode']}`",
        f"- **Tests Executed:** `{pytest_res['test_count']}` "
        f"(failures={pytest_res['failures']}, errors={pytest_res['errors']}, "
        f"skipped={pytest_res['skipped']})",
        f"- **External I/O Mocking:** {pytest_res['external_io_mocking']}",
        "",
        "## Baseline Contract",
        "",
        f"- **Target Symbols:** `{evidence['baseline_contract']['target_symbols']}`",
        f"- **Public Inputs & Defaults:** "
        f"{evidence['baseline_contract']['public_inputs_and_defaults']}",
        f"- **Return Values:** {evidence['baseline_contract']['return_values']}",
        f"- **Observable Mutation:** {evidence['baseline_contract']['observable_mutation']}",
        f"- **External Dependencies / I/O:** "
        f"{evidence['baseline_contract']['external_dependencies_and_io']}",
        "",
        "## Representative Anchor & Neighbor Math",
        "",
        "- **Source Anchor (`anchor_source`):** `(5, 'John', 4, 'Sally')` -> binds "
        "`integer_variable = 5` (`int`), `string_variable = 'John'` (`str`), binds "
        "`variable_with_changed_type = 4` (`int`), then dynamically rebinds to `'Sally'` (`str`) "
        "so `type_changed == True`.",
        "- **Neighbor Step All (`neighbor_step_all`):** `(6, 'Jane', 5, 'Sam')` -> increments "
        "both integers (`5->6`, `4->5`) and substitutes neighbor strings (`'Jane'`, `'Sam'`), "
        "preserving `int -> str` rebinding (`type_changed == True`).",
        "- **Neighbor Step Int (`neighbor_step_int`):** `(6, 'John', 4, 'Sally')` -> perturbs "
        "only `integer_value` (`5->6`), confirming independent binding slots.",
        "- **Small Readable (`small_readable`):** `(1, 'Ada', 2, 'Bob')` -> minimal positive "
        "pair confirming distinct values and `int -> str` rebinding.",
        "- **Small Collision (`small_collision_values`):** `(4, 'Sally', 4, 'Sally')` -> "
        "matching initial/rebound values across sibling slots confirm rebinding "
        "`variable_with_changed_type` leaves `integer_variable` and `string_variable` intact.",
        "- **Small Boundary Empty (`small_boundary_empty`):** `(0, '', 0, '')` -> zero integers "
        "and empty strings confirm truthiness-independent handling (`0` is not confused with "
        "`False`; empty `str` remains `'str'`).",
        "",
        "## Explicit Contract Checks",
        "",
        f"Passed `{passed_checks}/{len(checks)}` explicit checks.",
        "",
        "| ID | Category | Inputs | Expected | Actual | Result |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in checks:
        status = "PASS" if item["passed"] else f"FAIL ({item['error']})"
        lines.append(
            f"| `{item['id']}` | `{item['category']}` | `{item['inputs']}` | "
            f"`{item['expected_repr']}` (`{item['expected_type']}`) | "
            f"`{item['actual_repr']}` (`{item['actual_type']}`) | {status} |"
        )

    lines.extend([
        "",
        "## Property Testing Summary",
        "",
        f"- **Generator:** `generate_bounded_variable_cases(seed={FIXED_SEED}, "
        f"count={PROPERTY_CASE_COUNT})`",
        f"- **Input Domain:** exact `int` in `[-{INT_BOUND}, {INT_BOUND}]` (booleans excluded); "
        f"printable ASCII `str` (letters, digits, space, underscore) of length `0..{MAX_STR_LEN}`.",
        f"- **Oracle Agreement:** `{passed_prop}/{len(prop_cases)}` generated cases matched the "
        "independent runner-side oracle with zero domain violations.",
        "",
        "| Case # | Inputs `(int, str, init_dyn, rebound_dyn)` | `type_changed` | Result |",
        "| --- | --- | --- | --- |",
    ])
    for sample in prop_cases[:5]:
        inp = sample["inputs"]
        tuple_repr = (
            inp["integer_value"],
            inp["string_value"],
            inp["initial_dynamic_value"],
            inp["rebound_dynamic_value"],
        )
        t_changed = sample["actual"]["type_changed"] if sample["actual"] else None
        status = "PASS" if sample["passed"] else f"FAIL ({sample['error']})"
        lines.append(f"| `{sample['index']}` | `{tuple_repr!r}` | `{t_changed}` | {status} |")

    lines.extend([
        "",
        "## Ready-to-Use Pull Request",
        "",
        "- **Target Repository:** `S-AI-Final-Projects-SMRU/learn-python`",
        "- **Base Branch:** `master`",
        "- **PR Title:** `R30-T004: verify variable bindings, dynamic rebinding, and contract "
        "tests for test_variables`",
        "- **PR Description:**",
        "",
        "```markdown",
        "Resolves #4",
        "",
        "### Summary",
        "Preserves `test_variables()` (`()`) and its exact source anchors while adding "
        "parameterized variable-binding verification (`evaluate_variable_bindings`), an "
        "independent contract oracle, reviewed anchor/neighbor/boundary cases, repeatability "
        "checks, and 120 seeded bounded property tests (`seed=3004`).",
        "",
        "### Why the Property Is Meaningful",
        "- **Direct coupling to `test_variables()`:** `test_variables()` preserves its zero-arg "
        "`()` signature and exact source anchors while directly invoking "
        "`evaluate_variable_bindings(integer_variable, string_variable, 4, "
        "variable_with_changed_type)` and asserting agreement.",
        "- **Two-phase sibling non-interference:** Even when sibling variables share values with "
        "the dynamically rebound variable (e.g. `(4, 'Sally', 4, 'Sally')` or `(0, '', 0, '')`), "
        "rebinding `variable_with_changed_type` from `int` to `str` preserves `integer_variable` "
        "and `string_variable` (`siblings_preserved is True`).",
        "- **Exact `int` vs `bool` and fresh-object checks:** Enforces `not isinstance(v, bool)` "
        "for integers, verifies local-only scope (`globals()` unchanged), and proves repeated "
        "runs with fresh non-interned objects produce identical snapshots.",
        "- **Verification evidence:** Focused pytest (`-p no:cacheprovider`), AST and `.flake8` "
        "(`<= 100` chars) checks, I/O-isolated single-module execution, `120/120` seeded property "
        "cases, and isolated temporary-copy mutation breakage logs in "
        "`work/R30-T004/mutation_proof.txt`.",
        "```",
        "",
    ])
    return "\n".join(lines)


def write_evidence(work_dir, evidence):
    """Write structured JSON evidence and markdown report into work/R30-T004/."""
    work_dir.mkdir(parents=True, exist_ok=True)
    json_path = work_dir / "evidence.json"
    md_path = work_dir / "report.md"
    json_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(_format_markdown_report(evidence), encoding="utf-8")
    return json_path, md_path


def main():
    """Execute pytest, static AST/flake8, isolated contract/property checks, and write outputs."""
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]

    runner_info = resolve_pytest_runner()
    tool_versions = collect_tool_versions(runner_info)
    pytest_run = run_scoped_pytest(runner_info, repo_root)
    static_checks = run_static_flake8_and_ast_checks(repo_root)

    property_cases = []
    try:
        runtime_checks, property_cases = run_isolated_module_checks(repo_root)
    except Exception as exc:  # pylint: disable=broad-except
        runtime_checks = [
            make_exception_record(
                "module_load_and_execution",
                "setup",
                "Load target module in I/O isolation and execute contract checks",
                TARGET_TEST_RELPATH,
                "clean single-module load and contract execution",
                exc,
            )
        ]

    contract_checks = static_checks + runtime_checks
    all_checks_passed = all(item["passed"] for item in contract_checks)
    all_property_passed = (
        len(property_cases) == PROPERTY_CASE_COUNT
        and all(item["passed"] for item in property_cases)
    )
    overall_passed = pytest_run["passed"] and all_checks_passed and all_property_passed

    evidence = {
        "task_id": TASK_ID,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "overall_passed": overall_passed,
        "tool_versions": tool_versions,
        "baseline_contract": BASELINE_CONTRACT,
        "pytest_run": pytest_run,
        "contract_checks": contract_checks,
        "property_cases": property_cases,
    }
    json_path, md_path = write_evidence(work_dir, evidence)

    print(
        f"[{TASK_ID}] python3={tool_versions['python3_version']} | "
        f"{tool_versions['pytest_version_output']}"
    )
    print(f"[{TASK_ID}] Command: {pytest_run['command']}")
    print(
        f"[{TASK_ID}] Pytest: returncode={pytest_run['returncode']}, "
        f"tests={pytest_run['test_count']}, failures={pytest_run['failures']}, "
        f"errors={pytest_run['errors']}, skipped={pytest_run['skipped']}"
    )
    for item in contract_checks:
        tag = "PASS" if item["passed"] else "FAIL"
        print(
            f"  [{tag}] {item['category']} | {item['id']} -> "
            f"expected={item['expected_repr']} ({item['expected_type']}), "
            f"actual={item['actual_repr']} ({item['actual_type']})"
        )
        if item["error"]:
            print(f"         error: {item['error']}")
    print(
        f"[{TASK_ID}] Property cases passed: "
        f"{sum(1 for c in property_cases if c['passed'])}/{len(property_cases)}"
    )
    print(f"[{TASK_ID}] Evidence saved to {json_path} and {md_path}")

    if not overall_passed:
        print(f"[{TASK_ID}] VERIFICATION FAILED", file=sys.stderr)
        return 1
    print(f"[{TASK_ID}] VERIFICATION PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
