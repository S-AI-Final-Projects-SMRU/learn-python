"""Automated verification runner for coursework task R30-T008.

Executes focused pytest checks on src/data_types/test_dictionaries.py using the project
test configuration, imports and invokes only the target module with external I/O mocked,
verifies documented absent-result, KeyError, and TypeError branches alongside source
anchors, derived neighbors, caller-state preservation, and post-failure valid calls,
saves structured evidence to work/R30-T008/, and exits non-zero when any check fails.
"""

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


TASK_ID = "R30-T008"
TARGET_RELPATH = "src/data_types/test_dictionaries.py"
TARGET_MODULE_NAME = "src.data_types.test_dictionaries"
TARGET_FUNCTION_NAME = "test_dictionary"

REQUIRED_ANCHOR_SNIPPETS = (
    "assert isinstance(fruits_dictionary, dict)",
    "assert fruits_dictionary['apple'] == 'green'",
    "assert fruits_dictionary['banana'] == 'yellow'",
)

REQUIRED_TEST_NAMES = (
    "test_dictionary",
    "test_dictionary_anchors_and_neighboring_inputs",
    "test_dictionary_total_absent_and_empty_branches",
    "test_dictionary_missing_key_lookup_and_delete_failures",
    "test_dictionary_unhashable_key_rejection",
)

BASELINE_CONTRACT = {
    "target_file": TARGET_RELPATH,
    "target_symbol": "test_dictionary() [line 24]",
    "public_inputs": (
        "Zero-parameter test function `()`. Internally constructs `fruits_dictionary` "
        "(`{'cherry': 'red', 'apple': 'green', 'banana': 'yellow'}` at #L27-L31), "
        "`dictionary_via_constructor` (#L61), `dictionary_via_expression` (#L69), "
        "and `dictionary_for_string_keys` (#L76)."
    ),
    "result": (
        "Returns `None` after all assertions pass; raises `AssertionError` on mismatch, "
        "`KeyError` on missing-key subscript/delete (#L36-L38, #L57), or `TypeError` on "
        "unhashable keys (#L11-L15)."
    ),
    "mutation_behavior": (
        "Local-only mutations inside `test_dictionary()` frame: updates `'apple'` to "
        "`'red'` (#L45), adds `'pineapple': 'yellow'` (#L48), and deletes `'pineapple'` "
        "(#L57) restoring key order `['cherry', 'apple', 'banana']`. No module globals, "
        "caller-owned objects, or persistent external state are mutated."
    ),
    "external_dependencies": (
        "None. Zero imports in baseline; uses only built-in `dict`, `isinstance`, "
        "`in`/`not in`, subscript `[]`/`del`, `list`, `sorted`, and `assert` statements; "
        "zero file, network, clock, randomness, or stdin/stdout I/O."
    ),
}

BRANCH_INVENTORY = (
    {
        "branch_id": "total_membership_absent_key",
        "kind": "total_absent_result",
        "source_lines": "#L41-L42",
        "source_snippet": "assert 'pineapple' not in fruits_dictionary",
        "smallest_input": "key='' (and baseline key='pineapple') on fruits_dictionary",
        "expected_outcome": "in -> False, not in -> True, .get(key) -> None (no exception)",
    },
    {
        "branch_id": "total_empty_dict_contract",
        "kind": "total_empty_case",
        "source_lines": "#L18",
        "source_snippet": "A pair of braces creates an empty dictionary: {}.",
        "smallest_input": "empty_dict={}, key=''",
        "expected_outcome": "len({}) == 0, list({}) == [], '' in {} is False, {}.get('') is None",
    },
    {
        "branch_id": "missing_key_subscript_lookup",
        "kind": "raise_key_error",
        "source_lines": "#L36-L38",
        "source_snippet": "assert fruits_dictionary['apple'] == 'green'",
        "smallest_input": "key='' (and 'pineapple') on fruits_dictionary; key='' on {}",
        "expected_outcome": (
            "raises KeyError(key); caller dict unchanged; valid lookup succeeds after"
        ),
    },
    {
        "branch_id": "missing_key_deletion",
        "kind": "raise_key_error",
        "source_lines": "#L57",
        "source_snippet": "del fruits_dictionary['pineapple']",
        "smallest_input": "del fruits_dictionary[''] and repeat del fruits_dictionary['pineapple']",
        "expected_outcome": "raises KeyError(key); caller dict unchanged; valid ops succeed after",
    },
    {
        "branch_id": "unhashable_list_key_rejection",
        "kind": "reject_type_error",
        "source_lines": "#L13-L15",
        "source_snippet": "You can't use lists as keys",
        "smallest_input": "bad_list=[] across [], in, .get, []=, del, and {k: 'x'}",
        "expected_outcome": "raises TypeError(\"unhashable type: 'list'\"); dict & list unchanged",
    },
    {
        "branch_id": "unhashable_mutable_tuple_key_rejection",
        "kind": "reject_type_error",
        "source_lines": "#L12-L13",
        "source_snippet": "if a tuple contains any mutable object ... cannot be used as a key",
        "smallest_input": "bad_tuple=([],) across [], in, .get, []=, del, and {k: 'x'}",
        "expected_outcome": "raises TypeError(\"unhashable type: 'list'\"); dict & tuple unchanged",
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
                args = [*args[:idx], *split_arg, *args[idx + 1:]]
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


def run_focused_pytest(repo_root, target_python, env_info):
    """Run pytest focused exclusively on src/data_types/test_dictionaries.py."""
    use_shim = bool(
        env_info.get("py_pkg_version") and env_info.get("bundled_py_shim_exists")
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
        junit_path = Path(tmp_dir) / "junit.xml"
        pytest_args = ["-v", f"--junitxml={junit_path}", TARGET_RELPATH]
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


def check_ast_and_branch_contract(target_path):
    """Verify public interface, anchors, and documented source-line branches."""
    source = target_path.read_text(encoding="utf-8")
    lines = source.splitlines()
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
        raise AssertionError("test_dictionary() must keep zero-parameter signature")

    for anchor in REQUIRED_ANCHOR_SNIPPETS:
        if anchor not in source:
            raise AssertionError(f"Missing required anchor line: {anchor!r}")

    if "assert 'pineapple' not in fruits_dictionary" not in lines[41]:
        raise AssertionError(f"Expected absent-key check at #L42, got {lines[41]!r}")
    if "del fruits_dictionary['pineapple']" not in lines[56]:
        raise AssertionError(f"Expected delete check at #L57, got {lines[56]!r}")

    return {
        "test_dictionary_lineno": fn_node.lineno,
        "zero_arg_signature": zero_arg_signature,
        "anchors_present": True,
        "line_42_absent_check": lines[41].strip(),
        "line_57_delete_check": lines[56].strip(),
        "defined_test_functions": sorted(
            name for name in functions if name.startswith("test_")
        ),
    }


def import_target_module_isolated(repo_root):
    """Import only src.data_types.test_dictionaries and verify no sibling modules load."""
    repo_str = str(repo_root)
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
    before = {name for name in sys.modules if name.startswith("src")}
    module = importlib.import_module(TARGET_MODULE_NAME)
    after = {name for name in sys.modules if name.startswith("src")}
    newly_loaded = sorted(after - before)
    allowed = {"src", "src.data_types", TARGET_MODULE_NAME}
    unexpected = [name for name in newly_loaded if name not in allowed]
    if unexpected:
        raise AssertionError(f"Unexpected src modules imported: {unexpected!r}")
    return module, newly_loaded


def exact_value_and_type_match(actual, expected):
    """Compare values and exact runtime types (preventing bool/int conflation)."""
    return (
        actual == expected
        and type(actual) is type(expected)
    )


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
    """Execute explicit anchor, neighbor, absent-result, failure, and recovery checks."""
    checks = []
    failures = []

    def _record(check_id, category, inputs_repr, expected, fn):
        try:
            actual = fn()
            passed = exact_value_and_type_match(actual, expected)
        except Exception as exc:  # noqa: BLE001
            actual = f"EXCEPTION: {exc!r}"
            passed = False
        checks.append(
            make_check_record(check_id, category, inputs_repr, expected, actual, passed)
        )
        if not passed:
            failures.append(
                f"{check_id} ({inputs_repr}): expected {expected!r} "
                f"({type(expected).__name__}), got {actual!r} ({type(actual).__name__})"
            )

    def _record_exception(check_id, category, inputs_repr, expected_exc_type, expected_substr, fn):
        try:
            result = fn()
            actual = f"NO_EXCEPTION: {result!r}"
            passed = False
        except Exception as exc:  # noqa: BLE001
            actual = f"{type(exc).__name__}: {exc}"
            passed = type(exc) is expected_exc_type and expected_substr in str(exc)
        expected_desc = f"{expected_exc_type.__name__}({expected_substr!r})"
        checks.append(
            make_check_record(
                check_id, category, inputs_repr, expected_desc, actual, passed
            )
        )
        if not passed:
            failures.append(
                f"{check_id} ({inputs_repr}): expected {expected_desc}, got {actual!r}"
            )

    anchor_pairs = module.ANCHOR_FRUIT_PAIRS
    fruits = module.build_fruits_dictionary()

    # 1. Source anchors & independent oracle cross-check.
    _record(
        "anchor_isinstance_dict",
        "source_anchor",
        "isinstance(fruits_dictionary, dict)",
        True,
        lambda: isinstance(fruits, dict),
    )
    _record(
        "anchor_apple_green",
        "source_anchor",
        "fruits_dictionary['apple']",
        "green",
        lambda: fruits["apple"],
    )
    _record(
        "anchor_apple_oracle",
        "source_anchor_oracle",
        "independent_dict_query(ANCHOR_FRUIT_PAIRS, 'apple')",
        "green",
        lambda: module.independent_dict_query(anchor_pairs, "apple"),
    )
    _record(
        "anchor_banana_yellow",
        "source_anchor",
        "fruits_dictionary['banana']",
        "yellow",
        lambda: fruits["banana"],
    )
    _record(
        "anchor_banana_oracle",
        "source_anchor_oracle",
        "independent_dict_query(ANCHOR_FRUIT_PAIRS, 'banana')",
        "yellow",
        lambda: module.independent_dict_query(anchor_pairs, "banana"),
    )

    # 2. Derived neighboring supported inputs & independent calculations.
    _record(
        "neighbor_cherry_red",
        "derived_neighbor",
        "fruits_dictionary['cherry']",
        "red",
        lambda: fruits["cherry"],
    )
    _record(
        "neighbor_cherry_oracle",
        "derived_neighbor_oracle",
        "independent_dict_query(ANCHOR_FRUIT_PAIRS, 'cherry')",
        "red",
        lambda: module.independent_dict_query(anchor_pairs, "cherry"),
    )
    neighbor_pairs = anchor_pairs + (("date", "brown"),)
    neighbor_dict = dict(fruits, date="brown")
    _record(
        "neighbor_stepped_date",
        "derived_neighbor",
        "dict(fruits_dictionary, date='brown')['date']",
        "brown",
        lambda: neighbor_dict["date"],
    )
    _record(
        "neighbor_stepped_date_oracle",
        "derived_neighbor_oracle",
        "independent_dict_query(neighbor_pairs, 'date')",
        "brown",
        lambda: module.independent_dict_query(neighbor_pairs, "date"),
    )
    _record(
        "neighbor_stepped_key_order",
        "derived_neighbor",
        "list(dict(fruits_dictionary, date='brown'))",
        ["cherry", "apple", "banana", "date"],
        lambda: list(neighbor_dict),
    )
    _record(
        "neighbor_immutable_tuple_key",
        "derived_neighbor",
        "{(1,): 'one'}[(1,)]",
        "one",
        lambda: {(1,): "one"}[(1,)],
    )

    # 3. Total absent-result and empty-dictionary contract cases (#L42, #L18).
    _record(
        "absent_empty_str_in_fruits",
        "total_absent_result",
        "'' in fruits_dictionary",
        False,
        lambda: "" in fruits,
    )
    _record(
        "absent_pineapple_not_in_fruits",
        "total_absent_result",
        "'pineapple' not in fruits_dictionary",
        True,
        lambda: "pineapple" not in fruits,
    )
    _record(
        "absent_empty_str_get_none",
        "total_absent_result",
        "fruits_dictionary.get('')",
        None,
        lambda: fruits.get(""),
    )
    _record(
        "absent_pineapple_get_fallback",
        "total_absent_result",
        "fruits_dictionary.get('pineapple', 'missing')",
        "missing",
        lambda: fruits.get("pineapple", "missing"),
    )
    _record(
        "empty_dict_len",
        "total_empty_case",
        "len({})",
        0,
        lambda: len({}),
    )
    _record(
        "empty_dict_get_none",
        "total_empty_case",
        "{}.get('')",
        None,
        lambda: {}.get(""),
    )

    # 4. Missing-key subscript & deletion failure cases (#L36-L38, #L57) + state/recovery.
    caller_dict = module.build_fruits_dictionary()
    caller_id = id(caller_dict)
    _record_exception(
        "fail_subscript_empty_key",
        "raise_key_error",
        "caller_dict[''] (#L36-L38)",
        KeyError,
        "''",
        lambda: caller_dict[""],
    )
    _record_exception(
        "fail_subscript_pineapple_key",
        "raise_key_error",
        "caller_dict['pineapple'] (#L36-L38)",
        KeyError,
        "'pineapple'",
        lambda: caller_dict["pineapple"],
    )
    _record_exception(
        "fail_delete_empty_key",
        "raise_key_error",
        "del caller_dict[''] (#L57)",
        KeyError,
        "''",
        lambda: caller_dict.__delitem__(""),
    )
    _record_exception(
        "fail_delete_pineapple_key",
        "raise_key_error",
        "del caller_dict['pineapple'] (#L57)",
        KeyError,
        "'pineapple'",
        lambda: caller_dict.__delitem__("pineapple"),
    )
    _record(
        "caller_state_after_key_errors",
        "state_preservation",
        "[id preserved, exact items, exact key order]",
        [
            True,
            [("cherry", "red"), ("apple", "green"), ("banana", "yellow")],
            ["cherry", "apple", "banana"],
        ],
        lambda: [
            id(caller_dict) == caller_id,
            list(caller_dict.items()),
            list(caller_dict),
        ],
    )
    _record(
        "valid_lookup_after_key_errors",
        "post_failure_recovery",
        "caller_dict['apple'] after KeyError cases",
        "green",
        lambda: caller_dict["apple"],
    )

    # 5. Unhashable key rejection (#L11-L15) + caller-state preservation + valid call after.
    bad_list = []
    bad_tuple = ([],)
    bad_list_id = id(bad_list)
    bad_tuple_id = id(bad_tuple)
    _record_exception(
        "fail_unhashable_list_subscript",
        "reject_type_error",
        "caller_dict[[]] (#L13-L15)",
        TypeError,
        "unhashable type",
        lambda: caller_dict[bad_list],
    )
    _record_exception(
        "fail_unhashable_list_in",
        "reject_type_error",
        "[] in caller_dict (#L13-L15, #L41)",
        TypeError,
        "unhashable type",
        lambda: bad_list in caller_dict,
    )
    _record_exception(
        "fail_unhashable_tuple_subscript",
        "reject_type_error",
        "caller_dict[([],)] (#L12-L13)",
        TypeError,
        "unhashable type",
        lambda: caller_dict[bad_tuple],
    )
    _record_exception(
        "fail_unhashable_tuple_literal",
        "reject_type_error",
        "{([],): 'x'} (#L12-L13)",
        TypeError,
        "unhashable type",
        lambda: {bad_tuple: "x"},
    )
    _record(
        "caller_state_after_type_errors",
        "state_preservation",
        "[dict id preserved, items, bad_list intact, bad_tuple intact]",
        [
            True,
            [("cherry", "red"), ("apple", "green"), ("banana", "yellow")],
            True,
            True,
        ],
        lambda: [
            id(caller_dict) == caller_id,
            list(caller_dict.items()),
            bad_list == [] and id(bad_list) == bad_list_id,
            bad_tuple == ([],) and id(bad_tuple) == bad_tuple_id,
        ],
    )
    _record(
        "valid_test_dictionary_after_failures",
        "post_failure_recovery",
        "test_dictionary() after all failure cases",
        None,
        lambda: module.test_dictionary(),
    )

    # 6. Execute all target module test_* functions inside mocked external I/O.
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
            "- **External I/O Mocking:** Imported only `src.data_types.test_dictionaries` "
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
        "## Named Source Branches Exercised",
        "",
        "| Branch ID | Kind | Source Line(s) | Smallest Input | Expected Outcome |",
        "| --- | --- | --- | --- | --- |",
    ]
    for branch in BRANCH_INVENTORY:
        lines.append(
            f"| `{branch['branch_id']}` | `{branch['kind']}` | `{branch['source_lines']}` "
            f"| `{branch['smallest_input']}` | {branch['expected_outcome']} |"
        )

    lines.extend([
        "",
        "## Explicit Contract, Absent-Result, Failure & Recovery Checks",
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


def main():
    """Run all checks, write work/R30-T008 evidence, and return 0 iff all pass."""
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

    ast_result = check_ast_and_branch_contract(target_path)
    ast_ok = (
        ast_result["test_dictionary_lineno"] == 24
        and ast_result["zero_arg_signature"]
        and ast_result["anchors_present"]
        and all(
            name in ast_result["defined_test_functions"] for name in REQUIRED_TEST_NAMES
        )
    )
    checks.append(
        make_check_record(
            "ast_interface_and_branches",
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
                ["src", "src.data_types", TARGET_MODULE_NAME],
                loaded_src_modules,
                all(
                    name in {"src", "src.data_types", TARGET_MODULE_NAME}
                    for name in loaded_src_modules
                ),
            )
        )
        runtime_checks, runtime_failures = run_explicit_contract_checks(module)
        checks.extend(runtime_checks)
        failures.extend(runtime_failures)

    passed_count = sum(1 for item in checks if item["passed"])
    total_count = len(checks)
    overall_ok = not failures and passed_count == total_count

    evidence = {
        "task_id": TASK_ID,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "overall_verdict": "PASS" if overall_ok else "FAIL",
        "tool_versions": tool_versions,
        "baseline_contract": BASELINE_CONTRACT,
        "branch_inventory": list(BRANCH_INVENTORY),
        "ast_contract": ast_result,
        "native_pytest": native_pytest,
        "summary": {
            "total": total_count,
            "passed": passed_count,
            "failed": total_count - passed_count,
        },
        "failures": failures,
        "checks": checks,
    }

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
