"""Automated verification runner for coursework task R30-T005.

Executes focused pytest tests on src/standard_libraries/test_glob.py using the project
test configuration, imports and invokes only that target module with external I/O
mocked/blocked, verifies explicit expected-vs-actual anchor, neighboring, dependency-
injection, and fresh-isolation checks, writes structured evidence to work/R30-T005/,
and exits non-zero if any check or pytest assertion fails.
"""

import ast
import builtins
import configparser
from contextlib import contextmanager
from datetime import datetime, timezone
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import platform
import posixpath
import re
import shlex
import shutil
import socket
import subprocess
import sys
import sysconfig
import tempfile
from unittest.mock import patch
import xml.etree.ElementTree as ET


TASK_ID = "R30-T005"
TARGET_TEST_RELPATH = "src/standard_libraries/test_glob.py"
SOURCE_ANCHOR_SNIPPET = (
    "assert sorted(glob.glob('src/standard_libraries/glob_files/*.txt')) == sorted(["
)
ANCHOR_PATTERN = "src/standard_libraries/glob_files/*.txt"
ANCHOR_EXPECTED = [
    "src/standard_libraries/glob_files/first_file.txt",
    "src/standard_libraries/glob_files/second_file.txt",
]

CONTROLLED_STATE = {
    "src/standard_libraries/glob_files": (
        "first_file.txt",
        "second_file.txt",
        "notes.md",
        ".hidden.txt",
    ),
}

EXPECTED_REVIEWED_CASES = (
    (
        "anchor_txt_wildcard",
        "source_anchor",
        "src/standard_libraries/glob_files/*.txt",
        (
            "src/standard_libraries/glob_files/first_file.txt",
            "src/standard_libraries/glob_files/second_file.txt",
        ),
    ),
    (
        "neighbor_first_prefix",
        "derived_neighbor",
        "src/standard_libraries/glob_files/first_*.txt",
        ("src/standard_libraries/glob_files/first_file.txt",),
    ),
    (
        "neighbor_second_prefix",
        "derived_neighbor",
        "src/standard_libraries/glob_files/second_*.txt",
        ("src/standard_libraries/glob_files/second_file.txt",),
    ),
    (
        "neighbor_single_char_qmark",
        "derived_neighbor",
        "src/standard_libraries/glob_files/?????_file.txt",
        ("src/standard_libraries/glob_files/first_file.txt",),
    ),
    (
        "neighbor_nonmatching_py_ext",
        "derived_neighbor",
        "src/standard_libraries/glob_files/*.py",
        (),
    ),
    (
        "neighbor_matching_md_ext",
        "derived_neighbor",
        "src/standard_libraries/glob_files/*.md",
        ("src/standard_libraries/glob_files/notes.md",),
    ),
)

BASELINE_CONTRACT = {
    "target_file": TARGET_TEST_RELPATH,
    "baseline_symbol": "test_glob() [near line 11]",
    "updated_symbol": "test_glob(glob_fn=None)",
    "public_inputs_and_defaults": (
        "Baseline `test_glob()` accepted zero parameters `()` and hardcoded the relative "
        "wildcard pattern `'src/standard_libraries/glob_files/*.txt'`. Updated "
        "`test_glob(glob_fn=None)` preserves zero-argument callers via default `glob_fn=None` "
        "while allowing explicit dependency injection of a `glob`-compatible callable."
    ),
    "return_values": (
        "`test_glob(...)` returns `None` once the sorted glob assertion passes and raises "
        "`AssertionError` on mismatch. Underlying `glob.glob(pattern)` returns `list[str]` "
        "of matched pathnames in filesystem entry order, normalized via `sorted(...)`."
    ),
    "mutation_behavior": (
        "Does not mutate module globals, caller arguments, or disk files. However, baseline "
        "`test_glob()` is NOT pure because its result depends on mutable external "
        "filesystem directory state and current working directory (`os.getcwd()`)."
    ),
    "observable_dependencies": (
        "1) Standard library `glob` module (`glob.glob`); "
        "2) OS filesystem directory traversal/stat I/O (`os.scandir`, `os.listdir`, "
        "`os.stat`, `os.lstat`) and process working directory (`os.getcwd()`) for the "
        "relative path `'src/standard_libraries/glob_files/*.txt'`. "
        "No network access, no real user account, no GUI interaction, no wall-clock time, "
        "and no randomness."
    ),
}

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


def runner_independent_glob_oracle(entries_by_dir, pattern):
    """Independently compute sorted matches using regex translation (no glob/fnmatch)."""
    directory, file_pattern = posixpath.split(pattern)
    regex_parts = ["^"]
    for char in file_pattern:
        if char == "*":
            regex_parts.append("[^/]*")
        elif char == "?":
            regex_parts.append("[^/]")
        else:
            regex_parts.append(re.escape(char))
    regex_parts.append("$")
    compiled = re.compile("".join(regex_parts))

    matches = []
    for entry in entries_by_dir.get(directory, ()):
        if entry.startswith(".") and not file_pattern.startswith("."):
            continue
        if compiled.match(entry):
            matches.append(posixpath.join(directory, entry) if directory else entry)
    return sorted(matches)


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
    """Run focused pytest targeting only src/standard_libraries/test_glob.py."""
    if invocation["mode"] == "failed":
        cmd = invocation["cmd_prefix"] + [
            "-v",
            "-p",
            "no:cacheprovider",
            TARGET_TEST_RELPATH,
        ]
        return {
            "command": shlex.join(cmd),
            "command_argv": cmd,
            "cwd": str(repo_root),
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
            "stderr": invocation["startup_error"] or "pytest startup failed",
        }

    with tempfile.TemporaryDirectory() as tmpdir:
        junit_path = Path(tmpdir) / "junit.xml"
        cmd = invocation["cmd_prefix"] + [
            "-v",
            "-p",
            "no:cacheprovider",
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
        case["name"] == "test_glob" and case["status"] == "passed"
        for case in summary["cases"]
    )
    passed = (
        proc.returncode == 0
        and nonzero_count
        and target_test_executed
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
        "target_test_executed": target_test_executed,
        "failures": summary["failures"],
        "errors": summary["errors"],
        "skipped": summary["skipped"],
        "cases": summary["cases"],
        "passed": passed,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def exact_match(actual, expected):
    """Compare values with exact bool/type distinction."""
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


def check_flake8_line_length(repo_root):
    """Verify target file satisfies .flake8 max-line-length."""
    cfg = configparser.ConfigParser()
    cfg.read(repo_root / ".flake8", encoding="utf-8")
    max_limit = cfg.getint("flake8", "max-line-length", fallback=100)
    target_text = (repo_root / TARGET_TEST_RELPATH).read_text(encoding="utf-8")
    offending = [
        {"line": idx, "length": len(line)}
        for idx, line in enumerate(target_text.splitlines(), start=1)
        if len(line) > max_limit
    ]
    return {"max_allowed_limit": max_limit, "offending_lines": offending}


def check_ast_anchor_contract(repo_root):
    """Verify source anchor, default parameter preservation, and explicit expected values."""
    target_source = (repo_root / TARGET_TEST_RELPATH).read_text(encoding="utf-8")
    tree = ast.parse(target_source)
    test_glob_node = next(
        (
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "test_glob"
        ),
        None,
    )
    if test_glob_node is None:
        return {"verified": False, "reason": "test_glob function missing"}

    args = test_glob_node.args
    has_default_preserving_callers = (
        len(args.args) == 1
        and args.args[0].arg == "glob_fn"
        and len(args.defaults) == 1
        and isinstance(args.defaults[0], ast.Constant)
        and args.defaults[0].value is None
    )
    has_verbatim_anchor = SOURCE_ANCHOR_SNIPPET in target_source
    anchor_assert_found = any(
        isinstance(node, ast.Assert)
        and "glob.glob('src/standard_libraries/glob_files/*.txt')" in ast.unparse(node)
        and "first_file.txt" in ast.unparse(node)
        and "second_file.txt" in ast.unparse(node)
        for node in ast.walk(test_glob_node)
    )
    verified = (
        has_default_preserving_callers and has_verbatim_anchor and anchor_assert_found
    )
    return {
        "verified": verified,
        "has_default_preserving_callers": has_default_preserving_callers,
        "has_verbatim_anchor": has_verbatim_anchor,
        "anchor_assert_found": anchor_assert_found,
    }


def load_only_target_module(repo_root):
    """Import only src/standard_libraries/test_glob.py and inspect loaded modules."""
    target_path = repo_root / TARGET_TEST_RELPATH
    before_modules = set(sys.modules)
    spec = importlib.util.spec_from_file_location("target_test_glob", target_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module from {target_path}")
    module = importlib.util.module_from_spec(spec)
    with (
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
    """Execute static, isolation, mocked-I/O, neighbor, and repeatability checks."""
    results = [
        evaluate_case(
            "flake8_line_length",
            "static_style",
            "Verify line lengths stay within .flake8 max-line-length=100",
            TARGET_TEST_RELPATH,
            {"max_allowed_limit": 100, "offending_lines": []},
            lambda: check_flake8_line_length(repo_root),
        ),
        evaluate_case(
            "ast_anchor_contract",
            "static_ast",
            "Verify test_glob default parameter and verbatim anchor assertion",
            TARGET_TEST_RELPATH,
            {
                "verified": True,
                "has_default_preserving_callers": True,
                "has_verbatim_anchor": True,
                "anchor_assert_found": True,
            },
            lambda: check_ast_anchor_contract(repo_root),
        ),
    ]

    mod, unexpected_repo_modules = load_only_target_module(repo_root)
    results.append(
        evaluate_case(
            "isolated_module_import",
            "isolation",
            "Import only src/standard_libraries/test_glob.py with zero sibling src imports",
            f"spec_from_file_location({TARGET_TEST_RELPATH!r})",
            [],
            lambda: unexpected_repo_modules,
        )
    )

    with block_external_io():
        def _probe_unmocked_io_guard():
            try:
                mod.test_glob()
            except AssertionError as exc:
                return "Blocked unmocked external I/O" in str(exc)
            return False

        results.append(
            evaluate_case(
                "unmocked_io_guard_active",
                "mock_guard",
                "Confirm unmocked test_glob() hits the external I/O guard",
                "test_glob() with real FS blocked and glob.glob unmocked",
                True,
                _probe_unmocked_io_guard,
            )
        )

        def _run_mocked_default_caller():
            log = []
            controlled = mod.make_controlled_glob(
                CONTROLLED_STATE,
                raw_order="forward",
                call_log=log,
            )
            with patch.object(mod.glob, "glob", side_effect=controlled):
                ret = mod.test_glob()
            return [ret, log]

        results.append(
            evaluate_case(
                "default_caller_mocked_glob",
                "mocked_dependency",
                "Run zero-arg test_glob() with glob.glob mocked and disk I/O blocked",
                "patch.object(glob, 'glob', controlled) -> test_glob()",
                [None, [(ANCHOR_PATTERN, tuple(ANCHOR_EXPECTED))]],
                _run_mocked_default_caller,
            )
        )

        def _run_injected_reverse_caller():
            log = []
            controlled = mod.make_controlled_glob(
                CONTROLLED_STATE,
                raw_order="reverse",
                call_log=log,
            )
            ret = mod.test_glob(glob_fn=controlled)
            return [ret, log]

        results.append(
            evaluate_case(
                "injected_dependency_reverse_order",
                "dependency_injection",
                "Run test_glob(glob_fn=...) with reverse directory order",
                "test_glob(glob_fn=reverse_controlled_glob)",
                [
                    None,
                    [
                        (
                            ANCHOR_PATTERN,
                            (
                                "src/standard_libraries/glob_files/second_file.txt",
                                "src/standard_libraries/glob_files/first_file.txt",
                            ),
                        ),
                    ],
                ],
                _run_injected_reverse_caller,
            )
        )

        for case_id, category, pattern, expected_tuple in EXPECTED_REVIEWED_CASES:
            expected_sorted = sorted(expected_tuple)

            def _eval_case(pat=pattern):
                oracle_out = runner_independent_glob_oracle(CONTROLLED_STATE, pat)
                mod_oracle_out = mod.independent_glob_filter(CONTROLLED_STATE, pat)
                controlled = mod.make_controlled_glob(CONTROLLED_STATE, raw_order="reverse")
                actual_out = sorted(controlled(pat))
                assert oracle_out == mod_oracle_out, (
                    f"oracle divergence: {oracle_out!r} vs {mod_oracle_out!r}"
                )
                return actual_out

            results.append(
                evaluate_case(
                    case_id,
                    category,
                    f"Verify controlled glob and independent oracle on {pattern}",
                    f"pattern={pattern!r} under CONTROLLED_STATE",
                    expected_sorted,
                    _eval_case,
                )
            )

        def _run_fresh_twice_and_post_neighbor():
            fresh_one = mod.make_controlled_glob(CONTROLLED_STATE, raw_order="forward")
            fresh_two = mod.make_controlled_glob(CONTROLLED_STATE, raw_order="reverse")
            ret_one = mod.test_glob(glob_fn=fresh_one)
            out_one = sorted(fresh_one(ANCHOR_PATTERN))
            ret_two = mod.test_glob(glob_fn=fresh_two)
            out_two = sorted(fresh_two(ANCHOR_PATTERN))

            mutable_dir = {
                "src/standard_libraries/glob_files": [
                    "first_file.txt",
                    "second_file.txt",
                    "notes.md",
                    ".hidden.txt",
                ],
            }
            shared_controlled = mod.make_controlled_glob(mutable_dir, raw_order="reverse")
            mutable_dir["src/standard_libraries/glob_files"].append("leaked.txt")
            prior_neighbor = sorted(
                shared_controlled("src/standard_libraries/glob_files/first_*.txt")
            )
            raw_prior = shared_controlled("src/standard_libraries/glob_files/first_*.txt")
            raw_prior.append("src/standard_libraries/glob_files/tampered.txt")
            ret_after = mod.test_glob(glob_fn=shared_controlled)
            out_after = sorted(shared_controlled(ANCHOR_PATTERN))
            return [
                ret_one,
                out_one,
                ret_two,
                out_two,
                prior_neighbor,
                ret_after,
                out_after,
            ]

        results.append(
            evaluate_case(
                "fresh_twice_and_post_neighbor_isolation",
                "repeatability_isolation",
                "Run anchor twice in fresh isolated states and once after another valid input",
                "fresh_one -> fresh_two -> first_*.txt + mutation -> anchor",
                [
                    None,
                    ANCHOR_EXPECTED,
                    None,
                    ANCHOR_EXPECTED,
                    ["src/standard_libraries/glob_files/first_file.txt"],
                    None,
                    ANCHOR_EXPECTED,
                ],
                _run_fresh_twice_and_post_neighbor,
            )
        )

        def _run_module_mocked_tests():
            mod.test_glob_with_controlled_dependency_and_mock()
            mod.test_glob_neighboring_supported_inputs()
            mod.test_glob_fresh_isolated_runs_and_input_isolation()
            return True

        results.append(
            evaluate_case(
                "module_self_tests_under_mocked_io",
                "module_tests_mocked_io",
                "Invoke target module's controlled/mocked test functions with external I/O blocked",
                "test_glob_*() inside block_external_io()",
                True,
                _run_module_mocked_tests,
            )
        )

    return results


def format_markdown_report(evidence):
    """Build markdown verification report from structured evidence."""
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
        f"- **`python3` (runner):** `{tools['python3_version']}` (`{tools['python3_executable']}`)",
        f"- **`pytest`:** `{tools['pytest_version_output']}` "
        f"(Python `{tools['pytest_python_version']}` at `{tools['pytest_python_executable']}`)",
        f"- **Command Executed:** `{pytest_res['command']}`",
        f"- **Exit Code:** `{pytest_res['returncode']}`",
        f"- **Tests Executed:** `{pytest_res['test_count']}` "
        f"(failures={pytest_res['failures']}, errors={pytest_res['errors']}, "
        f"skipped={pytest_res['skipped']})",
        f"- **External I/O Mocking:** Only `{TARGET_TEST_RELPATH}` imported in-process; "
        "`builtins.open`, `builtins.input`, `builtins.print`, `os.scandir`, `os.listdir`, "
        "`os.stat`, `os.lstat`, `os.getcwd`, and `socket.socket` patched to fail on unmocked "
        "calls while `glob.glob` / `glob_fn` ran against controlled in-memory state.",
        "",
        "## Baseline Contract & Observable Dependencies",
        "",
        f"- **Baseline / Updated Symbol:** `{evidence['baseline_contract']['baseline_symbol']}` "
        f"-> `{evidence['baseline_contract']['updated_symbol']}`",
        f"- **Public Inputs & Defaults:** "
        f"{evidence['baseline_contract']['public_inputs_and_defaults']}",
        f"- **Return Values:** {evidence['baseline_contract']['return_values']}",
        f"- **Mutation Behavior:** {evidence['baseline_contract']['mutation_behavior']}",
        f"- **Observable Dependencies:** "
        f"{evidence['baseline_contract']['observable_dependencies']}",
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
    """Persist structured JSON and markdown evidence files into work/R30-T005/."""
    work_dir.mkdir(parents=True, exist_ok=True)
    json_path = work_dir / "evidence.json"
    md_path = work_dir / "report.md"
    json_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(format_markdown_report(evidence), encoding="utf-8")
    return json_path, md_path


def main():
    """Execute focused pytest and mocked-I/O checks, save evidence, and return status code."""
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]

    target_python, pytest_bin, _shebang = resolve_target_python()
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
            "expected": "all checks executed",
            "expected_repr": "'all checks executed'",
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
            f"  [{tag}] {item['category']} | {item['inputs']} -> "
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
