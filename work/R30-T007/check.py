"""Automated verification runner for coursework task R30-T007.

Executes focused pytest checks on src/operators/test_bitwise.py using the project test
configuration, imports and invokes only the target module with external I/O mocked,
compares hand-calculated intermediate states against a sys.settrace execution trace,
executes the docstring worked example and asserts its displayed output, cross-checks
source anchors and derived neighboring inputs against an independent bit-level oracle,
saves structured evidence to work/R30-T007/, and exits non-zero if any check fails.
"""

import ast
import builtins
import configparser
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timezone
import doctest
import importlib.metadata
import importlib.util
import io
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


TASK_ID = "R30-T007"
TARGET_RELPATH = "src/operators/test_bitwise.py"
TARGET_MODULE_NAME = "src.operators.test_bitwise"
TARGET_FUNCTION_NAME = "test_bitwise_operators"

BASELINE_CONTRACT = {
    "target_file": TARGET_RELPATH,
    "target_symbol": "test_bitwise_operators() [near line 9]",
    "public_inputs": (
        "Zero-parameter test function `()`. Internally uses integer anchor literals "
        "`5` (`0b0101`) and `3` (`0b0011`) for `&`, `|`, `^`/`^=`, unary `5` for `~`, "
        "and `(5, 1)` / `(5, 2)` for `>>` and `<<`."
    ),
    "result": (
        "Returns `None` after asserting all 8 bitwise checks (`5 & 3 == 1`, `5 | 3 == 7`, "
        "`~5 == -6`, `5 ^ 3 == 6`, `5 >> 1 == 2`, `5 >> 2 == 1`, `5 << 1 == 10`, "
        "`5 << 2 == 20`); raises `AssertionError` on any mismatch."
    ),
    "mutation_behavior": (
        "No module-global or external mutation. Inside the local frame, `number` is bound "
        "to `5` (`0b0101`) and then decisively rebound via `number ^= 3` to `6` (`0b0110`), "
        "which persists through the remaining shift checks until `test_bitwise_operators()` "
        "returns `None`."
    ),
    "external_dependencies": (
        "None. Zero imports in baseline; uses only built-in integer bitwise operators and "
        "`assert` with no file, network, clock, randomness, or stdin/stdout I/O."
    ),
}

REQUIRED_ANCHOR_COMMENTS = (
    "assert 5 & 3 == 1  # 0b0001",
    "assert 5 | 3 == 7  # 0b0111",
    "assert ~5 == -6",
)

EXPECTED_HAND_TRACE = [
    ("assert 5 & 3 == 1  # 0b0001", {}),
    ("assert 5 | 3 == 7  # 0b0111", {}),
    ("assert ~5 == -6", {}),
    ("number = 5  # 0b0101", {}),
    ("number ^= 3  # 0b0011", {"number": 5}),
    ("assert 5 ^ 3 == 6  # 0b0110", {"number": 6}),
    ("assert 5 >> 1 == 2  # 0b0010", {"number": 6}),
    ("assert 5 >> 2 == 1  # 0b0001", {"number": 6}),
    ("assert 5 << 1 == 10  # 0b1010", {"number": 6}),
    ("assert 5 << 2 == 20  # 0b10100", {"number": 6}),
    ("return:assert 5 << 2 == 20  # 0b10100", {"number": 6}),
]

EXPECTED_DOCTEST_DISPLAYED_OUTPUTS = [
    {"source": "(f'{lhs:#06b}', f'{rhs:#06b}')", "expected_output": "('0b0101', '0b0011')\n"},
    {
        "source": "(lhs & rhs, f'{lhs & rhs:#06b}', lhs | rhs, f'{lhs | rhs:#06b}', ~lhs)",
        "expected_output": "(1, '0b0001', 7, '0b0111', -6)\n",
    },
    {"source": "(number, f'{number:#06b}')", "expected_output": "(6, '0b0110')\n"},
    {
        "source": "(neighbor & rhs, f'{neighbor & rhs:#06b}', neighbor | rhs, ~neighbor)",
        "expected_output": "(2, '0b0010', 7, -7)\n",
    },
    {"source": "repr(test_bitwise_operators())", "expected_output": "'None'\n"},
]

BITWISE_CASES = (
    # Executable source anchors (5, 3).
    ("anchor_and_5_3", "source_anchor", "&", 5, 3, 1),
    ("anchor_or_5_3", "source_anchor", "|", 5, 3, 7),
    ("anchor_not_5", "source_anchor", "~", 5, None, -6),
    # Remaining assertions in test_bitwise_operators().
    ("source_xor_5_3", "source_assertion", "^", 5, 3, 6),
    ("source_rshift_5_1", "source_assertion", ">>", 5, 1, 2),
    ("source_rshift_5_2", "source_assertion", ">>", 5, 2, 1),
    ("source_lshift_5_1", "source_assertion", "<<", 5, 1, 10),
    ("source_lshift_5_2", "source_assertion", "<<", 5, 2, 20),
    # Derived neighboring supported input (lhs = 5 + 1 = 6, rhs = 3).
    ("neighbor_and_6_3", "derived_neighbor", "&", 6, 3, 2),
    ("neighbor_or_6_3", "derived_neighbor", "|", 6, 3, 7),
    ("neighbor_not_6", "derived_neighbor", "~", 6, None, -7),
    ("neighbor_xor_6_3", "derived_neighbor", "^", 6, 3, 5),
    ("neighbor_rshift_6_1", "derived_neighbor", ">>", 6, 1, 3),
    ("neighbor_rshift_6_2", "derived_neighbor", ">>", 6, 2, 1),
    ("neighbor_lshift_6_1", "derived_neighbor", "<<", 6, 1, 12),
    ("neighbor_lshift_6_2", "derived_neighbor", "<<", 6, 2, 24),
    # Additional adjacent & small-domain boundary inputs.
    ("adjacent_and_4_3", "boundary_adjacent", "&", 4, 3, 0),
    ("adjacent_or_4_3", "boundary_adjacent", "|", 4, 3, 7),
    ("adjacent_not_4", "boundary_adjacent", "~", 4, None, -5),
    ("adjacent_and_5_2", "boundary_adjacent", "&", 5, 2, 0),
    ("zero_and_0_0", "boundary_zero", "&", 0, 0, 0),
    ("zero_or_0_0", "boundary_zero", "|", 0, 0, 0),
    ("zero_not_0", "boundary_zero", "~", 0, None, -1),
    ("zero_xor_0_0", "boundary_zero", "^", 0, 0, 0),
    ("neg_and_neg6_3", "boundary_negative", "&", -6, 3, 2),
    ("neg_or_neg6_3", "boundary_negative", "|", -6, 3, -5),
    ("neg_not_neg6", "boundary_negative", "~", -6, None, 5),
    ("neg_xor_neg6_3", "boundary_negative", "^", -6, 3, -7),
    ("neg_rshift_neg6_1", "boundary_negative", ">>", -6, 1, -3),
    ("neg_lshift_neg6_1", "boundary_negative", "<<", -6, 1, -12),
)

PYTHON_BITWISE_OPS = {
    "&": lambda lhs, rhs: lhs & rhs,
    "|": lambda lhs, rhs: lhs | rhs,
    "^": lambda lhs, rhs: lhs ^ rhs,
    "~": lambda lhs, _rhs: ~lhs,
    ">>": lambda lhs, rhs: lhs >> rhs,
    "<<": lambda lhs, rhs: lhs << rhs,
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


def _int_to_twos_complement_bits(value, width):
    """Convert signed int into little-endian two's-complement bits via divmod only."""
    modulus = 2 ** width
    unsigned = value % modulus
    bits = []
    for _ in range(width):
        unsigned, bit = divmod(unsigned, 2)
        bits.append(bit)
    return bits


def _twos_complement_bits_to_int(bits):
    """Convert little-endian two's-complement bit list back to signed int."""
    width = len(bits)
    total = 0
    for index, bit in enumerate(bits):
        total += bit * (2 ** index)
    sign_threshold = 2 ** (width - 1)
    if total >= sign_threshold:
        return total - (2 ** width)
    return total


def independent_bitwise_oracle(op_symbol, lhs, rhs=None):
    """Compute bitwise operations independently without &, |, ^, ~, >>, or <<."""
    if not (isinstance(lhs, int) and not isinstance(lhs, bool)):
        raise TypeError("lhs must be an exact int (not bool)")
    if op_symbol == "~":
        width = lhs.bit_length() + 2
        bits = _int_to_twos_complement_bits(lhs, width)
        inverted = [1 - bit for bit in bits]
        return _twos_complement_bits_to_int(inverted)

    if not (isinstance(rhs, int) and not isinstance(rhs, bool)):
        raise TypeError("rhs must be an exact int (not bool)")
    if op_symbol == ">>":
        if rhs < 0:
            raise ValueError("negative shift count")
        return lhs // (2 ** rhs)
    if op_symbol == "<<":
        if rhs < 0:
            raise ValueError("negative shift count")
        return lhs * (2 ** rhs)

    width = max(lhs.bit_length(), rhs.bit_length()) + 2
    lhs_bits = _int_to_twos_complement_bits(lhs, width)
    rhs_bits = _int_to_twos_complement_bits(rhs, width)
    if op_symbol == "&":
        out_bits = [a * b for a, b in zip(lhs_bits, rhs_bits)]
    elif op_symbol == "|":
        out_bits = [1 if (a + b) > 0 else 0 for a, b in zip(lhs_bits, rhs_bits)]
    elif op_symbol == "^":
        out_bits = [(a + b) % 2 for a, b in zip(lhs_bits, rhs_bits)]
    else:
        raise ValueError(f"Unsupported operator: {op_symbol}")
    return _twos_complement_bits_to_int(out_bits)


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


def run_focused_pytest(repo_root, target_python, env_info, extra_args=()):
    """Run pytest focused exclusively on src/operators/test_bitwise.py."""
    use_shim = bool(
        env_info.get("py_pkg_version") and env_info.get("bundled_py_shim_exists")
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
        junit_path = Path(tmp_dir) / "junit.xml"
        pytest_args = ["-v", *extra_args, f"--junitxml={junit_path}", TARGET_RELPATH]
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


def check_ast_and_doc_contract(target_path):
    """Verify public signature, anchor statements, and worked-example documentation."""
    source = target_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(target_path))
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    assert [fn.name for fn in functions] == [TARGET_FUNCTION_NAME], (
        f"Expected only public function {TARGET_FUNCTION_NAME!r}, "
        f"got {[fn.name for fn in functions]!r}"
    )
    fn_node = functions[0]
    args = fn_node.args
    zero_arg_signature = (
        not args.posonlyargs
        and not args.args
        and not args.kwonlyargs
        and args.vararg is None
        and args.kwarg is None
    )
    assert zero_arg_signature, "test_bitwise_operators() must keep zero-parameter signature"

    assert_nodes = [
        node for node in ast.walk(fn_node) if isinstance(node, ast.Assert)
    ]
    assert len(assert_nodes) == 8, f"Expected 8 assertions, found {len(assert_nodes)}"
    for anchor_line in REQUIRED_ANCHOR_COMMENTS:
        assert anchor_line in source, f"Missing required anchor line: {anchor_line!r}"

    docstring = ast.get_docstring(fn_node) or ""
    assert "from src.operators.test_bitwise import test_bitwise_operators" in docstring
    assert "number = 5; number ^= 3" in docstring
    assert "test_bitwise_operators()" in docstring
    return {
        "public_functions": [fn.name for fn in functions],
        "zero_arg_signature": zero_arg_signature,
        "assertion_count": len(assert_nodes),
        "anchors_present": True,
        "docstring_has_valid_import": True,
        "docstring_names_decisive_transition": True,
    }


def import_target_module_isolated(repo_root):
    """Import only src.operators.test_bitwise and verify no sibling src.* modules load."""
    repo_str = str(repo_root)
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
    before = {name for name in sys.modules if name.startswith("src")}
    module = importlib.import_module(TARGET_MODULE_NAME)
    after = {name for name in sys.modules if name.startswith("src")}
    newly_loaded = sorted(after - before)
    allowed = {"src", "src.operators", TARGET_MODULE_NAME}
    unexpected = [name for name in newly_loaded if name not in allowed]
    assert not unexpected, f"Unexpected src modules imported: {unexpected!r}"
    return module, newly_loaded


def run_traced_execution(target_fn, source_lines):
    """Trace test_bitwise_operators() line-by-line and capture intermediate locals."""
    captured = []
    target_code = target_fn.__code__

    def _tracer(frame, event, _arg):
        if frame.f_code is target_code and event in ("line", "return"):
            idx = frame.f_lineno - 1
            src_line = source_lines[idx].strip() if 0 <= idx < len(source_lines) else ""
            label = src_line if event == "line" else f"return:{src_line}"
            captured.append((label, dict(frame.f_locals)))
        return _tracer

    sys.settrace(_tracer)
    try:
        ret = target_fn()
    finally:
        sys.settrace(None)
    return captured, ret


class _CapturingDocTestRunner(doctest.DocTestRunner):
    """DocTestRunner subclass that records every example's expected and actual output."""

    def __init__(self):
        super().__init__(verbose=False)
        self.records = []

    def report_start(self, out, test, example):
        """Suppress default verbose output."""

    def report_success(self, out, test, example, got):
        """Record passing example and its actual displayed output."""
        self.records.append({
            "source": example.source.strip(),
            "expected": example.want,
            "actual": got,
            "status": "passed",
        })

    def report_failure(self, out, test, example, got):
        """Record failing example with expected vs actual output."""
        self.records.append({
            "source": example.source.strip(),
            "expected": example.want,
            "actual": got,
            "status": "failed",
        })
        super().report_failure(out, test, example, got)

    def report_unexpected_exception(self, out, test, example, exc_info):
        """Record unexpected exception raised during doctest example."""
        self.records.append({
            "source": example.source.strip(),
            "expected": example.want,
            "actual": f"EXCEPTION: {exc_info[1]!r}",
            "status": "error",
        })
        super().report_unexpected_exception(out, test, example, exc_info)


def find_module_doctests(module):
    """Discover non-empty doctest suites on the target module."""
    finder = doctest.DocTestFinder()
    tests = [test for test in finder.find(module) if test.examples]
    assert tests, "Expected at least one executable doctest worked example."
    return tests


def execute_and_assert_doctest(tests):
    """Run discovered doctests via DocTestRunner and assert displayed outputs."""
    runner = _CapturingDocTestRunner()
    output_buffer = io.StringIO()
    total_attempted = 0
    total_failed = 0
    with redirect_stdout(output_buffer):
        for test in tests:
            result = runner.run(test, out=output_buffer.write)
            total_attempted += result.attempted
            total_failed += result.failed

    assert total_attempted == 10, f"Expected 10 doctest steps, ran {total_attempted}"
    assert total_failed == 0, (
        f"Doctest failed ({total_failed}/{total_attempted}): {output_buffer.getvalue()}"
    )

    displayed_records = [
        {
            "source": rec["source"],
            "expected_output": rec["expected"],
            "actual_output": rec["actual"],
        }
        for rec in runner.records
        if rec["expected"]
    ]
    actual_for_assertion = [
        {"source": rec["source"], "expected_output": rec["actual_output"]}
        for rec in displayed_records
    ]
    assert actual_for_assertion == EXPECTED_DOCTEST_DISPLAYED_OUTPUTS, (
        f"Displayed doctest outputs mismatch:\n"
        f"expected={EXPECTED_DOCTEST_DISPLAYED_OUTPUTS!r}\n"
        f"actual={actual_for_assertion!r}"
    )
    return {
        "attempted": total_attempted,
        "failed": total_failed,
        "displayed_outputs": displayed_records,
    }


def execute_doctest_examples_mocked_io(tests):
    """Execute each doctest statement under strict block_external_io() and assert output."""
    ns = {}
    captured_outputs = []
    for test in tests:
        for example in test.examples:
            buf = io.StringIO()
            with redirect_stdout(buf):
                exec(compile(example.source, "<worked-example>", "single"), ns)
            got = buf.getvalue()
            if example.want:
                assert got == example.want, (
                    f"Mocked-I/O doctest output mismatch for {example.source.strip()!r}: "
                    f"expected {example.want!r}, got {got!r}"
                )
                captured_outputs.append({
                    "source": example.source.strip(),
                    "expected_output": example.want,
                    "actual_output": got,
                })
    return captured_outputs


def make_check_record(check_id, category, inputs_desc, expected, actual, passed):
    """Build a standardized explicit expected-vs-actual check dictionary."""
    return {
        "id": check_id,
        "category": category,
        "inputs": inputs_desc,
        "expected": repr(expected),
        "actual": repr(actual),
        "expected_type": type(expected).__name__,
        "actual_type": type(actual).__name__,
        "passed": bool(passed),
    }


def _md_cell(text):
    """Escape pipe characters so Markdown table cells stay aligned."""
    return str(text).replace("|", "\\|")


def build_markdown_report(evidence):
    """Render concise verification report markdown from structured evidence."""
    lines = [
        f"# Verification Report: {TASK_ID}",
        "",
        f"- **Timestamp (UTC):** {evidence['timestamp_utc']}",
        f"- **Overall Verdict:** {evidence['overall_verdict']}",
        f"- **Target File:** `{TARGET_RELPATH}`",
        "",
        "## Tool Versions & Native Pytest Run",
        "",
        f"- **`python3` (runner):** `{evidence['tool_versions']['runner_python_version']}` "
        f"(`{evidence['tool_versions']['runner_python_executable']}`)",
        f"- **`pytest`:** `{evidence['tool_versions']['pytest_version_output']}` "
        f"(Python `{evidence['tool_versions']['target_python_version']}` at "
        f"`{evidence['tool_versions']['target_python_executable']}`)",
        f"- **Native Pytest Command:** `{evidence['native_pytest']['command']}`",
        f"- **Native Pytest Result:** exit={evidence['native_pytest']['exit_code']}, "
        f"tests={evidence['native_pytest']['summary']['tests']} "
        f"(failures={evidence['native_pytest']['summary']['failures']}, "
        f"errors={evidence['native_pytest']['summary']['errors']}, "
        f"skipped={evidence['native_pytest']['summary']['skipped']})",
        f"- **Doctest Pytest Command:** `{evidence['doctest_pytest']['command']}`",
        f"- **Doctest Pytest Result:** exit={evidence['doctest_pytest']['exit_code']}, "
        f"tests={evidence['doctest_pytest']['summary']['tests']} "
        f"(failures={evidence['doctest_pytest']['summary']['failures']}, "
        f"errors={evidence['doctest_pytest']['summary']['errors']}, "
        f"skipped={evidence['doctest_pytest']['summary']['skipped']})",
        f"- **Linters:** `flake8` installed={evidence['tool_versions']['flake8_installed']}, "
        f"`pylint` installed={evidence['tool_versions']['pylint_installed']} "
        f"(static `.flake8` max-line-length=100 check verified directly)",
        "",
        "## Baseline Contract (Recorded Before Edits)",
        "",
        f"- **Target Symbol:** `{BASELINE_CONTRACT['target_symbol']}`",
        f"- **Public Inputs:** {BASELINE_CONTRACT['public_inputs']}",
        f"- **Result:** {BASELINE_CONTRACT['result']}",
        f"- **Mutation Behavior:** {BASELINE_CONTRACT['mutation_behavior']}",
        f"- **External Dependencies:** {BASELINE_CONTRACT['external_dependencies']}",
        "",
        "## Hand-Calculated Intermediate States vs Traced Execution",
        "",
        "- **Decisive State Transition:** Local namespace starts empty `{}` across `&`, `|`, "
        "and `~` anchors, binds `number = 5` (`0b0101`), and transitions via `number ^= 3` "
        "(`0b0101 ^ 0b0011 -> 0b0110`) to `{'number': 6}`, which remains unchanged through all "
        "four shift assertions until returning `None`.",
        "",
        "| Step | Statement | Expected Locals | Actual Locals |",
        "| --- | --- | --- | --- |",
    ]
    for idx, step in enumerate(evidence["trace_comparison"]["steps"], start=1):
        lines.append(
            f"| {idx} | `{_md_cell(step['statement'])}` | `{_md_cell(step['expected_locals'])}` | "
            f"`{_md_cell(step['actual_locals'])}` |"
        )

    lines.extend([
        "",
        "## Worked Example Displayed Output Assertions",
        "",
        "| Expression | Expected Output | Actual Output |",
        "| --- | --- | --- |",
    ])
    for item in evidence["doctest_verification"]["displayed_outputs"]:
        exp_clean = _md_cell(item["expected_output"].rstrip("\n"))
        act_clean = _md_cell(item["actual_output"].rstrip("\n"))
        lines.append(f"| `{_md_cell(item['source'])}` | `{exp_clean}` | `{act_clean}` |")

    lines.extend([
        "",
        "## Explicit Expected-vs-Actual Checks",
        "",
        f"Passed `{evidence['summary']['passed']}/{evidence['summary']['total']}` checks.",
        "",
        "| ID | Category | Inputs | Expected | Actual | Result |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for chk in evidence["checks"]:
        status = "PASS" if chk["passed"] else "FAIL"
        lines.append(
            f"| `{_md_cell(chk['id'])}` | `{_md_cell(chk['category'])}` | "
            f"`{_md_cell(chk['inputs'])}` | "
            f"`{_md_cell(chk['expected'])}` (`{chk['expected_type']}`) | "
            f"`{_md_cell(chk['actual'])}` (`{chk['actual_type']}`) | {status} |"
        )
    lines.append("")
    return "\n".join(lines)


def main():
    """Execute all R30-T007 verification checks, persist evidence, and exit non-zero on failure."""
    repo_root = Path(__file__).resolve().parents[2]
    work_dir = repo_root / "work" / TASK_ID
    work_dir.mkdir(parents=True, exist_ok=True)
    target_path = repo_root / TARGET_RELPATH

    target_python, pytest_bin, _shebang = resolve_target_python()
    env_info = probe_python_environment(target_python)
    tool_versions = collect_tool_versions(repo_root, target_python, pytest_bin, env_info)

    checks = []
    trace_comparison = {"matched": False, "steps": []}
    doctest_verification = {"attempted": 0, "failed": 0, "displayed_outputs": []}
    failures = []

    native_pytest = run_focused_pytest(repo_root, target_python, env_info)
    native_ok = (
        native_pytest["exit_code"] == 0
        and native_pytest["summary"]["tests"] == 1
        and native_pytest["summary"]["failures"] == 0
        and native_pytest["summary"]["errors"] == 0
        and native_pytest["summary"]["skipped"] == 0
    )
    checks.append(
        make_check_record(
            "native_pytest_focused",
            "native_pytest",
            TARGET_RELPATH,
            {"exit_code": 0, "tests": 1, "failures": 0, "errors": 0, "skipped": 0},
            {
                "exit_code": native_pytest["exit_code"],
                **{
                    k: native_pytest["summary"][k]
                    for k in ("tests", "failures", "errors", "skipped")
                },
            },
            native_ok,
        )
    )
    if not native_ok:
        failures.append("Focused native pytest run failed or returned unexpected test count.")

    doctest_pytest = run_focused_pytest(
        repo_root, target_python, env_info, extra_args=("--doctest-modules",)
    )
    doctest_pytest_ok = (
        doctest_pytest["exit_code"] == 0
        and doctest_pytest["summary"]["tests"] == 2
        and doctest_pytest["summary"]["failures"] == 0
        and doctest_pytest["summary"]["errors"] == 0
        and doctest_pytest["summary"]["skipped"] == 0
    )
    checks.append(
        make_check_record(
            "native_pytest_doctest_modules",
            "native_pytest",
            f"--doctest-modules {TARGET_RELPATH}",
            {"exit_code": 0, "tests": 2, "failures": 0, "errors": 0, "skipped": 0},
            {
                "exit_code": doctest_pytest["exit_code"],
                **{
                    k: doctest_pytest["summary"][k]
                    for k in ("tests", "failures", "errors", "skipped")
                },
            },
            doctest_pytest_ok,
        )
    )
    if not doctest_pytest_ok:
        failures.append("Pytest --doctest-modules run failed or returned unexpected test count.")

    style_result = check_static_style(repo_root, target_path)
    style_expected = {
        "max_line_length": 100,
        "offending_lines": [],
        "trailing_whitespace_lines": [],
        "ends_with_single_newline": True,
    }
    style_ok = style_result == style_expected
    checks.append(
        make_check_record(
            "flake8_style_contract",
            "static_style",
            TARGET_RELPATH,
            style_expected,
            style_result,
            style_ok,
        )
    )
    if not style_ok:
        failures.append(f"Static style violation: {style_result!r}")

    try:
        ast_contract = check_ast_and_doc_contract(target_path)
        checks.append(
            make_check_record(
                "ast_and_doc_contract",
                "static_ast",
                TARGET_RELPATH,
                True,
                ast_contract["anchors_present"] and ast_contract["zero_arg_signature"],
                True,
            )
        )
    except (AssertionError, SyntaxError) as exc:
        checks.append(
            make_check_record(
                "ast_and_doc_contract",
                "static_ast",
                TARGET_RELPATH,
                True,
                f"{type(exc).__name__}: {exc}",
                False,
            )
        )
        failures.append(f"AST/doc contract failed ({type(exc).__name__}): {exc}")

    try:
        target_module, newly_loaded = import_target_module_isolated(repo_root)
        checks.append(
            make_check_record(
                "isolated_module_import",
                "isolation",
                TARGET_MODULE_NAME,
                True,
                all(
                    name in {"src", "src.operators", TARGET_MODULE_NAME}
                    for name in newly_loaded
                ),
                True,
            )
        )

        source_lines = target_path.read_text(encoding="utf-8").splitlines()
        discovered_doctests = find_module_doctests(target_module)
        with block_external_io():
            guard_triggered = False
            try:
                open("nonexistent.txt", "r", encoding="utf-8")
            except AssertionError:
                guard_triggered = True
            checks.append(
                make_check_record(
                    "external_io_mock_guard",
                    "mock_guard",
                    "builtins.open inside block_external_io()",
                    True,
                    guard_triggered,
                    guard_triggered,
                )
            )
            if not guard_triggered:
                failures.append("External I/O mock guard failed to intercept open().")

            target_fn = getattr(target_module, TARGET_FUNCTION_NAME)
            repeat_returns = [target_fn(), target_fn()]
            repeat_ok = repeat_returns == [None, None]
            checks.append(
                make_check_record(
                    "target_repeatability_mocked_io",
                    "repeatability",
                    "test_bitwise_operators() x2",
                    [None, None],
                    repeat_returns,
                    repeat_ok,
                )
            )
            if not repeat_ok:
                failures.append(f"Unexpected return values: {repeat_returns!r}")

            captured_trace, trace_ret = run_traced_execution(target_fn, source_lines)
            trace_ok = captured_trace == EXPECTED_HAND_TRACE and trace_ret is None
            trace_comparison = {
                "matched": trace_ok,
                "return_value": repr(trace_ret),
                "steps": [
                    {
                        "statement": exp_stmt,
                        "expected_locals": exp_locals,
                        "actual_statement": act_stmt if idx < len(captured_trace) else None,
                        "actual_locals": act_locals if idx < len(captured_trace) else None,
                    }
                    for idx, (exp_stmt, exp_locals) in enumerate(EXPECTED_HAND_TRACE)
                    for act_stmt, act_locals in (
                        [captured_trace[idx]]
                        if idx < len(captured_trace)
                        else [(None, None)]
                    )
                ],
            }
            checks.append(
                make_check_record(
                    "hand_vs_traced_execution",
                    "execution_trace",
                    "sys.settrace(test_bitwise_operators)",
                    True,
                    trace_ok,
                    trace_ok,
                )
            )
            if not trace_ok:
                failures.append(
                    f"Trace mismatch: expected {EXPECTED_HAND_TRACE!r}, got {captured_trace!r}"
                )

            mocked_outputs = execute_doctest_examples_mocked_io(discovered_doctests)
            checks.append(
                make_check_record(
                    "doctest_examples_strict_mocked_io",
                    "documentation_example",
                    "compile/exec doctest examples inside block_external_io()",
                    len(EXPECTED_DOCTEST_DISPLAYED_OUTPUTS),
                    len(mocked_outputs),
                    len(mocked_outputs) == len(EXPECTED_DOCTEST_DISPLAYED_OUTPUTS),
                )
            )

            for case_id, category, op_symbol, lhs, rhs, expected in BITWISE_CASES:
                actual = PYTHON_BITWISE_OPS[op_symbol](lhs, rhs)
                oracle_actual = independent_bitwise_oracle(op_symbol, lhs, rhs)
                py_ok = type(actual) is int and actual == expected
                ora_ok = type(oracle_actual) is int and oracle_actual == expected
                expr = f"~{lhs}" if op_symbol == "~" else f"{lhs} {op_symbol} {rhs}"
                checks.append(
                    make_check_record(
                        case_id, category, expr, expected, actual, py_ok
                    )
                )
                checks.append(
                    make_check_record(
                        f"{case_id}_oracle",
                        f"{category}_oracle",
                        expr,
                        expected,
                        oracle_actual,
                        ora_ok,
                    )
                )
                if not py_ok or not ora_ok:
                    failures.append(
                        f"{case_id} ({expr}): expected {expected!r}, "
                        f"python={actual!r}, oracle={oracle_actual!r}"
                    )

        doctest_verification = execute_and_assert_doctest(discovered_doctests)
        checks.append(
            make_check_record(
                "doctest_worked_example_output",
                "documentation_example",
                "doctest.DocTestRunner(test_bitwise_operators.__doc__)",
                len(EXPECTED_DOCTEST_DISPLAYED_OUTPUTS),
                len(doctest_verification["displayed_outputs"]),
                True,
            )
        )
    except Exception as exc:  # noqa: BLE001
        failures.append(f"In-process verification failure: {exc}")
        checks.append(
            make_check_record(
                "in_process_execution",
                "error",
                TARGET_MODULE_NAME,
                "no exception",
                repr(exc),
                False,
            )
        )

    passed_count = sum(1 for item in checks if item["passed"])
    total_count = len(checks)
    overall_ok = not failures and passed_count == total_count

    evidence = {
        "task_id": TASK_ID,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "overall_verdict": "PASS" if overall_ok else "FAIL",
        "tool_versions": tool_versions,
        "baseline_contract": BASELINE_CONTRACT,
        "native_pytest": native_pytest,
        "doctest_pytest": doctest_pytest,
        "trace_comparison": trace_comparison,
        "doctest_verification": doctest_verification,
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
        f"native pytest={native_pytest['summary']['tests']} tests, "
        f"doctest pytest={doctest_pytest['summary']['tests']} tests)"
    )
    if failures:
        for item in failures:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
