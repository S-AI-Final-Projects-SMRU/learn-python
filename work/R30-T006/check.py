"""Automated verification runner for coursework task R30-T006.

Runs focused pytest tests on src/functions/test_function_scopes.py using the project
test configuration, imports and invokes only that target module with external I/O
mocked/blocked, verifies explicit expected-vs-actual anchor, derived neighbor, boundary,
and before/after refactoring agreement checks, writes structured evidence to
work/R30-T006/, and exits non-zero when any check or pytest assertion fails.
"""

import ast
import builtins
import configparser
from contextlib import contextmanager
from datetime import datetime, timezone
import importlib.metadata
import importlib.util
import inspect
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
from unittest.mock import patch
import tempfile
import xml.etree.ElementTree as ET


TASK_ID = "R30-T006"
TARGET_TEST_RELPATH = "src/functions/test_function_scopes.py"
STAGE_ORDER = ("initial", "after_local", "after_nonlocal", "after_global")

SOURCE_ANCHOR_SNIPPETS = (
    "assert test_variable == 'initial value inside test function'",
    "assert test_variable == 'initial value inside test function'",
    "assert test_variable == 'nonlocal value'",
)

BASELINE_CONTRACT = {
    "target_file": TARGET_TEST_RELPATH,
    "baseline_symbol": "test_function_scopes() [near line 43/52]",
    "extracted_helper": "scope_state_snapshot(enclosing_value, returned_value=None)",
    "public_inputs": (
        "`test_function_scopes()` takes zero parameters `()`; `test_global_variable_access()` "
        "takes zero parameters `()`. Extracted `scope_state_snapshot(enclosing_value, "
        "returned_value=None)` accepts `enclosing_value` and optional `returned_value` "
        "defaulting to `None`."
    ),
    "result": (
        "`test_function_scopes()` returns `None` after asserting all four enclosing "
        "`test_variable` bindings and per-step snapshots (raising `AssertionError` on "
        "mismatch). `scope_state_snapshot(...)` returns `{'returned': returned_value, "
        "'enclosing': enclosing_value, 'global': globals()['test_variable']}`."
    ),
    "mutation_behavior": (
        "Enclosing `test_variable` starts at `'initial value inside test function'`, is "
        "unchanged by `do_local()`, becomes `'nonlocal value'` after `do_nonlocal()`, and "
        "stays `'nonlocal value'` after `do_global()`. Module-global `test_variable` starts "
        "at `'initial global value'` on import and is mutated to `'global value'` by "
        "`do_global()`, which `test_global_variable_access()` relies on. "
        "`scope_state_snapshot` performs no mutation."
    ),
    "external_dependencies": (
        "None. Uses only Python's lexical scoping (`local`, `nonlocal`, `global`), `globals()`, "
        "and `assert`; zero file I/O, network access, stdin/stdout, clock, or randomness."
    ),
    "readability_improvement": (
        "Extracted `scope_state_snapshot(enclosing_value, returned_value=None)` while keeping "
        "`test_variable`, `do_local`, `do_nonlocal`, `do_global`, and all four "
        "`assert test_variable == ...` anchors directly visible in `test_function_scopes`. "
        "Makes the previously discarded inner return values and invisible module-global "
        "mutation explicit at every step without obscuring how `local`, `nonlocal`, and "
        "`global` bind variables."
    ),
}

# Independent reviewed expected-result catalog for anchors, derived neighbors, and boundaries.
RUNNER_REVIEWED_CASES = (
    (
        "anchor_default_fixture",
        "source_anchor",
        (
            "initial global value",
            "initial value inside test function",
            "local value",
            "nonlocal value",
            "global value",
        ),
        {
            "initial": {
                "returned": None,
                "enclosing": "initial value inside test function",
                "global": "initial global value",
            },
            "after_local": {
                "returned": "local value",
                "enclosing": "initial value inside test function",
                "global": "initial global value",
            },
            "after_nonlocal": {
                "returned": "nonlocal value",
                "enclosing": "nonlocal value",
                "global": "initial global value",
            },
            "after_global": {
                "returned": "global value",
                "enclosing": "nonlocal value",
                "global": "global value",
            },
        },
    ),
    (
        "neighbor_step_all_values",
        "derived_neighbor",
        (
            "initial global value v2",
            "initial value inside test function v2",
            "local value v2",
            "nonlocal value v2",
            "global value v2",
        ),
        {
            "initial": {
                "returned": None,
                "enclosing": "initial value inside test function v2",
                "global": "initial global value v2",
            },
            "after_local": {
                "returned": "local value v2",
                "enclosing": "initial value inside test function v2",
                "global": "initial global value v2",
            },
            "after_nonlocal": {
                "returned": "nonlocal value v2",
                "enclosing": "nonlocal value v2",
                "global": "initial global value v2",
            },
            "after_global": {
                "returned": "global value v2",
                "enclosing": "nonlocal value v2",
                "global": "global value v2",
            },
        },
    ),
    (
        "neighbor_step_nonlocal_only",
        "derived_neighbor",
        (
            "initial global value",
            "initial value inside test function",
            "local value",
            "nonlocal value step 2",
            "global value",
        ),
        {
            "initial": {
                "returned": None,
                "enclosing": "initial value inside test function",
                "global": "initial global value",
            },
            "after_local": {
                "returned": "local value",
                "enclosing": "initial value inside test function",
                "global": "initial global value",
            },
            "after_nonlocal": {
                "returned": "nonlocal value step 2",
                "enclosing": "nonlocal value step 2",
                "global": "initial global value",
            },
            "after_global": {
                "returned": "global value",
                "enclosing": "nonlocal value step 2",
                "global": "global value",
            },
        },
    ),
    (
        "neighbor_short_tokens",
        "derived_neighbor",
        ("G0", "E0", "L1", "N1", "G1"),
        {
            "initial": {"returned": None, "enclosing": "E0", "global": "G0"},
            "after_local": {"returned": "L1", "enclosing": "E0", "global": "G0"},
            "after_nonlocal": {"returned": "N1", "enclosing": "N1", "global": "G0"},
            "after_global": {"returned": "G1", "enclosing": "N1", "global": "G1"},
        },
    ),
    (
        "boundary_empty_strings",
        "boundary_falsy",
        ("g0", "", "", "", ""),
        {
            "initial": {"returned": None, "enclosing": "", "global": "g0"},
            "after_local": {"returned": "", "enclosing": "", "global": "g0"},
            "after_nonlocal": {"returned": "", "enclosing": "", "global": "g0"},
            "after_global": {"returned": "", "enclosing": "", "global": ""},
        },
    ),
    (
        "boundary_collision_values",
        "boundary_collision",
        ("same", "same", "same", "same", "same"),
        {
            "initial": {"returned": None, "enclosing": "same", "global": "same"},
            "after_local": {"returned": "same", "enclosing": "same", "global": "same"},
            "after_nonlocal": {"returned": "same", "enclosing": "same", "global": "same"},
            "after_global": {"returned": "same", "enclosing": "same", "global": "same"},
        },
    ),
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


def runner_independent_scope_oracle(
    initial_global,
    initial_enclosing,
    local_value,
    nonlocal_value,
    global_value,
):
    """Independently compute scope transitions from explicit namespace slot updates."""
    slots = {"G": initial_global, "E": initial_enclosing}
    result = {}
    operations = (
        ("initial", None, None),
        ("after_local", "L", local_value),
        ("after_nonlocal", "E", nonlocal_value),
        ("after_global", "G", global_value),
    )
    for stage_name, target_slot, new_value in operations:
        if target_slot in ("E", "G"):
            slots[target_slot] = new_value
        returned = new_value if target_slot is not None else None
        result[stage_name] = {
            "returned": returned,
            "enclosing": slots["E"],
            "global": slots["G"],
        }
    return result


def _read_shebang_interpreter(script_path):
    """Extract Python interpreter path from a script shebang if available."""
    candidate = Path(script_path)
    if not candidate.is_file():
        return None
    lines = candidate.read_text(encoding="utf-8", errors="replace").splitlines()
    if not lines or not lines[0].startswith("#!"):
        return None
    parts = shlex.split(lines[0][2:].strip())
    return parts[0] if parts else None


def resolve_target_python():
    """Return (target_python, pytest_bin, shebang_python) for running pytest."""
    pytest_bin = shutil.which("pytest")
    if importlib.util.find_spec("pytest") is not None:
        return sys.executable, pytest_bin, None
    if pytest_bin:
        shebang_python = _read_shebang_interpreter(pytest_bin)
        if shebang_python and Path(shebang_python).exists():
            return shebang_python, pytest_bin, shebang_python
        return pytest_bin, pytest_bin, None
    raise RuntimeError("Neither `python3 -m pytest` nor `pytest` on PATH is available.")


def probe_python_environment(target_python):
    """Inspect target Python version, pytest/py versions, and purelib/py.py shim presence."""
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


def select_pytest_invocation(target_python, env_probe):
    """Choose direct or shim-assisted pytest argv prefix."""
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
        }

    combined = direct_ver.stdout + "\n" + direct_ver.stderr
    legacy_crash = (
        "AttributeError: __spec__" in combined
        and ("apipkg" in combined or "py/_vendored_packages" in combined)
    )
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
            }

    return {
        "cmd_prefix": direct_cmd,
        "mode": "failed",
        "version_output": direct_output,
        "startup_error": direct_output,
    }


def collect_tool_versions(target_python, pytest_bin, env_probe, invocation):
    """Collect runner Python, pytest Python, and tool version metadata."""
    return {
        "python3_version": platform.python_version(),
        "python3_executable": sys.executable,
        "pytest_python_version": env_probe["python_version"],
        "pytest_python_executable": target_python,
        "pytest_bin_on_path": pytest_bin,
        "pytest_pkg_version": env_probe["pytest_pkg_version"],
        "py_pkg_version": env_probe["py_pkg_version"],
        "pytest_execution_mode": invocation["mode"],
        "pytest_version_output": invocation["version_output"],
        "flake8_executable": shutil.which("flake8"),
        "pylint_executable": shutil.which("pylint"),
    }


def parse_junit_summary(junit_path):
    """Parse test counts and individual test records from pytest JUnit XML."""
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
    """Run focused pytest targeting only src/functions/test_function_scopes.py."""
    if invocation["mode"] == "failed":
        cmd = invocation["cmd_prefix"] + ["-v", TARGET_TEST_RELPATH]
        return {
            "command": shlex.join(cmd),
            "command_argv": cmd,
            "cwd": str(repo_root),
            "returncode": 1,
            "test_count": 0,
            "nonzero_test_count": False,
            "required_tests_passed": False,
            "failures": 0,
            "errors": 1,
            "skipped": 0,
            "cases": [],
            "passed": False,
            "stdout": "",
            "stderr": invocation["startup_error"] or "pytest startup failed",
        }

    with tempfile.TemporaryDirectory() as tmpdir:
        junit_path = Path(tmpdir) / "junit.xml"
        cmd = invocation["cmd_prefix"] + [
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
    passed_names = {
        case["name"] for case in summary["cases"] if case["status"] == "passed"
    }
    required_names = {
        "test_function_scopes",
        "test_global_variable_access",
        "test_scope_state_snapshot_anchor_and_neighbor",
        "test_function_scopes_repeatable_and_preserves_interface",
    }
    required_tests_passed = required_names.issubset(passed_names)
    passed = (
        proc.returncode == 0
        and nonzero_count
        and required_tests_passed
        and summary["failures"] == 0
        and summary["errors"] == 0
        and summary["skipped"] == 0
    )
    return {
        "command": shlex.join(cmd),
        "command_argv": cmd,
        "cwd": str(repo_root),
        "returncode": proc.returncode,
        "test_count": summary["tests"],
        "nonzero_test_count": nonzero_count,
        "required_tests_passed": required_tests_passed,
        "failures": summary["failures"],
        "errors": summary["errors"],
        "skipped": summary["skipped"],
        "cases": summary["cases"],
        "passed": passed,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def exact_match(actual, expected):
    """Compare nested values with exact type and None/bool/str distinction."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        if list(actual.keys()) != list(expected.keys()):
            return False
        return all(exact_match(actual[k], expected[k]) for k in expected)
    if isinstance(expected, (list, tuple)) and isinstance(actual, type(expected)):
        if len(actual) != len(expected):
            return False
        return all(exact_match(a, e) for a, e in zip(actual, expected))
    return (
        actual == expected
        and isinstance(actual, type(expected))
        and (isinstance(actual, bool) is isinstance(expected, bool))
    )


def evaluate_case(case_id, category, description, inputs_repr, expected, fn):
    """Run one check callable and capture expected vs actual metadata."""
    try:
        actual = fn()
        matched = exact_match(actual, expected)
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
            "actual_repr": f"<{type(exc).__name__}>",
            "actual_type": type(exc).__name__,
            "passed": False,
            "error": f"{type(exc).__name__}: {exc}",
        }


@contextmanager
def block_external_io():
    """Patch filesystem, stdio, cwd, and socket I/O to fail loudly if invoked."""
    def _blocked(api_name):
        def _raiser(*_args, **_kwargs):
            raise AssertionError(f"Blocked unmocked external I/O call: {api_name}")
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


def check_flake8_style(repo_root):
    """Verify target file satisfies .flake8 max-line-length and clean line endings."""
    cfg = configparser.ConfigParser()
    cfg.read(repo_root / ".flake8", encoding="utf-8")
    max_limit = cfg.getint("flake8", "max-line-length", fallback=100)
    target_text = (repo_root / TARGET_TEST_RELPATH).read_text(encoding="utf-8")
    offending_lines = [
        {"line": idx, "length": len(line)}
        for idx, line in enumerate(target_text.splitlines(), start=1)
        if len(line) > max_limit
    ]
    trailing_ws_lines = [
        idx
        for idx, line in enumerate(target_text.splitlines(), start=1)
        if line != line.rstrip()
    ]
    return {
        "max_allowed_limit": max_limit,
        "offending_lines": offending_lines,
        "trailing_whitespace_lines": trailing_ws_lines,
        "ends_with_newline": target_text.endswith("\n"),
    }


def check_ast_refactor_contract(repo_root):
    """Verify nested closures, anchor asserts, zero-arg interface, and snapshot helper AST."""
    target_source = (repo_root / TARGET_TEST_RELPATH).read_text(encoding="utf-8")
    tree = ast.parse(target_source)
    funcs = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    scopes_fn = funcs.get("test_function_scopes")
    helper_fn = funcs.get("scope_state_snapshot")
    global_fn = funcs.get("test_global_variable_access")
    if not (scopes_fn and helper_fn and global_fn):
        return {"verified": False, "reason": "required function definitions missing"}

    scopes_zero_args = (
        len(scopes_fn.args.args) == 0
        and len(scopes_fn.args.kwonlyargs) == 0
        and scopes_fn.args.vararg is None
        and scopes_fn.args.kwarg is None
    )
    scopes_nested_names = sorted(
        node.name for node in scopes_fn.body if isinstance(node, ast.FunctionDef)
    )
    helper_arg_names = [arg.arg for arg in helper_fn.args.args]
    helper_default_is_none = (
        len(helper_fn.args.defaults) == 1
        and isinstance(helper_fn.args.defaults[0], ast.Constant)
        and helper_fn.args.defaults[0].value is None
    )
    calls_extracted_helper = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "scope_state_snapshot"
        for node in ast.walk(scopes_fn)
    )
    verbatim_anchors_present = all(
        snippet in target_source for snippet in SOURCE_ANCHOR_SNIPPETS
    )
    enclosing_assert_sources = [
        ast.unparse(node)
        for node in ast.walk(scopes_fn)
        if isinstance(node, ast.Assert)
        and isinstance(node.test, ast.Compare)
        and isinstance(node.test.left, ast.Name)
        and node.test.left.id == "test_variable"
    ]
    expected_enclosing_asserts = [
        "assert test_variable == 'initial value inside test function'",
        "assert test_variable == 'initial value inside test function'",
        "assert test_variable == 'nonlocal value'",
        "assert test_variable == 'nonlocal value'",
    ]
    verified = (
        scopes_zero_args
        and scopes_nested_names == ["do_global", "do_local", "do_nonlocal"]
        and calls_extracted_helper
        and verbatim_anchors_present
        and enclosing_assert_sources == expected_enclosing_asserts
        and helper_arg_names == ["enclosing_value", "returned_value"]
        and helper_default_is_none
    )
    return {
        "verified": verified,
        "scopes_zero_args": scopes_zero_args,
        "scopes_nested_names": scopes_nested_names,
        "calls_extracted_helper": calls_extracted_helper,
        "verbatim_anchors_present": verbatim_anchors_present,
        "enclosing_assert_count": len(enclosing_assert_sources),
        "helper_arg_names": helper_arg_names,
    }


def load_only_target_module(repo_root):
    """Import only src/functions/test_function_scopes.py and inspect loaded modules."""
    target_path = repo_root / TARGET_TEST_RELPATH
    before_modules = set(sys.modules)
    spec = importlib.util.spec_from_file_location("target_test_function_scopes", target_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module from {target_path}")
    module = importlib.util.module_from_spec(spec)
    with (
        patch.object(builtins, "input", side_effect=AssertionError("import called input")),
        patch.object(builtins, "print", side_effect=AssertionError("import called print")),
        patch.object(os, "scandir", side_effect=AssertionError("import called os.scandir")),
        patch.object(os, "listdir", side_effect=AssertionError("import called os.listdir")),
        patch.object(os, "getcwd", side_effect=AssertionError("import called os.getcwd")),
        patch.object(socket, "socket", side_effect=AssertionError("import called socket")),
    ):
        spec.loader.exec_module(module)
    new_modules = sorted(set(sys.modules) - before_modules)
    unexpected_repo_modules = [
        name for name in new_modules
        if name == "src" or name.startswith("src.") or name.startswith("tests.")
    ]
    return module, unexpected_repo_modules


def run_explicit_checks(repo_root):
    """Execute static, isolation, mocked-I/O, anchor/neighbor, and failure checks."""
    results = [
        evaluate_case(
            "flake8_style",
            "static_style",
            "Verify .flake8 max-line-length=100, clean line endings, and no trailing spaces",
            TARGET_TEST_RELPATH,
            {
                "max_allowed_limit": 100,
                "offending_lines": [],
                "trailing_whitespace_lines": [],
                "ends_with_newline": True,
            },
            lambda: check_flake8_style(repo_root),
        ),
        evaluate_case(
            "ast_refactor_contract",
            "static_ast",
            "Verify zero-arg test_function_scopes, nested closures, anchors, and snapshot AST",
            TARGET_TEST_RELPATH,
            {
                "verified": True,
                "scopes_zero_args": True,
                "scopes_nested_names": ["do_global", "do_local", "do_nonlocal"],
                "calls_extracted_helper": True,
                "verbatim_anchors_present": True,
                "enclosing_assert_count": 4,
                "helper_arg_names": ["enclosing_value", "returned_value"],
            },
            lambda: check_ast_refactor_contract(repo_root),
        ),
    ]

    mod, unexpected_repo_modules = load_only_target_module(repo_root)
    results.append(
        evaluate_case(
            "isolated_module_import",
            "isolation",
            "Import only src/functions/test_function_scopes.py with zero sibling src imports",
            f"spec_from_file_location({TARGET_TEST_RELPATH!r})",
            [],
            lambda: unexpected_repo_modules,
        )
    )

    with block_external_io():
        def _probe_io_guard():
            try:
                open("probe.txt", "r", encoding="utf-8")
            except AssertionError as exc:
                return "Blocked unmocked external I/O" in str(exc)
            return False

        results.append(
            evaluate_case(
                "external_io_guard_active",
                "mock_guard",
                "Confirm external I/O calls are blocked in-process",
                "builtins.open inside block_external_io()",
                True,
                _probe_io_guard,
            )
        )

        def _capture_stages_with_module_snapshot(g0, e0, l1, n1, g1):
            saved = mod.test_variable
            mod.test_variable = g0
            try:
                stages = {"initial": mod.scope_state_snapshot(e0)}
                stages["after_local"] = mod.scope_state_snapshot(e0, l1)
                stages["after_nonlocal"] = mod.scope_state_snapshot(n1, n1)
                mod.test_variable = g1
                stages["after_global"] = mod.scope_state_snapshot(n1, g1)
                final_global = mod.test_variable
            finally:
                mod.test_variable = saved
            return stages, final_global

        def _check_before_after_agreement():
            saved = mod.test_variable
            mod.test_variable = "initial global value"
            try:
                initial_global = mod.test_variable
                sig = str(inspect.signature(mod.test_function_scopes))
                public_ret = mod.test_function_scopes()
                post_public_global = mod.test_variable
                global_access_ret = mod.test_global_variable_access()
            finally:
                mod.test_variable = saved

            snapshot_stages, post_snapshot_global = _capture_stages_with_module_snapshot(
                "initial global value",
                "initial value inside test function",
                "local value",
                "nonlocal value",
                "global value",
            )
            return {
                "signature": sig,
                "initial_global": initial_global,
                "public_return": public_ret,
                "post_public_global": post_public_global,
                "global_access_return": global_access_ret,
                "post_snapshot_global": post_snapshot_global,
                "snapshot_stages": snapshot_stages,
            }

        anchor_expected_stages = RUNNER_REVIEWED_CASES[0][3]
        results.append(
            evaluate_case(
                "before_after_baseline_agreement",
                "before_after_agreement",
                "Verify test_function_scopes and snapshot helper match baseline contract",
                "test_function_scopes() + scope_state_snapshot() from 'initial global value'",
                {
                    "signature": "()",
                    "initial_global": "initial global value",
                    "public_return": None,
                    "post_public_global": "global value",
                    "global_access_return": None,
                    "post_snapshot_global": "global value",
                    "snapshot_stages": anchor_expected_stages,
                },
                _check_before_after_agreement,
            )
        )

        for case_id, category, inputs, expected_stages in RUNNER_REVIEWED_CASES:
            initial_global, initial_enclosing, local_val, nonlocal_val, global_val = inputs

            def _run_case(
                g0=initial_global,
                e0=initial_enclosing,
                l1=local_val,
                n1=nonlocal_val,
                g1=global_val,
            ):
                oracle_stages = runner_independent_scope_oracle(g0, e0, l1, n1, g1)
                actual_stages, final_global = _capture_stages_with_module_snapshot(
                    g0,
                    e0,
                    l1,
                    n1,
                    g1,
                )
                return {
                    "runner_oracle": oracle_stages,
                    "actual_stages": actual_stages,
                    "final_global": final_global,
                }

            results.append(
                evaluate_case(
                    case_id,
                    category,
                    "Cross-check runner independent oracle against scope_state_snapshot",
                    (
                        f"initial_global={initial_global!r}, "
                        f"initial_enclosing={initial_enclosing!r}, "
                        f"local={local_val!r}, nonlocal={nonlocal_val!r}, global={global_val!r}"
                    ),
                    {
                        "runner_oracle": expected_stages,
                        "actual_stages": expected_stages,
                        "final_global": global_val,
                    },
                    _run_case,
                )
            )

        def _run_module_self_tests():
            saved = mod.test_variable
            mod.test_variable = "initial global value"
            try:
                returns = [
                    mod.test_function_scopes(),
                    mod.test_global_variable_access(),
                    mod.test_scope_state_snapshot_anchor_and_neighbor(),
                    mod.test_function_scopes_repeatable_and_preserves_interface(),
                ]
                final_global = mod.test_variable
            finally:
                mod.test_variable = saved
            return {"returns": returns, "final_global": final_global}

        results.append(
            evaluate_case(
                "module_self_tests_under_mocked_io",
                "module_tests_mocked_io",
                "Execute all module test_* functions in-process with external I/O blocked",
                "4 test functions in src/functions/test_function_scopes.py",
                {"returns": [None, None, None, None], "final_global": "global value"},
                _run_module_self_tests,
            )
        )

        def _probe_failure_propagation():
            saved = mod.test_variable
            mod.test_variable = "initial global value"
            try:
                mod.test_global_variable_access()
                return False
            except AssertionError:
                return True
            finally:
                mod.test_variable = saved

        results.append(
            evaluate_case(
                "assertion_failure_propagation",
                "failure_propagation",
                "Confirm assertion mismatch raises AssertionError instead of passing silently",
                "test_global_variable_access() with test_variable='initial global value'",
                True,
                _probe_failure_propagation,
            )
        )

    return results


def format_markdown_report(evidence):
    """Build a concise markdown report from structured evidence."""
    tools = evidence["tool_versions"]
    pytest_res = evidence["pytest_run"]
    contract = evidence["baseline_contract"]
    cases = evidence["contract_checks"]
    passed_cases = sum(1 for item in cases if item["passed"])

    lines = [
        f"# Verification Report: {evidence['task_id']}",
        "",
        f"- **Timestamp (UTC):** {evidence['timestamp_utc']}",
        f"- **Overall Verdict:** {'PASS' if evidence['overall_passed'] else 'FAIL'}",
        f"- **Target File:** `{contract['target_file']}`",
        "",
        "## Tool Versions & Command",
        "",
        f"- **`python3` (runner):** `{tools['python3_version']}` (`{tools['python3_executable']}`)",
        f"- **`pytest`:** `{tools['pytest_version_output']}` "
        f"(Python `{tools['pytest_python_version']}` at `{tools['pytest_python_executable']}`)",
        f"- **Execution Mode:** `{tools['pytest_execution_mode']}`",
        f"- **Command Executed:** `{pytest_res['command']}`",
        f"- **Exit Code:** `{pytest_res['returncode']}`",
        f"- **Tests Executed:** `{pytest_res['test_count']}` "
        f"(failures={pytest_res['failures']}, errors={pytest_res['errors']}, "
        f"skipped={pytest_res['skipped']})",
        "- **External I/O Mocking:** Only `src/functions/test_function_scopes.py` imported "
        "in-process; `builtins.open`, `builtins.input`, `builtins.print`, `os.scandir`, "
        "`os.listdir`, `os.stat`, `os.lstat`, `os.getcwd`, and `socket.socket` blocked.",
        "",
        "## Baseline Contract & Readability Improvement",
        "",
        f"- **Baseline / Extracted Symbols:** `{contract['baseline_symbol']}` -> "
        f"`{contract['extracted_helper']}`",
        f"- **Public Inputs:** {contract['public_inputs']}",
        f"- **Result:** {contract['result']}",
        f"- **Mutation Behavior:** {contract['mutation_behavior']}",
        f"- **External Dependencies:** {contract['external_dependencies']}",
        f"- **Readability Improvement:** {contract['readability_improvement']}",
        "",
        "## Explicit Contract, Neighbor, and Isolation Checks",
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
    """Persist structured JSON and markdown evidence files into work/R30-T006/."""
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

    target_python, pytest_bin, _ = resolve_target_python()
    env_probe = probe_python_environment(target_python)
    invocation = select_pytest_invocation(target_python, env_probe)
    tool_versions = collect_tool_versions(target_python, pytest_bin, env_probe, invocation)
    pytest_run = run_scoped_pytest(invocation, repo_root)

    try:
        contract_checks = run_explicit_checks(repo_root)
    except Exception as exc:  # pylint: disable=broad-except
        contract_checks = [{
            "id": "runner_setup",
            "category": "setup",
            "description": "Import target module and run explicit contract checks",
            "inputs": TARGET_TEST_RELPATH,
            "expected": "all explicit checks pass",
            "expected_repr": "'all explicit checks pass'",
            "expected_type": "str",
            "actual": None,
            "actual_repr": f"<{type(exc).__name__}>",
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
        f"[{TASK_ID}] python3={tool_versions['python3_version']} | "
        f"{tool_versions['pytest_version_output']} "
        f"(mode={tool_versions['pytest_execution_mode']})"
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
            f"  [{tag}] {item['id']} ({item['category']}) | {item['inputs']} -> "
            f"expected={item['expected_repr']} ({item['expected_type']}), "
            f"actual={item['actual_repr']} ({item['actual_type']})"
        )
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
