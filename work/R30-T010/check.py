"""Automated verification runner for coursework task R30-T010.

Verifies src/control_flow/test_while.py by:
1. Checking static .flake8 style, AST interface/anchors, and absence of mutant or
   test-only branches.
2. Running focused pytest using the project test configuration and recording the
   exact command and nonzero test count.
3. Importing and invoking only src.control_flow.test_while with external I/O mocked.
4. Verifying source anchors, derived neighbors, reduced regression cases, domain
   rejections, repeated runs with fresh equivalent inputs, and independent oracle math.
5. Testing plausible one-line mutants (boundary comparison, accumulation, step,
   return condition) in isolated temporary copies and proving that the original
   passes while each mutant fails the same named assertion and exits non-zero.
6. Saving structured evidence to work/R30-T010/ and exiting non-zero on failure.
"""

import argparse
import ast
import builtins
import configparser
from contextlib import contextmanager
from datetime import datetime, timezone
import importlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import socket
import subprocess
import sys
import sysconfig
import tempfile
from unittest.mock import patch
import xml.etree.ElementTree as ET


TASK_ID = "R30-T010"
TARGET_RELPATH = "src/control_flow/test_while.py"
TARGET_MODULE_NAME = "src.control_flow.test_while"
TARGET_FUNCTION_NAME = "test_while_statement"
REQUIRED_ANCHOR = "assert result == 32"

REQUIRED_TEST_NAMES = (
    "test_while_statement",
    "test_while_statement_anchors_and_neighboring_inputs",
    "test_while_statement_protected_conditions_regression",
    "test_while_statement_repeatability_and_fresh_inputs",
)

BASELINE_CONTRACT = {
    "target_file": TARGET_RELPATH,
    "target_symbol": "test_while_statement() [line 17]",
    "public_inputs": (
        "Zero-parameter test function `()`. Internally initializes `number = 2` (#L21), "
        "`power = 5` (#L22), and `result = 1` (#L24), then computes `2 ** 5` via "
        "`while power > 0:` (#L26-L28)."
    ),
    "result": (
        "Returns `None` after asserting `assert result == 32` (#L31); raises "
        "`AssertionError` when `result != 32`."
    ),
    "mutation_behavior": (
        "Local-only frame rebinding: `result` iterates 1 -> 2 -> 4 -> 8 -> 16 -> 32 "
        "and `power` decrements 5 -> 4 -> 3 -> 2 -> 1 -> 0 while `number` stays 2. "
        "Zero module globals, caller-owned objects, or external state are mutated; "
        "repeated runs produce identical results."
    ),
    "external_dependencies": (
        "None. Zero imports in baseline; uses only built-in `int` arithmetic (`*=`, `-=`), "
        "`while` comparison (`>`), and `assert` statements; zero file, network, clock, "
        "randomness, or stdio I/O."
    ),
}

MUTANT_SPECS = (
    {
        "id": "mutant_boundary_ge_zero",
        "category": "boundary_comparison",
        "description": "Change `while remaining_power > 0:` to `>= 0` (extra iteration at 0)",
        "old": "    while remaining_power > 0:",
        "new": "    while remaining_power >= 0:",
        "reduced_input": (2, 0),
        "expected_output": 1,
        "mutant_output": 2,
        "named_assertion": "regression_zero_exponent_boundary_base2",
        "failing_test": "test_while_statement_protected_conditions_regression",
        "expected_anchor_test_passes": False,
        "semantic_reason": (
            "Inclusive `>= 0` runs one extra loop iteration when remaining_power == 0, "
            "multiplying result by base once too often (2^0 becomes 2 instead of 1)."
        ),
    },
    {
        "id": "mutant_boundary_gt_one",
        "category": "boundary_comparison",
        "description": "Change `while remaining_power > 0:` to `> 1` (stops before power == 1)",
        "old": "    while remaining_power > 0:",
        "new": "    while remaining_power > 1:",
        "reduced_input": (2, 1),
        "expected_output": 2,
        "mutant_output": 1,
        "named_assertion": "regression_unit_exponent_boundary_base2",
        "failing_test": "test_while_statement_protected_conditions_regression",
        "expected_anchor_test_passes": False,
        "semantic_reason": (
            "Stopping at `> 1` skips the final multiplication at remaining_power == 1, "
            "returning 1 instead of 2 for 2^1."
        ),
    },
    {
        "id": "mutant_accum_hardcoded_base_2",
        "category": "accumulation_hardcoded_base",
        "description": (
            "Change `result *= number` to `result *= 2` "
            "(evades original `2^5 == 32` anchor!)"
        ),
        "old": "        result *= number",
        "new": "        result *= 2",
        "reduced_input": (3, 1),
        "expected_output": 3,
        "mutant_output": 2,
        "named_assertion": "regression_non_two_base_accumulation_reduced",
        "failing_test": "test_while_statement_protected_conditions_regression",
        "expected_anchor_test_passes": True,
        "semantic_reason": (
            "Hardcoding factor `2` still satisfies the original `2^5 == 32` anchor in "
            "`test_while_statement`, but produces 2 instead of 3 on reduced non-2 base `(3, 1)`."
        ),
    },
    {
        "id": "mutant_step_minus_two",
        "category": "accumulation_step_size",
        "description": "Change `remaining_power -= 1` to `-= 2` (skips iterations for power >= 2)",
        "old": "        remaining_power -= 1",
        "new": "        remaining_power -= 2",
        "reduced_input": (2, 2),
        "expected_output": 4,
        "mutant_output": 2,
        "named_assertion": "regression_unit_step_decrement_even",
        "failing_test": "test_while_statement_protected_conditions_regression",
        "expected_anchor_test_passes": False,
        "semantic_reason": (
            "Decrementing by 2 passes power <= 1 but halves the iteration count for "
            "power == 2, returning 2^1 = 2 instead of 2^2 = 4."
        ),
    },
    {
        "id": "mutant_return_number",
        "category": "return_condition",
        "description": (
            "Change `return result` to `return number` (returns base instead of product)"
        ),
        "old": "    return result",
        "new": "    return number",
        "reduced_input": (2, 0),
        "expected_output": 1,
        "mutant_output": 2,
        "named_assertion": "regression_zero_exponent_boundary_base2",
        "failing_test": "test_while_statement_protected_conditions_regression",
        "expected_anchor_test_passes": False,
        "semantic_reason": (
            "Returning `number` matches 2^1 == 2 by coincidence, but returns 2 instead of 1 "
            "at boundary input `(2, 0)`."
        ),
    },
)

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


@contextmanager
def block_external_io():
    """Block unexpected filesystem, network, and console I/O during in-process checks."""

    def _blocked(name):
        def _raiser(*args, **kwargs):
            raise AssertionError(
                f"Unexpected external I/O call {name}{args!r} {kwargs!r}"
            )

        return _raiser

    with (
        patch.object(builtins, "open", _blocked("builtins.open")),
        patch.object(builtins, "input", _blocked("builtins.input")),
        patch.object(builtins, "print", _blocked("builtins.print")),
        patch.object(os, "scandir", _blocked("os.scandir")),
        patch.object(os, "listdir", _blocked("os.listdir")),
        patch.object(os, "stat", _blocked("os.stat")),
        patch.object(os, "lstat", _blocked("os.lstat")),
        patch.object(os, "getcwd", _blocked("os.getcwd")),
        patch.object(socket, "socket", _blocked("socket.socket")),
    ):
        yield


def _extract_env_interpreter(args):
    """Return the interpreter token named after an env invocation."""
    idx = 0
    end_of_options = False
    while idx < len(args):
        token = args[idx]
        if not end_of_options:
            if token == "--":
                end_of_options = True
                idx += 1
                continue
            if token in {"-u", "-C", "-P", "--unset", "--chdir"}:
                idx += 2
                continue
            if token == "-S" and idx + 1 < len(args):
                idx += 1
                split_arg = shlex.split(args[idx])
                args = [*args[:idx], *split_arg, *args[idx + 1 :]]
                continue
            if token.startswith("-"):
                idx += 1
                continue
        if "=" in token and not any(sep in token.split("=", 1)[0] for sep in ("/", "\\")):
            idx += 1
            continue
        return token
    return None


def _read_shebang_interpreter(script_path):
    """Extract Python interpreter path or name from a script shebang if available."""
    candidate = Path(script_path)
    if not candidate.is_file():
        return None
    lines = candidate.read_text(encoding="utf-8", errors="replace").splitlines()
    if not lines or not lines[0].startswith("#!"):
        return None
    shebang = lines[0][2:].strip()
    if not shebang:
        return None
    try:
        parts = shlex.split(shebang)
    except ValueError:
        parts = shebang.split()
    if not parts:
        return None
    if Path(parts[0]).name == "env":
        return _extract_env_interpreter(parts[1:])
    return parts[0]


def resolve_target_python():
    """Return (target_python, pytest_bin, shebang_python) for running pytest."""
    pytest_bin = shutil.which("pytest")
    if importlib.util.find_spec("pytest") is not None:
        return sys.executable, pytest_bin, None
    if pytest_bin:
        shebang_python = _read_shebang_interpreter(pytest_bin)
        if shebang_python:
            has_sep = os.path.sep in shebang_python or (
                bool(os.altsep) and os.altsep in shebang_python
            )
            resolved_python = (
                shebang_python if has_sep else shutil.which(shebang_python)
            )
            if resolved_python and Path(resolved_python).is_file():
                return resolved_python, pytest_bin, resolved_python
        return pytest_bin, pytest_bin, None
    raise RuntimeError("Neither `python3 -m pytest` nor `pytest` on PATH is available.")


def probe_python_environment(target_python):
    """Inspect target Python version, pytest/py packages, and purelib/py.py shim."""
    if Path(target_python).resolve() == Path(sys.executable).resolve():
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
        return json.loads(proc.stdout.strip())
    return {
        "python_version": None,
        "pytest_pkg_version": None,
        "py_pkg_version": None,
        "bundled_py_shim_exists": False,
    }


def collect_tool_versions(repo_root, target_python, pytest_bin, env_info):
    """Collect python3, pytest, linter, and repository git version metadata."""
    pytest_version_proc = subprocess.run(
        [target_python, "-m", "pytest", "--version"],
        capture_output=True,
        text=True,
        cwd=repo_root,
        check=False,
    )
    flake8_bin = shutil.which("flake8")
    pylint_bin = shutil.which("pylint")
    git_branch = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True,
        text=True,
        cwd=repo_root,
        check=False,
    ).stdout.strip()
    git_commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        cwd=repo_root,
        check=False,
    ).stdout.strip()

    return {
        "runner_python_version": platform.python_version(),
        "runner_python_executable": sys.executable,
        "target_python_executable": target_python,
        "target_python_version": env_info.get("python_version"),
        "pytest_bin": pytest_bin,
        "pytest_pkg_version": env_info.get("pytest_pkg_version"),
        "pytest_version_output": (
            pytest_version_proc.stdout or pytest_version_proc.stderr
        ).strip(),
        "py_pkg_version": env_info.get("py_pkg_version"),
        "flake8_installed": bool(flake8_bin),
        "pylint_installed": bool(pylint_bin),
        "platform": platform.platform(),
        "git_branch": git_branch,
        "git_head": git_commit,
    }


def parse_junit_xml(junit_path):
    """Parse test counts and test case records from pytest JUnit XML."""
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


def run_focused_pytest(repo_root, target_python, env_info, rel_target=TARGET_RELPATH):
    """Run pytest focused exclusively on target file using the repo configuration."""
    use_shim = bool(
        env_info.get("py_pkg_version") and env_info.get("bundled_py_shim_exists")
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
        junit_path = Path(tmp_dir) / "junit.xml"
        pytest_args = ["-v", f"--junitxml={junit_path}", rel_target]
        if use_shim:
            cmd = [target_python, "-c", PY_SHIM_RUNNER, *pytest_args]
            display_cmd = (
                f"{shlex.quote(target_python)} -c <py-shim> "
                + " ".join(shlex.quote(arg) for arg in pytest_args)
            )
            mode = "py_shim"
        else:
            cmd = [target_python, "-m", "pytest", *pytest_args]
            display_cmd = " ".join(shlex.quote(part) for part in cmd)
            mode = "direct"

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=repo_root,
            check=False,
        )
        summary = parse_junit_xml(junit_path)
        return {
            "mode": mode,
            "command": display_cmd,
            "exit_code": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "summary": summary,
        }


def check_static_style(repo_root, target_path):
    """Verify .flake8 max-line-length, whitespace, and trailing-newline compliance."""
    flake8_cfg = configparser.ConfigParser()
    flake8_cfg.read(repo_root / ".flake8", encoding="utf-8")
    max_len = int(flake8_cfg.get("flake8", "max-line-length", fallback="100"))

    raw = target_path.read_text(encoding="utf-8")
    lines = raw.splitlines()
    too_long = [
        {"line": idx, "length": len(line)}
        for idx, line in enumerate(lines, start=1)
        if len(line) > max_len
    ]
    trailing_ws = [
        idx for idx, line in enumerate(lines, start=1) if line != line.rstrip(" \t")
    ]
    ends_with_newline = raw.endswith("\n") and not raw.endswith("\n\n")
    return {
        "max_line_length": max_len,
        "offending_lines": too_long,
        "trailing_whitespace_lines": trailing_ws,
        "ends_with_single_newline": ends_with_newline,
    }


def check_ast_and_contract(target_path):
    """Verify public interface, coupling to test_while_statement, and clean source."""
    source = target_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(target_path))
    functions = {
        node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)
    }
    if TARGET_FUNCTION_NAME not in functions:
        raise AssertionError(f"Missing {TARGET_FUNCTION_NAME!r} in {target_path}")

    fn_node = functions[TARGET_FUNCTION_NAME]
    args = fn_node.args
    zero_arg_signature = (
        not args.posonlyargs
        and not args.args
        and not args.kwonlyargs
        and args.vararg is None
        and args.kwarg is None
    )
    if not zero_arg_signature:
        raise AssertionError("test_while_statement() must keep zero-parameter signature")

    if REQUIRED_ANCHOR not in source:
        raise AssertionError(f"Missing required source anchor: {REQUIRED_ANCHOR!r}")

    called_names = {
        node.func.id
        for node in ast.walk(fn_node)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    coupled_to_while_power = "while_power" in called_names

    # Ensure no test-only branches or deliberate mutants remain in final source.
    arg_names = {
        arg.arg
        for fn in functions.values()
        for arg in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs)
    }
    forbidden_names = {"mutate", "mutant", "test_mode", "force_fail"}
    no_test_only_branch = not (arg_names & forbidden_names)

    return {
        "test_while_statement_lineno": fn_node.lineno,
        "zero_arg_signature": zero_arg_signature,
        "anchor_present": True,
        "coupled_to_while_power": coupled_to_while_power,
        "no_test_only_branch": no_test_only_branch,
        "defined_test_functions": sorted(
            name for name in functions if name.startswith("test_")
        ),
    }


def import_target_module_isolated(repo_root):
    """Import only src.control_flow.test_while and verify no sibling modules load."""
    repo_str = str(repo_root)
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
    for mod_name in list(sys.modules):
        if mod_name == TARGET_MODULE_NAME or mod_name.startswith(f"{TARGET_MODULE_NAME}."):
            del sys.modules[mod_name]

    before = {name for name in sys.modules if name.startswith("src")}
    module = importlib.import_module(TARGET_MODULE_NAME)
    after = {name for name in sys.modules if name.startswith("src")}
    newly_loaded = sorted(after - before)
    allowed = {"src", "src.control_flow", TARGET_MODULE_NAME}
    unexpected = [name for name in newly_loaded if name not in allowed]
    if unexpected:
        raise AssertionError(f"Unexpected src modules imported: {unexpected!r}")
    return module, newly_loaded


def exact_value_and_type_match(actual, expected):
    """Compare values and exact runtime types (preventing bool/int conflation)."""
    return actual == expected and type(actual) is type(expected)


def make_check_record(check_id, category, inputs_repr, expected, actual, passed):
    """Build a JSON-serializable check record."""
    return {
        "id": check_id,
        "category": category,
        "inputs": inputs_repr,
        "expected": repr(expected),
        "expected_type": type(expected).__name__,
        "actual": repr(actual),
        "actual_type": type(actual).__name__,
        "passed": bool(passed),
    }


def run_explicit_contract_checks(module):
    """Execute explicit anchor, neighbor, regression, error, and repeatability checks."""
    checks = []
    failures = []

    def _record(check_id, category, inputs_repr, expected, fn):
        try:
            actual = fn()
            passed = exact_value_and_type_match(actual, expected)
        except Exception as exc:  # noqa: BLE001
            actual = f"EXCEPTION: {type(exc).__name__}: {exc}"
            passed = False
        checks.append(
            make_check_record(check_id, category, inputs_repr, expected, actual, passed)
        )
        if not passed:
            failures.append(
                f"{check_id} ({inputs_repr}): expected {expected!r} "
                f"({type(expected).__name__}), got {actual!r} ({type(actual).__name__})"
            )

    def _record_exception(check_id, category, inputs_repr, expected_exc, fn):
        try:
            result = fn()
            actual = f"NO_EXCEPTION: {result!r}"
            passed = False
        except Exception as exc:  # noqa: BLE001
            actual = f"{type(exc).__name__}: {exc}"
            passed = type(exc) is expected_exc
        expected_desc = expected_exc.__name__
        checks.append(
            make_check_record(check_id, category, inputs_repr, expected_desc, actual, passed)
        )
        if not passed:
            failures.append(
                f"{check_id} ({inputs_repr}): expected {expected_desc}, got {actual!r}"
            )

    # 1. Source anchor (2, 5) -> 32 and derived neighboring supported inputs.
    anchor_and_neighbors = (
        ("anchor_2_5", "source_anchor", 2, 5, 32),
        ("neighbor_2_6_power_plus_1", "derived_neighbor", 2, 6, 64),
        ("neighbor_2_4_power_minus_1", "derived_neighbor", 2, 4, 16),
        ("neighbor_3_5_base_plus_1", "derived_neighbor", 3, 5, 243),
        ("neighbor_1_5_base_minus_1", "derived_neighbor", 1, 5, 1),
    )
    for check_id, category, number, power, expected in anchor_and_neighbors:
        _record(
            check_id,
            category,
            f"while_power({number}, {power})",
            expected,
            lambda n=number, p=power: module.while_power(n, p),
        )
        _record(
            f"{check_id}_oracle",
            f"{category}_oracle",
            f"independent_power_oracle({number}, {power}) & ({number} ** {power})",
            [expected, expected],
            lambda n=number, p=power: [module.independent_power_oracle(n, p), n**p],
        )

    # 2. Protected regression cases (boundary comparison, accumulation, step, return).
    regression_cases = (
        ("regression_zero_exponent_boundary_base2", 2, 0, 1),
        ("regression_zero_exponent_boundary_base0", 0, 0, 1),
        ("regression_unit_exponent_boundary_base2", 2, 1, 2),
        ("regression_non_two_base_accumulation_reduced", 3, 1, 3),
        ("regression_unit_exponent_boundary_base0", 0, 1, 0),
        ("regression_unit_step_decrement_even", 2, 2, 4),
        ("regression_unit_step_decrement_signed", -2, 3, -8),
        ("regression_float_base", 2.5, 2, 6.25),
    )
    for case_name, number, power, expected in regression_cases:
        _record(
            case_name,
            "protected_regression",
            f"while_power({number!r}, {power!r})",
            expected,
            lambda n=number, p=power: module.while_power(n, p),
        )

    # 3. Domain rejections.
    _record_exception(
        "reject_negative_power",
        "domain_rejection",
        "while_power(2, -1)",
        ValueError,
        lambda: module.while_power(2, -1),
    )
    _record_exception(
        "reject_bool_base",
        "domain_rejection",
        "while_power(True, 2)",
        TypeError,
        lambda: module.while_power(True, 2),
    )
    _record_exception(
        "reject_bool_power",
        "domain_rejection",
        "while_power(2, True)",
        TypeError,
        lambda: module.while_power(2, True),
    )
    _record_exception(
        "reject_float_power",
        "domain_rejection",
        "while_power(2, 1.5)",
        TypeError,
        lambda: module.while_power(2, 1.5),
    )

    # 4. Repeatability, fresh equivalent inputs, and no observable mutation.
    globals_before = tuple(sorted(module.__dict__.keys()))
    _record(
        "repeat_test_while_statement_calls",
        "repeatability",
        "test_while_statement() x 2",
        [None, None],
        lambda: [module.test_while_statement(), module.test_while_statement()],
    )
    fresh_a = float("2.5")
    fresh_b = float("5.0") / 2.0
    _record(
        "fresh_equivalent_distinct_inputs",
        "fresh_equivalence",
        "while_power(float('2.5'), 2) vs while_power(float('5.0') / 2.0, 2)",
        [True, 6.25, 6.25],
        lambda: [
            fresh_a is not fresh_b,
            module.while_power(fresh_a, 2),
            module.while_power(fresh_b, 2),
        ],
    )
    _record(
        "module_globals_unchanged",
        "mutation_isolation",
        "sorted(module.__dict__.keys()) after repeated runs",
        globals_before,
        lambda: tuple(sorted(module.__dict__.keys())),
    )

    # 5. Execute every test_* function directly inside block_external_io().
    for test_name in REQUIRED_TEST_NAMES:
        test_fn = getattr(module, test_name)
        _record(
            f"module_fn_{test_name}",
            "module_tests_mocked_io",
            f"{test_name}() inside block_external_io()",
            None,
            test_fn,
        )

    return checks, failures


def run_named_assertion_in_file(
    module_path, module_alias, named_assertion, number, power, expected
):
    """Load module_path isolated with I/O mocked and run the named assertion."""
    prev_dont_write = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(module_alias, module_path)
        mod = importlib.util.module_from_spec(spec)
        with block_external_io():
            spec.loader.exec_module(mod)
            try:
                anchor_ok = mod.test_while_statement() is None
            except AssertionError:
                anchor_ok = False
            try:
                actual_value = mod.while_power(number, power)
            except Exception as exc:  # noqa: BLE001
                actual_value = f"EXCEPTION: {type(exc).__name__}: {exc}"
            try:
                mod._assert_while_power_case(named_assertion, number, power, expected)
                return True, None, actual_value, anchor_ok
            except AssertionError as exc:
                return False, str(exc), actual_value, anchor_ok
    finally:
        sys.dont_write_bytecode = prev_dont_write


def run_mutation_verification(repo_root, target_path, target_python, env_info):
    """Run original vs mutated temp copies and verify failure propagation."""
    original_src = target_path.read_text(encoding="utf-8")
    checks = []
    failures = []
    mutant_records = []

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_root = Path(tmp_dir)

        for spec in MUTANT_SPECS:
            count = original_src.count(spec["old"])
            if count != 1:
                raise AssertionError(
                    f"Mutant {spec['id']} pattern count={count} (expected 1)"
                )
            mutated_src = original_src.replace(spec["old"], spec["new"], 1)
            mutant_repo = tmp_root / spec["id"]
            (mutant_repo / "src" / "control_flow").mkdir(parents=True)
            for cfg in (".flake8", "pylintrc"):
                src_cfg = repo_root / cfg
                if src_cfg.is_file():
                    shutil.copy2(src_cfg, mutant_repo / cfg)
            (mutant_repo / "src" / "__init__.py").write_text("", encoding="utf-8")
            (mutant_repo / "src" / "control_flow" / "__init__.py").write_text(
                "", encoding="utf-8"
            )
            mutated_rel = TARGET_RELPATH
            mutated_path = mutant_repo / mutated_rel
            mutated_path.write_text(mutated_src, encoding="utf-8")

            num, pwr = spec["reduced_input"]
            expected = spec["expected_output"]
            named = spec["named_assertion"]

            orig_passed, orig_err, orig_val, orig_anchor_ok = run_named_assertion_in_file(
                target_path, f"_orig_{spec['id']}", named, num, pwr, expected
            )
            mut_passed, mut_err, mut_val, mut_anchor_ok = run_named_assertion_in_file(
                mutated_path, f"_mut_{spec['id']}", named, num, pwr, expected
            )
            pytest_mut = run_focused_pytest(
                mutant_repo, target_python, env_info, rel_target=mutated_rel
            )
            mut_summary = pytest_mut["summary"]
            failed_tests = [
                case["name"]
                for case in mut_summary["cases"]
                if case["status"] == "failed"
            ]
            named_assert_in_msg = bool(mut_err and named in mut_err)
            detected = (
                orig_passed
                and orig_anchor_ok
                and (not mut_passed)
                and named_assert_in_msg
                and pytest_mut["exit_code"] != 0
                and spec["failing_test"] in failed_tests
                and (mut_anchor_ok == spec["expected_anchor_test_passes"])
            )

            record = {
                "id": spec["id"],
                "category": spec["category"],
                "description": spec["description"],
                "reduced_input": list(spec["reduced_input"]),
                "expected_output": expected,
                "original_output": orig_val,
                "mutant_output": mut_val,
                "named_assertion": named,
                "original_passed_named_assertion": orig_passed,
                "mutant_failed_named_assertion": not mut_passed,
                "mutant_assertion_message": mut_err,
                "original_anchor_test_passed": orig_anchor_ok,
                "mutant_anchor_test_passed": mut_anchor_ok,
                "mutant_pytest_exit_code": pytest_mut["exit_code"],
                "mutant_failed_tests": failed_tests,
                "semantic_reason": spec["semantic_reason"],
                "detected": detected,
            }
            mutant_records.append(record)
            checks.append(
                make_check_record(
                    f"mutation_{spec['id']}",
                    "mutation_detection",
                    f"{spec['id']} input={spec['reduced_input']!r} assert={named}",
                    {
                        "original_passed": True,
                        "mutant_passed": False,
                        "mutant_output": spec["mutant_output"],
                        "pytest_nonzero": True,
                        "regression_test_failed": True,
                    },
                    {
                        "original_passed": orig_passed,
                        "mutant_passed": mut_passed,
                        "mutant_output": mut_val,
                        "pytest_nonzero": pytest_mut["exit_code"] != 0,
                        "regression_test_failed": spec["failing_test"] in failed_tests,
                    },
                    detected,
                )
            )
            if not detected:
                failures.append(
                    f"Mutant detection failed for {spec['id']}: {record!r} (orig_err={orig_err!r})"
                )

        # Also prove check.py itself propagates failures with a non-zero exit code.
        prop_spec = MUTANT_SPECS[0]
        prop_repo = tmp_root / "prop_repo"
        (prop_repo / "src" / "control_flow").mkdir(parents=True)
        (prop_repo / "work" / TASK_ID).mkdir(parents=True)
        for cfg in (".flake8", "pylintrc"):
            src_cfg = repo_root / cfg
            if src_cfg.is_file():
                shutil.copy2(src_cfg, prop_repo / cfg)
        (prop_repo / "src" / "__init__.py").write_text("", encoding="utf-8")
        (prop_repo / "src" / "control_flow" / "__init__.py").write_text("", encoding="utf-8")
        (prop_repo / TARGET_RELPATH).write_text(
            original_src.replace(prop_spec["old"], prop_spec["new"], 1),
            encoding="utf-8",
        )
        shutil.copy2(
            Path(__file__).resolve(),
            prop_repo / "work" / TASK_ID / "check.py",
        )
        prop_proc = subprocess.run(
            [sys.executable, str(prop_repo / "work" / TASK_ID / "check.py"), "--verify-only"],
            capture_output=True,
            text=True,
            cwd=prop_repo,
            check=False,
        )
        prop_ok = prop_proc.returncode != 0
        checks.append(
            make_check_record(
                "runner_failure_propagation_nonzero_exit",
                "failure_propagation",
                "python3 work/R30-T010/check.py --verify-only on mutated temp repo",
                True,
                prop_ok,
                prop_ok,
            )
        )
        if not prop_ok:
            failures.append(
                f"check.py did not exit non-zero on mutated temp repo: exit={prop_proc.returncode}"
            )

    temp_cleaned_up = not Path(tmp_dir).exists()
    checks.append(
        make_check_record(
            "temp_mutant_dir_cleaned_up",
            "cleanup",
            "TemporaryDirectory exited",
            True,
            temp_cleaned_up,
            temp_cleaned_up,
        )
    )
    if not temp_cleaned_up:
        failures.append(f"Temporary directory was not cleaned up: {tmp_dir}")

    return mutant_records, checks, failures


def build_markdown_report(evidence):
    """Render concise Markdown verification report."""
    tools = evidence["tool_versions"]
    pytest_info = evidence["native_pytest"]
    summary = pytest_info["summary"]
    lines = [
        f"# Verification Report: {TASK_ID}",
        "",
        f"- **Timestamp (UTC):** {evidence['timestamp_utc']}",
        f"- **Overall Verdict:** {evidence['overall_verdict']}",
        f"- **Target File:** `{TARGET_RELPATH}`",
        "",
        "## Tool Versions & Native Pytest Command",
        "",
        (
            f"- **Runner `python3`:** `{tools['runner_python_version']}` "
            f"(`{tools['runner_python_executable']}`)"
        ),
        (
            f"- **Target `python3`:** `{tools['target_python_version']}` "
            f"(`{tools['target_python_executable']}`)"
        ),
        f"- **`pytest`:** `{tools['pytest_version_output']}`",
        f"- **Command Executed:** `{pytest_info['command']}`",
        f"- **Exit Code:** `{pytest_info['exit_code']}`",
        (
            f"- **Tests Executed:** `{summary['tests']}` "
            f"(failures={summary['failures']}, errors={summary['errors']}, "
            f"skipped={summary['skipped']})"
        ),
        (
            "- **External I/O Mocking:** Imported only `src.control_flow.test_while` "
            "in-process inside `block_external_io()` (patching `builtins.open`, "
            "`builtins.input`, `builtins.print`, `os.scandir`, `os.listdir`, `os.stat`, "
            "`os.lstat`, `os.getcwd`, and `socket.socket`)."
        ),
        "",
        "## Baseline Contract",
        "",
        f"- **Target Symbol:** `{BASELINE_CONTRACT['target_symbol']}`",
        f"- **Public Inputs:** {BASELINE_CONTRACT['public_inputs']}",
        f"- **Result:** {BASELINE_CONTRACT['result']}",
        f"- **Mutation Behavior:** {BASELINE_CONTRACT['mutation_behavior']}",
        f"- **External Dependencies:** {BASELINE_CONTRACT['external_dependencies']}",
        "",
        "## Temporary-Copy Mutant Detection Proofs",
        "",
        (
            "| Mutant ID | Category | Reduced Input | Expected | Mutant Actual | "
            "Named Assertion | Anchor Test | Pytest Exit |"
        ),
        "| --- | --- | --- | ---: | ---: | --- | --- | ---: |",
    ]
    for item in evidence["mutants"]:
        anchor_state = "PASS (evaded!)" if item["mutant_anchor_test_passed"] else "FAIL"
        lines.append(
            f"| `{item['id']}` | `{item['category']}` | `{tuple(item['reduced_input'])}` "
            f"| `{item['expected_output']}` | `{item['mutant_output']}` "
            f"| `{item['named_assertion']}` | {anchor_state} "
            f"| `{item['mutant_pytest_exit_code']}` |"
        )

    lines.extend([
        "",
        "## Explicit Checks (Inputs, Expected vs Actual)",
        "",
        f"Passed `{evidence['summary']['passed']}/{evidence['summary']['total']}` checks.",
        "",
        "| ID | Category | Inputs | Expected | Actual | Result |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for item in evidence["checks"]:
        status = "PASS" if item["passed"] else "FAIL"
        inputs_cell = item["inputs"].replace("|", "\\|")
        expected_cell = item["expected"].replace("|", "\\|")
        actual_cell = item["actual"].replace("|", "\\|")
        lines.append(
            f"| `{item['id']}` | `{item['category']}` | `{inputs_cell}` "
            f"| `{expected_cell}` (`{item['expected_type']}`) "
            f"| `{actual_cell}` (`{item['actual_type']}`) | {status} |"
        )
    return "\n".join(lines) + "\n"


def parse_args(argv):
    """Parse CLI arguments for check.py."""
    parser = argparse.ArgumentParser(description="Run R30-T010 verification checks.")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Skip temp-copy mutant harness (used inside temp failure-propagation probes).",
    )
    return parser.parse_args(argv)


def main(argv=None):
    """Run all checks, write work/R30-T010 evidence, and return 0 iff all pass."""
    args = parse_args(argv)
    repo_root = Path(__file__).resolve().parents[2]
    target_path = repo_root / TARGET_RELPATH
    work_dir = repo_root / "work" / TASK_ID
    work_dir.mkdir(parents=True, exist_ok=True)

    target_python, pytest_bin, _ = resolve_target_python()
    env_info = probe_python_environment(target_python)
    tool_versions = collect_tool_versions(repo_root, target_python, pytest_bin, env_info)

    checks = []
    failures = []

    style_result = check_static_style(repo_root, target_path)
    style_ok = (
        not style_result["offending_lines"]
        and not style_result["trailing_whitespace_lines"]
        and style_result["ends_with_single_newline"]
    )
    checks.append(
        make_check_record(
            "flake8_style_and_newline",
            "static_style",
            TARGET_RELPATH,
            {
                "max_line_length": style_result["max_line_length"],
                "offending_lines": [],
                "trailing_whitespace_lines": [],
                "ends_with_single_newline": True,
            },
            style_result,
            style_ok,
        )
    )
    if not style_ok:
        failures.append(f"Static style violation: {style_result!r}")

    ast_result = check_ast_and_contract(target_path)
    ast_ok = (
        ast_result["test_while_statement_lineno"] == 17
        and ast_result["zero_arg_signature"]
        and ast_result["anchor_present"]
        and ast_result["coupled_to_while_power"]
        and ast_result["no_test_only_branch"]
        and all(
            name in ast_result["defined_test_functions"] for name in REQUIRED_TEST_NAMES
        )
    )
    checks.append(
        make_check_record(
            "ast_interface_anchor_and_purity",
            "static_ast",
            TARGET_RELPATH,
            True,
            ast_ok,
            ast_ok,
        )
    )
    if not ast_ok:
        failures.append(f"AST contract failure: {ast_result!r}")

    native_pytest = run_focused_pytest(repo_root, target_python, env_info)
    summary = native_pytest["summary"]
    passed_names = {
        case["name"] for case in summary["cases"] if case["status"] == "passed"
    }
    pytest_ok = (
        native_pytest["exit_code"] == 0
        and summary["tests"] > 0
        and summary["failures"] == 0
        and summary["errors"] == 0
        and all(name in passed_names for name in REQUIRED_TEST_NAMES)
    )
    checks.append(
        make_check_record(
            "native_focused_pytest",
            "pytest",
            native_pytest["command"],
            {"exit_code": 0, "nonzero_tests": True, "required_passed": True},
            {
                "exit_code": native_pytest["exit_code"],
                "tests": summary["tests"],
                "failures": summary["failures"],
                "errors": summary["errors"],
                "passed_names": sorted(passed_names),
            },
            pytest_ok,
        )
    )
    if not pytest_ok:
        failures.append(
            f"Native pytest failed (exit={native_pytest['exit_code']}, "
            f"summary={summary!r}): {native_pytest['stderr']}"
        )

    with block_external_io():
        guard_triggered = False
        try:
            open("unmocked_io_probe.txt", encoding="utf-8")
        except AssertionError as exc:
            guard_triggered = "Unexpected external I/O call" in str(exc)
        checks.append(
            make_check_record(
                "io_mock_guard_active",
                "mock_guard",
                "open('unmocked_io_probe.txt') inside block_external_io()",
                True,
                guard_triggered,
                guard_triggered,
            )
        )
        if not guard_triggered:
            failures.append("External I/O mock guard did not intercept builtins.open()")

        module, loaded_src_modules = import_target_module_isolated(repo_root)
        checks.append(
            make_check_record(
                "isolated_module_import",
                "isolation",
                TARGET_MODULE_NAME,
                ["src", "src.control_flow", TARGET_MODULE_NAME],
                loaded_src_modules,
                all(
                    name in {"src", "src.control_flow", TARGET_MODULE_NAME}
                    for name in loaded_src_modules
                ),
            )
        )
        runtime_checks, runtime_failures = run_explicit_contract_checks(module)
        checks.extend(runtime_checks)
        failures.extend(runtime_failures)

    mutants = []
    if not args.verify_only:
        mutants, mutant_checks, mutant_failures = run_mutation_verification(
            repo_root, target_path, target_python, env_info
        )
        checks.extend(mutant_checks)
        failures.extend(mutant_failures)

    passed_count = sum(1 for item in checks if item["passed"])
    total_count = len(checks)
    overall_ok = not failures and passed_count == total_count

    evidence = {
        "task_id": TASK_ID,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "overall_verdict": "PASS" if overall_ok else "FAIL",
        "tool_versions": tool_versions,
        "baseline_contract": BASELINE_CONTRACT,
        "ast_contract": ast_result,
        "native_pytest": native_pytest,
        "mutants": mutants,
        "summary": {
            "total": total_count,
            "passed": passed_count,
            "failed": total_count - passed_count,
        },
        "failures": failures,
        "checks": checks,
    }

    if not args.verify_only:
        (work_dir / "evidence.json").write_text(
            json.dumps(evidence, indent=2) + "\n", encoding="utf-8"
        )
        (work_dir / "report.md").write_text(
            build_markdown_report(evidence), encoding="utf-8"
        )

    print(
        f"[{TASK_ID}] {evidence['overall_verdict']} "
        f"({passed_count}/{total_count} checks passed; "
        f"pytest={summary['tests']} tests)"
    )
    if failures:
        for item in failures:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
